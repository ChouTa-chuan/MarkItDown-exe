"""A10 反例：來源變動、漏檔、比較值造假與 metadata 截斷都不可冒充證據。"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import microsoft_runtime as ms


class MicrosoftProbeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.bundle = self.root/'bundle'
        self.redist = self.root/'VC/Redist/MSVC/14.44/x64/Microsoft.VC143.CRT'
        self.redist.mkdir(parents=True)
        self.names = ms.targets()
        rows = []
        for index, name in enumerate(self.names):
            file = self.bundle/'_internal'/name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(('synthetic runtime '+str(index)).encode())
            reference = self.redist/ms.official_name(name)
            reference.write_bytes(b'synthetic official comparison')
            rows.append(dict(file=name, source_directory=str(file.parent), origin='python-runtime',
                             distributions=[], bundled_sha256=ms.digest(file), source_sha256=ms.digest(file)))
        self.review = dict(profile='base', accepted=True, selection=dict(source_commit='a'*40),
                           classification_input=dict(report=dict(native_files=rows)))
        basis = self.root/ms.BASIS_PATH
        basis.parent.mkdir(parents=True)
        basis.write_text(json.dumps(self.review))
        registry = self.root/'packaging/redistribution/obligations.json'
        registry.parent.mkdir(parents=True)
        registry.write_text(json.dumps(dict(profiles=dict(base=dict(entries=[dict(id='base-microsoft',native_files=self.names)])))))
        self.identities = lambda paths: {p:dict(company='Microsoft Corporation',file_version='14.0.0.0',
                                                 signature_status='Valid',signer='CN=Microsoft, O=Microsoft Corporation') for p in paths}

    def probe(self):
        with patch.object(ms.sys, 'platform', 'win32'):
            return ms.probe(self.bundle, self.review, root=self.root, redist=self.redist, identity=self.identities)

    def test_each_renamed_copy_is_separate_and_mismatch_is_not_approval(self):
        report = self.probe()
        ms.validate_probe(report)
        self.assertEqual(len(report['files']),14)
        self.assertEqual(sum(r['renamed'] for r in report['files']),2)
        self.assertEqual(sum(r['matches_official'] for r in report['files']),0)
        self.assertTrue(all(report[f] is False for f in ms.FLAGS))

    def test_rejects_mutated_bundle(self):
        (self.bundle/'_internal'/self.names[0]).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'differs from provenance'):
            self.probe()

    def test_rejects_missing_runtime(self):
        (self.bundle/'_internal'/self.names[0]).unlink()
        with self.assertRaisesRegex(ValueError,'Missing runtime'):
            self.probe()

    def test_rejects_missing_official_reference(self):
        (self.redist/ms.official_name(self.names[0])).unlink()
        with self.assertRaisesRegex(ValueError,'reference missing'):
            self.probe()

    def test_a6_mismatch_does_not_reuse_historical_identity(self):
        path = self.root/ms.BASIS_PATH
        basis = json.loads(path.read_text())
        basis['classification_input']['report']['native_files'][0]['bundled_sha256'] = 'b'*64
        path.write_text(json.dumps(basis))
        report = self.probe()
        self.assertFalse(report['files'][0]['matches_a6'])
        self.assertEqual(report['files'][0]['identity']['file_version'],'14.0.0.0')

    def test_failed_signature_stays_an_explicit_gap(self):
        self.identities = lambda paths: {p:dict(identity_error='Signature query failed') for p in paths}
        report = self.probe()
        self.assertIn('identity_error',report['files'][0]['identity'])
        self.assertNotIn('signature_status',report['files'][0]['identity'])

    def test_transport_roundtrip_rejects_missing_duplicate_and_out_of_range_parts(self):
        report = self.probe()
        parts = ms.encoded_parts(report)
        self.assertEqual(ms.decode_parts(parts),report)
        for broken in ([],parts[:-1],parts+[parts[0]], [{**p,'part':len(parts)+1} for p in parts]):
            with self.assertRaises(ValueError):
                ms.decode_parts(broken)

    def test_transport_rejects_changed_digest_or_source(self):
        parts = ms.encoded_parts(self.probe())
        for key,value in [('sha256','0'*64),('source_commit','b'*40)]:
            broken = [{**p,key:value} for p in parts]
            with self.assertRaises(ValueError):
                ms.decode_parts(broken)

    def test_rejects_forged_official_match_and_renamed_marker(self):
        report = self.probe()
        for key,value in [('matches_official',True),('official_sha256','b'*64),('renamed',True)]:
            broken = copy.deepcopy(report)
            broken['files'][0][key] = value
            with self.assertRaises(ValueError):
                ms.validate_probe(broken)

    def test_probe_cannot_publish_product_approval(self):
        for flag in ms.FLAGS:
            report = self.probe()
            report[flag] = True
            with self.assertRaisesRegex(ValueError,'Invalid Microsoft probe'):
                ms.encoded_parts(report)

    def test_missing_or_duplicate_copy_is_rejected(self):
        for action in ('missing','duplicate'):
            report = self.probe()
            if action == 'missing':
                report['files'].pop()
            else:
                report['files'][-1] = report['files'][0]
            with self.assertRaises(ValueError):
                ms.validate_probe(report)

    def catalog_fixture(self):
        report = self.probe()
        def pin(name, value):
            path = self.root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps(value))
            return dict(path=name,sha256=ms.digest(path))
        probe_ref = pin('evidence/probe.json',report)
        notice = pin('evidence/terms.txt','Synthetic terms, not legal evidence')
        import embedded_components
        lock_path = 'packaging/profiles/base-windows-runtime.txt'
        target = self.root/lock_path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((ROOT/lock_path).read_bytes())
        lock = embedded_components.read_lock(target)
        containers = {d:dict(version=lock[d]['version'],sha256=sorted(lock[d]['hashes'])[0])
                      for d in ['numpy','pandas','pyside6-essentials','shiboken6']}
        catalog = dict(schema_version=1,profile='base',registry_entry='base-microsoft',
                       source_commit=self.review['selection']['source_commit'],
                       basis=dict(path=ms.BASIS_PATH,sha256=ms.digest(self.root/ms.BASIS_PATH)),
                       probe=probe_ref,files=report['files'],references=report['references'],
                       lock=dict(path=lock_path,sha256=ms.digest(target)),containers=containers,
                       version_basis='pe-version-resource',documents=[dict(snapshot=notice)],
                       unverified_terms=False,legal_approval=False)
        entry = dict(native_files=self.names,requires_user_decision=True,status='evidence_complete',
                     evidence=[dict(path=ms.CATALOG_PATH,sha256='0'*64)])
        return catalog, entry

    def test_catalog_binds_fourteen_copies_and_does_not_require_matching_newer_redist(self):
        catalog, entry = self.catalog_fixture()
        result = ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)
        self.assertEqual(result['identity_gaps'],[])
        self.assertEqual(result['official_matches'],0)
        self.assertFalse(result['legal_approval'])

    def test_catalog_rejects_missing_copy_and_changed_observation(self):
        for mode in ('missing','changed'):
            catalog, entry = self.catalog_fixture()
            if mode == 'missing':
                catalog['files'].pop()
            else:
                catalog['files'][0]['identity']['file_version'] = 'invented'
            with self.assertRaises(ValueError):
                ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)

    def write_probe(self, report, name):
        path = self.root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(report))
        return dict(path=name,sha256=ms.digest(path))

    def test_probe_basis_source_must_equal_the_catalog_source(self):
        # A13b 收回放寬：探測記錄的基準來源必須等於目錄（登記表）來源，不能只是基準檔自洽。
        catalog, entry = self.catalog_fixture()
        report = self.probe()
        report['basis']['source_commit'] = 'f'*40
        catalog['probe'] = self.write_probe(report, 'evidence/probe-wrong-basis.json')
        with self.assertRaisesRegex(ValueError,'Probe basis source differs'):
            ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)

    def test_probe_basis_document_must_match_its_recorded_hash(self):
        catalog, entry = self.catalog_fixture()
        report = self.probe()
        report['basis']['sha256'] = 'e'*64
        catalog['probe'] = self.write_probe(report, 'evidence/probe-wrong-hash.json')
        with self.assertRaisesRegex(ValueError,'Probe basis differs'):
            ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)

    def test_probe_from_an_old_candidate_basis_is_rejected(self):
        # 反例：基準檔換成舊候選（來源 f*40，與目錄來源 a*40 不同）。探測與目錄都綁同一份舊基準，
        # 雜湊一致也必須拒絕；這正是 A12 放寬曾允許、A13b 收回的情形。
        old = dict(self.review, selection=dict(source_commit='f'*40))
        (self.root/ms.BASIS_PATH).write_text(json.dumps(old))
        catalog, entry = self.catalog_fixture()
        report = self.probe()
        self.assertEqual(report['basis']['source_commit'], 'f'*40)
        catalog['basis'] = dict(path=ms.BASIS_PATH, sha256=ms.digest(self.root/ms.BASIS_PATH))
        catalog['probe'] = self.write_probe(report, 'evidence/probe-old-candidate.json')
        with self.assertRaisesRegex(ValueError,'Probe basis source differs'):
            ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)

    def test_catalog_rejects_changed_terms_and_probe_bytes(self):
        for target in ('documents','probe'):
            catalog, entry = self.catalog_fixture()
            ref = catalog['probe'] if target == 'probe' else catalog['documents'][0]['snapshot']
            (self.root/ref['path']).write_text('changed')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):
                ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)

    def test_catalog_cannot_close_with_signature_gap_or_unverified_terms(self):
        self.identities = lambda paths: {p:dict(identity_error='Signature query failed') for p in paths}
        catalog, entry = self.catalog_fixture()
        with self.assertRaisesRegex(ValueError,'must stay open'):
            ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)
        entry['status'] = 'open'
        self.assertTrue(ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)['identity_gaps'])
        catalog['unverified_terms'] = True
        entry['status'] = 'evidence_complete'
        with self.assertRaises(ValueError):
            ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)

    def test_catalog_rejects_unlocked_wheel_container(self):
        catalog, entry = self.catalog_fixture()
        catalog['containers']['numpy']['sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError,'differs from lock'):
            ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)

    def test_known_qt_signer_is_a_review_fact_and_does_not_override_a13(self):
        self.identities = lambda paths: {p:dict(company='Microsoft Corporation',file_version='14.0',
                                              signature_status='Valid',signer='CN=The QT Company Oy, O=The QT Company Oy')
                                         for p in paths}
        catalog, entry = self.catalog_fixture()
        # 官方 Redist 身分由 Microsoft 簽署；此反例只改來源複本的簽署者。
        path = self.root/catalog['probe']['path']
        observed = json.loads(path.read_text())
        for ref in observed['references'].values():
            ref['identity']['signer'] = 'CN=Microsoft, O=Microsoft Corporation'
        path.write_text(json.dumps(observed))
        catalog['probe']['sha256'] = ms.digest(path)
        catalog['references'] = observed['references']
        result = ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)
        self.assertEqual(result['identity_gaps'],[])
        self.assertEqual(len(result['signature_review_files']),14)
        self.assertFalse(result['legal_approval'])

    def test_catalog_preserves_a13_user_decision_requirement(self):
        catalog, entry = self.catalog_fixture()
        entry['requires_user_decision'] = False
        with self.assertRaisesRegex(ValueError,'A13 user decision'):
            ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)
        entry['requires_user_decision'] = True
        catalog['legal_approval'] = True
        with self.assertRaisesRegex(ValueError,'premature legal approval'):
            ms.check_catalog(catalog,report=self.review,entry=entry,root=self.root)

    def test_installed_terms_preserve_original_bytes_and_exclude_unrelated_license(self):
        english = self.root/'Licenses/1033/license.txt'
        english.parent.mkdir(parents=True)
        raw = b'MICROSOFT SOFTWARE LICENSE TERMS\r\nMICROSOFT VISUAL STUDIO ENTERPRISE 2022\r\nOriginal terms\r\n'
        english.write_bytes(raw)
        (english.parent/'license.other.txt').write_text('Third party license')
        result = ms.installed_terms(self.redist)
        self.assertEqual(len(result['documents']),1)
        import base64
        self.assertEqual(base64.b64decode(result['documents'][0]['content_base64']),raw)

    def source_fixture(self, version='1'):
        from types import SimpleNamespace
        basis = self.root/ms.BASIS_PATH
        report = json.loads(basis.read_text())
        for row in report['classification_input']['report']['native_files']:
            row.update(origin='installed-wheel',distributions=[dict(name='synthetic',version='1')])
        basis.write_text(json.dumps(report))
        return SimpleNamespace(version=version,locate_file=lambda name:self.bundle/'_internal'/name)

    def test_source_reconstruction_is_explicit_and_hash_bound_to_a6(self):
        dist = self.source_fixture()
        with patch.object(ms.sys,'platform','win32'), patch.object(ms,'find_vc_redist',return_value=self.redist), \
             patch.object(ms.importlib.metadata,'distribution',return_value=dist), patch.object(ms,'describe',self.identities):
            report = ms.probe_sources(self.review['selection'],root=self.root)
        ms.validate_probe(report)
        self.assertEqual(report['observation_scope'],'installed-source-reconstruction')
        self.assertTrue(all(r['matches_a6'] for r in report['files']))
        self.assertTrue(all(report[f] is False for f in ms.FLAGS))

    def test_source_reconstruction_rejects_other_wheel_version(self):
        dist = self.source_fixture(version='2')
        with patch.object(ms.sys,'platform','win32'), patch.object(ms,'find_vc_redist',return_value=self.redist), \
             patch.object(ms.importlib.metadata,'distribution',return_value=dist), \
             self.assertRaisesRegex(ValueError,'differs from A6'):
            ms.probe_sources(self.review['selection'],root=self.root)

    def test_repository_catalog_is_wired_to_gates_and_preserves_qt_signer_findings(self):
        import redistribution_gates as gates
        registry = gates.read_json(gates.REGISTRY)
        # 登記表綁 B3-9 候選 X（4807d0c）；探測基準為同一候選的審閱。A6 與 A10 的探測只作歷史輸入。
        report = gates.read_json(ROOT/'docs/development-records/runs/f7a-y-review-2026-12-21/base-source-review.json')
        result = gates.assess(report,registry)
        self.assertEqual(result['microsoft_catalogs'][0]['files'],14)
        self.assertFalse(result['runtime_sbom_complete'])
        self.assertTrue(result['runtime_sbom_disclosed'])
        self.assertTrue(result['redistribution_approved'])
        # 2026-12-22 base-clean-machine-manual 已依使用者決定關閉，base 的 release_ready 為 True。
        self.assertTrue(result['release_ready'])
        entry = next(e for e in registry['profiles']['base']['entries'] if e['id']=='base-microsoft')
        self.assertTrue(entry['requires_user_decision'])
        # A13-1 決定寫入：條目為 user_approved，決定列引用固定存檔 D 節的原文一行。
        self.assertEqual(entry['status'],'user_approved')
        self.assertTrue(entry['decision_source']['quote'].startswith('| 2026-11-18 | 使用者 A13 決定 | A13-1（base-microsoft）'))
        catalog = gates.read_json(ROOT/ms.CATALOG_PATH)
        qt_signed = [r for r in catalog['files'] if 'O=The QT Company Oy' in r['identity'].get('signer','')]
        self.assertEqual(len(qt_signed),9)
        self.assertTrue(all(r['identity']['signature_status']=='Valid' for r in qt_signed))
        self.assertEqual(result['microsoft_catalogs'][0]['identity_gaps'],[])
        self.assertEqual(set(result['microsoft_catalogs'][0]['signature_review_files']),{r['file'] for r in qt_signed})

    def test_probe_refuses_non_windows(self):
        with patch.object(ms.sys,'platform','linux'), self.assertRaisesRegex(ValueError,'requires Windows'):
            ms.probe(self.bundle,self.review,root=self.root,redist=self.redist)


class CpuMicrosoftProbeTests(unittest.TestCase):
    """B3-9b2c：cpu 專用探測只含登記表 cpu-microsoft 的六個候選檔，另產新檔，不改 base 的十四檔探測。

    以合成來源模擬已安裝的 wheel、Python 執行期與官方 Redist；只驗證流程與拒絕條件，不宣稱 Windows 實機結果。
    """
    VERSIONS = {'shapely': '2.2.0', 'numpy': '2.5.4'}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.site = self.root/'site'
        self.base_prefix = self.root/'python'
        self.redist = self.root/'VC/Redist/MSVC/14.44/x64/Microsoft.VC143.CRT'
        self.redist.mkdir(parents=True)
        self.base_prefix.mkdir()
        self.cpu_names = list(ms.CPU_FILES)
        rows = []
        for name in self.cpu_names:
            # 官方參考以小寫檔名放置；系統來源以候選的原始大小寫放置（Windows 不分大小寫，Linux 測試需分開）。
            reference = self.redist/ms.official_name(name)
            if not reference.exists():
                reference.write_bytes(b'synthetic official comparison')
            source = self._source(name)
            source.parent.mkdir(parents=True, exist_ok=True)
            if not source.exists():
                source.write_bytes(('synthetic cpu runtime '+name).encode())
            digest = ms.digest(source)
            rows.append(dict(file=name, origin=self._origin(name), distributions=self._owners(name),
                             bundled_sha256=digest, source_sha256=digest, source_directory=str(source.parent)))
        self.basis = self.root/ms.CPU_BASIS_PATH
        self.basis.parent.mkdir(parents=True)
        self.basis.write_text(json.dumps(dict(profile='cpu', accepted=True, selection=dict(source_commit='a'*40),
                                              classification_input=dict(report=dict(native_files=rows)))))
        registry = self.root/'packaging/redistribution/obligations.json'
        registry.parent.mkdir(parents=True)
        registry.write_text(json.dumps(dict(profiles=dict(
            base=dict(entries=[dict(id='base-microsoft', native_files=['vcruntime140.dll'])]),
            cpu=dict(entries=[dict(id='cpu-microsoft', native_files=self.cpu_names)])))))
        self.identities = lambda paths: {p: dict(company='Microsoft Corporation', file_version='14.0.0.0',
                                                 signature_status='Valid', signer='CN=Microsoft, O=Microsoft Corporation')
                                         for p in paths}

    def _origin(self, name):
        if name.startswith(('numpy.libs/', 'Shapely.libs/')):
            return 'installed-wheel'
        return 'python-runtime' if name.startswith('vcruntime') else 'system-native'

    def _owners(self, name):
        if name.startswith('numpy.libs/'):
            return [dict(name='numpy', version=self.VERSIONS['numpy'])]
        if name.startswith('Shapely.libs/'):
            return [dict(name='shapely', version=self.VERSIONS['shapely'])]
        return []

    def _source(self, name):
        origin = self._origin(name)
        if origin == 'installed-wheel':
            return self.site/name
        if origin == 'python-runtime':
            return self.base_prefix/name
        return self.redist/name

    def probe(self, profile='cpu'):
        site = self.site
        versions = self.VERSIONS

        class Dist:
            def __init__(self, name):
                self.version = versions[name]

            def locate_file(self, name):
                return site/name
        with patch.object(ms.sys, 'platform', 'win32'), \
                patch.object(ms, 'find_vc_redist', lambda: self.redist), \
                patch.object(ms.sys, 'base_prefix', str(self.base_prefix)), \
                patch.object(ms.importlib.metadata, 'distribution', lambda name: Dist(name)), \
                patch.object(ms, 'describe', self.identities):
            return ms.probe_sources(dict(source_commit='a'*40), root=self.root, profile=profile)

    def test_cpu_probe_contains_exactly_the_six_candidate_files(self):
        report = self.probe()
        ms.validate_probe(report)
        self.assertEqual(report['profile'], 'cpu')
        self.assertEqual(report['basis']['path'], ms.CPU_BASIS_PATH)
        self.assertEqual({r['file'] for r in report['files']}, set(ms.CPU_FILES))
        self.assertEqual(len(report['files']), 6)
        self.assertEqual(sum(r['renamed'] for r in report['files']), 2)
        self.assertTrue(all(report[f] is False for f in ms.FLAGS))
        self.assertFalse(any('PySide' in r['file'] or 'shiboken' in r['file'] for r in report['files']))

    def test_cpu_probe_rejects_base_shape_and_mixed_pyside_rows(self):
        base_like = self.probe()
        base_like['profile'] = 'base'
        with self.assertRaisesRegex(ValueError, 'Probe basis differs'):
            ms.validate_probe(base_like)
        report = self.probe()
        extra = copy.deepcopy(report['files'][0])
        extra['file'] = 'PySide6/MSVCP140.dll'
        extra['official_name'] = 'msvcp140.dll'
        report['files'].append(extra)
        with self.assertRaisesRegex(ValueError, 'exactly six'):
            ms.validate_probe(report)
        swapped = self.probe()
        swapped['files'][0]['file'] = 'PySide6/MSVCP140.dll'
        swapped['files'][0]['official_name'] = 'msvcp140.dll'
        with self.assertRaisesRegex(ValueError, 'only the CPU candidate'):
            ms.validate_probe(swapped)

    def test_cpu_probe_rejects_base_basis_and_base_count(self):
        report = self.probe()
        report['basis']['path'] = ms.BASIS_PATH
        with self.assertRaisesRegex(ValueError, 'Probe basis differs'):
            ms.validate_probe(report)
        report = self.probe()
        report['files'] = report['files'][:5]
        with self.assertRaisesRegex(ValueError, 'exactly six'):
            ms.validate_probe(report)

    def test_base_profile_constants_are_unchanged(self):
        self.assertEqual(ms.PROFILE_ENTRIES['base'], dict(entry='base-microsoft', basis=ms.BASIS_PATH, count=14,
                                                          count_message='Probe must contain exactly fourteen separate files'))

    def test_probe_sources_refuses_unknown_profile_and_non_windows(self):
        with self.assertRaisesRegex(ValueError, 'Unknown Microsoft probe profile'):
            self.probe('gpu')
        with patch.object(ms.sys, 'platform', 'linux'), self.assertRaisesRegex(ValueError, 'requires Windows'):
            ms.probe_sources(dict(source_commit='a'*40), root=self.root, profile='cpu')

    def test_registry_cpu_entry_matches_the_constant_and_base_stays_fourteen(self):
        self.assertEqual(sorted(ms.targets(ms.ROOT, 'cpu')), sorted(ms.CPU_FILES))
        self.assertEqual(len(ms.targets(ms.ROOT, 'cpu')), 6)
        self.assertEqual(len(ms.targets(ms.ROOT)), 14)

    def test_shapely_renamed_copy_maps_to_official_msvcp140(self):
        self.assertEqual(ms.official_name('Shapely.libs/msvcp140-0fa7eb792d3fbcf2233e4ea47e9144b9.dll'), 'msvcp140.dll')
        self.assertEqual(ms.official_name('Shapely.libs/geos_c-6dd9fd915eef8a7928285416bef1e666.dll'),
                         'geos_c-6dd9fd915eef8a7928285416bef1e666.dll')


class MicrosoftEvidenceWorkflowTests(unittest.TestCase):
    """B3-6d6a：靜態檢查 microsoft-runtime-evidence.yml 的 cpu job 已接上 cpu 專用探測。

    只做 YAML 解析與規則比對，不執行 workflow（hosted Windows 的實際執行未在本機驗證）。
    """

    WORKFLOW = ROOT/'.github'/'workflows'/'microsoft-runtime-evidence.yml'
    STEP_NAME = 'Observe CPU Microsoft runtime copies against the official Redist'
    COMMAND = 'scripts/microsoft_runtime.py --installed-sources --profile cpu'
    OUTPUT = 'out/cpu-evidence-reports/microsoft-runtime-cpu.json'

    @classmethod
    def setUpClass(cls):
        cls.text = cls.WORKFLOW.read_text(encoding='utf-8')
        cls.document = yaml.safe_load(cls.text)
        cls.cpu_steps = cls.document['jobs']['cpu-evidence']['steps']

    def _step(self, name):
        found = [s for s in self.cpu_steps if s.get('name') == name]
        self.assertEqual(len(found), 1, 'cpu-evidence must contain exactly one step named '+name)
        return found[0]

    def test_cpu_probe_step_runs_cpu_profile_with_pinned_source_and_output(self):
        step = self._step(self.STEP_NAME)
        self.assertEqual(step.get('shell'), 'pwsh')
        self.assertEqual(step['env']['EXPECTED_SOURCE'], '${{ github.sha }}')
        self.assertIn(self.COMMAND, step['run'])
        self.assertIn('--expected-source "$env:EXPECTED_SOURCE"', step['run'])
        self.assertIn('--output '+self.OUTPUT, step['run'])
        self.assertIn('out/cpu-evidence-env/Scripts/python.exe', step['run'])
        self.assertNotIn('--bundle', step['run'])
        self.assertNotIn('--source-review', step['run'])
        self.assertNotIn('--basis', step['run'])

    def test_cpu_probe_step_runs_after_observations_and_before_upload(self):
        names = [s.get('name') for s in self.cpu_steps]
        index = names.index(self.STEP_NAME)
        upload = [i for i, s in enumerate(self.cpu_steps) if str(s.get('uses', '')).startswith('actions/upload-artifact@')]
        self.assertEqual(len(upload), 1)
        self.assertLess(index, upload[0])
        self.assertIn('Observe CPU build declarations and loaded native modules', names[:index])

    def test_cpu_probe_output_is_uploaded_under_the_unchanged_artifact_name(self):
        upload = self.cpu_steps[-1]
        self.assertEqual(upload['uses'], 'actions/upload-artifact@v4')
        self.assertEqual(upload['with']['name'], 'cpu-native-observation-reports')
        self.assertEqual(upload['with']['path'], 'out/cpu-evidence-reports/')
        self.assertTrue(self.OUTPUT.startswith(upload['with']['path']))
        self.assertEqual(upload['with']['retention-days'], 7)

    def test_cpu_probe_does_not_upload_or_copy_runtime_binaries(self):
        step = self._step(self.STEP_NAME)
        self.assertNotRegex(step['run'], r'(?i)copy-item|\bcp\b|\.dll')
        for job in self.document['jobs'].values():
            for s in job.get('steps', []):
                if str(s.get('uses', '')).startswith('actions/upload-artifact@'):
                    self.assertNotRegex(str(s['with'].get('path', '')), r'(?i)\.dll|_internal')

    def test_base_probe_step_still_uses_the_base_profile(self):
        base = self.document['jobs']['evidence']['steps']
        probe = [s for s in base if 'microsoft_runtime.py' in str(s.get('run', ''))]
        self.assertEqual(len(probe), 1)
        self.assertNotIn('--profile', probe[0]['run'])
        self.assertIn('out/microsoft-reports/microsoft-runtime.json', probe[0]['run'])


if __name__ == '__main__':
    unittest.main()
