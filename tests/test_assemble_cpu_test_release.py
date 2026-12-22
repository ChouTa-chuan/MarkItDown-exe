"""從命令列組裝小型合成檔案，並覆蓋報告、指紋及輸出的拒絕路徑。"""

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import assemble_cpu_test_release as subject
import check_native_transfer as native_transfer
import check_test_channel_isolation as isolation_report
import cpu_test_build as plan_rules
import cpu_test_channel_acceptance as acceptance
import cpu_test_channel_rehearsal as rehearsal
import make_cpu_test_build_records as records

VERSION = '0.19.1'
RUN = dict(commit='a' * 40, run_id='765', run_attempt='1')
TEMPLATE = ROOT / 'packaging/cpu-test-channel/component-template.json'


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.artifact = self.root / 'cpu-test-build-records'
        self.artifact.mkdir()
        self.output = self.root / 'assembled'
        self.plan = self.root / 'plan.json'
        self.setup = self.root / f'MarkItDownBase-Setup-{VERSION}-windows-x64.exe'
        self.setup.write_bytes(b'MZ synthetic Setup')
        self.zip = self.root / records.PACKAGE_FILE_NAME
        with zipfile.ZipFile(self.zip, 'w') as archive:
            archive.writestr('NOTICE.txt', 'Synthetic notice')
            archive.writestr('docs/synthetic.txt', b'CPU placeholder')
        template = records.load_template(TEMPLATE)
        package, files = records.read_package(self.zip, template['disk_mib'])
        build = records.make_record('build', records.PRODUCER_BUILD, template, RUN, package, files)
        self.write(self.artifact / 'build-record.json', build)
        records.verify_mode(template, self.zip, RUN, self.artifact / 'verify-record.json')

        # 基本包使用正式的報告產生入口，輸入仍是暫存區裡的假資料。
        bundle = self.root / 'MarkItDownBase'
        profile = bundle / records.BASE_PROFILE_RELATIVE
        profile.parent.mkdir(parents=True)
        self.write(profile, dict(source_version=VERSION, test_channel='cpu-test',
                                 native_ocr_integrated=True, platform='windows'))
        (bundle / 'MarkItDownBase.exe').write_bytes(b'MZ synthetic base')
        lifecycle = dict.fromkeys(records.BASE_LIFECYCLE_TRUE, True)
        lifecycle.update(dict.fromkeys(records.BASE_LIFECYCLE_NULL))
        native = self.write(self.root / 'windows-build.json', dict(installer_requested=True, **lifecycle))
        installer = self.write(self.root / 'installer.json', dict(
            source_version=VERSION, accepted=True, installer_sha256=self.digest(self.setup),
            installer_bytes=self.setup.stat().st_size))
        isolation = self.write(self.artifact / 'isolation-report.json', dict(
            schema_version=isolation_report.SCHEMA_VERSION, check='test-channel-isolation',
            accepted=True, expected='cpu-test', declared='cpu-test'))
        provenance = self.write(self.root / 'provenance.json', {'synthetic': True})
        records.base_report_mode(template, self.artifact / 'build-record.json', self.zip, RUN,
                                 windows_build=native, installer_report=installer, isolation_report=isolation,
                                 bundle_provenance=provenance, bundle=bundle, setup_dir=self.root,
                                 output=self.artifact / 'base-package-report.json')

        self.write(self.artifact / 'worker-isolation-report.json', dict(
            schema_version=records.SCHEMA_VERSION, check=records.WORKER_REPORT_CHECK, accepted=True, expected='none',
            module_present=False, key_present=False))
        self.write(self.artifact / 'rehearsal-report.json', dict(
            schema_version=rehearsal.SCHEMA_VERSION, check='cpu-test-channel-rehearsal', accepted=True,
            pairing_matches=True, revision=int(RUN['run_id'])))
        self.write(self.artifact / 'native-transfer-report.json', dict(
            schema_version=native_transfer.SCHEMA_VERSION, check='cpu-test-native-transfer', accepted=True))
        self.write(self.artifact / 'cpu-test-acceptance-report.json', dict(
            schema_version=acceptance.SCHEMA_VERSION, check='cpu-test-in-app-acceptance', accepted=True,
            frozen=dict(checked=True, passed=True, expect='rejected')))
        self.write(self.plan, dict(
            schema_version=plan_rules.SCHEMA_VERSION, check='cpu-test-build-plan',
            candidate_source=RUN['commit'], control_source='c' * 40,
            registry_sha256='b' * 64, public_upload_enabled=False, publish_allowed=False,
            profiles={name: dict(review_file=plan_rules.REVIEW_FILES[name], review_sha256='d' * 64,
                                 flags=dict(zip(plan_rules.FLAG_ORDER, plan_rules.EXPECTED_FLAGS[name])))
                      for name in plan_rules.PROFILES}))

    @staticmethod
    def write(path, value):
        path.write_text(json.dumps(value), encoding='utf-8')
        return path

    @staticmethod
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def arguments(self, *, output=None):
        return ['--artifact-dir', str(self.artifact), '--plan', str(self.plan), '--setup', str(self.setup),
                '--cpu-zip', str(self.zip), '--output', str(output or self.output)]

    def cli(self, *, output=None):
        # -S 確認正常入口不載入已安裝的第三方套件。
        return subprocess.run([sys.executable, '-S', str(subject.__file__), *self.arguments(output=output)],
                              capture_output=True, encoding='utf-8', timeout=30,
                              env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})

    def rejected(self, message, *, output=None, existing=False):
        result = self.cli(output=output)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertEqual(result.stderr.rstrip('\r\n'), '組裝被拒：' + message)
        self.assertEqual((output or self.output).exists(), existing)
        self.assertEqual(list(self.root.glob('.markitdown-assemble-*')), [])

    def change(self, path, callback):
        data = json.loads(path.read_text(encoding='utf-8'))
        callback(data)
        self.write(path, data)

    def test_cli_assembles_packages_and_consistent_fingerprints(self):
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({item.name for item in self.output.iterdir()},
                         {'base', 'cpu', 'README.md', 'BUILD-INFO.json', 'SHA256SUMS.txt'})
        self.assertEqual((self.output / 'base' / self.setup.name).read_bytes(), self.setup.read_bytes())
        self.assertEqual((self.output / 'cpu' / self.zip.name).read_bytes(), self.zip.read_bytes())
        self.assertIn('未公開', (self.output / 'README.md').read_text(encoding='utf-8'))
        self.assertIn('B3-12c2', (self.output / 'README.md').read_text(encoding='utf-8'))
        info = json.loads((self.output / 'BUILD-INFO.json').read_text(encoding='utf-8'))
        self.assertEqual({key: info[key] for key in RUN}, RUN)
        self.assertIs(info['published'], False)
        self.assertIs(info['catalog_included'], False)
        self.assertIs(info['public_upload_enabled'], False)
        self.assertEqual(info['flags'], {name: dict(zip(plan_rules.FLAG_ORDER, expected))
                                        for name, expected in plan_rules.EXPECTED_FLAGS.items()})
        self.assertEqual(set(info['build_reports']), records.BUILD_ARTIFACT_FILES)
        for name, fingerprint in info['files'].items():
            path = self.output / name
            self.assertEqual(fingerprint, dict(bytes=path.stat().st_size, sha256=self.digest(path)))
        sums = (self.output / 'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines()
        self.assertEqual({line.split('  ')[1] for line in sums}, set(info['files']) | {'BUILD-INFO.json'})
        for line in sums:
            digest, name = line.split('  ')
            self.assertEqual(digest, self.digest(self.output / name))

    def test_missing_or_extra_report(self):
        path = self.artifact / 'verify-record.json'
        raw = path.read_bytes()
        path.unlink()
        self.rejected('建置報告目錄缺少或多出檔案。')
        path.write_bytes(raw)
        self.write(self.artifact / 'private-extra.json', dict(secret='do-not-report'))
        self.rejected('建置報告目錄缺少或多出檔案。')

    def test_each_input_uses_its_producers_schema_version(self):
        producers = {
            self.artifact / 'base-package-report.json': records,
            self.artifact / 'build-record.json': records,
            self.artifact / 'verify-record.json': records,
            self.artifact / 'isolation-report.json': isolation_report,
            self.artifact / 'worker-isolation-report.json': records,
            self.artifact / 'rehearsal-report.json': rehearsal,
            self.artifact / 'cpu-test-acceptance-report.json': acceptance,
            self.artifact / 'native-transfer-report.json': native_transfer,
            self.plan: plan_rules,
        }
        for path, producer in producers.items():
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['schema_version'], producer.SCHEMA_VERSION)
        result = self.cli(output=self.root / 'all-producer-versions')
        self.assertEqual(result.returncode, 0, result.stderr)

        for path, producer in producers.items():
            with self.subTest(report=path.name):
                original = path.read_bytes()
                self.change(path, lambda data: data.update(schema_version=producer.SCHEMA_VERSION + 1))
                self.rejected('組裝紀錄的格式版本不符。')
                path.write_bytes(original)

    def test_missing_setup_or_zip(self):
        for path in (self.setup, self.zip):
            with self.subTest(file=path.name):
                raw = path.read_bytes()
                path.unlink()
                self.rejected('安裝檔或 CPU ZIP 缺失或不是一般檔案。')
                path.write_bytes(raw)

    def test_equal_length_tampering_in_either_input(self):
        for path in (self.setup, self.zip):
            with self.subTest(file=path.name):
                raw = path.read_bytes()
                path.write_bytes(bytes((raw[0] ^ 1,)) + raw[1:])
                self.rejected('安裝檔或 CPU ZIP 的雜湊或長度不符。')
                path.write_bytes(raw)

    def test_short_and_long_package_rejected(self):
        raw = self.zip.read_bytes()
        for mutated in (raw[:-1], raw + b'X'):
            with self.subTest(length=len(mutated)):
                self.zip.write_bytes(mutated)
                self.rejected('安裝檔或 CPU ZIP 的雜湊或長度不符。')

    def test_wrong_run_or_commit(self):
        base = self.artifact / 'base-package-report.json'
        original = base.read_bytes()
        for key, value in (('run_id', '999'), ('commit', 'f' * 40)):
            with self.subTest(key=key):
                self.change(base, lambda data: data.update({key: value}))
                self.rejected('建置報告的提交或執行編號不一致。')
                base.write_bytes(original)

    def test_conflicting_build_records(self):
        self.change(self.artifact / 'verify-record.json',
                    lambda data: data['package'].update(sha256='0' * 64))
        self.rejected('CPU 建置與驗證紀錄不一致。')

    def test_base_receipt_cpu_zip_differs_from_both_records(self):
        self.change(self.artifact / 'base-package-report.json',
                    lambda data: data['cpu_zip'].update(bytes=1))
        self.rejected('CPU ZIP 的指紋紀錄不一致。')

    def test_missing_plan_or_plan_for_another_source(self):
        self.change(self.plan, lambda data: data.update(candidate_source='f' * 40))
        self.rejected('建置計畫種類或來源提交與報告不符。')
        self.plan.unlink()
        self.rejected('紀錄缺失或不是一般檔案。')

    def test_wrong_flags_or_wrong_boolean_type_for_either_profile(self):
        original = self.plan.read_bytes()
        for profile in plan_rules.PROFILES:
            # 每個 profile 寫入「與該 profile 期望相反的 bool」，以及 0。base 的 release_ready 期望為 True，
            # 不能固定寫 True，否則 base 會少測到一種拒絕情況。
            expected_release = plan_rules.EXPECTED_FLAGS[profile][plan_rules.FLAG_ORDER.index('release_ready')]
            for value in (not expected_release, 0):
                with self.subTest(profile=profile, value=value):
                    self.change(self.plan, lambda data: data['profiles'][profile]['flags'].update(release_ready=value))
                    self.rejected('測試版四旗標與預期不符。')
                    self.plan.write_bytes(original)

    def test_publication_switch_or_plan_permission_is_refused(self):
        original = self.plan.read_bytes()
        for key in ('publish_allowed', 'public_upload_enabled'):
            with self.subTest(key=key):
                self.change(self.plan, lambda data: data.update({key: True}))
                self.rejected('公開開關與本機組裝限制不符。')
                self.plan.write_bytes(original)
        stderr = io.StringIO()
        with patch.object(plan_rules, 'CPU_PUBLIC_UPLOAD_ENABLED', True), contextlib.redirect_stderr(stderr):
            self.assertEqual(subject.main(self.arguments()), 1)
        self.assertEqual(stderr.getvalue(), '組裝被拒：公開開關與本機組裝限制不符。\n')
        self.assertFalse(self.output.exists())

    def test_rejects_failed_acceptance_and_non_test_base(self):
        path = self.artifact / 'cpu-test-acceptance-report.json'
        original = path.read_bytes()
        self.change(path, lambda data: data.update(accepted=False))
        self.rejected('建置或驗收報告未通過。')
        path.write_bytes(original)
        self.change(self.artifact / 'base-package-report.json',
                    lambda data: data['profile'].update(native_ocr_integrated=False))
        self.rejected('基本包未符合四語 CPU 測試通道規格。')

    def test_rejects_base_claims_of_publication_or_release_readiness(self):
        path = self.artifact / 'base-package-report.json'
        original = path.read_bytes()
        for flag in ('setup_uploaded', 'zip_uploaded', 'release_ready', 'clean_machine_accepted'):
            with self.subTest(flag=flag):
                self.change(path, lambda data: data.update({flag: True}))
                self.rejected('基本包報告的上傳或驗收旗標不符。')
                path.write_bytes(original)

    def test_malformed_or_duplicate_json_uses_fixed_error(self):
        for raw in ('{"secret": "do not print",', '{"secret": "first", "secret": "do not print"}'):
            with self.subTest(raw=raw):
                self.plan.write_text(raw, encoding='utf-8')
                self.rejected('組裝紀錄不是有效的 JSON。')

    def test_existing_output_is_preserved(self):
        self.output.mkdir()
        sentinel = self.output / 'local.txt'
        sentinel.write_text('keep me', encoding='utf-8')
        self.rejected('輸出目錄已存在，拒絕覆寫。', existing=True)
        self.assertEqual(sentinel.read_text(encoding='utf-8'), 'keep me')
        self.assertEqual(list(self.output.iterdir()), [sentinel])

    def test_output_in_worktree_is_refused(self):
        output = ROOT / self.root.name
        self.rejected('輸出目錄必須位於專案工作樹之外。', output=output)

    def test_missing_output_parent_is_reported_without_creating_it(self):
        parent = self.root / 'missing-parent'
        self.rejected('輸出目錄的上層目錄不存在或不是資料夾。', output=parent / 'assembled')
        self.assertFalse(parent.exists())


if __name__ == '__main__':
    unittest.main()
