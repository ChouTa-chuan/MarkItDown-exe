"""B3-6a：prepare_worker_assets 對 --models 的離線核對與拒絕條件（不連網、不建置 worker）。"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_worker_assets import OCR_TARGETS, ocr_model_sources, prepare
from fetch_ppocrv6_models import ModelError
from ocr_fixture import fake_pin, sha, write_models


class OcrPrepareTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.pin = fake_pin()
        self.models = write_models(self.root/'models')
        self.output = self.root/'assets'

    def test_cli_requires_models_argument(self):
        result = subprocess.run([sys.executable, str(ROOT/'scripts/prepare_worker_assets.py'), '--output', str(self.output)],
                                capture_output=True, text=True, timeout=120)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('--models', result.stderr)
        self.assertFalse(self.output.exists())

    def test_positive_sources_map_to_managed_targets(self):
        sources = ocr_model_sources(self.models, ROOT, self.pin)
        self.assertEqual(sorted(sources), sorted(OCR_TARGETS.values()))
        self.assertEqual(sources[OCR_TARGETS['onnx']], self.models/'inference.onnx')
        self.assertEqual(sources[OCR_TARGETS['keys']], self.models/'ppocrv6-small-rec-keys.txt')
        for path in sources.values():
            self.assertTrue(Path(path).is_file())

    def test_missing_model_file_is_rejected_before_output_exists(self):
        (self.models/'inference.onnx').unlink()
        with self.assertRaises(ValueError):
            prepare(self.output, ROOT, self.models, ocr_pin=self.pin)
        self.assertFalse(self.output.exists())

    def test_one_changed_byte_is_rejected(self):
        data = bytearray((self.models/'inference.onnx').read_bytes())
        data[-1] ^= 0x10
        (self.models/'inference.onnx').write_bytes(bytes(data))
        with self.assertRaises(ModelError):
            prepare(self.output, ROOT, self.models, ocr_pin=self.pin)
        self.assertFalse(self.output.exists())

    def test_unregistered_extra_file_is_rejected(self):
        (self.models/'notes.txt').write_text('extra', encoding='utf-8')
        with self.assertRaisesRegex(ModelError, '多出未登記'):
            prepare(self.output, ROOT, self.models, ocr_pin=self.pin)
        self.assertFalse(self.output.exists())

    def test_keys_file_not_derived_from_yml_is_rejected(self):
        # 字表與 yml 推導結果不同；即使大小與雜湊被同步改寫，也要由 yml 重推比對時拒絕。
        other = '一\n三\n二\n'.encode('utf-8')
        (self.models/'ppocrv6-small-rec-keys.txt').write_bytes(other)
        pin = dict(self.pin, keys=dict(self.pin['keys'], bytes=len(other), sha256=sha(other)))
        with self.assertRaisesRegex(ModelError, '推導結果不一致'):
            ocr_model_sources(self.models, ROOT, pin)

    def test_tampered_note_in_project_is_rejected(self):
        project = self.root/'project'
        (project/'packaging/ocr-models').mkdir(parents=True)
        for name in ('MODEL-NOTICE.md', 'PaddleOCR-LICENSE.txt'):
            shutil.copyfile(ROOT/'packaging/ocr-models'/name, project/'packaging/ocr-models'/name)
        (project/'packaging/ocr-models/MODEL-NOTICE.md').write_text('被改寫的說明', encoding='utf-8')
        with self.assertRaisesRegex(ModelError, 'MODEL-NOTICE'):
            ocr_model_sources(self.models, project, self.pin)


class PackagedOcrBundleTests(unittest.TestCase):
    """打包後第二道檢查：package_cpu_worker.verify_ocr_bundle 與 package() 的拒絕行為。"""

    def setUp(self):
        import json
        from unittest.mock import patch
        import package_cpu_worker as packager
        from ocr_fixture import FAKE_ONNX, FAKE_KEYS, fake_pin, sha
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.packager = packager
        self.project = self.root/'project'
        (self.project/'packaging/ocr-models').mkdir(parents=True)
        for name in ('MODEL-NOTICE.md', 'PaddleOCR-LICENSE.txt'):
            shutil.copyfile(ROOT/'packaging/ocr-models'/name, self.project/'packaging/ocr-models'/name)
        self.pin = fake_pin()
        (self.project/'packaging/ocr-models/ppocrv6-small-rec.json').write_text(json.dumps(self.pin), encoding='utf-8')
        self.v4 = b'fake v4 rec bytes'
        patcher = patch.dict(packager.MODEL_HASHES, {'ch_PP-OCRv4_rec_infer.onnx': sha(self.v4)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.bundle = self.root/'bundle'
        assets = self.bundle/'_internal/worker-assets/models'
        assets.mkdir(parents=True)
        (assets/'ppocrv6-small-rec.onnx').write_bytes(FAKE_ONNX)
        (assets/'ppocrv6-small-rec-keys.txt').write_bytes(FAKE_KEYS)
        shutil.copyfile(ROOT/'packaging/ocr-models/MODEL-NOTICE.md', assets/'MODEL-NOTICE.md')
        shutil.copyfile(ROOT/'packaging/ocr-models/PaddleOCR-LICENSE.txt', assets/'PaddleOCR-LICENSE.txt')
        v4 = self.bundle/packager.V4_REC
        v4.parent.mkdir(parents=True)
        v4.write_bytes(self.v4)

    def verify(self):
        return self.packager.verify_ocr_bundle(self.bundle, self.project)

    def test_positive_bundle_is_accepted(self):
        result = self.verify()
        self.assertEqual(result['v4_rec'], sha(self.v4))

    def test_changed_v6_onnx_is_rejected(self):
        path = self.bundle/'_internal/worker-assets/models/ppocrv6-small-rec.onnx'
        path.write_bytes(b'X' * len(path.read_bytes()))
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.verify()

    def test_missing_keys_file_is_rejected(self):
        (self.bundle/'_internal/worker-assets/models/ppocrv6-small-rec-keys.txt').unlink()
        with self.assertRaises(ValueError):
            self.verify()

    def test_missing_v4_rec_is_rejected_in_this_stage(self):
        (self.bundle/self.packager.V4_REC).unlink()
        with self.assertRaisesRegex(ValueError, 'v4 rec'):
            self.verify()

    def test_tampered_repo_note_is_rejected(self):
        (self.project/'packaging/ocr-models/MODEL-NOTICE.md').write_text('changed', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'MODEL-NOTICE'):
            self.verify()

    def test_package_refuses_before_creating_output(self):
        (self.bundle/'_internal/worker-assets/models/ppocrv6-small-rec.onnx').unlink()
        output = self.root/'package'
        with patch_root(self.packager, self.project):
            with self.assertRaises(ValueError):
                self.packager.package(self.bundle, output)
        self.assertFalse(output.exists())


def patch_root(module, project):
    """讓 package() 使用測試專用的 project 來源；只替換 verify 的預設路徑。"""
    from unittest.mock import patch
    original = module.verify_ocr_bundle

    def verify(bundle, project_arg=project):
        return original(bundle, project)
    return patch.object(module, 'verify_ocr_bundle', verify)


if __name__ == '__main__':
    unittest.main()
