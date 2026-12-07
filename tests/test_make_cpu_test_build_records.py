"""B3-7b2-2 驗收：CPU 測試通道的建置紀錄產生、核對、產物白名單與私鑰標記掃描。

全部在 Linux 執行：ZIP 由真實的 scripts/package_cpu_worker.py 產生（只把描述的平台改寫為 windows，因為
Linux 上 packager 會寫入 linux；Windows 的真實平台由 CI 的範本核對）。簽章用測試內隨機產生的 Ed25519 金鑰，
並以 patch 把簽署腳本的已審閱公鑰換成臨時公鑰；他鑰驗證則用內建真實政策。
"""
import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from desktop_app.components import test_channel
from desktop_app.components.catalog import CatalogError, CatalogVerifier, TrustPolicy

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
TEMPLATE = ROOT / 'packaging' / 'cpu-test-channel' / 'component-template.json'
PUBLISHED = ROOT / 'packaging' / 'cpu-test-channel' / 'published-revisions.json'
COMMIT = 'a' * 40
RUN_ID = '77'
NOW = datetime(2026, 12, 4, 1, 0, 0, tzinfo=timezone.utc)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


records = load('make_cpu_test_build_records', SCRIPTS / 'make_cpu_test_build_records.py')
signer = load('sign_cpu_test_catalog', SCRIPTS / 'sign_cpu_test_catalog.py')
packager = load('package_cpu_worker', SCRIPTS / 'package_cpu_worker.py')
RecordError = records.RecordError


def quiet_call(function, *args, **kwargs):
    """packager 與 main 會印出摘要；測試只關心回傳值與例外，這裡吞掉輸出。"""
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return function(*args, **kwargs)


def make_package(directory, members=None):
    """用真實 packager 產生 ZIP 與描述，再把描述的平台改成 Windows（範本要求的值）。"""
    members = members if members is not None else {
        'worker/onnx_worker.exe': b'MZ fake worker bytes',
        'models/rec.onnx': bytes(range(256)) * 4,
    }
    bundle = directory / 'bundle'
    for name, data in members.items():
        target = bundle / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    output = directory / 'package'
    # B3-6a 之後 packager 會核對官方 v6 模型，但這裡的 bundle 是合成的，只驗證描述與 ZIP 的紀錄流程。
    # 打包前的 OCR 資產核對由 tests/test_ocr_model_prepare.py 的 PackagedOcrBundleTests 覆蓋（與 test_candidate_inventory 同一做法）。
    with patch.object(packager, 'verify_ocr_bundle', return_value={}):
        quiet_call(packager.package, bundle.resolve(), output.resolve())
    descriptor_path = output / 'component.json'
    descriptor = json.loads(descriptor_path.read_text(encoding='utf-8'))
    descriptor['platforms'] = ['windows']
    descriptor_path.write_text(json.dumps(descriptor, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return output / records.PACKAGE_FILE_NAME, descriptor_path


def write_zip(path, entries, *, compression=zipfile.ZIP_DEFLATED):
    """直接寫 ZIP，用於製造 packager 不會產生的反例（重複名稱、目錄成員等）。"""
    with zipfile.ZipFile(path, 'x', compression=compression) as target:
        for name, data in entries:
            if name.endswith('/'):
                target.writestr(name, '')
            else:
                target.writestr(name, data)
    return path


class RecordTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.zip_path, self.descriptor_path = make_package(self.dir)
        self.template = records.load_template(TEMPLATE)
        self.run = records.check_run(RUN_ID, '1', COMMIT)

    def tearDown(self):
        self._tmp.cleanup()

    def fresh(self, stem):
        """每次呼叫都給新檔名，避免測試之間共用輸出檔。"""
        self._counter = getattr(self, '_counter', 0) + 1
        return self.dir / ('%s-%d.json' % (stem, self._counter))

    def build(self, descriptor=None, zip_path=None, output=None):
        """以指定描述（預設為真實 packager 的描述）呼叫 build 模式，回傳紀錄或拋出例外。"""
        component = self.descriptor_path
        if descriptor is not None:
            component = self.write_json(self.fresh('component').name, descriptor)
        output = output or self.fresh('build')
        quiet_call(records.build_mode, self.template, component, zip_path or self.zip_path, self.run, output)
        return json.loads(output.read_text(encoding='utf-8'))

    def verify(self, zip_path=None, output=None):
        output = output or self.fresh('verify')
        quiet_call(records.verify_mode, self.template, zip_path or self.zip_path, self.run, output)
        return json.loads(output.read_text(encoding='utf-8'))

    def descriptor(self):
        return json.loads(self.descriptor_path.read_text(encoding='utf-8'))

    def write_json(self, name, value):
        path = self.dir / name
        path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2), encoding='utf-8')
        return path


