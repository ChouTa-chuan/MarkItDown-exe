"""B3-7b2-3 驗收：應用程式內驗收腳本（scripts/cpu_test_channel_acceptance.py）的 Linux 單元測試。

範圍與限制：
- 服務序列（匯入目錄、離線匯入、健康、一個位元組改動、還原、反例、移除）以真實的 ComponentManagement、真實簽章與
  真實 ZIP 執行；只有健康探針以測試替身注入，因為真正的 CPU worker 只能在 hosted Windows 執行。
- 凍結端以注入的假執行器測試判斷邏輯；真正的凍結 Core 基本包 --cli 只能在 hosted Windows 執行，見證據 README。
- 以下測試通過不代表 hosted Windows 已通過；報告中的 frozen.checked 會標示是否執行凍結端。
"""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from desktop_app.capabilities import HealthResult, HostContext
from desktop_app.components.contracts import Version
from desktop_app.settings import load_settings

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
TEMPLATE = ROOT / 'packaging' / 'cpu-test-channel' / 'component-template.json'
PUBLISHED = ROOT / 'packaging' / 'cpu-test-channel' / 'published-revisions.json'
COMMIT = 'a' * 40
RUN_ID = '77'
KEY = ('onnx-cpu-ocr', '1.0.1')
# 測試用主機：平台與架構對應範本的 windows／x86_64；應用程式版本落在範本允許區間內。
HOST = HostContext('windows', 'x86_64', Version.parse('0.19.1'), Version.parse('1.0.0'))
EXPECTED_SEQUENCE = [
    'builtin_fingerprint_matches_source',
    'sign_with_one_time_key',
    'catalog_file_import',
    'offline_zip_install',
    'health_after_install',
    'health_fails_after_one_byte_change',
    'health_after_restore',
    'builtin_policy_refuses_one_time_catalog',
    'unpaired_zip_bytes_differ_from_catalog',
    'catalog_file_for_unpaired_case',
    'unpaired_zip_refused',
    'remove_installed_component',
]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


acceptance = load('cpu_test_channel_acceptance', SCRIPTS / 'cpu_test_channel_acceptance.py')
rehearsal = acceptance.rehearsal
records = load('make_cpu_test_build_records', SCRIPTS / 'make_cpu_test_build_records.py')
packager = load('package_cpu_worker', SCRIPTS / 'package_cpu_worker.py')


def quiet(function, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return function(*args, **kwargs)


def fake_health(spec, directory, host):
    """測試替身健康探針：只回報通過。真正的 CPU worker 健康檢查在 hosted Windows 執行。"""
    return HealthResult(True, '測試替身健康探針；非真正 worker')


def test_key_generator(work):
    """與 ssh-keygen 相同格式的一次性 Ed25519 金鑰。Linux 測試環境不一定有 ssh-keygen，正式路徑仍用它。"""
    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption())
    public = key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode('ascii')
    return private, public


class FakeProcess:
    """模擬 subprocess.run 的返回值；writes 指定時會在 argv 的輸出路徑寫入文字，模擬凍結程式產生的 Markdown。"""

    def __init__(self, returncode, writes=None):
        self.returncode = returncode
        self.writes = writes
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), kwargs))
        if self.writes is not None:
            Path(argv[3]).write_text(self.writes, encoding='utf-8')
        return subprocess.CompletedProcess(argv, self.returncode)


