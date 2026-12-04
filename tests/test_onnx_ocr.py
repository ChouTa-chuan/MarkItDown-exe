import importlib.util
import hashlib
import json
from pathlib import Path
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch

from desktop_app import onnx_ocr
from desktop_app.core import Cancelled, Request
from desktop_app.devices import DeviceReport, GPU
from desktop_app.onnx_ocr import (MODEL_HASHES, V4_NOTICE, V4_REC_NAME, V6_CTC_CLASSES, V6_KEYS_NAME,
    V6_KEYS_BYTES, V6_KEYS_LINES, V6_KEYS_SHA256, V6_NOTICE, V6_ONNX_BYTES, V6_ONNX_NAME, V6_ONNX_SHA256,
    V6Paths, OnnxOCR, check_ctc_classes, gpu_admission, verify_models, verify_v6_files)

READY = DeviceReport((GPU('test', 'test', 4096, 2048, 'test'),), ('CUDAExecutionProvider',), ())
ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent/'fixtures'
V6_ENV = 'MARKITDOWN_OCR_V6_DIR'


def v6_recognizer_or_skip(test):
    """取得 CI 或本機提供的 PP-OCRv6 目錄。

    沒有模型檔時，本機回報「未驗證（跳過）」；CI（環境變數 CI=true）必須提供，缺少就失敗，
    不允許把跳過當成通過。
    """
    raw = os.environ.get(V6_ENV, '')
    if not raw:
        if os.environ.get('CI') == 'true':
            test.fail(f'CI 必須以 {V6_ENV} 提供 PP-OCRv6 模型；skip 不得算通過。')
        test.skipTest(f'未驗證（跳過）：未設定 {V6_ENV}，本機沒有 PP-OCRv6 模型檔。')
    return V6Paths(Path(raw)/V6_ONNX_NAME, Path(raw)/V6_KEYS_NAME)


def fixture_spec(name):
    return json.loads((FIXTURES/f'{name}.json').read_text(encoding='utf-8'))


class FixedQualityRasterTests(unittest.TestCase):
    def test_known_gap_uses_the_same_raster_and_reference_on_all_platforms(self):
        root=Path(__file__).parent/'fixtures'
        spec=json.loads((root/'ocr-traditional-meeting.json').read_text(encoding='utf-8'))
        self.assertEqual(hashlib.sha256((root/'ocr-traditional-meeting.png').read_bytes()).hexdigest(),spec['sha256'])
        self.assertEqual(spec['reference'],'繁體中文文件測試\n會議紀錄與資料轉換')

    def test_simplified_and_english_rasters_match_recorded_hashes(self):
        for name in ('ocr-simplified-meeting', 'ocr-english-document'):
            spec = fixture_spec(name)
            raw = (FIXTURES/f'{name}.png').read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), spec['sha256'], name)