class TemplateTest(RecordTestCase):
    def test_reviewed_template_is_loaded_and_bound(self):
        self.assertEqual(self.template['sha256'], signer.REVIEWED_TEMPLATE_SHA256)
        self.assertEqual(self.template['disk_mib'], 2048)
        self.assertEqual((self.template['platform'], self.template['architecture']), ('windows', 'x86_64'))
        self.assertEqual(self.template['version'], '1.0.1')

    def test_rejects_template_for_another_component(self):
        data = json.loads(TEMPLATE.read_text(encoding='utf-8'))
        data['component_id'] = 'onnx-other'
        with self.assertRaises(RecordError):
            records.load_template(self.write_json('template.json', data))

    def test_rejects_template_without_disk_limit(self):
        data = json.loads(TEMPLATE.read_text(encoding='utf-8'))
        del data['resources']['disk_mib']
        with self.assertRaises(RecordError):
            records.load_template(self.write_json('template.json', data))

    def test_disk_limit_constant_matches_template_and_signer_rules(self):
        self.assertEqual(records.MIB * self.template['disk_mib'], 2048 * records.MIB)
        self.assertEqual(records.RECORD_KEYS, signer.RECORD_KEYS)
        self.assertEqual(records.BINDING_KEYS, signer.BINDING_KEYS)
        self.assertEqual(records.MAX_FILES, signer.MAX_FILES)
        self.assertEqual(records.MAX_RECORD_BYTES, signer.MAX_RECORD_BYTES)


class PathRuleTest(unittest.TestCase):
    """本檔的路徑規則必須與簽署腳本逐例一致：同一個輸入，兩邊要同時接受或同時拒絕。"""

    SAMPLES = [
        'NOTICE.txt', 'worker/onnx_worker.exe', 'ok name.onnx', 'models/rec.onnx',
        'a\\b', 'C:/x', '/abs', '../x', 'a/./b', 'con.txt', 'a/CON', 'trail. ', 'bad<name', 'ctrl\x01',
        'x' * 241, 'a/b/', '', 'a//b', 'aux', 'lpt1.txt', 'com²', 'name.',
    ]

    def test_same_decision_as_signer(self):
        for sample in self.SAMPLES:
            with self.subTest(sample=sample):
                try:
                    signer._safe_path(sample)
                    signer_ok = True
                except signer.SigningError:
                    signer_ok = False
                try:
                    records.check_member_path(sample)
                    records_ok = True
                except RecordError:
                    records_ok = False
                self.assertEqual(records_ok, signer_ok)


