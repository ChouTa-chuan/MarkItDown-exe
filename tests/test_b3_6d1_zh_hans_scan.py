"""B3-6d1：公開簡中掃描評估腳本的計分、拒絕條件，以及證據目錄的格式檢查。

全部使用自製的小型資料或暫存檔，不連網、不需要模型；真實結果只在證據 JSON 中檢查一致性。
"""
from pathlib import Path
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT/'docs/development-records/runs/b3-6d1-public-zh-hans-scan-2026-12-12'
sys.path.insert(0, str(EVIDENCE))
import evaluate_zh_hans_scan as evaluation

FORBIDDEN_SUFFIXES = {'.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp', '.pdf', '.webp'}
MAX_EVIDENCE_BYTES = 1024*1024


class ScoringTests(unittest.TestCase):
    def test_punctuation_is_counted_only_in_punct_edits(self):
        scored = evaluation.score_pair('你好，世界。', '你好世界')
        self.assertEqual(scored['ref_chars'], 4)
        self.assertEqual(scored['edits'], 0)
        self.assertEqual(scored['edits_with_punct'], 2)
        self.assertEqual(scored['punct_edits'], 2)

    def test_fullwidth_and_halfwidth_punctuation_difference_is_listed_separately(self):
        scored = evaluation.score_pair('(ab)', '（ab）')
        self.assertEqual(scored['edits'], 0)
        self.assertEqual(scored['punct_edits'], 2)

    def test_whitespace_is_ignored_by_normalization(self):
        self.assertEqual(evaluation.score_pair('全 形', '全形')['edits_with_punct'], 0)

    def test_multiset_error_ignores_order(self):
        self.assertEqual(evaluation.multiset_error('abc', 'cba')['errors'], 0)
        scored = evaluation.multiset_error('abc', 'abd')
        self.assertEqual((scored['missed'], scored['extra'], scored['errors']), (1, 1, 2))

    def test_latex_answer_is_converted_to_plain_text(self):
        source = r'\begin{tabular}{ll} 1. 白酒 & \(20 \%\) 加 0.5 元 \\ \multicolumn{1}{c|}{项目} & \section*{第一章} \\ \hline'
        text = evaluation.latex_to_text(source)
        self.assertIn('20 %', text)
        self.assertIn('项目', text)
        self.assertIn('第一章', text)
        self.assertNotIn('\\', text)
        self.assertNotIn('{', text)


class RefusalTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_input_hash_mismatch_is_refused(self):
        path = self.root/'sample.bin'
        path.write_bytes(b'abc')
        actual, size = evaluation.sha256_file(path)
        self.assertEqual(evaluation.check_file(path, actual, size), actual)
        with self.assertRaises(ValueError):
            evaluation.check_file(path, '0'*64)
        with self.assertRaises(ValueError):
            evaluation.check_file(path, actual, size+1)

    def test_page_or_box_count_mismatch_is_refused(self):
        documents = [dict(document=[{}, {}]) for _ in range(49)]
        with self.assertRaises(ValueError):
            evaluation.check_pages(documents, 50, 98)
        documents = [dict(document=[{}]) for _ in range(50)]
        with self.assertRaises(ValueError):
            evaluation.check_pages(documents, 50, 3629)

    def test_tsv_row_count_mismatch_is_refused(self):
        path = self.root/'sample.tsv'
        header = '\t'.join(['index', 'image', 'image_name', 'question', 'answer', 'category', 'l2-category', 'split'])
        row = '\t'.join(['0', 'AA==', 'a.jpg', 'q', 'answer', 'c', 'l', 's'])
        path.write_text(header+'\n'+row+'\n'+row+'\n', encoding='utf-8')
        self.assertEqual(len(evaluation.read_tsv(path, 2)), 2)
        with self.assertRaises(ValueError):
            evaluation.read_tsv(path, 3)

    def test_model_hash_mismatch_is_refused(self):
        onnx = self.root/'inference.onnx'
        keys = self.root/'keys.txt'
        onnx.write_bytes(b'not the pinned model')
        keys.write_bytes(b'not the pinned keys')
        with self.assertRaises(ValueError):
            evaluation.check_models(onnx, keys)


class EvidenceTests(unittest.TestCase):
    def test_evidence_folder_has_no_images_pdfs_or_large_files(self):
        offenders = []
        for path in EVIDENCE.rglob('*'):
            if not path.is_file():
                continue
            if path.suffix.lower() in FORBIDDEN_SUFFIXES or path.stat().st_size > MAX_EVIDENCE_BYTES:
                offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [])

    def test_results_summary_is_consistent_with_per_page_rows(self):
        results = json.loads((EVIDENCE/'results.json').read_text(encoding='utf-8'))
        primary = results['primary']
        pages = primary['per_page']
        self.assertEqual(primary['pages'], len(pages))
        self.assertEqual(primary['totals']['v6_edits'], sum(p['v6_edits'] for p in pages))
        expected = [p['page_id'] for p in pages if p['v6_edits'] > p['v4_edits']]
        self.assertEqual([row['page_id'] for row in primary['strict_failures']], expected)
        self.assertEqual(primary['strict_failure_count'], len(expected))

    def test_manifest_file_hashes_match_evidence_files(self):
        import hashlib
        manifest = json.loads((EVIDENCE/'manifest.json').read_text(encoding='utf-8'))
        for name, digest in manifest['files'].items():
            data = (EVIDENCE/name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest, name)


if __name__ == '__main__':
    unittest.main()