class BackendPolicyTests(unittest.TestCase):
    def test_gpu_memory_reserve(self):
        self.assertTrue(gpu_admission(READY, 768)[0])
        self.assertFalse(gpu_admission(READY, 2048)[0])

    def test_provider_alone_is_insufficient(self):
        self.assertFalse(gpu_admission(DeviceReport((), ('CUDAExecutionProvider',), ()), 768)[0])

    def test_no_provider_is_not_gpu_ready(self):
        self.assertFalse(gpu_admission(DeviceReport(READY.gpus, ('CPUExecutionProvider',), ()), 768)[0])

    def test_explicit_gpu_not_silently_downgraded(self):
        with patch('desktop_app.onnx_ocr.verify_models'), patch('desktop_app.devices.probe_devices',
              return_value=DeviceReport((), (), ())), patch.object(OnnxOCR, '_create') as create:
            with self.assertRaises(RuntimeError):
                OnnxOCR('gpu')
            create.assert_not_called()

    def test_registered_cuda_sessions_checked(self):
        sessions = [MagicMock() for _ in range(3)]
        for session in sessions: session.get_providers.return_value = ['CPUExecutionProvider']
        with patch('desktop_app.onnx_ocr.verify_models'), patch('desktop_app.devices.probe_devices', return_value=READY), \
             patch.object(OnnxOCR, '_create'), patch.object(OnnxOCR, 'sessions', return_value=sessions):
            with self.assertRaisesRegex(RuntimeError, '初始化失敗'):
                OnnxOCR('gpu')

    def test_auto_init_fallback_requires_checkpoint(self):
        events=[]
        sessions = [MagicMock()]
        sessions[0].set_providers.side_effect=RuntimeError('CUDA OOM')
        with patch('desktop_app.onnx_ocr.verify_models'), patch('desktop_app.devices.probe_devices', return_value=READY), \
             patch.object(OnnxOCR, '_create', side_effect=lambda threads:events.append('create')), \
             patch.object(OnnxOCR, 'sessions', return_value=sessions):
            engine=OnnxOCR('auto',checkpoint=lambda:events.append('checkpoint'))
        self.assertEqual(engine.actual_device,'cpu')
        self.assertEqual(events.count('create'),2)
        self.assertEqual(events[-2:],['checkpoint','create'])

    def test_cancel_never_falls_back(self):
        with patch('desktop_app.onnx_ocr.verify_models'), patch.object(OnnxOCR, '_create') as create:
            with self.assertRaises(Cancelled):
                OnnxOCR('cpu', checkpoint=lambda: (_ for _ in ()).throw(Cancelled()))
            create.assert_not_called()

    def test_auto_inference_retries_once_on_cpu(self):
        from PIL import Image
        engine = object.__new__(OnnxOCR)
        engine.actual_device='cuda';engine.requested_device='auto';engine.threads=1
        engine.notice='test';events=[]
        engine.checkpoint=lambda:events.append('checkpoint')
        engine.progress=lambda message:None
        engine.engine=MagicMock(side_effect=RuntimeError('CUDA OOM'))
        def create(threads):
            events.append('create')
            engine.engine=MagicMock(return_value=([[None,'Recovered',0.9]],None))
        with Image.new('RGB',(32,32)) as image, patch.object(engine,'_create',side_effect=create):
            text,_=engine.recognize(image)
        self.assertEqual(text,'Recovered')
        self.assertEqual(engine.actual_device,'cpu')
        self.assertEqual(events.count('create'),1)
        self.assertEqual(events[1:3],['checkpoint','create'])


def fake_engine(classes, characters):
    """模擬 RapidOCR 物件：ONNX 輸出類別與 RapidOCR 讀入的字元表數目。"""
    engine = MagicMock()
    output = MagicMock()
    output.shape = [1, 80, classes]
    engine.text_rec.session.session.get_outputs.return_value = [output]
    engine.text_rec.postprocess_op.character = ['x'] * characters
    return engine


def fake_rapidocr_module(engine):
    module = types.ModuleType('rapidocr_onnxruntime')
    module.RapidOCR = MagicMock(return_value=engine)
    return module


