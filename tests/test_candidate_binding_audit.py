"""B3-9c：合成證據及 A13b 歷史差異皆可重跑，不使用產品或真實使用者文件。"""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import candidate_binding_audit as audit

X = '1' * 40
SHA = '2' * 64
NATIVE = 'native.dll'
BUNDLE = '_internal/desktop_app/data/licenses/known-gaps.json'
LICENSE = 'src/desktop_app/data/licenses/known-gaps.json'
ROW = '_internal/native.dll'
OBS = 'evidence/windows-observation.json'
ORIGIN = 'evidence/origin-known-review.json'
CAT = 'packaging/embedded/base-windows.json'
ARCHIVE = 'docs/history/status/2026-12-08-approval.md'


class CandidateBindingAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = X
        self.license = self.write(LICENSE, '{}')
        self.origin = self.write(ORIGIN, {'rows':[{'path':ROW,'sha256':SHA}]})
        self.obs = self.write(OBS, {'check':'cpu-native-observation','records':{
            'example':{'binaries':{NATIVE:SHA}}}})
        self.archive = self.write(ARCHIVE, '固定決定\n')
        self.refs = {}
        self.make_reviews()
        self.cat = self.write(CAT, {'profile':'base','source_commit':X,'source_review':self.refs['base']})
        self.entries = {
            'base': [
                {'id':'base-binding','status':'evidence_complete',
                 'evidence':[self.refs['base'],self.license,self.origin,self.obs,self.cat],
                 'decision_source':{**self.archive,'quote':'範例'}},
                {'id':'base-open', 'status':'open','evidence':[self.write('evidence/open.txt','示例')]},
            ],
            'cpu': [{'id':'cpu-binding','status':'evidence_complete','evidence':[self.refs['cpu']]}],
        }
        self.update_registry()
        es,_,_,_ = audit.enumerate_evidence(self.root)
        self.manifest = dict(schema_version=1,source_commit=X,reviews=self.refs,rows=[])
        by_path = {
            self.license['path']:{'rule':'bundled','bundle_path':BUNDLE},
            self.origin['path']: {'rule':'row-hashes'}, self.obs['path']:{'rule':'native-sha'},
            self.cat['path']:{'rule':'catalog-source'}, self.archive['path']:{'rule':'decision-archive'},
        }
        for e in es:
            if e.blocking:
                self.manifest['rows'].append(
                    {k:getattr(e,k) for k in ('profile','owner','location','path','sha256')}
                    | by_path.get(e.path,{'rule':'candidate-review'}))

    def write(self,name,value):
        p = self.root / name
        p.parent.mkdir(parents=True,exist_ok=True)
        data = (value if isinstance(value,str) else json.dumps(value,ensure_ascii=False)).encode()
        p.write_bytes(data)
        return dict(path=name,sha256=hashlib.sha256(data).hexdigest())

    def make_reviews(self, *, review_source=X, add_disclosure=True, pin=True, event='workflow_dispatch', attachments=()):
        for profile in ('base','cpu'):
            inventory = [{'path':ROW,'sha256':SHA}]
            if profile=='base' and add_disclosure:
                inventory.append({'path':BUNDLE,'sha256':self.license['sha256']})
            if profile == 'cpu':
                inventory.extend(attachments)
            raw = dict(profile=profile,source_commit=review_source,
                       native_files=[{'file':NATIVE,'bundled_sha256':SHA}],
                       candidate_inventory={'files':inventory})
            payload = dict(check='candidate-source-review',schema_version=1,accepted=True,profile=profile,
                           selection=dict(source_commit=review_source,explicitly_pinned=pin,event=event),
                           classification_input={'report':raw},
                           classification={'files':[dict(path=ROW,sha256=SHA,status='origin-known')]})
            self.refs[profile] = self.write(f'evidence/{profile}-source-review.json',payload)

    def update_registry(self):
        self.write(audit.REGISTRY,dict(schema_version=3,profiles={p:dict(source_commit=self.source,entries=e)
                                                                for p,e in self.entries.items()}))

    def rebind(self,old,new):
        for es in self.entries.values():
            for e in es:
                e['evidence'] = [new if r['path']==old['path'] else r for r in e['evidence']]
        self.update_registry()
        for row in self.manifest['rows']:
            if row['path']==old['path']:
                row.update(new)

    def assert_blocked(self, reason, *, owner=None):
        r = audit.audit(self.root,self.manifest)
        self.assertFalse(r['accepted'])
        self.assertTrue(any(row['status']==audit.FAIL and row['reason']==reason
                            and row['blocking'] and (owner is None or row['owner']==owner)
                            for row in r['rows']),r)

    def test_synthetic_positive_and_open_entries(self):
        r = audit.audit(self.root,self.manifest)
        self.assertTrue(r['accepted'])
        self.assertTrue(r['completed'])
        self.assertTrue(any(x['status']==audit.SKIP and not x['blocking'] for x in r['rows']))

    def test_old_source_review_rejected_even_if_hash_is_current(self):
        old = self.refs.copy()
        self.make_reviews(review_source='3'*40)
        for p in old:
            self.rebind(old[p],self.refs[p])
        self.assert_blocked(audit.BAD_REVIEW,owner='候選審閱')

    def test_unpinned_or_wrong_event_rejected(self):
        for pin,event in ((False,'workflow_dispatch'),(True,'pull_request')):
            with self.subTest(pin=pin,event=event):
                old = self.refs.copy()
                self.make_reviews(pin=pin,event=event)
                for p in old:
                    self.rebind(old[p],self.refs[p])
                self.assert_blocked(audit.BAD_REVIEW,owner='候選審閱')

    def test_a13c_outer_hash_updated_but_old_row_rejected(self):
        stale = self.write(ORIGIN,{'rows':[{'path':ROW,'sha256':'8'*64}]})
        self.rebind(self.origin,stale)
        self.assert_blocked(audit.BAD_ROWS,owner='base-binding')

    def test_a13c_row_set_must_match_exactly(self):
        for rows in ([],[{'path':ROW,'sha256':SHA},{'path':'extra.pyd','sha256':SHA}]):
            with self.subTest(rows=rows):
                self.rebind(self.origin,self.write(ORIGIN,{'rows':rows}))
                self.assert_blocked(audit.BAD_ROWS)

    def test_disclosure_not_in_candidate_rejected(self):
        old = self.refs.copy()
        self.make_reviews(add_disclosure=False)
        for p in old:
            self.rebind(old[p],self.refs[p])
        self.assert_blocked(audit.BAD_BUNDLE)

    def test_v6_pin_and_both_packaged_model_attachments(self):
        paths = [f'packaging/ocr-models/{name}' for name in audit.ATTACHMENTS]
        refs = [self.write(p, f'附件 {i}\n') for i, p in enumerate(paths)]
        pin = self.write(audit.PIN, {slot:dict(file=Path(r['path']).name, sha256=r['sha256'])
                                    for slot, r in zip(('note','license'),refs,strict=True)})
        pkg = [{'path':f"_internal/worker-assets/models/{Path(r['path']).name}",'sha256':r['sha256']}
               for r in refs]
        old = self.refs['cpu']
        self.make_reviews(attachments=pkg)
        self.rebind(old,self.refs['cpu'])
        self.manifest['rows'].append(dict(**pin,profile='cpu',owner=audit.PIN,location='/pin',
                                         rule='x-tree-blob',git_blob=audit.worktree_blob_id(self.root/audit.PIN)))
        for slot, ref, bundled in zip(('note','license'),refs,pkg,strict=True):
            self.manifest['rows'].append(dict(**ref,profile='cpu',owner=audit.PIN,location=f'/{slot}',
                                             rule='bundled',bundle_path=bundled['path']))
        result = audit.audit(self.root,self.manifest)
        self.assertTrue(result['accepted'])
        self.assertFalse(result['completed'])  # 沒有 --git 時 pin 不列為通過。
        self.manifest['rows'][-1]['bundle_path'] = '_internal/worker-assets/licenses/PaddleOCR-LICENSE.txt'
        self.assert_blocked(audit.BAD_BUNDLE,owner=audit.PIN)

    def test_reference_without_rule_rejected(self):
        self.manifest['rows'][0].pop('rule')
        self.assert_blocked(audit.BAD_RULE)
        self.manifest['rows'][0]['rule']='未定義'
        self.assert_blocked(audit.BAD_RULE)

    def test_duplicate_extra_and_missing_rows_rejected(self):
        rows = self.manifest['rows']
        orig = rows[:]
        for trial,reason in ((orig+orig[:1],audit.BAD_DUPLICATE),
                             (orig+[{**orig[0],'location':'/evidence/99'}],audit.BAD_EXTRA),
                             (orig[1:],audit.BAD_MISSING)):
            with self.subTest(reason=reason):
                self.manifest['rows']=trial
                self.assert_blocked(reason)

    def test_windows_observation_native_sha_mismatch_rejected(self):
        for use_delayed in (False,True):
            with self.subTest(use_delayed=use_delayed):
                raw = {'check':'cpu-native-observation','records':{'example':{'binaries':{NATIVE:SHA}}}}
                if use_delayed:
                    raw['delayed_windows'] = {'loaded_modules':{NATIVE:'8'*64}}
                else:
                    raw['records']['example']['binaries'][NATIVE] = '8'*64
                self.rebind(self.obs,self.write(OBS,raw))
                self.assert_blocked(audit.BAD_NATIVE)

    def test_old_review_dir_requires_successful_native_or_row_proof(self):
        path = 'docs/development-records/runs/a12-fixed-review-2026-11-18/origin-known-review.json'
        new = self.write(path,{'rows':[{'path':ROW,'sha256':SHA}]})
        self.rebind(self.origin,new)
        row = next(r for r in self.manifest['rows'] if r['path']==path)
        self.assertTrue(audit.audit(self.root,self.manifest)['accepted'])
        row.update(rule='x-tree-blob',git_blob='0'*40)
        self.assert_blocked(audit.BAD_OLD)

    def test_git_rule_is_unexecuted_without_flag_and_rejects_missing_x(self):
        ref = self.write('evidence/tree.txt','範例')
        self.entries['base'][0]['evidence'].append(ref)
        self.update_registry()
        self.manifest['rows'].append(dict(**ref,profile='base',owner='base-binding',
                                         location='/evidence/5',rule='x-tree-blob',git_blob='1'*40))
        self.assert_blocked(audit.BAD_GIT)
        self.manifest['rows'][-1]['git_blob'] = audit.worktree_blob_id(self.root/ref['path'])
        r = audit.audit(self.root,self.manifest)
        self.assertTrue(r['accepted'])
        self.assertFalse(r['completed'])
        self.assertTrue(any(x['status']==audit.SKIP and x.get('path')==ref['path'] for x in r['rows']))
        r = audit.audit(self.root,self.manifest,git=True)
        self.assertFalse(r['accepted'])
        self.assertTrue(any(x['reason']==audit.BAD_GIT for x in r['rows']))

    def test_archive_and_catalog_identity_cannot_be_swapped(self):
        self.rebind(self.cat,self.write(CAT,dict(profile='base',source_commit='2'*40,
                                                 source_review=self.refs['base'])))
        self.assert_blocked(audit.BAD_CATALOG)

    def prepare_local_git_blob(self):
        def git(*args):
            return subprocess.check_output(['git', '-C', str(self.root), *args], stderr=subprocess.PIPE)

        name = 'evidence/tree.txt'
        ref = self.write(name, '真實 Git blob 的測試內容\n')
        git('init', '--quiet', '--object-format=sha1')
        git('-c', 'core.autocrlf=false', 'add', '--', name)
        git('-c', 'user.name=Binding test', '-c', 'user.email=binding@example.invalid',
            '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=' + os.devnull, 'commit', '-qm', 'Fixture')
        self.source = git('rev-parse', 'HEAD').decode().strip()
        blob = git('rev-parse', f'{self.source}:{name}').decode().strip()
        self.manifest['source_commit'] = self.source
        old_reviews = self.refs.copy()
        self.make_reviews(review_source=self.source)
        for profile, old_ref in old_reviews.items():
            self.rebind(old_ref, self.refs[profile])
        self.rebind(self.cat, self.write(CAT, dict(profile='base', source_commit=self.source,
                                                  source_review=self.refs['base'])))
        evidence = self.entries['base'][0]['evidence']
        self.manifest['rows'].append(dict(**ref, profile='base', owner='base-binding',
                                         location=f'/evidence/{len(evidence)}', rule='x-tree-blob', git_blob=blob))
        evidence.append(ref)
        self.update_registry()
        return name, blob, ref['sha256']

    def test_git_mode_accepts_real_blob_and_sha(self):
        name, _, _ = self.prepare_local_git_blob()
        result = audit.audit(self.root, self.manifest, git=True)
        self.assertTrue(result['accepted'], result)
        self.assertTrue(result['completed'])
        row = next(row for row in result['rows'] if row.get('path') == name)
        self.assertEqual(row['status'], audit.PASS)

    def test_git_mode_rejects_wrong_blob_or_sha(self):
        name, blob, digest = self.prepare_local_git_blob()
        for wrong_blob, wrong_sha in (('a' * 40, digest), (blob, 'b' * 64)):
            with self.subTest(wrong_blob=wrong_blob, wrong_sha=wrong_sha):
                with self.assertRaisesRegex(audit.AuditError, audit.BAD_GIT):
                    audit.git_blob(self.root, self.source, name, wrong_blob, wrong_sha)
        self.manifest['rows'][-1]['git_blob'] = 'a' * 40
        result = audit.audit(self.root, self.manifest, git=True)
        self.assertFalse(result['accepted'])
        row = next(row for row in result['rows'] if row.get('path') == name)
        self.assertEqual(row['reason'], audit.BAD_GIT)

    def test_cli_incomplete_reports_counts_and_a_distinct_exit(self):
        self.prepare_local_git_blob()
        manifest = self.root / self.write('manifest.json', self.manifest)['path']
        argv = [sys.executable, str(ROOT / 'scripts/candidate_binding_audit.py'), str(manifest), '--root', str(self.root)]
        for flags, code in (([], audit.INCOMPLETE), (['--report-only'], 0), (['--git'], 0)):
            with self.subTest(flags=flags):
                result = subprocess.run(argv + flags, capture_output=True, encoding='utf-8',
                                        env={**os.environ, 'PYTHONIOENCODING': 'utf-8'}, check=False)
                self.assertEqual(result.returncode, code, result.stderr)
                report = json.loads(result.stdout)
                self.assertTrue(report['accepted'])
                self.assertEqual(report['completed'], '--git' in flags)
                self.assertEqual(report['summary'], {key: sum(row['status'] == status for row in report['rows'])
                                                     for key, status in (('passed', audit.PASS), ('failed', audit.FAIL),
                                                                         ('skipped', audit.SKIP))})
                self.assertIn(f"未執行 {report['summary']['skipped']}", result.stderr)
                self.assertEqual('未完成' in result.stderr, '--git' not in flags)

    def test_windows_git_environment_preserves_system_root(self):
        raw = b'fixture'
        blob = 'a' * 40
        system_root = r'D:\Windows'
        with (patch.object(audit.os, 'name', 'nt'), patch.dict(os.environ, {'SystemRoot': system_root}),
              patch.object(audit.shutil, 'which', return_value='git.exe'),
              patch.object(audit.subprocess, 'run') as run):
            run.side_effect = [subprocess.CompletedProcess([], 0, stdout=out) for out in (blob.encode(), b'blob', raw)]
            audit.git_blob(self.root, X, 'fixture', blob, hashlib.sha256(raw).hexdigest())
        for call in run.call_args_list:
            self.assertNotIn('--no-lazy-fetch', call.args[0])
            self.assertEqual(call.kwargs['env']['SystemRoot'], system_root)
            self.assertEqual(call.kwargs['env']['GIT_NO_LAZY_FETCH'], '1')
            self.assertEqual(call.kwargs['env']['GIT_ALLOW_PROTOCOL'], '')

    def bind_review_derived(self, payload):
        ref = self.write('evidence/evidence-assessment.json', payload)
        evidence = self.entries['base'][0]['evidence']
        row = dict(**ref, profile='base', owner='base-binding',
                   location=f'/evidence/{len(evidence)}', rule='review-derived')
        evidence.append(ref)
        self.manifest['rows'].append(row)
        self.update_registry()
        return row

    def test_review_derived_accepts_both_source_shapes_and_inventory_subset(self):
        for binding in (dict(source_commit=X, source_review=self.refs['base']),
                        dict(fixed_candidate=dict(source_commit=X, review=self.refs['base']))):
            with self.subTest(binding=binding):
                self.setUp()
                payload = dict(binding, evidence=[
                    {'group': [{'candidate_path': BUNDLE, 'sha256': self.license['sha256']}]},
                    {'path': 'scripts/reference.py', 'sha256': 'd' * 64},
                ])
                self.bind_review_derived(payload)
                result = audit.audit(self.root, self.manifest, git=True)
                self.assertTrue(result['accepted'], result)
                self.assertTrue(result['completed'])

    def test_review_derived_rejects_wrong_or_conflicting_source_commit(self):
        self.bind_review_derived(dict(source_commit=X, source_review=self.refs['base'],
                                      fixed_candidate=dict(source_commit='3' * 40)))
        self.assert_blocked(audit.BAD_DERIVED_SOURCE, owner='base-binding')

    def test_review_derived_rejects_wrong_review_path_sha_or_profile(self):
        base = self.refs['base']
        for ref in (dict(base, path='evidence/other-review.json'), dict(base, sha256='4' * 64), self.refs['cpu']):
            with self.subTest(ref=ref):
                self.setUp()
                self.bind_review_derived(dict(fixed_candidate=dict(source_commit=X, review=ref)))
                self.assert_blocked(audit.BAD_DERIVED_SOURCE, owner='base-binding')

    def test_review_derived_checks_nested_path_pairs_against_full_inventory(self):
        for field in ('path', 'candidate_path'):
            with self.subTest(field=field):
                self.setUp()
                self.bind_review_derived(dict(source_commit=X, source_review=self.refs['base'],
                                              evidence=[{'nested': [{field: BUNDLE, 'sha256': 'd' * 64}]}]))
                self.assert_blocked(audit.BAD_DERIVED_HASH, owner='base-binding')

    def test_evidence_assessment_rejects_every_other_rule(self):
        row = self.bind_review_derived(dict(source_commit=X, source_review=self.refs['base']))
        for rule in audit.RULES - {'review-derived'}:
            with self.subTest(rule=rule):
                other = dict(row, rule=rule)
                if rule == 'bundled':
                    other['bundle_path'] = BUNDLE
                if rule == 'x-tree-blob':
                    other['git_blob'] = audit.worktree_blob_id(self.root / row['path'])
                self.manifest['rows'][-1] = other
                self.assert_blocked(audit.BAD_RULE, owner='base-binding')


