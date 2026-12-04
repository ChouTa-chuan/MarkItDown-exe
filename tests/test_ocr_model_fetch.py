"""B3-6a：固定 PP-OCRv6 small 模型的取得、字表推導與拒絕條件（假 opener，不連網）。

真實檔案取得在雲端無法驗證（huggingface.co CONNECT 403），此處只驗證流程與拒絕條件，
並把 pin 與既有證據、授權原文做一致性比對。
"""
from pathlib import Path
import copy
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_ppocrv6_models as fetch
from fetch_ppocrv6_models import ModelError, derive_keys, fetch as run_fetch, load_pin, verify_model_files
from ocr_fixture import (FAKE_KEYS, FAKE_ONNX, FAKE_YML, REAL_PIN, REVISION, fake_opener, fake_payloads,
                         fake_pin, sha, write_models)

RUNS = ROOT/'docs/development-records/runs'
PACKAGING = ROOT/'packaging/ocr-models'


class PinTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def write_pin(self, value):
        path = self.root/'pin.json'
        path.write_text(json.dumps(value), encoding='utf-8')
        return path

    def test_real_pin_is_structurally_valid(self):
        value = load_pin(REAL_PIN)
        self.assertEqual(value['keys']['lines'] + 2, value['ctc_output_classes'])

    def test_pin_rejects_non_https_url(self):
        value = fake_pin()
        value['files']['inference.onnx']['url'] = value['files']['inference.onnx']['url'].replace('https://', 'http://')
        with self.assertRaisesRegex(ModelError, 'https'):
            load_pin(self.write_pin(value))

    def test_pin_rejects_foreign_host_and_revision_mismatch(self):
        value = fake_pin()
        value['files']['inference.yml']['url'] = 'https://example.com/' + REVISION + '/inference.yml'
        with self.assertRaisesRegex(ModelError, '主機或 revision'):
            load_pin(self.write_pin(value))
        value = fake_pin()
        value['files']['inference.yml']['url'] = value['files']['inference.yml']['url'].replace(REVISION, 'a' * 40)
        with self.assertRaisesRegex(ModelError, '主機或 revision'):
            load_pin(self.write_pin(value))

    def test_pin_rejects_short_revision_and_bad_hash(self):
        value = fake_pin()
        value['source']['revision'] = REVISION[:12]
        with self.assertRaisesRegex(ModelError, 'revision'):
            load_pin(self.write_pin(value))
        value = fake_pin()
        value['files']['inference.onnx']['sha256'] = 'X' * 64
        with self.assertRaisesRegex(ModelError, '格式'):
            load_pin(self.write_pin(value))

    def test_pin_rejects_declared_size_over_cap(self):
        value = fake_pin()
        value['files']['inference.onnx']['bytes'] = fetch.MAX_BYTES + 1
        with self.assertRaisesRegex(ModelError, '格式'):
            load_pin(self.write_pin(value))

    def test_pin_rejects_class_count_not_lines_plus_two(self):
        value = fake_pin()
        value['ctc_output_classes'] = 6
        with self.assertRaisesRegex(ModelError, '加 2'):
            load_pin(self.write_pin(value))

    def test_size_cap_is_32_mib(self):
        self.assertEqual(fetch.MAX_BYTES, 32 * 1024 * 1024)


class DeriveTests(unittest.TestCase):
    def test_derives_one_line_per_entry_with_lf(self):
        data, count = derive_keys(FAKE_YML)
        self.assertEqual((data, count), (FAKE_KEYS, 3))

    def test_rejects_unparseable_yaml(self):
        with self.assertRaisesRegex(ModelError, '無法解析'):
            derive_keys(b'PostProcess: [unclosed')

    def test_rejects_non_utf8(self):
        with self.assertRaisesRegex(ModelError, '無法解析'):
            derive_keys('PostProcess: x'.encode('utf-16'))

    def test_rejects_missing_character_dict(self):
        with self.assertRaisesRegex(ModelError, 'character_dict'):
            derive_keys(b'PostProcess:\n  other: 1\n')
        with self.assertRaisesRegex(ModelError, 'character_dict'):
            derive_keys(b'- just a list\n')

    def test_rejects_empty_or_non_list_dictionary(self):
        with self.assertRaisesRegex(ModelError, '非空清單'):
            derive_keys(b'PostProcess:\n  character_dict: []\n')
        with self.assertRaisesRegex(ModelError, '非空清單'):
            derive_keys(b'PostProcess:\n  character_dict: abc\n')

    def test_rejects_entry_with_newline_or_empty_string(self):
        with self.assertRaisesRegex(ModelError, '換行'):
            derive_keys('PostProcess:\n  character_dict:\n  - "a\\nb"\n'.encode('utf-8'))
        with self.assertRaisesRegex(ModelError, '換行'):
            derive_keys('PostProcess:\n  character_dict:\n  - ""\n'.encode('utf-8'))


class FetchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.pin = fake_pin()
        self.payloads = fake_payloads(self.pin)

    def out(self, name='models'):
        return self.root/name

    def leftover_parts(self, directory):
        return [p.name for p in Path(directory).iterdir() if p.name.startswith('.part-')] if Path(directory).exists() else []

    def test_success_writes_three_verified_files_and_no_temporary_files(self):
        opener = fake_opener(self.payloads)
        run_fetch(self.pin, self.out(), opener=opener)
        out = self.out()
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         sorted(['inference.onnx', 'inference.yml', 'ppocrv6-small-rec-keys.txt']))
        self.assertEqual((out/'inference.onnx').read_bytes(), FAKE_ONNX)
        self.assertEqual((out/'ppocrv6-small-rec-keys.txt').read_bytes(), FAKE_KEYS)
        verify_model_files(out, self.pin)
        self.assertEqual(len(opener.calls), 2)

    def test_hash_mismatch_with_same_size_is_rejected_without_final_file(self):
        bad = dict(self.payloads)
        url = self.pin['files']['inference.onnx']['url']
        bad[url] = b'X' * len(FAKE_ONNX)
        with self.assertRaisesRegex(ModelError, 'SHA-256'):
            run_fetch(self.pin, self.out(), opener=fake_opener(bad))
        self.assertFalse((self.out()/'inference.onnx').exists())
        self.assertEqual(self.leftover_parts(self.out()), [])

    def test_size_mismatch_truncated_download_is_rejected(self):
        bad = dict(self.payloads)
        bad[self.pin['files']['inference.onnx']['url']] = FAKE_ONNX[:-1]
        with self.assertRaisesRegex(ModelError, '大小'):
            run_fetch(self.pin, self.out(), opener=fake_opener(bad))
        self.assertFalse((self.out()/'inference.onnx').exists())

    def test_download_over_cap_is_rejected_while_streaming(self):
        # 宣告大小在上限內，但實際串流多出一個位元組，必須在串流中途被中止。
        bad = dict(self.payloads)
        bad[self.pin['files']['inference.onnx']['url']] = FAKE_ONNX + b'x'
        with self.assertRaisesRegex(ModelError, '超過大小上限'):
            run_fetch(self.pin, self.out(), opener=fake_opener(bad), max_bytes=len(FAKE_ONNX))
        self.assertFalse((self.out()/'inference.onnx').exists())
        self.assertEqual(self.leftover_parts(self.out()), [])

    def test_declared_size_over_cap_is_rejected_before_download(self):
        opener = fake_opener(self.payloads)
        with self.assertRaisesRegex(ModelError, '超過上限'):
            run_fetch(self.pin, self.out(), opener=opener, max_bytes=len(FAKE_ONNX) - 1)
        self.assertEqual(opener.calls, [])

    def test_non_https_url_is_rejected_before_any_request(self):
        pin = copy.deepcopy(self.pin)
        pin['files']['inference.onnx']['url'] = pin['files']['inference.onnx']['url'].replace('https://', 'http://')
        opener = fake_opener(self.payloads)
        with self.assertRaisesRegex(ModelError, 'https'):
            run_fetch(pin, self.out(), opener=opener)
        self.assertEqual(opener.calls, [])

    def test_redirect_to_non_https_final_url_is_rejected(self):
        redirects = {self.pin['files']['inference.onnx']['url']: 'http://cdn.example.com/inference.onnx'}
        with self.assertRaisesRegex(ModelError, 'https'):
            run_fetch(self.pin, self.out(), opener=fake_opener(self.payloads, redirects))
        self.assertFalse((self.out()/'inference.onnx').exists())

    def test_keys_line_count_mismatch_is_rejected(self):
        pin = copy.deepcopy(self.pin)
        pin['keys']['lines'] = 4
        with self.assertRaisesRegex(ModelError, '行數'):
            run_fetch(pin, self.out(), opener=fake_opener(self.payloads))

    def test_keys_hash_mismatch_is_rejected_by_offline_verification(self):
        pin = copy.deepcopy(self.pin)
        pin['keys']['sha256'] = sha(b'other')
        with self.assertRaisesRegex(ModelError, 'SHA-256'):
            run_fetch(pin, self.out(), opener=fake_opener(self.payloads))

    def test_yml_without_dictionary_is_rejected_after_hash_check(self):
        other_yml = b'PostProcess:\n  other: 1\n'
        pin = copy.deepcopy(self.pin)
        pin['files']['inference.yml'].update(bytes=len(other_yml), sha256=sha(other_yml))
        payloads = dict(self.payloads)
        payloads[pin['files']['inference.yml']['url']] = other_yml
        with self.assertRaisesRegex(ModelError, 'character_dict'):
            run_fetch(pin, self.out(), opener=fake_opener(payloads))

    def test_existing_output_directory_is_refused(self):
        self.out().mkdir()
        with self.assertRaises(FileExistsError):
            run_fetch(self.pin, self.out(), opener=fake_opener(self.payloads))

    def test_offline_verify_rejects_extra_or_missing_files(self):
        out = write_models(self.root/'ok')
        verify_model_files(out, self.pin)
        (out/'extra.bin').write_bytes(b'x')
        with self.assertRaisesRegex(ModelError, '多出未登記'):
            verify_model_files(out, self.pin)
        (out/'extra.bin').unlink()
        (out/'inference.yml').unlink()
        with self.assertRaisesRegex(ModelError, '缺檔'):
            verify_model_files(out, self.pin)

    def test_offline_verify_rejects_one_changed_byte(self):
        out = write_models(self.root/'bytes')
        data = bytearray((out/'inference.onnx').read_bytes())
        data[0] ^= 1
        (out/'inference.onnx').write_bytes(bytes(data))
        with self.assertRaisesRegex(ModelError, 'SHA-256'):
            verify_model_files(out, self.pin)