class AcceptanceFixture(unittest.TestCase):
    """建立真實 ZIP、建置紀錄與驗證紀錄；每個案例使用獨立目錄。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        bundle = self.dir / 'bundle'
        (bundle / 'worker').mkdir(parents=True)
        (bundle / 'worker' / 'onnx_worker.exe').write_bytes(b'MZ fake worker')
        (bundle / 'rec.onnx').write_bytes(bytes(range(200)))
        package_dir = self.dir / 'package'
        # 合成 bundle 不含官方 v6 模型；OCR 資產核對由 test_ocr_model_prepare 覆蓋。
        with patch.object(packager, 'verify_ocr_bundle', return_value={}):
            quiet(packager.package, bundle.resolve(), package_dir.resolve())
        descriptor_path = package_dir / 'component.json'
        descriptor = json.loads(descriptor_path.read_text(encoding='utf-8'))
        descriptor['platforms'] = ['windows']
        descriptor_path.write_text(json.dumps(descriptor, ensure_ascii=False), encoding='utf-8')
        self.zip_path = package_dir / records.PACKAGE_FILE_NAME
        template = records.load_template(TEMPLATE)
        run = records.check_run(RUN_ID, '1', COMMIT)
        self.build_record = self.dir / 'build-record.json'
        self.verify_record = self.dir / 'verify-record.json'
        quiet(records.build_mode, template, descriptor_path, self.zip_path, run, self.build_record)
        quiet(records.verify_mode, template, self.zip_path, run, self.verify_record)

    def run_acceptance(self, name='run', **changes):
        options = dict(template=TEMPLATE, build_record=self.build_record, verify_record=self.verify_record,
                       published=PUBLISHED, zip_path=self.zip_path, run_id=RUN_ID, run_attempt='1', commit=COMMIT,
                       work=self.dir / name, report_path=self.dir / (name + '-report.json'), host=HOST,
                       health_checks={'onnx.cpu.health': fake_health}, key_generator=test_key_generator)
        options.update(changes)
        return quiet(acceptance.run_acceptance, **options)


class PositiveSequenceTests(AcceptanceFixture):
    def test_full_sequence_completes_and_writes_a_new_report(self):
        report = self.run_acceptance()
        self.assertTrue(report['accepted'], report)
        self.assertEqual([step['name'] for step in report['steps']], EXPECTED_SEQUENCE)
        self.assertTrue(all(step['passed'] for step in report['steps']))
        written = json.loads((self.dir / 'run-report.json').read_text(encoding='utf-8'))
        self.assertEqual(written, report)

    def test_report_is_public_only_and_contains_no_key_material(self):
        report = self.run_acceptance()
        text = json.dumps(report, ensure_ascii=False)
        self.assertNotIn('PRIVATE KEY', text)
        self.assertNotIn('OPENSSH', text)
        self.assertNotIn(str(self.dir), text)
        self.assertTrue(report['ephemeral_key_fingerprint'].startswith('SHA256:'))
        self.assertTrue(report['synthetic_github_metadata'])

    def test_one_time_key_files_are_deleted_after_signing(self):
        report = self.run_acceptance()
        self.assertTrue(report['accepted'])
        leftovers = [p.name for p in (self.dir / 'run').rglob('ephemeral-ed25519*')]
        self.assertEqual(leftovers, [])

    def test_frozen_check_is_reported_as_not_run_without_an_executable(self):
        report = self.run_acceptance()
        self.assertFalse(report['frozen']['checked'])
        self.assertIn('hosted Windows', report['frozen']['reason'])

    def test_not_covered_list_names_the_remaining_boundaries(self):
        report = self.run_acceptance()
        self.assertTrue(any('B3-7b3' in item for item in report['not_covered']))


class RefusalCaseTests(AcceptanceFixture):
    def test_builtin_policy_refuses_the_one_time_catalog(self):
        report = self.run_acceptance()
        step = next(s for s in report['steps'] if s['name'] == 'builtin_policy_refuses_one_time_catalog')
        self.assertTrue(step['passed'])
        self.assertEqual(step['detail'], 'CatalogError')

    def test_builtin_refusal_is_not_counted_when_the_refusal_is_for_another_reason(self):
        # 以不相容的錯誤類別取代拒絕訊息時，必須判為失敗，不得因為 failed 就通過。
        with patch.object(acceptance, 'error_class', return_value='OSError'):
            report = self.run_acceptance('odd')
        step = next(s for s in report['steps'] if s['name'] == 'builtin_policy_refuses_one_time_catalog')
        self.assertFalse(step['passed'])
        self.assertFalse(report['accepted'])

    def test_unpaired_zip_is_refused_after_catalog_import(self):
        report = self.run_acceptance()
        step = next(s for s in report['steps'] if s['name'] == 'unpaired_zip_refused')
        self.assertTrue(step['passed'])
        pairing = next(s for s in report['steps'] if s['name'] == 'unpaired_zip_bytes_differ_from_catalog')
        self.assertTrue(pairing['passed'])

    def test_unpaired_case_does_not_count_when_catalog_import_fails(self):
        # 目錄匯入失敗時，離線匯入的失敗不是不配對的證據：反例不得被記錄為通過。
        real = acceptance.record_service

        def failing_catalog(steps, name, result):
            if name == 'catalog_file_for_unpaired_case':
                steps.append(dict(name=name, passed=False, detail='forced'))
                return False
            return real(steps, name, result)

        with patch.object(acceptance, 'record_service', side_effect=failing_catalog):
            report = self.run_acceptance('no-catalog')
        self.assertFalse(report['accepted'])
        self.assertNotIn('unpaired_zip_refused', [s['name'] for s in report['steps']])


class TamperTests(AcceptanceFixture):
    def test_harness_fails_when_a_tampered_file_still_passes_health(self):
        # 若健康檢查沒有重驗已安裝檔（模擬不重驗），改動後仍會 completed；驗收必須判為失敗，不能沿用固定的 passed。
        from desktop_app.components import lifecycle
        with patch.object(lifecycle.ComponentManager, 'check_health', lambda self, *args, **kwargs: None):
            report = self.run_acceptance('no-detect')
        self.assertFalse(report['accepted'])
        step = next(s for s in report['steps'] if s['name'] == 'health_fails_after_one_byte_change')
        self.assertFalse(step['passed'])
        self.assertEqual(step['detail'], 'completed')

    def test_one_byte_change_makes_health_fail_and_restore_passes_again(self):
        report = self.run_acceptance()
        tampered = next(s for s in report['steps'] if s['name'] == 'health_fails_after_one_byte_change')
        restored = next(s for s in report['steps'] if s['name'] == 'health_after_restore')
        self.assertTrue(tampered['passed'])
        self.assertTrue(restored['passed'])

    def test_removal_at_the_end_leaves_no_installed_worker_file(self):
        report = self.run_acceptance()
        self.assertTrue(report['accepted'])
        installed = list((self.dir / 'run' / 'managed').rglob('onnx_worker.exe'))
        self.assertEqual(installed, [], '移除後應無殘留的已安裝檔')


class RefusalOfDangerousInputsTests(AcceptanceFixture):
    def test_refuses_when_the_build_job_carries_the_private_key_secret(self):
        with patch.dict('os.environ', {acceptance.SECRET_ENV: 'Zm9v'}):
            with self.assertRaises(acceptance.AcceptanceError):
                acceptance.run_acceptance(template=TEMPLATE, build_record=self.build_record,
                                          verify_record=self.verify_record, published=PUBLISHED,
                                          zip_path=self.zip_path, run_id=RUN_ID, run_attempt='1', commit=COMMIT,
                                          work=self.dir / 'secret', report_path=self.dir / 'secret.json')
        self.assertFalse((self.dir / 'secret').exists())

    def test_refuses_an_existing_work_directory_or_report(self):
        (self.dir / 'taken').mkdir()
        with self.assertRaises(acceptance.AcceptanceError):
            self.run_acceptance('taken')
        (self.dir / 'report-taken-report.json').write_text('{}', encoding='utf-8')
        with self.assertRaises(acceptance.AcceptanceError):
            self.run_acceptance('report-taken')

    def test_signing_failure_writes_a_rejected_report_without_success(self):
        with patch.object(rehearsal, 'sign_with_ephemeral_key', return_value=(1, '')):
            report = self.run_acceptance('sign-fails')
        self.assertFalse(report['accepted'])
        self.assertIn('臨時金鑰簽署被拒絕。', report['reasons'])


class UnpairedCopyTests(AcceptanceFixture):
    def test_unpaired_copy_keeps_members_and_changes_only_the_bytes(self):
        target = self.dir / 'copy.zip'
        acceptance.unpaired_copy(self.zip_path, target)
        with zipfile.ZipFile(self.zip_path) as source, zipfile.ZipFile(target) as copy:
            self.assertEqual(sorted(source.namelist()), sorted(copy.namelist()))
            for name in source.namelist():
                self.assertEqual(source.read(name), copy.read(name))
        self.assertNotEqual(self.zip_path.read_bytes(), target.read_bytes())

    def test_unpaired_copy_refuses_to_overwrite_an_existing_file(self):
        target = self.dir / 'exists.zip'
        target.write_bytes(b'x')
        with self.assertRaises(FileExistsError):
            acceptance.unpaired_copy(self.zip_path, target)


class FrozenCheckTests(AcceptanceFixture):
    def setUp(self):
        super().setUp()
        self.work = self.dir / 'frozen-work'
        self.work.mkdir()
        self.data = self.dir / 'frozen-data'
        self.data.mkdir()
        self.exe = Path('MarkItDownBaseCore.exe')

    def check(self, runner, expect='rejected', expected_text='WORKER HEALTH CHECK 12345'):
        return acceptance.frozen_check(self.exe, work=self.work, data_dir=self.data, expect=expect,
                                       expected_text=expected_text, runner=runner)

    def test_rejected_passes_only_with_nonzero_exit_and_no_output(self):
        result = self.check(FakeProcess(1))
        self.assertTrue(result['passed'])
        self.assertEqual(result['returncode'], 1)
        self.assertFalse(result['output_created'])

    def test_rejected_fails_when_the_frozen_program_exits_zero(self):
        self.assertFalse(self.check(FakeProcess(0))['passed'])

    def test_rejected_fails_when_an_output_file_is_produced(self):
        self.assertFalse(self.check(FakeProcess(1, writes='leaked text'))['passed'])

    def test_converted_passes_only_with_the_expected_text_in_output(self):
        result = self.check(FakeProcess(0, writes='WORKER HEALTH\nCHECK 12345'), expect='converted')
        self.assertTrue(result['passed'])
        self.assertTrue(result['expected_text_found'])
        self.assertEqual(len(result['output_sha256']), 64)

    def test_converted_fails_without_the_expected_text(self):
        result = self.check(FakeProcess(0, writes='something else'), expect='converted')
        self.assertFalse(result['passed'])
        self.assertFalse(result['expected_text_found'])

    def test_argv_uses_managed_cpu_and_the_controller_data_root(self):
        runner = FakeProcess(1)
        self.check(runner)
        argv, kwargs = runner.calls[0]
        self.assertEqual(argv[1], '--cli')
        self.assertIn('--ocr-backend', argv)
        self.assertEqual(argv[argv.index('--ocr-backend') + 1], 'managed_cpu')
        self.assertEqual(argv[argv.index('--component-id') + 1], 'onnx-cpu-ocr')
        self.assertEqual(argv[argv.index('--component-version') + 1], '1.0.1')
        settings_path = Path(argv[argv.index('--settings') + 1])
        self.assertEqual(settings_path.parent, self.data)
        settings = load_settings(settings_path)
        self.assertEqual(settings.ocr_backend, 'managed_cpu')
        self.assertEqual(settings.component_preferences[0].component_id, 'onnx-cpu-ocr')
        self.assertEqual(kwargs['cwd'], str(self.work))

    def test_unknown_expectation_is_refused(self):
        with self.assertRaises(acceptance.AcceptanceError):
            self.check(FakeProcess(1), expect='maybe')

    def test_full_run_with_frozen_executable_reports_the_frozen_step(self):
        runner = FakeProcess(1)
        report = self.run_acceptance('with-frozen', frozen_exe=self.exe, frozen_runner=runner)
        self.assertTrue(report['frozen']['checked'])
        self.assertTrue(report['frozen']['passed'])
        self.assertIn('frozen_cli_rejected', [s['name'] for s in report['steps']])
        self.assertTrue(report['accepted'])

    def test_full_run_fails_when_the_frozen_program_accepts_the_one_time_catalog(self):
        report = self.run_acceptance('frozen-accepts', frozen_exe=self.exe, frozen_runner=FakeProcess(0))
        self.assertFalse(report['frozen']['passed'])
        self.assertFalse(report['accepted'])


class SampleTests(unittest.TestCase):
    def test_fixed_sample_matches_its_facts_and_expected_text(self):
        self.assertEqual(acceptance.load_sample(), 'WORKER HEALTH CHECK 12345')

    def test_error_class_keeps_only_the_exception_name(self):
        self.assertEqual(acceptance.error_class('CatalogError: 可信目錄內沒有指定的元件版本。'), 'CatalogError')
        self.assertEqual(acceptance.error_class('no colon here'), 'unclassified')
        self.assertEqual(acceptance.error_class('C:\\Users\\x: path leak'), 'C')

    def test_catalog_error_family_contains_the_base_and_subclasses(self):
        self.assertIn('CatalogError', acceptance.CATALOG_ERROR_NAMES)
        self.assertIn('CatalogExpiredError', acceptance.CATALOG_ERROR_NAMES)
        self.assertNotIn('OSError', acceptance.CATALOG_ERROR_NAMES)


if __name__ == '__main__':
    unittest.main()
