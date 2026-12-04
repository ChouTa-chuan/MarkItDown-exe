"""B3-7b2-3 驗收：應用程式內驗收腳本（scripts/cpu_test_channel_acceptance.py）的 Linux 單元測試。

範圍與限制：
- 服務序列（匯入目錄、離線匯入、健康、一個位元組改動、還原、反例、移除）以真實的 ComponentManagement、真實簽章與
  真實 ZIP 執行；只有健康探針以測試替身注入，因為真正的 CPU worker 只能在 hosted Windows 執行。
- 凍結端分兩層：(1) 注入假執行器測試判斷邏輯；(2) 以真實子程序執行「凍結端替身」（見 FrozenStubFixture），
  替身移除 --cli 並把來源換成內建測試政策，等同 cpu-test 凍結建置的來源選擇。真正的凍結 exe 只能在 hosted Windows 執行。
- 以下測試通過不代表 hosted Windows 已通過；報告中的 frozen.checked 會標示是否執行凍結端。
"""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from desktop_app.capabilities import HealthResult, HostContext
from desktop_app.components import test_channel
from desktop_app.components.contracts import Version
from desktop_app.components.management import CORRUPT_MESSAGE, ComponentManagement, TrustedSource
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
# 實測的「未配對 ZIP」與「健康失敗」類別；測試鎖定它們，避免改成別的原因仍被算作通過。
UNPAIRED_CLASS = 'IntegrityError'
TAMPER_CLASS = 'IntegrityError'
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
# 凍結端替身：與 cpu-test 凍結建置相同，來源為內建測試政策；只有 --cli 會進入 CLI。
# 用 __main__ 守衛，讓 multiprocessing 的 spawn 子程序重新匯入時不會因 argv 不同而結束。
STUB_SOURCE = '''import sys
sys.path.insert(0, __SRC__)
from desktop_app.components import channel_source, test_channel
channel_source.default_source = lambda **_: channel_source.TrustedSource(test_channel.policy(), catalog_url=None)
if __name__ == '__main__':
    if sys.argv[1:2] != ['--cli']:
        raise SystemExit(2)
    del sys.argv[1]
    from desktop_app.cli import main
    raise SystemExit(main())
'''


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
    """模擬 subprocess.run 的返回值；writes 指定時會在 argv 的輸出路徑寫入文字，stdout 模擬凍結程式的輸出。"""

    def __init__(self, returncode, writes=None, stdout=None):
        self.returncode = returncode
        self.writes = writes
        self.stdout = stdout
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), kwargs))
        if self.writes is not None:
            Path(argv[3]).write_text(self.writes, encoding='utf-8')
        return subprocess.CompletedProcess(argv, self.returncode, stdout=self.stdout)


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

    def signed_service(self, name):
        """以一次性金鑰簽署並只匯入目錄（不安裝）的服務：用來測試「目錄已在、但 ZIP 有別的錯誤」的情境。"""
        work = self.dir / name
        work.mkdir()
        private, public_line = test_key_generator(work)
        catalog = work / 'catalog' / 'cpu-test-catalog.json'
        catalog.parent.mkdir()
        code, _ = rehearsal.sign_with_ephemeral_key(
            rehearsal.load_signer(), private, public_line, template=TEMPLATE, build_record=self.build_record,
            verify_record=self.verify_record, published=PUBLISHED, output=catalog, run_id=RUN_ID, run_attempt='1',
            commit=COMMIT)
        self.assertEqual(code, 0)
        service = ComponentManagement(work / 'managed', source=TrustedSource(rehearsal.temporary_policy(public_line)),
                                      host=HOST, health_checks={'onnx.cpu.health': fake_health})
        imported = quiet(service.run, 'catalog_file', path=catalog)
        self.assertEqual(imported.state, 'completed')
        return service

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

    def test_builtin_refusal_is_not_counted_for_a_real_missing_file(self):
        # 真實的另一種錯誤：目錄檔不存在時是 FileNotFoundError，不是 CatalogError 家族，不得算作信任拒絕。
        # 不 patch error_class；錯誤來自 ComponentManagement 的真實執行結果。
        refused = ComponentManagement(self.dir / 'missing-catalog', source=TrustedSource(test_channel.policy()))
        result = refused.run('catalog_file', path=self.dir / 'no-such.json')
        steps = []
        self.assertFalse(acceptance.record_refusal(steps, 'builtin_policy_refuses_one_time_catalog', result))
        self.assertEqual(steps[0]['detail'], 'FileNotFoundError')

    def test_builtin_refusal_for_the_catalog_family_still_counts(self):
        # 對照：同樣是拒絕，若類別屬於 CatalogError 家族（例如目錄無法解析），仍應算作通過。
        refused = ComponentManagement(self.dir / 'empty-catalog', source=TrustedSource(test_channel.policy()))
        empty = self.dir / 'empty.json'
        empty.write_bytes(b'')
        result = refused.run('catalog_file', path=empty)
        steps = []
        self.assertTrue(acceptance.record_refusal(steps, 'builtin_policy_refuses_one_time_catalog', result))
        self.assertEqual(steps[0]['detail'], 'CatalogError')

    def test_unpaired_zip_is_refused_after_catalog_import(self):
        report = self.run_acceptance()
        step = next(s for s in report['steps'] if s['name'] == 'unpaired_zip_refused')
        self.assertTrue(step['passed'])
        self.assertEqual(step['detail'], UNPAIRED_CLASS)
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


