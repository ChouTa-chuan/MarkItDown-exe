"""F1：基本包無黑色 cmd 視窗的結構檢查，以及無主控台（stdio 為 None）時入口仍不崩潰。

Linux 只能證明旗標與入口行為；CREATE_NO_WINDOW 實際不彈窗、PyInstaller 視窗程式能否取得 stdout，
仍須 hosted Windows CI 或實機驗證，本檔不宣稱已驗收。
"""
import ast
from collections import Counter
import io
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from desktop_app import process_flags

CREATE_NO_WINDOW = 0x08000000
ENTRY = ROOT / 'packaging/desktop_entry.py'

# 所有由基本包啟動的子程序都必須帶無視窗旗標。目前沒有例外；若日後有，必須在此寫明原因。
ALLOWED_EXCEPTIONS = {}
# 目前 src/ 內的子程序呼叫點數量；新增或移除呼叫點時，這裡要同步，讓審查者看見新呼叫點。
EXPECTED_SITES = Counter({
    ('component_workers/client.py', 'Popen'): 1,
    ('devices.py', 'run'): 1,
    ('pdf_pipeline.py', 'run'): 1,
    ('pdf_pipeline.py', 'Popen'): 1,
    ('onboarding/service.py', 'Popen'): 1,
})
SPAWN_ATTRIBUTES = {'Popen', 'run', 'check_output', 'call', 'check_call'}
SHELL_ESCAPES = {('os', 'system'), ('os', 'popen'), ('os', 'startfile')}
FLAG_HELPERS = {'no_window_flags', 'merged_creationflags'}


def _calls_in_tree(tree):
    """回傳 (檔案內 subprocess 呼叫的屬性名, 該呼叫節點)；只看 subprocess.X 形式的呼叫。"""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            value = node.func.value
            if isinstance(value, ast.Name) and value.id == 'subprocess' and node.func.attr in SPAWN_ATTRIBUTES:
                yield node.func.attr, node


def _uses_flag_helper(call):
    keyword = next((item for item in call.keywords if item.arg == 'creationflags'), None)
    if keyword is None:
        return False
    return any(isinstance(node, ast.Name) and node.id in FLAG_HELPERS for node in ast.walk(keyword.value))


class SpecTests(unittest.TestCase):
    def _exe_line(self, name):
        """回傳 EXE(...) 陳述式全文（可能跨行）；以「結尾為 )」的行作為結束。"""
        lines = (ROOT / 'packaging' / name).read_text(encoding='utf-8').splitlines()
        starts = [i for i, line in enumerate(lines) if line.lstrip().startswith('exe') and 'EXE(' in line]
        self.assertEqual(len(starts), 1, name)
        statement = []
        for line in lines[starts[0]:]:
            statement.append(line)
            if line.rstrip().endswith(')'):
                break
        return ' '.join(statement)

    def test_base_spec_builds_a_windowless_gui_executable(self):
        line = self._exe_line('base.spec')
        self.assertIn('console=False', line)
        self.assertNotIn('console=True', line)

    def test_base_spec_keeps_the_windowed_traceback_option_as_a_harmless_extra(self):
        # 此參數無法阻止未處理例外的對話框（hosted 已證實）；實際處理在入口 desktop_entry.py 的 report_startup_failure。
        self.assertIn('disable_windowed_traceback=True', self._exe_line('base.spec'))

    def test_ocr_worker_spec_keeps_its_console_for_stdio_pipes(self):
        line = self._exe_line('ocr-worker.spec')
        self.assertIn('console=True', line)
        self.assertNotIn('console=False', line)


class CreationFlagsHelperTests(unittest.TestCase):
    def test_non_windows_platforms_get_zero(self):
        for platform in ('linux', 'darwin', 'cygwin'):
            with self.subTest(platform=platform):
                self.assertEqual(process_flags.no_window_flags(platform), 0)

    def test_default_argument_matches_the_running_platform(self):
        if sys.platform != 'win32':
            self.assertEqual(process_flags.no_window_flags(), 0)

    def test_windows_returns_create_no_window_constant(self):
        with patch.object(subprocess, 'CREATE_NO_WINDOW', CREATE_NO_WINDOW, create=True):
            self.assertEqual(process_flags.no_window_flags('win32'), CREATE_NO_WINDOW)

    def test_merge_keeps_existing_bits_and_adds_the_window_flag(self):
        existing = 0x00000200  # CREATE_NEW_PROCESS_GROUP，代表呼叫點原有的旗標
        with patch.object(subprocess, 'CREATE_NO_WINDOW', CREATE_NO_WINDOW, create=True):
            self.assertEqual(process_flags.merged_creationflags(existing, 'win32'), existing | CREATE_NO_WINDOW)
            self.assertEqual(process_flags.merged_creationflags(existing, 'linux'), existing)
            self.assertEqual(process_flags.merged_creationflags(0, 'win32'), CREATE_NO_WINDOW)


