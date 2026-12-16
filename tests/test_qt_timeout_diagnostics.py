"""缺 Core 控制組的逾時診斷與「逾時一律判失敗」。全部使用注入的假程序、假時鐘與假視窗資料，不是 Windows 執行證據。"""
import ast
import io
import json
from pathlib import Path
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_qt_replacement as replacement


class FakeChild:
    """永不結束（或在指定次數後結束）的假程序；kill／wait 只記錄，不碰真實程序。"""

    pid = 4242

    def __init__(self, exit_code=None, polls_before_exit=0):
        self.exit_code = exit_code
        self.polls_before_exit = polls_before_exit
        self.returncode = None
        self.killed = False

    def poll(self):
        if self.exit_code is not None and self.polls_before_exit <= 0:
            self.returncode = self.exit_code
            return self.returncode
        self.polls_before_exit -= 1
        return None

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return self.returncode


class FakeClock:
    """每次讀取時前進 step 秒，讓逾時分支可在不睡眠的情況下到達。"""

    def __init__(self, step):
        self.now = 0.0
        self.step = step

    def __call__(self):
        self.now += self.step
        return self.now


def _success_report(missing):
    def phase(digest):
        return dict(opened=True, normal_exit=True, returncode=0,
            qt_core=dict(path='C:/temp/bundle/_internal/PySide6/Qt6Core.dll', sha256=digest))
    return dict(schema_version=1, check='qt-replacement', platform='win32', hosted_ci=True,
        accepted=True, original_bundle_unchanged=True, original_sha256='1'*64,
        replacement_sha256='2'*64, input_sha256='3'*64, clean_machine_accepted=False,
        physical_machine_accepted=False, gpu_executed=False, redistribution_approved=False, release_ready=False,
        phases=dict(baseline=phase('1'*64), replaced=phase('2'*64), restored=phase('1'*64), missing=missing))


class TimeoutIsFailureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.reports = Path(temp.name) / 'reports'
        self.reports.mkdir()

    def test_timeout_raises_a_failure_and_never_returns_a_returncode(self):
        child = FakeChild()  # 永不結束
        seen = {}
        def diagnose(pid):
            seen['pid'] = pid
            return dict(root_pid=pid, process_count=1, processes=[], window_count=0, owned_windows=[],
                        other_visible_windows=[], collection_notes=[])
        def terminate(process):
            seen['terminated'] = process.pid
        with self.assertRaises(replacement.MissingControlTimeout) as caught:
            replacement.run_missing_control(Path('app.exe'), {}, self.reports, self.reports,
                popen=lambda *a, **k: child, clock=FakeClock(10.0), pause=lambda s: None,
                diagnose=diagnose, terminate=terminate)
        self.assertIsInstance(caught.exception, ValueError)
        self.assertEqual(seen, dict(pid=4242, terminated=4242))
        self.assertIn('did not exit within 45 seconds', str(caught.exception))
        self.assertEqual(caught.exception.diagnostics['root_pid'], 4242)
        self.assertEqual(caught.exception.diagnostics['log_bytes'], 0)
        saved = json.loads((self.reports/'missing-timeout-diagnostics.json').read_text(encoding='utf-8'))
        self.assertEqual(saved['root_pid'], 4242)

    def test_normal_exit_returns_code_and_the_captured_output(self):
        def popen(argv, cwd, env, stdout, stderr):
            stdout.write('ImportError: DLL load failed while importing QtCore\n'.encode('utf-8'))
            return FakeChild(exit_code=1, polls_before_exit=2)
        code, text = replacement.run_missing_control(Path('app.exe'), {}, self.reports, self.reports,
            popen=popen, clock=FakeClock(1.0), pause=lambda s: None,
            diagnose=lambda pid: self.fail('no diagnostics on a normal exit'))
        self.assertEqual(code, 1)
        self.assertIn('DLL load failed', text)

    def test_timeout_is_never_handed_to_the_control_validator(self):
        # 逾時的例外不能被 check() 吞掉；必須在 except 區塊內重新拋出（AST 檢查原始碼結構）。
        tree = ast.parse((ROOT / 'scripts/check_qt_replacement.py').read_text(encoding='utf-8'))
        handlers = [node for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler)
                    and isinstance(node.type, ast.Name) and node.type.id == 'MissingControlTimeout']
        self.assertEqual(len(handlers), 1)
        self.assertTrue(any(isinstance(node, ast.Raise) for node in handlers[0].body))

    def test_timeout_makes_check_rethrow_without_recording_a_missing_phase(self):
        # 以 AST 確認：missing 階段的 phases 寫入只出現在 validate_missing 之後，逾時不會到達那裡。
        source = (ROOT / 'scripts/check_qt_replacement.py').read_text(encoding='utf-8')
        self.assertLess(source.index('run_missing_control(app'), source.index("report['phases']['missing'] = dict("))
        self.assertLess(source.index("loader_observed = validate_missing("), source.index("report['phases']['missing'] = dict("))