class V6RecognizerUnitTests(unittest.TestCase):
    """不需要真實 v6 模型的拒絕路徑與接線測試；使用假檔案、替身物件與縮小的常數。"""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def write_pair(self, onnx=b'a'*10, keys=b'b'*7):
        paths = V6Paths(self.root/V6_ONNX_NAME, self.root/V6_KEYS_NAME)
        paths.onnx.write_bytes(onnx)
        paths.keys.write_bytes(keys)
        return paths

    def test_pinned_constants_match_the_packaged_pin(self):
        pin = json.loads((ROOT/'packaging/ocr-models/ppocrv6-small-rec.json').read_text(encoding='utf-8'))
        self.assertEqual(pin['files']['inference.onnx']['bytes'], V6_ONNX_BYTES)
        self.assertEqual(pin['files']['inference.onnx']['sha256'], V6_ONNX_SHA256)
        self.assertEqual(pin['keys']['lines'], V6_KEYS_LINES)
        self.assertEqual(pin['keys']['bytes'], V6_KEYS_BYTES)
        self.assertEqual(pin['keys']['sha256'], V6_KEYS_SHA256)
        self.assertEqual(pin['ctc_output_classes'], V6_CTC_CLASSES)

    def test_missing_v6_file_is_refused(self):
        paths = V6Paths(self.root/'none.onnx', self.root/'none.txt')
        with self.assertRaisesRegex(RuntimeError, '缺檔'):
            verify_v6_files(paths)

    def test_v6_size_mismatch_is_refused(self):
        paths = self.write_pair()
        with patch.object(onnx_ocr, 'V6_ONNX_BYTES', 999):
            with self.assertRaisesRegex(RuntimeError, '大小不符'):
                verify_v6_files(paths)

    def test_v6_hash_mismatch_is_refused(self):
        paths = self.write_pair()
        with patch.object(onnx_ocr, 'V6_ONNX_BYTES', 10):
            with self.assertRaisesRegex(RuntimeError, '完整性驗證失敗'):
                verify_v6_files(paths)

    def test_v6_exact_bytes_and_hashes_are_accepted(self):
        paths = self.write_pair(onnx=b'a'*10, keys=b'b'*7)
        with patch.object(onnx_ocr, 'V6_ONNX_BYTES', 10), \
             patch.object(onnx_ocr, 'V6_ONNX_SHA256', hashlib.sha256(b'a'*10).hexdigest()), \
             patch.object(onnx_ocr, 'V6_KEYS_BYTES', 7), \
             patch.object(onnx_ocr, 'V6_KEYS_SHA256', hashlib.sha256(b'b'*7).hexdigest()):
            verify_v6_files(paths)

    def test_ctc_class_count_must_equal_keys_plus_two(self):
        check_ctc_classes(fake_engine(V6_CTC_CLASSES, V6_CTC_CLASSES))
        with self.assertRaisesRegex(RuntimeError, '類別數不符'):
            check_ctc_classes(fake_engine(V6_CTC_CLASSES - 1, V6_CTC_CLASSES))
        with self.assertRaisesRegex(RuntimeError, '類別數不符'):
            check_ctc_classes(fake_engine(V6_CTC_CLASSES, V6_CTC_CLASSES - 1))

    def test_dynamic_ctc_dimension_is_refused(self):
        engine = fake_engine(V6_CTC_CLASSES, V6_CTC_CLASSES)
        engine.text_rec.session.session.get_outputs.return_value[0].shape = [1, 80, 'dynamic']
        with self.assertRaisesRegex(RuntimeError, '類別數不符'):
            check_ctc_classes(engine)

    def test_v6_create_passes_model_and_keys_paths(self):
        paths = V6Paths(Path('/managed/a.onnx'), Path('/managed/k.txt'))
        module = fake_rapidocr_module(fake_engine(V6_CTC_CLASSES, V6_CTC_CLASSES))
        engine = object.__new__(OnnxOCR)
        engine.recognizer = paths
        engine.engine = None
        with patch.dict(sys.modules, {'rapidocr_onnxruntime': module}):
            engine._create(2)
        options = module.RapidOCR.call_args.kwargs
        self.assertEqual(options['rec_model_path'], str(paths.onnx))
        self.assertEqual(options['rec_keys_path'], str(paths.keys))
        self.assertIsNotNone(engine.engine)

    def test_v6_class_mismatch_closes_the_engine(self):
        paths = V6Paths(Path('a.onnx'), Path('k.txt'))
        module = fake_rapidocr_module(fake_engine(6625, 6625))
        engine = object.__new__(OnnxOCR)
        engine.recognizer = paths
        engine.engine = None
        with patch.dict(sys.modules, {'rapidocr_onnxruntime': module}):
            with self.assertRaisesRegex(RuntimeError, '類別數不符'):
                engine._create(1)
        self.assertIsNone(engine.engine)

    def test_v4_default_path_passes_no_custom_paths_and_skips_ctc_check(self):
        module = fake_rapidocr_module(fake_engine(6625, 6625))
        engine = object.__new__(OnnxOCR)
        engine.recognizer = None
        engine.engine = None
        with patch.dict(sys.modules, {'rapidocr_onnxruntime': module}), \
             patch.object(onnx_ocr, 'check_ctc_classes') as check:
            engine._create(1)
        options = module.RapidOCR.call_args.kwargs
        self.assertNotIn('rec_model_path', options)
        self.assertNotIn('rec_keys_path', options)
        check.assert_not_called()

    def test_default_construction_keeps_v4_notice_and_v6_is_explicit(self):
        with patch('desktop_app.onnx_ocr.verify_models') as verify, patch.object(OnnxOCR, '_create'):
            default = OnnxOCR('cpu')
            verify.assert_called_with(None)
            managed = OnnxOCR('cpu', recognizer=V6Paths(self.root/'a', self.root/'b'))
            verify.assert_called_with(managed.recognizer)
        self.assertEqual(default.notice, V4_NOTICE)
        self.assertEqual(managed.notice, V6_NOTICE)
        self.assertIn('PP-OCRv6 small', managed.notice)
        self.assertIn('請核對', managed.notice)

    def test_recognizer_must_be_none_or_v6_paths(self):
        with self.assertRaisesRegex(ValueError, 'recognizer'):
            OnnxOCR('cpu', recognizer='ch_PP-OCRv4_rec_infer.onnx')

    def test_verify_models_skips_only_v4_rec_when_v6_is_used(self):
        if not importlib.util.find_spec('rapidocr_onnxruntime'):
            self.skipTest('Optional ONNX OCR package not installed')
        seen = []
        def fake_digest(path):
            seen.append(Path(path).name)
            return MODEL_HASHES[Path(path).name]
        paths = self.write_pair()
        with patch('desktop_app.onnx_ocr.digest', side_effect=fake_digest), \
             patch('desktop_app.onnx_ocr.verify_v6_files') as v6:
            verify_models(paths)
        self.assertNotIn(V4_REC_NAME, seen)
        self.assertEqual(sorted(seen), sorted(name for name in MODEL_HASHES if name != V4_REC_NAME))
        v6.assert_called_once_with(paths)

    def test_verify_models_without_recognizer_still_checks_v4_rec(self):
        if not importlib.util.find_spec('rapidocr_onnxruntime'):
            self.skipTest('Optional ONNX OCR package not installed')
        seen = []
        def fake_digest(path):
            seen.append(Path(path).name)
            return MODEL_HASHES[Path(path).name]
        with patch('desktop_app.onnx_ocr.digest', side_effect=fake_digest), \
             patch('desktop_app.onnx_ocr.verify_v6_files') as v6:
            verify_models()
        self.assertIn(V4_REC_NAME, seen)
        v6.assert_not_called()