class UnpairedFailureClassTests(AcceptanceFixture):
    """record_failure（不配對 ZIP）只接受 CatalogError 家族與 IntegrityError；其他類別一律不算。"""

    def test_allowed_classes_are_the_catalog_family_and_integrity_error(self):
        self.assertIn('CatalogError', acceptance.EXPECTED_FAILURE_CLASSES)
        self.assertIn('CatalogRevokedError', acceptance.EXPECTED_FAILURE_CLASSES)
        self.assertIn('IntegrityError', acceptance.EXPECTED_FAILURE_CLASSES)
        self.assertNotIn('OSError', acceptance.EXPECTED_FAILURE_CLASSES)
        self.assertNotIn('FileNotFoundError', acceptance.EXPECTED_FAILURE_CLASSES)

    def test_record_failure_counts_only_allowed_classes(self):
        for message, passed in [('IntegrityError: 元件包不是支援的 ZIP 格式。', True),
                                ('CatalogError: 目錄簽章或內容驗證失敗。', True),
                                ('OSError: disk full', False),
                                ('RuntimeError: boom', False),
                                ('no colon at all', False)]:
            steps = []
            result = SimpleNamespace(state='failed', message=message)
            self.assertEqual(acceptance.record_failure(steps, 'unpaired_zip_refused', result), passed, message)
            self.assertEqual(steps[0]['passed'], passed)

    def test_record_failure_refuses_a_completed_state(self):
        steps = []
        self.assertFalse(acceptance.record_failure(steps, 'unpaired_zip_refused',
                                                   SimpleNamespace(state='completed', message='ok')))

    def test_real_missing_zip_is_not_counted_as_an_unpaired_refusal(self):
        # 目錄已正確匯入後，ZIP 不存在造成 FileNotFoundError：不是「不配對」，不得算作通過。
        # 若目錄未匯入，離線匯入會得到 CatalogError「請先匯入」，那由控制端的前置步驟擋下，不在這裡計算。
        pairing = self.signed_service('missing-zip')
        result = pairing.run('offline', KEY, path=self.dir / 'no-such.zip')
        steps = []
        self.assertFalse(acceptance.record_failure(steps, 'unpaired_zip_refused', result))
        self.assertEqual(steps[0]['detail'], 'FileNotFoundError')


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
        # 失敗的類別要記入報告並鎖定：改動後的健康檢查必須是 IntegrityError，而不是任何其他失敗。
        self.assertEqual(tampered['detail'], TAMPER_CLASS)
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