class DiagnosticsTests(unittest.TestCase):
    def test_rows_are_bounded_and_owned_windows_are_separated(self):
        processes = [dict(pid=index, name='p%d' % index) for index in range(20)]
        windows = [dict(pid=7, owned=True, hung=False, title='x'*400, class_name='Dialog%d' % index)
                   for index in range(12)]
        windows += [dict(pid=99, owned=False, hung=True, title='', class_name='Other%d' % index)
                    for index in range(12)]
        value = replacement.timeout_diagnostics(4242, process_rows=processes, window_rows=windows)
        self.assertEqual(value['process_count'], 20)
        self.assertEqual(len(value['processes']), replacement.MAX_DIAGNOSTIC_PROCESSES)
        self.assertEqual(len(value['owned_windows']), replacement.MAX_DIAGNOSTIC_ITEMS)
        self.assertEqual(len(value['other_visible_windows']), replacement.MAX_DIAGNOSTIC_ITEMS)
        self.assertEqual(value['window_count'], 24)
        self.assertTrue(all(row['owned'] for row in value['owned_windows']))
        self.assertFalse(any(row['owned'] for row in value['other_visible_windows']))
        self.assertEqual(value['collection_notes'], [])
        replacement.validate_timeout_diagnostics(value)

    def test_collection_failures_are_recorded_and_do_not_hide_the_timeout(self):
        with patch.object(replacement, 'collect_process_rows', side_effect=RuntimeError('no psutil')), \
             patch.object(replacement, 'collect_window_rows', side_effect=OSError('no user32')):
            value = replacement.timeout_diagnostics(4242)
        self.assertEqual(value['collection_notes'], ['process: RuntimeError', 'window: OSError'])
        self.assertEqual(value['processes'], [])
        self.assertEqual(value['window_count'], 0)
        replacement.validate_timeout_diagnostics(value)

    def test_shape_validator_rejects_extra_keys_long_text_and_too_many_rows(self):
        base = replacement.timeout_diagnostics(1, process_rows=[], window_rows=[])
        replacement.validate_timeout_diagnostics(base)
        cases = [dict(base, command_line='C:/secret'),
                 dict(base, processes=[dict(pid=1, name='x'*(replacement.MAX_DIAGNOSTIC_TEXT+1))]),
                 dict(base, owned_windows=[dict(pid=1, title=['not', 'scalar'])]),
                 dict(base, other_visible_windows=[dict(pid=1)] * (replacement.MAX_DIAGNOSTIC_ITEMS+1)),
                 dict(base, root_pid='4242')]
        for changed in cases:
            with self.subTest(keys=sorted(changed)), self.assertRaisesRegex(ValueError, 'timeout diagnostics differs'):
                replacement.validate_timeout_diagnostics(changed)


class ReportCompatibilityTests(unittest.TestCase):
    def test_success_report_accepts_the_optional_diagnostics_field(self):
        missing = dict(returncode=1, expected_loader_failure=True, log_sha256='4'*64,
                       core_absent_before=True, core_absent_after=True, loader_message_observed=False)
        report = _success_report(missing)
        record = dict(member_sha256='2'*64)
        replacement.validate_report(report, record, '1'*64, '3'*64)
        diagnostics = replacement.timeout_diagnostics(4242, process_rows=[dict(pid=4242, name='app')], window_rows=[])
        replacement.validate_report(dict(report, timeout_diagnostics=diagnostics), record, '1'*64, '3'*64)
        with self.assertRaisesRegex(ValueError, 'timeout diagnostics differs'):
            replacement.validate_report(dict(report, timeout_diagnostics=dict(diagnostics, extra=1)), record,
                                        '1'*64, '3'*64)

    def test_publish_keeps_the_annotation_budget_by_omitting_only_the_diagnostics(self):
        # 讓完整報告超過 3900 bytes：長錯誤訊息加上滿額的程序清單（名稱各 120 字）。
        processes=[dict(pid=index, name='p' * 120) for index in range(replacement.MAX_DIAGNOSTIC_PROCESSES)]
        diagnostics = replacement.timeout_diagnostics(4242, process_rows=processes, window_rows=[])
        report = dict(_success_report(dict(returncode=1, expected_loader_failure=True, log_sha256='4'*64)),
                      accepted=False, error='x' * 2300, timeout_diagnostics=diagnostics)
        self.assertGreater(len(json.dumps(report, ensure_ascii=False, separators=(',', ':')).encode('utf-8')), 3900)
        output = io.StringIO()
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'true'}), redirect_stdout(output):
            replacement.publish(report)
        text = output.getvalue()
        self.assertIn('timeout_diagnostics_omitted', text)
        self.assertNotIn('"timeout_diagnostics":', text)
        self.assertLessEqual(len(text.encode('utf-8')), 3900 + 200)


if __name__ == '__main__':
    unittest.main()