class CryptographyObservationKeyTests(unittest.TestCase):
    """B3-9b2c：cryptography 觀測以候選完整路徑為鍵；舊觀測只有檔名，仍不能對上候選列（不放寬）。"""

    def test_new_observation_is_keyed_by_full_candidate_path(self):
        observed = {'check': 'cryptography-openssl', 'observed': {
            'binary': '_rust.pyd', 'binary_path': 'cryptography/hazmat/bindings/_rust.pyd', 'binary_sha256': SHA}}
        self.assertEqual(audit.observed_hashes(observed), {'cryptography/hazmat/bindings/_rust.pyd': SHA})

    def test_legacy_observation_keeps_basename_key_and_does_not_match_candidate_row(self):
        legacy = audit.safe_json(ROOT/'docs/development-records/runs/a9b-openssl-2026-11-18/windows-observation.json')
        self.assertNotIn('binary_path', legacy['observed'])
        self.assertEqual(audit.observed_hashes(legacy), {'_rust.pyd': legacy['observed']['binary_sha256']})

    def test_binary_path_tail_must_match_binary_name(self):
        for path in ('cryptography/hazmat/bindings/other.pyd', 'cryptography/hazmat/bindings/_rust.pyd.bak'):
            with self.subTest(path=path), self.assertRaises(audit.AuditError):
                audit.observed_hashes({'check': 'cryptography-openssl', 'observed': {
                    'binary': '_rust.pyd', 'binary_path': path, 'binary_sha256': SHA}})

    def test_full_path_observation_is_bound_by_native_sha_and_rejects_wrong_bytes(self):
        # 沿用同一組合成候選與登記表的建置方式（以另一個測試案例的 setUp 建立）。
        fixture = CandidateBindingAuditTests('test_synthetic_positive_and_open_entries')
        fixture.setUp()
        self.addCleanup(fixture.temp.cleanup)
        good = {'check': 'cryptography-openssl', 'observed': {'binary': NATIVE, 'binary_path': NATIVE, 'binary_sha256': SHA}}
        fixture.rebind(fixture.obs, fixture.write(OBS, good))
        self.assertTrue(audit.audit(fixture.root, fixture.manifest)['accepted'])
        bad = {'check': 'cryptography-openssl', 'observed': {'binary': NATIVE, 'binary_path': NATIVE, 'binary_sha256': '8' * 64}}
        fixture.rebind(fixture.obs, fixture.write(OBS, bad))
        fixture.assert_blocked(audit.BAD_NATIVE)