class SamplePdfTests(unittest.TestCase):
    def test_sample_pdf_is_a_pdf_with_an_image_and_no_native_text_layer(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'sample.pdf'
            acceptance.make_sample_pdf(target)
            data = target.read_bytes()
        self.assertTrue(data.startswith(b'%PDF'))
        self.assertIn(b'/Image', data)
        # 沒有字型資源即沒有原生文字層，因此受管路徑必須走 OCR。
        self.assertNotIn(b'/Font', data)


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

    def test_rejected_passes_only_with_nonzero_exit_no_output_and_the_trust_message(self):
        result = self.check(FakeProcess(1, stdout=CORRUPT_MESSAGE))
        self.assertTrue(result['passed'])
        self.assertEqual(result['returncode'], 1)
        self.assertFalse(result['output_created'])
        self.assertEqual(result['refusal_marker'], CORRUPT_MESSAGE)

    def test_rejected_fails_when_the_frozen_program_exits_zero(self):
        self.assertFalse(self.check(FakeProcess(0, stdout=CORRUPT_MESSAGE))['passed'])

    def test_rejected_fails_when_an_output_file_is_produced(self):
        self.assertFalse(self.check(FakeProcess(1, writes='leaked text', stdout=CORRUPT_MESSAGE))['passed'])

    def test_rejected_fails_without_any_trust_message(self):
        # 非零返回碼與沒有輸出檔仍不足以判為拒絕：輸出必須含信任拒絕訊息。
        result = self.check(FakeProcess(1))
        self.assertFalse(result['passed'])
        self.assertIsNone(result['refusal_marker'])

    def test_rejected_fails_for_the_unsupported_png_path_that_used_to_pass_vacuously(self):
        # 舊版以 PNG 輸入時實測的輸出；必須判為不通過。
        result = self.check(FakeProcess(1, stdout='failed: UnsupportedFormat: 尚未整合 .png 格式。'))
        self.assertFalse(result['passed'])
        self.assertIsNone(result['refusal_marker'])

    def test_rejected_fails_when_no_catalog_exists_even_though_the_error_is_a_catalog_error(self):
        # 沒有任何受管目錄時的 CatalogError 與錯鑰訊息不同，不得算作信任拒絕。
        result = self.check(FakeProcess(1, stdout='failed: CatalogError: 請先匯入受信任簽章目錄，或明確更新目錄。'))
        self.assertFalse(result['passed'])
        self.assertIsNone(result['refusal_marker'])

    def test_rejected_fails_when_there_is_no_trusted_source(self):
        result = self.check(FakeProcess(1, stdout='failed: ManagedOCRUnavailable: 尚無受信任選配來源；請開啟選配元件管理。'))
        self.assertFalse(result['passed'])

    def test_a_trust_message_mixed_with_an_unrelated_crash_is_not_a_refusal(self):
        text = CORRUPT_MESSAGE + '\nTraceback (most recent call last):\nModuleNotFoundError: x'
        self.assertFalse(self.check(FakeProcess(1, stdout=text))['passed'])

    def test_converted_passes_only_with_the_expected_text_in_output(self):
        result = self.check(FakeProcess(0, writes='WORKER HEALTH\nCHECK 12345'), expect='converted')
        self.assertTrue(result['passed'])
        self.assertTrue(result['expected_text_found'])
        self.assertEqual(len(result['output_sha256']), 64)

    def test_converted_fails_without_the_expected_text(self):
        result = self.check(FakeProcess(0, writes='something else'), expect='converted')
        self.assertFalse(result['passed'])
        self.assertFalse(result['expected_text_found'])

    def test_argv_uses_a_pdf_input_with_precise_quality_and_managed_cpu(self):
        runner = FakeProcess(1, stdout=CORRUPT_MESSAGE)
        self.check(runner)
        argv, kwargs = runner.calls[0]
        self.assertEqual(argv[1], '--cli')
        # 受管 CPU OCR 只走 .pdf 且 precise；缺一即空轉。
        self.assertTrue(argv[2].endswith('.pdf'), argv[2])
        self.assertEqual(argv[argv.index('--quality') + 1], 'precise')
        self.assertTrue(Path(argv[2]).read_bytes().startswith(b'%PDF'))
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

    def test_converted_uses_the_same_pdf_command(self):
        runner = FakeProcess(0, writes='WORKER HEALTH CHECK 12345')
        self.check(runner, expect='converted')
        argv, _ = runner.calls[0]
        self.assertTrue(argv[2].endswith('.pdf'))
        self.assertEqual(argv[argv.index('--quality') + 1], 'precise')

    def test_unknown_expectation_is_refused(self):
        with self.assertRaises(acceptance.AcceptanceError):
            self.check(FakeProcess(1), expect='maybe')

    def test_full_run_with_frozen_executable_reports_the_frozen_step(self):
        runner = FakeProcess(1, stdout=CORRUPT_MESSAGE)
        report = self.run_acceptance('with-frozen', frozen_exe=self.exe, frozen_runner=runner)
        self.assertTrue(report['frozen']['checked'])
        self.assertTrue(report['frozen']['passed'])
        self.assertIn('frozen_cli_rejected', [s['name'] for s in report['steps']])
        self.assertTrue(report['accepted'])

    def test_full_run_fails_when_the_frozen_program_refuses_without_the_trust_message(self):
        report = self.run_acceptance('frozen-vacuous', frozen_exe=self.exe, frozen_runner=FakeProcess(1))
        self.assertFalse(report['frozen']['passed'])
        self.assertFalse(report['accepted'])

    def test_full_run_fails_when_the_frozen_program_accepts_the_one_time_catalog(self):
        report = self.run_acceptance('frozen-accepts', frozen_exe=self.exe, frozen_runner=FakeProcess(0))
        self.assertFalse(report['frozen']['passed'])
        self.assertFalse(report['accepted'])


class FrozenStubFixture(AcceptanceFixture):
    """以真實子程序執行的凍結端替身：在 Linux 上驗證 CLI 的實際輸出，不依賴假執行器。

    替身是一支 shell 包裝檔，會以 Python 執行 STUB_SOURCE（來源為內建測試政策，等同 cpu-test 凍結建置）。
    """

    def setUp(self):
        super().setUp()
        stub = self.dir / 'stub.py'
        stub.write_text(STUB_SOURCE.replace('__SRC__', repr(str(ROOT / 'src'))), encoding='utf-8')
        self.wrapper = self.dir / 'frozen-stub'
        self.wrapper.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(stub))} "$@"\n',
                                encoding='utf-8')
        self.wrapper.chmod(0o755)

    def fresh_dirs(self, name):
        work = self.dir / (name + '-work')
        data = self.dir / (name + '-data')
        work.mkdir()
        data.mkdir()
        return work, data

    def frozen(self, name, data_dir=None, work=None):
        work, data = self.fresh_dirs(name) if work is None else (work, data_dir)
        return acceptance.frozen_check(self.wrapper, work=work, data_dir=data, expect='rejected',
                                       expected_text='WORKER HEALTH CHECK 12345', runner=subprocess.run)


