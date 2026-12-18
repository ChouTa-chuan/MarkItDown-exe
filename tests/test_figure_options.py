"""F6 圖片選項：純邏輯、命令列旗標組合與 Request 預設值（不依賴 Qt）。"""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from desktop_app.core import Request, State
from desktop_app.figure_options import cli_figure_flags, crop_checkbox_enabled, save_checkbox_enabled


class FigureRulesTests(unittest.TestCase):
    def test_crop_needs_save_and_idle(self):
        self.assertTrue(crop_checkbox_enabled(save_checked=True, busy=False))
        self.assertFalse(crop_checkbox_enabled(save_checked=False, busy=False))
        self.assertFalse(crop_checkbox_enabled(save_checked=True, busy=True))
        self.assertFalse(crop_checkbox_enabled(save_checked=False, busy=True))

    def test_save_is_locked_only_while_busy(self):
        self.assertTrue(save_checkbox_enabled(busy=False))
        self.assertFalse(save_checkbox_enabled(busy=True))

    def test_cli_flags_fall_back_to_saved_values(self):
        self.assertEqual(cli_figure_flags(False, False, None, None), (False, False))
        self.assertEqual(cli_figure_flags(True, True, None, None), (True, True))
        self.assertEqual(cli_figure_flags(True, False, None, None), (True, False))

    def test_cli_save_flag_overrides_saved_value(self):
        self.assertEqual(cli_figure_flags(False, False, True, None), (True, False))
        self.assertEqual(cli_figure_flags(True, False, False, None), (False, False))

    def test_cli_crop_alone_is_rejected(self):
        with self.assertRaises(ValueError):
            cli_figure_flags(False, False, None, True)
        with self.assertRaises(ValueError):
            cli_figure_flags(False, False, False, True)

    def test_cli_crop_with_save_is_accepted(self):
        self.assertEqual(cli_figure_flags(False, False, True, True), (True, True))

    def test_saved_crop_without_save_is_silently_ignored(self):
        # 已存的裁切偏好不是明確旗標，不應讓命令列失敗；Request 端會忽略它。
        self.assertEqual(cli_figure_flags(False, True, None, None), (False, True))


class RequestDefaultsTests(unittest.TestCase):
    def test_defaults_keep_current_behavior(self):
        request = Request(Path('a.txt'), Path('a.md'))
        self.assertFalse(request.save_images)
        self.assertFalse(request.crop_figures)
        self.assertFalse(request.auto_number)


@contextlib.contextmanager
def _cli(argv):
    """以替身 Runner 執行命令列入口，回傳 (結束碼或 None, 被傳入的 Request 或 None)。"""
    from desktop_app.cli import main
    with patch('sys.argv', ['cli', *argv]), patch('desktop_app.cli.Runner') as runner, \
            patch('sys.stdout', new_callable=io.StringIO), patch('sys.stderr', new_callable=io.StringIO) as err:
        runner.return_value.run.return_value = SimpleNamespace(state=State.COMPLETED, message='ok', output_path=None)
        code = None
        try:
            code = main()
        except SystemExit as exc:
            code = exc.code
        request = runner.return_value.run.call_args[0][0] if runner.return_value.run.called else None
        yield code, request, err.getvalue()


class CliFigureFlagTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / '來源.txt'
        self.source.write_text('# 標題\n', encoding='utf-8')

    def run_cli(self, *options):
        return _cli([str(self.source), str(self.root / '輸出.md'), *options])

    def test_default_request_is_unchanged(self):
        with self.run_cli() as (code, request, _):
            self.assertEqual(code, 0)
            self.assertFalse(request.save_images)
            self.assertFalse(request.crop_figures)
            self.assertFalse(request.auto_number)  # 明確目的地維持既有檔即拒絕

    def test_save_images_flag_reaches_request(self):
        with self.run_cli('--save-images') as (code, request, _):
            self.assertEqual(code, 0)
            self.assertTrue(request.save_images)
            self.assertFalse(request.crop_figures)

    def test_save_and_crop_flags_reach_request(self):
        with self.run_cli('--save-images', '--crop-figures') as (code, request, _):
            self.assertEqual(code, 0)
            self.assertTrue(request.save_images)
            self.assertTrue(request.crop_figures)

    def test_crop_alone_fails_without_running_conversion(self):
        with self.run_cli('--crop-figures') as (code, request, err):
            self.assertEqual(code, 2)
            self.assertIsNone(request)
            self.assertIn('--save-images', err)

    def test_crop_with_no_save_fails(self):
        with self.run_cli('--no-save-images', '--crop-figures') as (code, request, _):
            self.assertEqual(code, 2)
            self.assertIsNone(request)

    def test_explicit_destination_still_rejects_existing_file_with_images(self):
        # 明確目的地（CLI）的「既有檔即拒絕」由 planning.analyze 負責；圖片另存不改變它。
        from desktop_app.planning import analyze
        destination = self.root / '輸出.md'
        destination.write_text('舊檔', encoding='utf-8')
        with self.assertRaises(FileExistsError):
            analyze(Request(self.source, destination, save_images=True, auto_number=False))
        self.assertEqual(destination.read_text(encoding='utf-8'), '舊檔')

if __name__ == '__main__':
    unittest.main()
