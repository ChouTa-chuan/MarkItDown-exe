"""受管 CPU worker 的 PP-OCRv6 路徑選擇（B3-6b）。

只測路徑決定規則：凍結時忽略環境變數、非凍結時必須明確指定、失敗不退回 v4。
不啟動真正的 worker 程序，也不需要真實 v6 模型。
"""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from desktop_app.component_workers import protocol as wire
from desktop_app.component_workers import server
from desktop_app.onnx_ocr import V6_KEYS_NAME, V6_ONNX_NAME, V6Paths
from test_onnx_ocr import V6_ENV, v6_recognizer_or_skip

ROOT = Path(__file__).resolve().parents[1]


class FrozenRecognizerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.meipass = Path(self.temp.name)/'bundle'

    def tearDown(self):
        self.temp.cleanup()

    def test_frozen_uses_bundled_models_and_ignores_the_environment(self):
        # 即使外部設定指向別處，凍結 worker 只能使用已安裝並由 manifest 驗證的模型。
        with patch.object(sys, 'frozen', True, create=True), \
             patch.object(sys, '_MEIPASS', str(self.meipass), create=True), \
             patch.dict(os.environ, {V6_ENV: str(Path(self.temp.name)/'elsewhere')}):
            paths = server.ocr_recognizer()
        models = self.meipass/'worker-assets'/'models'
        self.assertEqual(paths, V6Paths(models/V6_ONNX_NAME, models/V6_KEYS_NAME))

    def test_frozen_without_environment_still_uses_bundled_models(self):
        env = {key: value for key, value in os.environ.items() if key != V6_ENV}
        with patch.object(sys, 'frozen', True, create=True), \
             patch.object(sys, '_MEIPASS', str(self.meipass), create=True), \
             patch.dict(os.environ, env, clear=True):
            paths = server.ocr_recognizer()
        self.assertEqual(paths.onnx.parent, self.meipass/'worker-assets'/'models')


class SourceRecognizerTests(unittest.TestCase):
    def test_unfrozen_without_directory_fails_and_never_falls_back_to_v4(self):
        env = {key: value for key, value in os.environ.items() if key != V6_ENV}
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(wire.ProtocolError):
                server.ocr_recognizer()

    def test_unfrozen_empty_directory_is_refused(self):
        with patch.dict(os.environ, {V6_ENV: ''}):
            with self.assertRaises(wire.ProtocolError):
                server.ocr_recognizer()

    def test_unfrozen_accepts_the_declared_directory(self):
        with patch.dict(os.environ, {V6_ENV: '/models/v6'}):
            paths = server.ocr_recognizer()
        self.assertEqual(paths, V6Paths(Path('/models/v6')/V6_ONNX_NAME, Path('/models/v6')/V6_KEYS_NAME))


class PackagedNameTests(unittest.TestCase):
    def test_asset_names_match_the_prepare_step(self):
        # prepare_worker_assets 複製進 worker-assets/models 的檔名必須與 worker 讀取的檔名一致。
        text = (ROOT/'scripts/prepare_worker_assets.py').read_text(encoding='utf-8')
        self.assertIn(f"onnx='models/{V6_ONNX_NAME}'", text)
        self.assertIn(f"keys='models/{V6_KEYS_NAME}'", text)


class CiSkipPolicyTests(unittest.TestCase):
    """CI 必須真的跑 v6 測試：沒有模型時失敗，本機則明確跳過（而非記為通過）。"""

    class Harness:
        def fail(self, message):
            raise AssertionError(message)

        def skipTest(self, message):
            raise unittest.SkipTest(message)

    def test_ci_without_models_fails_instead_of_skipping(self):
        env = {key: value for key, value in os.environ.items() if key != V6_ENV}
        env['CI'] = 'true'
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(AssertionError):
                v6_recognizer_or_skip(self.Harness())

    def test_local_without_models_is_marked_skipped(self):
        env = {key: value for key, value in os.environ.items() if key not in (V6_ENV, 'CI')}
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(unittest.SkipTest) as caught:
                v6_recognizer_or_skip(self.Harness())
        self.assertIn('未驗證（跳過）', str(caught.exception))

    def test_declared_directory_is_used_in_ci(self):
        with patch.dict(os.environ, {V6_ENV: '/ci/models', 'CI': 'true'}):
            paths = v6_recognizer_or_skip(self.Harness())
        self.assertEqual(paths.onnx, Path('/ci/models')/V6_ONNX_NAME)


class LinuxWorkflowModelDirectoryTests(unittest.TestCase):
    """CI 的 MARKITDOWN_OCR_V6_DIR 目錄必須含程式要求的檔名（B3-6b 查驗發現取得腳本輸出名不同）。"""

    def test_workflow_renames_fetched_onnx_to_the_name_the_code_requires(self):
        text = (Path(__file__).resolve().parents[1]/'.github/workflows/linux-regression.yml').read_text(encoding='utf-8')
        self.assertIn('scripts/fetch_ppocrv6_models.py --output "$RUNNER_TEMP/ocr-models"', text)
        self.assertIn(
            'cp "$RUNNER_TEMP/ocr-models/inference.onnx" "$RUNNER_TEMP/ocr-models/%s"' % V6_ONNX_NAME, text)
        self.assertIn('MARKITDOWN_OCR_V6_DIR=$RUNNER_TEMP/ocr-models', text)
        self.assertLess(text.index('fetch_ppocrv6_models.py'),
                        text.index('cp "$RUNNER_TEMP/ocr-models/inference.onnx"'))


if __name__ == '__main__':
    unittest.main()