class SubprocessFlagScanTests(unittest.TestCase):
    def _scan(self):
        found = Counter()
        unflagged = []
        for path in sorted((ROOT / 'src/desktop_app').rglob('*.py')):
            relative = path.relative_to(ROOT / 'src/desktop_app').as_posix()
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            for attribute, call in _calls_in_tree(tree):
                found[(relative, attribute)] += 1
                if not _uses_flag_helper(call) and (relative, attribute, call.lineno) not in ALLOWED_EXCEPTIONS:
                    unflagged.append(f'{relative}:{call.lineno} subprocess.{attribute}')
        return found, unflagged

    def test_every_subprocess_spawn_under_src_uses_the_no_window_helper(self):
        _, unflagged = self._scan()
        self.assertEqual(unflagged, [])

    def test_spawn_call_sites_are_exactly_the_reviewed_ones(self):
        found, _ = self._scan()
        self.assertEqual(found, EXPECTED_SITES)

    def test_no_shell_escape_or_startfile_in_src_or_entry(self):
        for path in [*sorted((ROOT / 'src/desktop_app').rglob('*.py')), ENTRY]:
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                        and isinstance(node.func.value, ast.Name):
                    self.assertNotIn((node.func.value.id, node.func.attr), SHELL_ESCAPES, str(path))

    def test_entry_script_spawns_nothing_directly(self):
        tree = ast.parse(ENTRY.read_text(encoding='utf-8'), filename=str(ENTRY))
        self.assertEqual(list(_calls_in_tree(tree)), [])


class EntryStreamHelperTests(unittest.TestCase):
    def setUp(self):
        # 以 runpy 取得入口模組的函式；頂層的 ensure_standard_streams 在正常串流下是空操作。
        self.entry = runpy.run_path(str(ENTRY), run_name='entry_stream_test')

    def test_missing_streams_are_replaced_by_devnull_handles(self):
        with patch.object(sys, 'stdin', None), patch.object(sys, 'stdout', None), patch.object(sys, 'stderr', None):
            self.entry['ensure_standard_streams']()
            opened = [sys.stdin, sys.stdout, sys.stderr]
            try:
                for stream in opened:
                    self.assertIsNotNone(stream)
                # 直接呼叫 write／fileno 的第三方套件也必須不崩潰，因此檢查的是實際可用的檔案物件。
                sys.stdout.write('quiet')
                sys.stderr.write('quiet too')
                self.assertIsInstance(sys.stderr.fileno(), int)
            finally:
                for stream in opened:
                    stream.close()

    def test_existing_streams_are_left_untouched(self):
        stdout, stderr, stdin = io.StringIO(), io.StringIO(), io.StringIO()
        with patch.object(sys, 'stdin', stdin), patch.object(sys, 'stdout', stdout), patch.object(sys, 'stderr', stderr):
            self.entry['ensure_standard_streams']()
            self.assertIs(sys.stdout, stdout)
            self.assertIs(sys.stderr, stderr)
            self.assertIs(sys.stdin, stdin)

    def test_windows_error_uses_message_box_with_the_same_text(self):
        windll = MagicMock()
        with patch.dict(os.environ), patch('ctypes.windll', windll, create=True), \
             patch('sys.stderr', new_callable=io.StringIO) as output:
            os.environ.pop('GITHUB_ACTIONS', None)  # 一般使用者機器：非 CI 的 Windows 仍顯示對話框
            self.entry['show_error']('安裝尚未完成', platform='win32')
        windll.user32.MessageBoxW.assert_called_once()
        arguments = windll.user32.MessageBoxW.call_args.args
        self.assertIsNone(arguments[0])
        self.assertEqual(arguments[1], '安裝尚未完成')
        self.assertEqual(output.getvalue(), '')

    def test_hosted_ci_never_opens_a_modal_dialog_and_writes_stderr(self):
        windll = MagicMock()
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'true'}), patch('ctypes.windll', windll, create=True), \
             patch('sys.stderr', new_callable=io.StringIO) as output:
            self.entry['show_error']('安裝尚未完成', platform='win32')
        windll.user32.MessageBoxW.assert_not_called()
        self.assertIn('安裝尚未完成', output.getvalue())

    def test_hosted_ci_incomplete_install_exits_three_without_dialog(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        executable = root / 'MarkItDownBase.exe'
        executable.write_bytes(b'synthetic, never executed')
        (root / '.markitdown-install.pending').write_bytes(b'pending')
        windll = MagicMock()
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'true'}), patch.object(sys, 'platform', 'win32'), \
             patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'executable', str(executable)), \
             patch.object(sys, 'argv', ['app', '--self-test', '--report', str(root / 'never.json')]), \
             patch('ctypes.windll', windll, create=True), patch('multiprocessing.freeze_support'), \
             patch('sys.stderr', new_callable=io.StringIO) as output:
            with self.assertRaises(SystemExit) as caught:
                runpy.run_path(str(ENTRY), run_name='__main__')
        self.assertEqual(caught.exception.code, 3)
        windll.user32.MessageBoxW.assert_not_called()
        self.assertIn('安裝尚未完成', output.getvalue())
        self.assertFalse((root / 'never.json').exists())

    def test_message_box_failure_falls_back_to_stderr(self):
        windll = MagicMock()
        windll.user32.MessageBoxW.side_effect = OSError('no desktop')
        with patch('ctypes.windll', windll, create=True), patch('sys.stderr', new_callable=io.StringIO) as output:
            self.entry['show_error']('安裝尚未完成', platform='win32')
        self.assertIn('安裝尚未完成', output.getvalue())

    def test_non_windows_error_goes_to_stderr_without_touching_ctypes(self):
        with patch('ctypes.windll', create=True) as windll, patch('sys.stderr', new_callable=io.StringIO) as output:
            self.entry['show_error']('安裝尚未完成', platform='linux')
        windll.user32.MessageBoxW.assert_not_called()
        self.assertIn('安裝尚未完成', output.getvalue())