class EvidenceConsistencyTests(unittest.TestCase):
    """固定值必須與 b3b5／b3b4 證據及授權原文一致，不得各自手填。"""

    def test_pin_matches_b3b5_official_check(self):
        check = json.loads((RUNS/'b3b5-official-onnx-rerun-2026-11-20/official-onnx-check.json').read_text(encoding='utf-8'))
        v6 = check['models']['v6']
        pin = load_pin(REAL_PIN)
        self.assertEqual(pin['source']['revision'], v6['commit'])
        self.assertEqual(pin['source']['repo'], v6['repo'])
        self.assertEqual((pin['files']['inference.onnx']['bytes'], pin['files']['inference.onnx']['sha256']),
                         (v6['onnx_bytes'], v6['onnx_sha256']))
        self.assertEqual((pin['files']['inference.yml']['bytes'], pin['files']['inference.yml']['sha256']),
                         (v6['yml_bytes'], v6['yml_sha256']))
        self.assertEqual((pin['keys']['bytes'], pin['keys']['sha256']), (v6['chars_file_bytes'], v6['chars_file_sha256']))
        self.assertEqual(pin['keys']['lines'], v6['yml_character_entries'])
        self.assertEqual(pin['ctc_output_classes'], v6['ctc_output_classes'])
        self.assertEqual(v6['rapidocr_character_len_with_blank_and_space'], v6['ctc_output_classes'])
        self.assertFalse(v6['yml_contains_space_entry'])

    def test_pin_matches_b3b4_lfs_records(self):
        sources = json.loads((RUNS/'b3b4-v6-official-provenance-2026-11-20/sources.json').read_text(encoding='utf-8'))['official_v6_small_onnx']
        pin = load_pin(REAL_PIN)
        self.assertEqual(pin['source']['revision'], sources['commit'])
        self.assertEqual(pin['files']['inference.onnx']['sha256'], sources['lfs_sha256'])
        self.assertEqual(pin['files']['inference.onnx']['bytes'], sources['bytes'])
        yml = next(row for row in sources['other_files'] if row['file'] == 'inference.yml')
        self.assertEqual(pin['files']['inference.yml']['bytes'], yml['bytes'])

    def test_license_copy_matches_evidence_and_pin(self):
        evidence = RUNS/'b3b-ppocr-model-review-2026-11-20/PaddleOCR-v3.7.0-LICENSE.txt'
        pin = load_pin(REAL_PIN)
        copy_bytes = (PACKAGING/'PaddleOCR-LICENSE.txt').read_bytes()
        self.assertEqual(copy_bytes, evidence.read_bytes())
        self.assertEqual((len(copy_bytes), sha(copy_bytes)), (pin['license']['bytes'], pin['license']['sha256']))
        self.assertEqual(sha(copy_bytes), '3840c5c0c61c294264d2dd77b8777be6ddd90121ef4e0e64abcd22edea581d6e')

    def test_model_notice_matches_pin(self):
        note = (PACKAGING/'MODEL-NOTICE.md').read_bytes()
        pin = load_pin(REAL_PIN)
        self.assertEqual((len(note), sha(note)), (pin['note']['bytes'], pin['note']['sha256']))
        text = note.decode('utf-8')
        for phrase in ('待確認', 'Apache-2.0', REVISION):
            self.assertIn(phrase, text)


if __name__ == '__main__':
    unittest.main()