class ZipReadTest(RecordTestCase):
    def test_reads_members_sorted_with_hashes_and_package_digest(self):
        package, members = records.read_package(self.zip_path, 2048)
        self.assertEqual(package['sha256'], hashlib.sha256(self.zip_path.read_bytes()).hexdigest())
        self.assertEqual(package['bytes'], self.zip_path.stat().st_size)
        self.assertEqual([item['path'] for item in members], sorted(item['path'] for item in members))
        self.assertIn('NOTICE.txt', [item['path'] for item in members])

    def test_requires_nonempty_notice(self):
        path = write_zip(self.dir / records.PACKAGE_FILE_NAME, [('worker/a.exe', b'x')])
        with self.assertRaises(RecordError):
            records.read_package(path, 2048)

    def test_rejects_empty_notice(self):
        path = write_zip(self.dir / records.PACKAGE_FILE_NAME, [('NOTICE.txt', b''), ('a.bin', b'x')])
        with self.assertRaises(RecordError):
            records.read_package(path, 2048)

    def test_rejects_case_folded_duplicates(self):
        path = write_zip(self.dir / records.PACKAGE_FILE_NAME,
                         [('NOTICE.txt', b'n'), ('Worker/a.exe', b'1'), ('worker/A.exe', b'2')])
        with self.assertRaises(RecordError):
            records.read_package(path, 2048)

    def test_rejects_directory_entries(self):
        path = write_zip(self.dir / records.PACKAGE_FILE_NAME, [('NOTICE.txt', b'n'), ('worker/', None)])
        with self.assertRaises(RecordError):
            records.read_package(path, 2048)

    def test_rejects_unsafe_member_path(self):
        path = write_zip(self.dir / records.PACKAGE_FILE_NAME, [('NOTICE.txt', b'n'), ('CON.txt', b'x')])
        with self.assertRaises(RecordError):
            records.read_package(path, 2048)

    def test_rejects_wrong_package_file_name(self):
        path = write_zip(self.dir / 'other.zip', [('NOTICE.txt', b'n')])
        with self.assertRaises(RecordError):
            records.read_package(path, 2048)

    def test_rejects_too_many_members(self):
        entries = [('NOTICE.txt', b'n')] + [('f%05d.txt' % index, b'x') for index in range(records.MAX_FILES)]
        path = write_zip(self.dir / records.PACKAGE_FILE_NAME, entries)
        with self.assertRaises(RecordError):
            records.read_package(path, 2048)

    def test_total_unpacked_limit_is_enforced_early_and_exact_size_passes(self):
        # disk_mib=1 時，NOTICE 加上一個剛好湊滿 1 MiB 的成員可通過；多 1 byte 即提早失敗。
        exact = bytes(records.MIB - 10)
        ok = write_zip(self.dir / records.PACKAGE_FILE_NAME, [('NOTICE.txt', b'0123456789'), ('big.bin', exact)])
        _, members = records.read_package(ok, 1)
        self.assertEqual(sum(item['size'] for item in members), records.MIB)
        (self.dir / 'over').mkdir()
        over = write_zip(self.dir / 'over' / records.PACKAGE_FILE_NAME,
                         [('NOTICE.txt', b'0123456789'), ('big.bin', exact + b'!')])
        with self.assertRaises(RecordError) as caught:
            records.read_package(over, 1)
        self.assertIn('提早失敗', str(caught.exception))

    def test_crc_corruption_is_rejected(self):
        marker = b'PAYLOAD-MARKER-0123456789'
        path = write_zip(self.dir / records.PACKAGE_FILE_NAME,
                         [('NOTICE.txt', b'n'), ('data.bin', marker)], compression=zipfile.ZIP_STORED)
        raw = bytearray(path.read_bytes())
        position = raw.index(marker)
        raw[position] ^= 0x20
        path.write_bytes(bytes(raw))
        with self.assertRaises(RecordError):
            records.read_package(path, 2048)


class BuildModeTest(RecordTestCase):
    def test_build_record_has_fixed_fields_and_matches_package(self):
        record = self.build()
        self.assertEqual(set(record), records.RECORD_KEYS)
        self.assertEqual(record['record'], 'build')
        self.assertEqual(record['producer'], records.PRODUCER_BUILD)
        self.assertEqual(record['template_sha256'], signer.REVIEWED_TEMPLATE_SHA256)
        self.assertEqual(record['package']['sha256'], hashlib.sha256(self.zip_path.read_bytes()).hexdigest())
        self.assertEqual(record['package']['bytes'], self.zip_path.stat().st_size)
        self.assertEqual(record['files'], sorted(record['files'], key=lambda item: item['path']))

    def test_rejects_descriptor_that_disagrees_with_zip(self):
        cases = {
            'package_sha256': lambda d: d.update(package_sha256='0' * 64),
            'download_bytes': lambda d: d.update(download_bytes=d['download_bytes'] + 1),
            'unpacked_bytes': lambda d: d.update(unpacked_bytes=d['unpacked_bytes'] + 1),
            'file size': lambda d: d['files'][0].update(size=d['files'][0]['size'] + 1),
            'file sha': lambda d: d['files'][0].update(sha256='1' * 64),
            'file removed': lambda d: d['files'].pop(),
            'file added': lambda d: d['files'].append(dict(path='extra.bin', size=1, sha256='2' * 64)),
            'extra field': lambda d: d['files'][0].update(extra=1),
        }
        for label, mutate in cases.items():
            with self.subTest(case=label):
                descriptor = self.descriptor()
                mutate(descriptor)
                with self.assertRaises(RecordError):
                    self.build(descriptor=descriptor)

    def test_rejects_descriptor_identity_mismatch(self):
        cases = {
            'platform': lambda d: d.update(platforms=['linux']),
            'architecture': lambda d: d.update(architectures=['arm64']),
            'version': lambda d: d.update(version='1.0.0'),
            'component': lambda d: d.update(component_id='onnx-other'),
        }
        for label, mutate in cases.items():
            with self.subTest(case=label):
                descriptor = self.descriptor()
                mutate(descriptor)
                with self.assertRaises(RecordError):
                    self.build(descriptor=descriptor)

    def test_refuses_to_overwrite_existing_record(self):
        output = self.dir / 'existing.json'
        output.write_text('{}', encoding='utf-8')
        with self.assertRaises(RecordError):
            quiet_call(records.build_mode, self.template, self.descriptor_path, self.zip_path, self.run, output)
        self.assertEqual(output.read_text(encoding='utf-8'), '{}')

    def test_run_identity_rules(self):
        bad_cases = [
            (RUN_ID, '2', COMMIT),
            (RUN_ID, '', COMMIT),
            (RUN_ID, '01', COMMIT),
            (RUN_ID, None, COMMIT),
            ('0', '1', COMMIT),
            ('01', '1', COMMIT),
            ('', '1', COMMIT),
            (RUN_ID, '1', 'A' * 40),
            (RUN_ID, '1', 'a' * 39),
        ]
        for run_id, attempt, commit in bad_cases:
            with self.subTest(run_id=run_id, attempt=attempt, commit=commit):
                with self.assertRaises(RecordError):
                    records.check_run(run_id, attempt, commit)
        self.assertEqual(records.check_run(RUN_ID, '1', COMMIT)['run_id'], RUN_ID)