class RealSubprocessTests(FrozenStubFixture):
    def cli_output(self, source, name):
        """以真實子程序執行 `python -m desktop_app.cli <來源> out.md --ocr-backend managed_cpu --reserve-mib 0`，回傳輸出文字。"""
        work = self.dir / (name + '-cli')
        work.mkdir()
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
        completed = subprocess.run([sys.executable, '-m', 'desktop_app.cli', str(source), str(work / 'out.md'),
                                    '--quality', 'precise', '--ocr-backend', 'managed_cpu', '--reserve-mib', '0'],
                                   capture_output=True, timeout=300, cwd=str(work), env=env, check=False)
        self.assertNotEqual(completed.returncode, 0)
        self.assertFalse((work / 'out.md').exists())
        return (completed.stdout + completed.stderr).decode('utf-8', errors='replace')

    def test_plain_cli_pdf_no_longer_hits_unsupported_format_and_png_still_does(self):
        # 對照組：PNG 仍是 UnsupportedFormat（這就是舊版空轉的來源）；PDF 必須進入受管 OCR，並因缺受信任來源而失敗。
        png_output = self.cli_output(acceptance.SAMPLE, 'png')
        self.assertIn('UnsupportedFormat', png_output)
        pdf = self.dir / 'plain.pdf'
        acceptance.make_sample_pdf(pdf)
        pdf_output = self.cli_output(pdf, 'pdf')
        self.assertNotIn('UnsupportedFormat', pdf_output)
        # 實測訊息：非凍結 cpu-test 建置沒有受信任來源，因此回報「尚無受信任選配來源」（缺受管元件的情況之一）。
        self.assertIn('ManagedOCRUnavailable: 尚無受信任選配來源', pdf_output)

    def test_stub_without_any_catalog_reports_the_no_catalog_message_not_a_trust_refusal(self):
        work, data = self.fresh_dirs('no-catalog')
        result = self.frozen('no-catalog', data_dir=data, work=work)
        self.assertFalse(result['passed'])
        self.assertIsNone(result['refusal_marker'])
        self.assertFalse(result['output_created'])

    def test_wrong_key_catalog_is_refused_with_the_corrupt_message_and_differs_from_no_catalog(self):
        # 真實錯鑰路徑：控制端以一次性金鑰簽署並匯入，凍結替身以內建政策讀取，必須得到 CORRUPT_MESSAGE。
        report = self.run_acceptance('wrong-key', frozen_exe=self.wrapper, frozen_runner=subprocess.run)
        self.assertTrue(report['frozen']['checked'])
        self.assertTrue(report['frozen']['passed'], report['frozen'])
        self.assertEqual(report['frozen']['refusal_marker'], CORRUPT_MESSAGE)
        self.assertTrue(report['accepted'], report['reasons'])
        # 自我對照：沒有目錄的訊息與錯鑰訊息不同，判定函式能區分兩者。
        no_catalog = self.frozen('self-check')
        self.assertIsNone(no_catalog['refusal_marker'])
        self.assertNotEqual(no_catalog['refusal_marker'], report['frozen']['refusal_marker'])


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

    def test_trust_markers_hold_only_the_verification_failure_message(self):
        # 鎖定標記內容：沒有目錄或沒有來源的訊息不得進入信任標記（即使另有無關清單把它們擋下）。
        self.assertEqual(acceptance.TRUST_REFUSAL_MARKERS, (CORRUPT_MESSAGE,))
        self.assertNotIn('請先匯入受信任簽章目錄', acceptance.TRUST_REFUSAL_MARKERS[0])

    def test_refusal_marker_accepts_only_the_trust_message_without_unrelated_failures(self):
        self.assertEqual(acceptance.refusal_marker(CORRUPT_MESSAGE), CORRUPT_MESSAGE)
        self.assertIsNone(acceptance.refusal_marker('failed: UnsupportedFormat: 尚未整合 .png 格式。'))
        self.assertIsNone(acceptance.refusal_marker('failed: CatalogError: 請先匯入受信任簽章目錄，或明確更新目錄。'))
        self.assertIsNone(acceptance.refusal_marker(CORRUPT_MESSAGE + ' UnsupportedFormat'))
        self.assertIsNone(acceptance.refusal_marker(''))


if __name__ == '__main__':
    unittest.main()