class CandidateBindingRepositoryTests(unittest.TestCase):
    def test_schema_manifest_fields_and_rules_agree_with_script(self):
        schema = audit.safe_json(ROOT / 'scripts/candidate_binding_manifest.schema.json')
        row = schema['$defs']['row']
        self.assertEqual(set(schema['required']), audit.MANIFEST_FIELDS)
        self.assertEqual(set(schema['properties']), audit.MANIFEST_FIELDS)
        self.assertEqual(set(row['required']), audit.ROW_FIELDS)
        self.assertEqual(set(row['properties']['rule']['enum']), audit.RULES)
        extension_fields = {rule['if']['properties']['rule']['const']: frozenset(rule['then']['required'])
                            for rule in row['allOf']}
        self.assertEqual(extension_fields, audit.RULE_FIELDS)
        self.assertEqual(set(row['properties']), audit.ROW_FIELDS.union(*audit.RULE_FIELDS.values()))
        self.assertIs(schema['additionalProperties'], False)
        self.assertIs(row['additionalProperties'], False)

    @unittest.skipUnless(sys.platform.startswith('linux'), '固定候選 CI 檢查使用 Linux')
    def test_x_manifest_known_blockers_are_explicit(self):
        """B3-11d：綁定清單在 B3-11 基礎上加入 cpu-redistribution-decision（U2，2026-12-11）後重生，位於 b3-11d 目錄
        （候選 X＝4807d0c8；新增 13 列為 1 列決定出處與 12 列證據，皆通過；B3-11 清單保留為歷史，不再作為基準）。
        跳過的未執行列由 3 列降為 2 列（cpu-redistribution-decision 已有證據、不再是開放條目）。
        稽核不得通過；下列失敗是已知的設計缺口，需要規劃者或使用者決定，不是可以放寬稽核規則的理由。
        B3-6d-3a（X′ 內容提交）：為了 PP-OCRv6 限制句改為「簡中僅以公開範例驗證」，MODEL-NOTICE.md、ppocrv6-small-rec.json、
        known-gaps.md 的位元組改變；本綁定清單仍綁 X（4807d0c8），因此這三個隨包檔的雜湊不符，共 8 列新增失敗（第 4 項）。
        這些列不是新的綁定問題，重綁屬於 B3-6d-3e，須等 X′ 的 hosted 驗證後才能重生清單；在此之前不改綁定清單，也不放寬規則。
        這裡逐列明列，任何新增或消失的失敗都會被發現。未列入的失敗表示有新的綁定問題，必須回報，不能直接加進這個清單。
        已知缺口：
        1. base-wheels-cryptography：舊觀測 a9b 只記檔名 _rust.pyd，候選鍵是 cryptography/hazmat/bindings/_rust.pyd。
           B3-9b2c 已改觀測端：新觀測另記 binary_path（完整路徑），稽核以它為鍵；舊證據原地保留，仍失敗，直到以新觀測重新綁定。
        2. base-qt 與目錄自身（/@catalog）：packaging/qt/.../catalog.json 沒有來源審閱鍵，稽核要求有，但 K2 禁止新增欄位。
           B3-9b2c 不處理，待後續重綁。
        3. packaging/microsoft/cpu-windows.json 的 redist_probe：綁定的是 base 14 檔探測（含 PySide／shiboken），cpu 候選沒有這些檔。
           B3-9b2c 已能另產 cpu 專用六檔探測（microsoft_runtime.py --profile cpu），但目錄仍指向舊 base 探測；改指需要新候選 X′，故此列維持失敗。
        B3-9b2b-3 已移除原第 3 項（cpu-wheels 的 lxml 內嵌觀測）：內嵌觀測改為 X 基準的 cpu-embedded-runtime-decoded.json，不含 lxml。
        4. B3-6d-3a 新增（X′ 變更的三個隨包檔，見上文）：cpu-rapidocr-models 與 cpu-redistribution-decision 的 bundled／x-tree-blob 列，
           以及 ppocrv6-small-rec.json 自身（/pin）與它記錄的 MODEL-NOTICE（/note）、known-gaps.md 的雜湊列；皆為「證據路徑或檔案摘要不符」。
        """
        manifest = audit.safe_json(ROOT/'docs/development-records/runs/b3-11d-cpu-redistribution-2026-12-11/candidate-binding-manifest.json')
        self.assertEqual(manifest['source_commit'], '4807d0c8eb8e2b0fe65698f8d5489b12dafbda38')
        r = audit.audit(ROOT, manifest)
        self.assertFalse(r['accepted'])
        self.assertFalse(r['completed'])
        self.assertEqual(r['summary'], {'passed': 93, 'failed': 12, 'skipped': 623})
        failed = {(row['owner'], row['path'], row['rule']) for row in r['rows'] if row['status'] == audit.FAIL}
        self.assertEqual(failed, {
            ('base-wheels-cryptography', 'docs/development-records/runs/a9b-openssl-2026-11-18/windows-observation.json', 'native-sha'),
            ('base-qt', 'packaging/qt/6.12.0/thirdparty/catalog.json', 'catalog-source'),
            ('packaging/qt/6.12.0/thirdparty/catalog.json', 'packaging/qt/6.12.0/thirdparty/catalog.json', 'catalog-source'),
            ('packaging/microsoft/cpu-windows.json', 'docs/development-records/runs/b3-9g4-runtime-evidence-2026-12-10/microsoft-probe.json', 'native-sha'),
            # B3-6d-3a 新增（第 4 項）：X′ 變更的三個隨包檔，綁定清單仍綁 X。
            ('cpu-rapidocr-models', 'packaging/ocr-models/ppocrv6-small-rec.json', 'x-tree-blob'),
            ('cpu-rapidocr-models', 'packaging/ocr-models/MODEL-NOTICE.md', 'bundled'),
            ('cpu-rapidocr-models', 'src/desktop_app/data/licenses/known-gaps.md', 'bundled'),
            ('cpu-redistribution-decision', 'packaging/ocr-models/ppocrv6-small-rec.json', 'x-tree-blob'),
            ('cpu-redistribution-decision', 'packaging/ocr-models/MODEL-NOTICE.md', 'bundled'),
            ('cpu-redistribution-decision', 'src/desktop_app/data/licenses/known-gaps.md', 'bundled'),
            ('packaging/ocr-models/ppocrv6-small-rec.json', 'packaging/ocr-models/ppocrv6-small-rec.json', 'x-tree-blob'),
            ('packaging/ocr-models/ppocrv6-small-rec.json', 'packaging/ocr-models/MODEL-NOTICE.md', 'bundled'),
        })
        # 跳過的列只能是兩種：未啟用 Git 樹核對，或開放條目尚無證據（只記錄，不要求綁定）。
        skipped = {row['reason'] for row in r['rows'] if row['status'] == audit.SKIP}
        self.assertEqual(skipped, {'未啟用本地 Git 樹核對', '開放條目尚無證據'})

    def test_b3_9b2b_legacy_rebind_pairs_match_x_cpu_review(self):
        """B3-9b2b：舊證據（b3c notice-audit 67 對、libyaml-gap 2 對、b3a worker-originals 2 對）的候選 (path, sha256)
        必須逐一出現在 X cpu 審閱的 packages[].notices 或 native_files 中，不得略過任何一對。"""
        data = audit.safe_json(ROOT/'docs/development-records/runs/b3-9b2b-cpu-attribution-2026-12-10/legacy-evidence-rebind.json')
        review = audit.safe_json(ROOT/'docs/development-records/runs/b3-9-x-review-2026-12-10/cpu-source-review.json')
        self.assertEqual(data['source_commit'], '4807d0c8eb8e2b0fe65698f8d5489b12dafbda38')
        self.assertEqual(data['summary'], {'pairs': 71, 'candidate_notice_pairs': 36, 'native_file_pairs': 35, 'unmatched': 0})
        self.assertEqual(sum(len(legacy['pairs']) for legacy in data['legacy_files']), 71)
        self.assertEqual(rebind_mismatches(data, review), [])

    def test_b3_9b2b_rebind_recomputation_catches_tampered_pairs(self):
        """竄改候選對的摘要、路徑或類別，都必須被由 X 審閱重算的比對抓到，不能只看重綁檔自己的欄位。"""
        data = audit.safe_json(ROOT/'docs/development-records/runs/b3-9b2b-cpu-attribution-2026-12-10/legacy-evidence-rebind.json')
        review = audit.safe_json(ROOT/'docs/development-records/runs/b3-9-x-review-2026-12-10/cpu-source-review.json')
        pairs = data['legacy_files'][0]['pairs']
        notice = next(p for p in pairs if p['kind'] == 'candidate-notice')
        native = next(p for p in pairs if p['kind'] == 'native-file')
        tampers = {
            'digest': (notice, lambda p: p.update(sha256='0' * 64)),
            'path': (notice, lambda p: p.update(path=p['path'] + '.bak')),
            'kind': (native, lambda p: p.update(kind='candidate-notice')),
        }
        for label, (target, tamper) in tampers.items():
            with self.subTest(tamper=label):
                tampered = copy.deepcopy(data)
                tamper(next(p for p in tampered['legacy_files'][0]['pairs'] if p['path'] == target['path']))
                self.assertEqual(len(rebind_mismatches(tampered, review)), 1)


def rebind_mismatches(data, review):
    """回傳與 X cpu 審閱不相符的重綁對；類別決定比對 packages[].notices 或 native_files。"""
    notices = {(n['path'], n['sha256']) for pkg in review['packages'] for n in pkg.get('notices', [])}
    natives = {(n['file'], n['bundled_sha256']) for n in review['classification_input']['report']['native_files']}
    mismatches = []
    for legacy in data['legacy_files']:
        for pair in legacy['pairs']:
            allowed = notices if pair['kind'] == 'candidate-notice' else natives
            if (pair['path'], pair['sha256']) not in allowed:
                mismatches.append((legacy['id'], pair['kind'], pair['path']))
    return mismatches