class VerifyAndCompareTest(RecordTestCase):
    def test_independent_verify_matches_build_for_same_zip(self):
        build_path = self.dir / 'build-independent.json'
        verify_path = self.dir / 'verify-independent.json'
        build = self.build(output=build_path)
        verify = self.verify(output=verify_path)
        self.assertEqual(verify['producer'], records.PRODUCER_VERIFY)
        for key in records.BINDING_KEYS:
            self.assertEqual(build[key], verify[key], key)
        summary = quiet_call(records.compare_records, build_path, verify_path)
        self.assertEqual(summary['mode'], 'compare')

    def test_compare_rejects_each_binding_field_change(self):
        build_path = self.dir / 'build-0.json'
        build = self.build(output=build_path)
        verify = self.verify()
        changes = {
            'run_id': lambda r: r.update(run_id='78'),
            'run_attempt': lambda r: r.update(run_attempt='2'),
            'commit': lambda r: r.update(commit='b' * 40),
            'template_sha256': lambda r: r.update(template_sha256='c' * 64),
            'component_id': lambda r: r.update(component_id='onnx-other'),
            'version': lambda r: r.update(version='1.0.2'),
            'platform': lambda r: r.update(platform='linux'),
            'architecture': lambda r: r.update(architecture='arm64'),
            'package': lambda r: r['package'].update(sha256='d' * 64),
            'package bytes': lambda r: r['package'].update(bytes=r['package']['bytes'] + 1),
            'files': lambda r: r['files'][0].update(sha256='e' * 64),
        }
        self.assertEqual(build['files'], verify['files'])
        for label, mutate in changes.items():
            with self.subTest(field=label):
                changed = json.loads(json.dumps(verify))
                mutate(changed)
                path = self.write_json('verify-changed.json', changed)
                with self.assertRaises(RecordError):
                    quiet_call(records.compare_records, build_path, path)

    def test_compare_rejects_wrong_record_kind_or_producer(self):
        build_path = self.dir / 'build-0.json'
        self.build(output=build_path)
        verify = self.verify()
        wrong_producer = dict(verify, producer='someone_else')
        with self.assertRaises(RecordError):
            quiet_call(records.compare_records, build_path, self.write_json('wrong.json', wrong_producer))
        wrong_kind = dict(verify, record='build')
        with self.assertRaises(RecordError):
            quiet_call(records.compare_records, build_path, self.write_json('wrong-kind.json', wrong_kind))

    def test_compare_rejects_extra_field(self):
        build_path = self.dir / 'build-0.json'
        self.build(output=build_path)
        verify = dict(self.verify(), extra=True)
        with self.assertRaises(RecordError):
            quiet_call(records.compare_records, build_path, self.write_json('extra.json', verify))