@unittest.skipUnless(importlib.util.find_spec('rapidocr_onnxruntime'), 'Optional ONNX OCR package not installed')
class OnnxIntegrationTests(unittest.TestCase):
    def make_image(self, chinese=False):
        from PIL import Image,ImageDraw,ImageFont
        default='/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc' if chinese else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
        path=os.environ.get('TEST_CJK_FONT' if chinese else 'TEST_LATIN_FONT',default)
        if not Path(path).exists():self.skipTest('Sample font unavailable')
        image=Image.new('RGB',(1600,600),'white')
        draw=ImageDraw.Draw(image)
        text='繁體中文文件測試\n會議紀錄與資料轉換' if chinese else 'DOCUMENT SCAN TEST\nInvoice total 12345'
        draw.multiline_text((80,100),text,font=ImageFont.truetype(path,72),fill='black',spacing=30)
        return image

    def test_traditional_chinese_quality_v6(self):
        # B3-6b：受管 CPU 路徑改用 PP-OCRv6 small 後，固定繁中樣本必須通過（原預期失敗已移除）。
        # 斷言與圖片沿用 B3-6 前的已知缺口測試；只有識別模型改為 v6。
        recognizer=v6_recognizer_or_skip(self)
        engine=OnnxOCR('cpu',1,recognizer=recognizer)
        try:
            # This known gap is specific to a fixed raster, not the host's
            # selected CJK font. Keep the same target on Windows and Linux.
            from PIL import Image
            with Image.open(Path(__file__).parent/'fixtures/ocr-traditional-meeting.png') as image:
                text,_=engine.recognize(image)
            compact=''.join(text.split())
            self.assertIn('繁體中文',compact)
            self.assertIn('會議紀錄',compact)
            self.assertEqual(engine.actual_device,'cpu')
        finally:engine.close()

    def fixture_compact_text(self, name):
        from PIL import Image
        recognizer = v6_recognizer_or_skip(self)
        spec = fixture_spec(name)
        engine = OnnxOCR('cpu', 1, recognizer=recognizer)
        try:
            with Image.open(FIXTURES/f'{name}.png') as image:
                text, warning = engine.recognize(image)
        finally:
            engine.close()
        # 分數偏低時會附加提示，因此只檢查前綴，仍保留 v6 的揭露文字。
        self.assertTrue(warning.startswith(V6_NOTICE))
        return ''.join(text.split()), spec

    def test_simplified_chinese_quality_v6(self):
        compact, _ = self.fixture_compact_text('ocr-simplified-meeting')
        self.assertIn('简体中文', compact)
        self.assertIn('会议记录', compact)

    def test_english_quality_v6(self):
        compact, _ = self.fixture_compact_text('ocr-english-document')
        self.assertIn('DOCUMENTSCANTEST', compact)
        self.assertIn('Invoicetotal12345', compact)

    def test_pdf_onnx_needs_no_tesseract(self):
        from reportlab.pdfgen import canvas
        from desktop_app.conversion import convert_document
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'scan.pdf';target=root/'result.md'
            with self.make_image() as image:image.save(root/'scan.png')
            document=canvas.Canvas(str(source),pagesize=(800,600))
            document.drawImage(str(root/'scan.png'),0,150,800,300);document.save()
            with patch('desktop_app.pdf_pipeline.shutil.which',return_value=None):
                convert_document(Request(source,target,device='cpu',ocr_backend='onnx'),lambda:None)
            self.assertIn('DOCUMENT SCAN TEST',target.read_text(encoding='utf-8'))

    @unittest.skipUnless(shutil.which('tesseract'), 'Cross-check requires Tesseract')
    def test_crosscheck_keeps_primary_and_candidate(self):
        import subprocess
        from reportlab.pdfgen import canvas
        from desktop_app.conversion import convert_document
        if 'chi_tra' not in subprocess.run(['tesseract','--list-langs'],capture_output=True,text=True).stdout:
            self.skipTest('Traditional Chinese model unavailable')
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'scan.pdf';target=root/'result.md'
            with self.make_image(True) as image:image.save(root/'scan.png')
            document=canvas.Canvas(str(source),pagesize=(800,600))
            document.drawImage(str(root/'scan.png'),0,150,800,300);document.save()
            request=Request(source,target,device='cpu',ocr_backend='onnx_verify')
            convert_document(request,lambda:None)
            text=target.read_text(encoding='utf-8')
            self.assertIn('會議紀錄與資料轉換',''.join(text.split()))
            self.assertIn('未自動修字',text)
            self.assertIn('ONNX（候選結果）',text)
            self.assertIn('<details>',text)
            target.unlink()
            with patch('desktop_app.pdf_pipeline.shutil.which',return_value=None):
                with self.assertRaisesRegex(RuntimeError,'找不到 Tesseract'):
                    convert_document(request,lambda:None)
            self.assertFalse(target.exists())


if __name__ == '__main__':
    unittest.main()