class NoConsoleEntrySubprocessTests(unittest.TestCase):
    """以子程序模擬 GUI 基本包：入口執行前先把 sys.stdin／stdout／stderr 設為 None。"""

    WRAPPER = (
        "import runpy, sys\n"
        "entry = sys.argv[1]\n"
        "sys.stdin = sys.stdout = sys.stderr = None\n"
        "sys.argv = [entry, *sys.argv[2:]]\n"
        "runpy.run_path(entry, run_name='__main__')\n"
    )

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def _run(self, *arguments, executable=None):
        environment = {**os.environ, 'PYTHONPATH': str(ROOT / 'src'), 'QT_QPA_PLATFORM': 'offscreen',
                       'OMP_NUM_THREADS': '1', 'PYTHONUTF8': '1'}
        command = [sys.executable, '-c', self.WRAPPER, str(ENTRY), *arguments]
        if executable is not None:
            command = [sys.executable, '-c', self.WRAPPER.replace('entry = sys.argv[1]\n',
                       'entry = sys.argv[1]\nsys.frozen = True\nsys.executable = %r\n' % str(executable)), str(ENTRY),
                       *arguments]
        return subprocess.run(command, cwd=ROOT, env=environment, capture_output=True, timeout=240)

    def test_cli_help_with_missing_streams_exits_cleanly(self):
        result = self._run('--cli', '--help')
        self.assertEqual(result.returncode, 0, result.stderr.decode('utf-8', 'replace'))
        self.assertNotIn(b'Traceback', result.stderr)

    def test_cli_argument_error_with_missing_streams_still_exits_two(self):
        result = self._run('--cli')
        self.assertEqual(result.returncode, 2, result.stderr.decode('utf-8', 'replace'))
        self.assertNotIn(b'Traceback', result.stderr)

    def test_self_test_report_with_missing_streams_keeps_exit_code_contract(self):
        report = self.root / 'self-test.json'
        result = self._run('--self-test', '--report', str(report))
        self.assertIn(result.returncode, (0, 1), result.stderr.decode('utf-8', 'replace'))
        self.assertNotIn(b'Traceback', result.stderr)
        self.assertTrue(report.is_file())

    def test_incomplete_install_with_missing_streams_exits_three_without_traceback(self):
        executable = self.root / 'MarkItDownBase.exe'
        executable.write_bytes(b'synthetic, never executed')
        (self.root / '.markitdown-install.pending').write_bytes(b'pending')
        result = self._run('--self-test', '--report', str(self.root / 'never.json'), executable=executable)
        self.assertEqual(result.returncode, 3, result.stderr.decode('utf-8', 'replace'))
        self.assertNotIn(b'Traceback', result.stderr)
        self.assertFalse((self.root / 'never.json').exists())