class SignerContractTest(RecordTestCase):
    """本檔的紀錄必須能被簽署腳本接受；這是兩段程式之間的契約測試。"""

    def test_generated_records_pass_signer_validation_and_cross_check(self):
        build = self.build()
        verify = self.verify()
        reviewed = json.loads(TEMPLATE.read_text(encoding='utf-8'))
        signer.validate_record(build, 'build')
        signer.validate_record(verify, 'verify')
        signer.cross_check(build, verify, reviewed, signer.REVIEWED_TEMPLATE_SHA256)

    def test_end_to_end_signed_catalog_is_accepted_by_temp_policy_and_rejected_by_builtin(self):
        build_path = self.dir / 'build-0.json'
        build = self.build(output=build_path)
        verify_path = self.dir / 'verify-0.json'
        self.verify(output=verify_path)
        key = Ed25519PrivateKey.generate()
        public_line = key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode('ascii')
        pem = key.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption())
        published = self.write_json('published.json', {'schema_version': 1,
                                                       'catalogs': {signer.CATALOG_ID: {'highest_published_revision': 0}}})
        output = self.dir / 'cpu-test-catalog.json'
        environ = {signer.SECRET_ENV: base64.b64encode(pem).decode('ascii'), 'GITHUB_RUN_ID': RUN_ID,
                   'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_SHA': COMMIT, 'GITHUB_REF': 'refs/heads/main',
                   'GITHUB_EVENT_NAME': 'workflow_dispatch'}
        argv = ['--template', str(TEMPLATE), '--build-record', str(build_path), '--verify-record', str(verify_path),
                '--published-revisions', str(published), '--output', str(output)]
        with patch.object(signer, 'PUBLIC_KEY_OPENSSH', public_line):
            code = quiet_call(signer.main, argv, environ=environ, now=NOW)
        self.assertEqual(code, 0)
        envelope = output.read_bytes()
        temp_policy = TrustPolicy(
            policy_version=1, catalog_id=signer.CATALOG_ID, minimum_revision=1,
            keys={signer.KEY_ID: key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)},
            revoked_keys=frozenset(), allowed_origins=(test_channel.ALLOWED_ORIGIN,),
            max_validity_seconds=test_channel.MAX_VALIDITY_SECONDS, offline_only=True)
        verified = CatalogVerifier(temp_policy, clock=lambda: NOW).load(envelope)
        component = verified.component('onnx-cpu-ocr', '1.0.1')
        self.assertEqual(component.package_sha256, build['package']['sha256'])
        self.assertEqual(component.download_bytes, build['package']['bytes'])
        with self.assertRaises(CatalogError):
            CatalogVerifier(test_channel.policy()).load(envelope)


class ArtifactListTest(RecordTestCase):
    def check(self, names_and_bodies, allow=None):
        directory = self.dir / 'artifact'
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir()
        for name, body in names_and_bodies:
            target = directory / name
            if name.endswith('/'):
                target.mkdir()
            else:
                target.write_bytes(body)
        allowed = allow if allow is not None else ','.join(sorted(records.BUILD_ARTIFACT_FILES))
        argv = ['--mode', 'check-artifact', '--dir', str(directory), '--allow', allowed]
        return quiet_call(records.main, argv)

    def test_accepts_allowed_json_subset(self):
        self.assertEqual(self.check([('build-record.json', b'{}'), ('verify-record.json', b'[]')]), 0)

    def test_rejects_zip_exe_or_other_extension_even_if_named_in_allowlist(self):
        self.assertEqual(self.check([('build-record.json', b'{}'), ('onnx.zip', b'PK')]), 1)
        self.assertEqual(self.check([('build-record.json', b'{}'), ('tool.exe', b'MZ')]), 1)
        self.assertEqual(self.check([('build-record.json', b'{}')], allow='build-record.json,tool.exe'), 1)

    def test_rejects_unlisted_json(self):
        self.assertEqual(self.check([('build-record.json', b'{}'), ('secret.json', b'{}')]), 1)

    def test_rejects_subdirectory(self):
        self.assertEqual(self.check([('build-record.json', b'{}'), ('nested/', None)]), 1)

    def test_rejects_invalid_json_and_oversize(self):
        self.assertEqual(self.check([('build-record.json', b'{not json')]), 1)
        big = b'{"a":"' + b'x' * records.MAX_ARTIFACT_BYTES + b'"}'
        self.assertEqual(self.check([('build-record.json', big)]), 1)

    def test_rejects_empty_directory_and_missing_directory(self):
        self.assertEqual(self.check([]), 1)
        with self.assertRaises(RecordError):
            records.check_artifact_directory(self.dir / 'missing', frozenset({'build-record.json'}))

    def test_allowlists_are_json_only_and_sign_list_is_fixed(self):
        for name in records.BUILD_ARTIFACT_FILES | records.SIGN_ARTIFACT_FILES:
            self.assertTrue(name.endswith('.json'), name)
        self.assertEqual(records.SIGN_ARTIFACT_FILES, frozenset({'cpu-test-catalog.json', 'sign-summary.json'}))


