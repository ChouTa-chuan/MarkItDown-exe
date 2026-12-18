import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from desktop_app.settings import Settings, load_settings, save_settings


class SettingsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "中文設定.json"

    def test_round_trip(self):
        settings = Settings(ram_budget_mib=768, reserve_mib=1024, resource_wait_seconds=5)
        save_settings(settings, self.path)
        self.assertEqual(load_settings(self.path), settings)
        self.assertEqual(settings.policy().budget, 768*1024**2)

    def test_failed_save_preserves_existing(self):
        save_settings(Settings(), self.path)
        previous = self.path.read_bytes()
        with patch("desktop_app.settings.os.replace", side_effect=OSError("disk failure")):
            with self.assertRaises(OSError):
                save_settings(Settings(reserve_mib=0), self.path)
        self.assertEqual(self.path.read_bytes(), previous)
        self.assertEqual(list(self.path.parent.glob(".settings-*")), [])

    def test_future_version_not_overwritten(self):
        self.path.write_text('{"schema_version": 99}')
        with self.assertRaises(ValueError):
            load_settings(self.path)
        self.assertEqual(json.loads(self.path.read_text())["schema_version"], 99)

    def test_bad_values(self):
        for kwargs in [{"ram_budget_mib": True}, {"reserve_mib": -1},
                       {"resource_wait_seconds": float("nan")},
                       {"resource_wait_seconds": float("inf")}, {"schema_version": True}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Settings(**kwargs)

    def test_invalid_file_not_silently_reset(self):
        for content in ['[]', '{}', '{"schema_version":1,"unknown":5}', 'broken', '['*2000]:
            self.path.write_text(content)
            with self.subTest(content=content), self.assertRaises(ValueError):
                load_settings(self.path)

    def test_missing_explicit_file_is_error(self):
        with self.assertRaises(FileNotFoundError):
            load_settings(self.path)

    def test_oversized_file(self):
        self.path.write_text(" "*65537)
        with self.assertRaises(ValueError):
            load_settings(self.path)

    def test_v1_migrates_without_modifying_original(self):
        raw = '{"schema_version":1,"ram_budget_mib":768}'
        self.path.write_text(raw)
        saved = load_settings(self.path)
        self.assertEqual(saved.schema_version, 8)
        self.assertEqual(saved.ram_budget_mib, 768)
        self.assertIsNone(saved.ocr_data_dir)
        self.assertEqual(self.path.read_text(), raw)

    def test_ocr_paths_round_trip(self):
        settings = Settings(ocr_executable="C:/OCR/tesseract.exe", ocr_data_dir="C:/中文模型")
        save_settings(settings, self.path)
        self.assertEqual(load_settings(self.path), settings)

    def test_v2_migration_preserves_paths(self):
        self.path.write_text('{"schema_version":2,"ocr_data_dir":"C:/models"}')
        saved = load_settings(self.path)
        self.assertEqual(saved.schema_version, 8)
        self.assertEqual(saved.ocr_data_dir, 'C:/models')
        self.assertEqual(saved.cpu_threads, 1)

    def test_v3_migration_preserves_cpu_settings(self):
        self.path.write_text('{"schema_version":3,"device":"cpu","cpu_threads":2}')
        saved=load_settings(self.path)
        self.assertEqual(saved.schema_version,8)
        self.assertEqual(saved.cpu_threads,2)
        self.assertEqual(saved.ocr_backend,'tesseract')

    def test_onnx_settings_round_trip(self):
        saved=Settings(ocr_backend='onnx',vram_budget_mib=512)
        save_settings(saved,self.path)
        self.assertEqual(load_settings(self.path),saved)

    def test_v4_migrates_without_changing_backend(self):
        self.path.write_text('{"schema_version":4,"ocr_backend":"onnx"}')
        self.assertEqual(load_settings(self.path).ocr_backend,'onnx')
        self.assertEqual(load_settings(self.path).schema_version,8)

    def test_v7_migrates_to_v8_with_image_defaults_and_keeps_other_fields(self):
        raw = '{"schema_version":7,"ram_budget_mib":640,"ocr_data_dir":"C:/模型","ocr_languages":["eng"]}'
        self.path.write_text(raw, encoding='utf-8')
        loaded = load_settings(self.path)
        self.assertEqual(loaded.schema_version, 8)
        self.assertFalse(loaded.save_images_separately)
        self.assertFalse(loaded.crop_figures)
        self.assertEqual(loaded.ram_budget_mib, 640)
        self.assertEqual(loaded.ocr_data_dir, 'C:/模型')
        self.assertEqual(loaded.ocr_languages, ('eng',))
        # 讀取不寫檔；第一次明確儲存才保留 v7 原文備份。
        self.assertEqual(self.path.read_text(encoding='utf-8'), raw)
        save_settings(loaded, self.path)
        backups = list(self.path.parent.glob(self.path.name + '.pre-v7-*.bak'))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding='utf-8'), raw)
        self.assertTrue(json.loads(self.path.read_text(encoding='utf-8'))['save_images_separately'] is False)

    def test_v8_image_options_round_trip_and_do_not_backup(self):
        saved = Settings(save_images_separately=True, crop_figures=True)
        save_settings(saved, self.path)
        self.assertEqual(load_settings(self.path), saved)
        save_settings(saved, self.path)
        self.assertEqual(list(self.path.parent.glob(self.path.name + '.pre-v*.bak')), [])

    def test_image_options_must_be_json_booleans(self):
        for field in ('save_images_separately', 'crop_figures'):
            for value in (1, 'true', None, 0.0):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    Settings(**{field: value})
            self.path.write_text(json.dumps({'schema_version': 8, field: 'true'}), encoding='utf-8')
            raw = self.path.read_bytes()
            with self.subTest(file=field), self.assertRaises(ValueError):
                load_settings(self.path)
            self.assertEqual(self.path.read_bytes(), raw)

    def test_image_options_default_off_for_old_files(self):
        for version in range(1, 8):
            with self.subTest(version=version):
                self.path.write_text('{"schema_version":%d}' % version, encoding='utf-8')
                loaded = load_settings(self.path)
                self.assertFalse(loaded.save_images_separately)
                self.assertFalse(loaded.crop_figures)
