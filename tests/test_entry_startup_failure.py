"""GUI 啟動失敗由入口攔截：結束碼固定 1、stderr 有完整 traceback、友善訊息依 CI 條件決定是否開對話框。

全部以 sys.modules 注入模擬匯入失敗，不載入 Qt；Windows 對話框以 MagicMock 攔截，不得真的彈出。
"""
import io
import os
from pathlib import Path
import runpy
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / 'packaging/desktop_entry.py'


def _run_gui_entry(*, desktop_module, platform='linux', environment=None):
    """以 __main__ 方式執行入口（無 --self-test／--cli，非 frozen），回傳 (SystemExit 結束碼, stderr 文字, windll mock)。"""
    windll = MagicMock()
    env = {key: value for key, value in (environment or {}).items()}
    with patch.dict(os.environ, env), patch.dict(sys.modules, {'desktop_app.desktop': desktop_module}), \
         patch.object(sys, 'argv', ['MarkItDownBase.exe']), patch.object(sys, 'platform', platform), \
         patch('multiprocessing.freeze_support'), patch('ctypes.windll', windll, create=True), \
         patch('sys.stderr', new_callable=io.StringIO) as output:
        if 'GITHUB_ACTIONS' not in (environment or {}):
            os.environ.pop('GITHUB_ACTIONS', None)
        try:
            runpy.run_path(str(ENTRY), run_name='__main__')
        except SystemExit as caught:
            return caught.code, output.getvalue(), windll
        raise AssertionError('entry returned without SystemExit')


class _BrokenDesktopModule(types.ModuleType):
    """存取 main 時拋出 ImportError，模擬 Qt6Core 缺失時 desktop.py 頂層的 PySide6 匯入失敗（不是 ModuleNotFoundError）。"""

    def __getattr__(self, name):
        if name == 'main':
            raise ImportError('DLL load failed while importing QtCore: 找不到指定的模組。')
        raise AttributeError(name)


def _broken_import_module():
    return _BrokenDesktopModule('desktop_app.desktop')


class StartupFailureTests(unittest.TestCase):
    def setUp(self):
        self.entry = runpy.run_path(str(ENTRY), run_name='startup_failure_test')

    def test_import_failure_exits_one_and_writes_the_traceback_to_stderr(self):
        code, text, windll = _run_gui_entry(desktop_module=_broken_import_module())
        self.assertEqual(code, 1)
        self.assertIn('Traceback', text)
        self.assertIn('ImportError', text)
        self.assertIn('MarkItDown 無法啟動', text)
        windll.user32.MessageBoxW.assert_not_called()  # 非 Windows：只寫 stderr

    def test_hosted_ci_never_opens_a_dialog_for_a_startup_failure(self):
        code, text, windll = _run_gui_entry(desktop_module=_broken_import_module(), platform='win32',
                                            environment={'GITHUB_ACTIONS': 'true'})
        self.assertEqual(code, 1)
        windll.user32.MessageBoxW.assert_not_called()
        self.assertIn('ImportError', text)
        self.assertIn('MarkItDown 無法啟動', text)

    def test_windows_non_ci_shows_one_friendly_dialog_with_the_error_type(self):
        code, _text, windll = _run_gui_entry(desktop_module=_broken_import_module(), platform='win32')
        self.assertEqual(code, 1)
        windll.user32.MessageBoxW.assert_called_once()
        message = windll.user32.MessageBoxW.call_args.args[1]
        self.assertIn('MarkItDown 無法啟動', message)
        self.assertIn('錯誤類型：ImportError', message)
        self.assertIn('請重新執行安裝程式修復', message)

    def test_system_exit_from_the_gui_is_not_swallowed(self):
        module = types.ModuleType('desktop_app.desktop')
        def main():
            raise SystemExit(7)
        module.main = main
        code, _text, windll = _run_gui_entry(desktop_module=module, platform='win32')
        self.assertEqual(code, 7)
        windll.user32.MessageBoxW.assert_not_called()

    def test_keyboard_interrupt_is_not_swallowed(self):
        module = types.ModuleType('desktop_app.desktop')
        def main():
            raise KeyboardInterrupt
        module.main = main
        with self.assertRaises(KeyboardInterrupt):
            _run_gui_entry(desktop_module=module)

    def test_gui_return_value_becomes_the_exit_code(self):
        module = types.ModuleType('desktop_app.desktop')
        module.main = lambda: 0
        code, _text, _windll = _run_gui_entry(desktop_module=module)
        self.assertEqual(code, 0)

    def test_message_is_short_single_line_and_bounded(self):
        message = self.entry['startup_failure_message'](RuntimeError('  line one\n\nline two ' + 'x' * 500))
        self.assertTrue(message.startswith('MarkItDown 無法啟動'))
        self.assertIn('錯誤類型：RuntimeError', message)
        detail = message.splitlines()[-1]
        self.assertNotIn('\n', detail)
        self.assertLessEqual(len(detail), 200)
        self.assertNotIn('Traceback', message)

    def test_empty_detail_is_omitted(self):
        message = self.entry['startup_failure_message'](ValueError())
        self.assertEqual(message.splitlines()[-1], '錯誤類型：ValueError')

    def test_report_returns_one_and_still_shows_the_message_when_traceback_writing_fails(self):
        with patch('sys.stderr', new_callable=io.StringIO) as output, patch.object(sys, 'platform', 'linux'), \
             patch.object(self.entry['traceback'], 'print_exception', side_effect=OSError('closed')):
            code = self.entry['report_startup_failure'](ValueError('boom'))
        self.assertEqual(code, 1)
        self.assertIn('MarkItDown 無法啟動', output.getvalue())


if __name__ == '__main__':
    unittest.main()