class ScanTest(RecordTestCase):
    def test_clean_directory_passes_and_reports_counts_only(self):
        directory = self.dir / 'clean'
        directory.mkdir()
        (directory / 'build-record.json').write_text('{"ok": true}', encoding='utf-8')
        summary = quiet_call(records.scan_directory, directory)
        self.assertEqual(summary['scanned_files'], 1)

    def test_private_key_marker_is_rejected(self):
        directory = self.dir / 'leaky'
        (directory / 'nested').mkdir(parents=True)
        (directory / 'nested' / 'log.txt').write_text('-----BEGIN OPENSSH PRIVATE KEY-----\n', encoding='utf-8')
        with self.assertRaises(RecordError):
            records.scan_directory(directory)

    def test_empty_scan_range_is_not_a_pass(self):
        directory = self.dir / 'empty'
        directory.mkdir()
        with self.assertRaises(RecordError):
            records.scan_directory(directory)


class WorkerScanTest(RecordTestCase):
    def test_clean_worker_bundle_is_accepted(self):
        bundle = self.dir / 'worker'
        (bundle / 'lib').mkdir(parents=True)
        (bundle / 'worker.bin').write_bytes(b'ordinary worker bytes')
        (bundle / 'lib' / 'readme.txt').write_text('no policy here', encoding='utf-8')
        report = records.worker_isolation(bundle)
        self.assertTrue(report['accepted'])
        self.assertFalse(report['module_present'])
        self.assertFalse(report['key_present'])
        self.assertGreater(report['loose_files_scanned'], 0)

    def test_worker_containing_test_public_key_is_rejected(self):
        bundle = self.dir / 'worker'
        bundle.mkdir()
        (bundle / 'contaminated.txt').write_text(test_channel.PUBLIC_KEY_OPENSSH, encoding='utf-8')
        report = records.worker_isolation(bundle)
        self.assertFalse(report['accepted'])
        self.assertTrue(report['key_present'])
        # 模式層級：報告仍會寫成新檔（留證據），退出碼為 1。
        output = self.dir / 'report.json'
        code = quiet_call(records.main, ['--mode', 'worker-scan', '--bundle', str(bundle), '--output', str(output)])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(output.read_text(encoding='utf-8'))['accepted'])

    def test_worker_containing_test_module_path_is_rejected(self):
        bundle = self.dir / 'worker'
        (bundle / 'desktop_app' / 'components').mkdir(parents=True)
        (bundle / 'desktop_app' / 'components' / 'test_channel.py').write_text('x = 1\n', encoding='utf-8')
        report = records.worker_isolation(bundle)
        self.assertFalse(report['accepted'])
        self.assertTrue(report['module_present'])


class CliTest(RecordTestCase):
    def test_compare_mismatch_returns_one_with_fixed_message(self):
        build_path = self.dir / 'build-0.json'
        self.build(output=build_path)
        verify = dict(self.verify(), commit='b' * 40)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(io.StringIO()):
            code = records.main(['--mode', 'compare', '--build-record', str(build_path),
                                 '--verify-record', str(self.write_json('verify-x.json', verify))])
        self.assertEqual(code, 1)
        self.assertIn('紀錄被拒絕', stderr.getvalue())
        self.assertNotIn(COMMIT, stderr.getvalue())

    def test_build_success_returns_zero_and_summary_without_paths(self):
        output = self.dir / 'cli-build.json'
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            code = records.main(['--mode', 'build', '--template', str(TEMPLATE),
                                 '--component', str(self.descriptor_path), '--zip', str(self.zip_path),
                                 '--run-id', RUN_ID, '--run-attempt', '1', '--commit', COMMIT,
                                 '--output', str(output)])
        self.assertEqual(code, 0)
        summary = json.loads(stdout.getvalue())
        self.assertEqual(summary['record'], 'build')
        self.assertNotIn(str(self.dir), stdout.getvalue())

    def test_missing_required_argument_is_rejected(self):
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            code = records.main(['--mode', 'verify', '--template', str(TEMPLATE)])
        self.assertEqual(code, 1)


BASE_VERSION = '0.20.0'


class BaseReportTest(RecordTestCase):
    """B3-12b2：四語＋測試通道基本包與 CPU ZIP 的同一次 run 收據核對（合成 base-ci 目錄，ZIP 由真實 packager 產生）。"""

    def setUp(self):
        super().setUp()
        self.build_path = self.fresh('build-record')
        quiet_call(records.build_mode, self.template, self.descriptor_path, self.zip_path, self.run, self.build_path)
        base = self.dir / 'base-ci'
        self.reports = base / 'reports'
        self.reports.mkdir(parents=True)
        self.base_bundle = base / 'dist' / 'MarkItDownBase'
        self.setup_dir = base / 'installer-work' / 'setup'
        self.setup_dir.mkdir(parents=True)
        self.setup_path = self.setup_dir / f'MarkItDownBase-Setup-{BASE_VERSION}-windows-x64.exe'
        self.setup_path.write_bytes(b'MZ synthetic setup bytes')
        self.profile = dict(test_channel='cpu-test', native_ocr_integrated=True, platform='windows',
                            source_version=BASE_VERSION)
        self.windows = dict(installer_requested=True, build_verified=True, validation_accepted=True,
                            qt_replacement_accepted=True, installer_accepted=True, provenance_accepted=True,
                            overall_accepted=True, upgrade_accepted=None, recovery_accepted=None)
        self.installer = dict(accepted=True, source_version=BASE_VERSION)
        self.isolation = dict(accepted=True, expected='cpu-test', declared='cpu-test')
        self.write_bundle(self.base_bundle)
        self.write_reports()

    def write_bundle(self, bundle):
        """寫出合成的凍結包：build-profile.json 與主程式（只為讓檢查通過，不是真的可執行檔）。"""
        profile_dir = bundle / '_internal' / 'desktop_app' / 'data'
        profile_dir.mkdir(parents=True, exist_ok=True)
        (profile_dir / 'build-profile.json').write_text(json.dumps(self.profile), encoding='utf-8')
        (bundle / 'MarkItDownBase.exe').write_bytes(b'MZ synthetic frozen base')

    def write_reports(self):
        """依目前的 self.windows、self.installer 等內容重寫報告；安裝器收據的雜湊取自實際 Setup 檔。"""
        digest = hashlib.sha256(self.setup_path.read_bytes()).hexdigest()
        size = self.setup_path.stat().st_size
        installer = dict(self.installer, installer_sha256=digest, installer_bytes=size)
        for name, value in (('windows-build.json', self.windows), ('installer-lifecycle.json', installer),
                            ('test-channel-isolation.json', self.isolation)):
            (self.reports / name).write_text(json.dumps(value), encoding='utf-8')
        (self.reports / 'bundle-provenance.json').write_text('{"provenance": "synthetic"}', encoding='utf-8')

    def run_base(self, *, bundle=None, output=None, build_path=None):
        output = output or self.fresh('base-report')
        return quiet_call(records.base_report_mode, self.template, build_path or self.build_path, self.zip_path, self.run,
                          windows_build=self.reports / 'windows-build.json',
                          installer_report=self.reports / 'installer-lifecycle.json',
                          isolation_report=self.reports / 'test-channel-isolation.json',
                          bundle_provenance=self.reports / 'bundle-provenance.json',
                          bundle=bundle or self.base_bundle, setup_dir=self.setup_dir, output=output)

    def test_accepts_and_writes_fixed_shape_report(self):
        output = self.fresh('base-report')
        self.run_base(output=output)
        text = output.read_text(encoding='utf-8')
        report = json.loads(text)
        self.assertEqual(set(report), {'schema_version', 'check', 'run_id', 'run_attempt', 'commit', 'profile',
                                       'lifecycle', 'isolation', 'setup', 'base_bundle', 'cpu_zip',
                                       'bundle_provenance_sha256', 'setup_uploaded', 'zip_uploaded',
                                       'release_ready', 'clean_machine_accepted'})
        self.assertEqual(report['check'], records.BASE_CHECK)
        self.assertEqual((report['run_id'], report['run_attempt'], report['commit']), (RUN_ID, '1', COMMIT))
        self.assertEqual(report['profile'], dict(bundle_name='MarkItDownBase', source_version=BASE_VERSION,
                                                 test_channel='cpu-test', native_ocr_integrated=True, platform='windows'))
        self.assertIsNone(report['lifecycle']['upgrade_accepted'])
        self.assertIsNone(report['lifecycle']['recovery_accepted'])
        self.assertTrue(all(report['lifecycle'][key] is True for key in records.BASE_LIFECYCLE_TRUE))
        self.assertEqual(report['setup']['file_name'], self.setup_path.name)
        self.assertEqual(report['setup']['bytes'], self.setup_path.stat().st_size)
        self.assertEqual(report['cpu_zip']['sha256'], hashlib.sha256(self.zip_path.read_bytes()).hexdigest())
        self.assertEqual(report['cpu_zip']['bytes'], self.zip_path.stat().st_size)
        self.assertEqual(report['base_bundle']['files'], 2)
        for flag in ('setup_uploaded', 'zip_uploaded', 'release_ready', 'clean_machine_accepted'):
            self.assertIs(report[flag], False)
        self.assertNotIn(str(self.dir), text)

    def test_rejects_profile_that_is_not_the_four_language_test_base(self):
        cases = (('test_channel', 'none'), ('native_ocr_integrated', False), ('platform', 'linux'))
        for key, value in cases:
            with self.subTest(key=key):
                original = self.profile
                self.profile = dict(original, **{key: value})
                self.write_bundle(self.base_bundle)
                with self.assertRaises(RecordError):
                    self.run_base()
                self.profile = original
                self.write_bundle(self.base_bundle)

    def test_rejects_bundle_that_is_not_markitdown_base(self):
        core = self.dir / 'base-ci' / 'dist' / 'MarkItDownBaseCore'
        self.write_bundle(core)
        with self.assertRaises(RecordError):
            self.run_base(bundle=core)

    def test_rejects_any_failed_lifecycle_flag_and_any_upgrade_or_recovery_result(self):
        for key in ('installer_accepted', 'validation_accepted', 'overall_accepted'):
            with self.subTest(key=key):
                self.windows = dict(self.windows, **{key: False})
                self.write_reports()
                with self.assertRaises(RecordError):
                    self.run_base()
                self.windows = dict(self.windows, **{key: True})
                self.write_reports()
        self.windows = dict(self.windows, upgrade_accepted=True)
        self.write_reports()
        with self.assertRaises(RecordError):
            self.run_base()

    def test_rejects_setup_whose_hash_or_length_differs_from_installer_receipt(self):
        self.setup_path.write_bytes(b'MZ altered setup bytes!')
        with self.assertRaises(RecordError):
            self.run_base()

    def test_rejects_isolation_not_passed(self):
        self.isolation = dict(self.isolation, accepted=False)
        self.write_reports()
        with self.assertRaises(RecordError):
            self.run_base()

    def test_rejects_build_record_that_disagrees_with_zip_or_run(self):
        record = json.loads(self.build_path.read_text(encoding='utf-8'))
        record['package'] = dict(record['package'], sha256='0' * 64)
        with self.assertRaises(RecordError):
            self.run_base(build_path=self.write_json('tampered-build.json', record))
        record = json.loads(self.build_path.read_text(encoding='utf-8'))
        record['run_id'] = '999'
        with self.assertRaises(RecordError):
            self.run_base(build_path=self.write_json('other-run-build.json', record))

    def test_refuses_existing_output_and_symbolic_link_in_bundle(self):
        output = self.fresh('base-report')
        output.write_text('{}', encoding='utf-8')
        with self.assertRaises(RecordError):
            self.run_base(output=output)
        try:
            os.symlink(self.base_bundle / 'MarkItDownBase.exe', self.base_bundle / 'linked.exe')
        except (OSError, NotImplementedError):
            self.skipTest('此平台不允許建立符號連結')
        with self.assertRaises(RecordError):
            self.run_base()

    def test_cli_mode_requires_all_inputs_and_writes_summary_without_paths(self):
        argv = ['--mode', 'base-report', '--template', str(TEMPLATE), '--build-record', str(self.build_path)]
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(records.main(argv), 1)
        output = self.fresh('cli-base-report')
        argv = ['--mode', 'base-report', '--template', str(TEMPLATE), '--build-record', str(self.build_path),
                '--zip', str(self.zip_path), '--run-id', RUN_ID, '--run-attempt', '1', '--commit', COMMIT,
                '--windows-build', str(self.reports / 'windows-build.json'),
                '--installer-report', str(self.reports / 'installer-lifecycle.json'),
                '--isolation-report', str(self.reports / 'test-channel-isolation.json'),
                '--bundle-provenance', str(self.reports / 'bundle-provenance.json'),
                '--bundle', str(self.base_bundle), '--setup-dir', str(self.setup_dir), '--output', str(output)]
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(records.main(argv), 0)
        summary = json.loads(stdout.getvalue())
        self.assertEqual(summary['mode'], 'base-report')
        self.assertNotIn(str(self.dir), stdout.getvalue())

    def test_build_artifact_list_contains_the_two_new_reports(self):
        self.assertIn('native-transfer-report.json', records.BUILD_ARTIFACT_FILES)
        self.assertIn('base-package-report.json', records.BUILD_ARTIFACT_FILES)


if __name__ == '__main__':
    unittest.main()
