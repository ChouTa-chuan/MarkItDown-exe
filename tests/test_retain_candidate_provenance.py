"""B3-9b2a：候選 provenance 子集的保存、分片與離線還原；全部為合成檔案，不代表 Windows 實證。

真實 X 的 hosted artifact 只用於結構檢查（讀取庫內審閱），不需要真實 provenance。
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import candidate_review as review_module
import retain_candidate_provenance as subject

SOURCE = '69d3a7c4655ebf5bcea5aa8023ff6e4e118023d8'
REVIEW_DIR = ROOT/'docs/development-records/runs/b3-6d3-xp-review-2026-12-12'


def sha_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def synthetic_inventory(count=300):
    """每列都有獨特 sha，使 gzip+base64 後的分片數足以跨越多片，驗證分片邏輯。"""
    files = []
    for i in range(count):
        files.append(dict(path=f'_internal/synthetic/module-{i:04d}.dll', bytes=1000 + i,
                          sha256=sha_bytes(f'file-{i}'.encode()), role='native-binary',
                          owners=[dict(name='demo', version='1', evidence='analysis-source')],
                          notice_paths=[], review_reasons=['source-owner-unresolved'] if i % 4 == 0 else []))
    return dict(files=files, summary=dict(files=count, bytes=sum(r['bytes'] for r in files), unresolved_files=count // 4,
                                          runtime_sbom_complete=False, redistribution_approved=False, release_ready=False))


def synthetic_pure_modules(count=120):
    return [dict(name=f'pkg.mod{i}', origin='stdlib' if i % 2 else 'distribution') for i in range(count)]


class Fixture(unittest.TestCase):
    """建立合成 provenance 與對應審閱；所有雜湊都由 candidate_review 的 canonical 計算。"""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.profile = 'base'
        self.inventory = synthetic_inventory()
        self.pure = synthetic_pure_modules()
        self.report = dict(profile=self.profile, source_commit=SOURCE, source_version='0.19.1', accepted=True,
                           host_platform='win32', inventory_reverified=True, redistribution_approved=False,
                           release_ready=False, candidate_inventory=self.inventory,
                           python_archives=dict(base_library=dict(path='_internal/base_library.zip'),
                                                pure_modules=self.pure, summary=dict(unknown_modules=0)))
        self.provenance = self.root/'bundle-provenance.json'
        self.provenance.write_bytes(json.dumps(self.report, ensure_ascii=False, indent=2).encode('utf-8'))
        self.review_path = self.root/'review.json'
        self.write_review()
        self.output = self.root/'out'
        self.output.mkdir()

    def write_review(self, **overrides):
        base = dict(check='candidate-source-review', schema_version=1, profile=self.profile, accepted=True,
                    selection=dict(source_commit=SOURCE), candidate=dict(file='x.exe'),
                    provenance_report_sha256=sha_bytes(self.provenance.read_bytes()),
                    inventory_sha256=hashlib.sha256(review_module.canonical(self.inventory)).hexdigest(),
                    pure_modules_sha256=hashlib.sha256(review_module.canonical(self.pure)).hexdigest(),
                    runtime_sbom_complete=False, redistribution_approved=False, release_ready=False,
                    complete_candidate_inventory_embedded=False)
        base.update(overrides)
        self.review_path.write_text(json.dumps(base), encoding='utf-8')
        return base

    def build(self, profile=None, expected=SOURCE):
        return subject.build(profile or self.profile, self.provenance, self.review_path, expected, self.output)

    def record(self, profile=None):
        return json.loads((self.output/f'retained-{profile or self.profile}-subsets.json').read_text(encoding='utf-8'))


class RetainTests(Fixture):
    def test_positive_build_and_offline_restore(self):
        summary = self.build()
        self.assertEqual(summary['profile'], 'base')
        self.assertGreater(summary['parts'], 1)
        restored = subject.restore_file(self.output/'retained-base-subsets.json', self.review_path, 'base', SOURCE)
        self.assertEqual(restored['candidate_inventory'], self.inventory)
        self.assertEqual(restored['pure_modules'], self.pure)
        self.assertEqual(restored['source_commit'], SOURCE)

    def test_restore_accepts_subset_larger_than_eight_mebibytes(self):
        # 回歸：真實 cpu 子集超過 8 MiB，舊上限使離線還原失敗（hosted 第一次 dispatch 實際發生）。
        big = dict(check=subject.CHECK, schema_version=subject.SCHEMA_VERSION, profile='cpu',
                   source_commit=SOURCE, blob='x' * (9 * 1024 * 1024))
        restored = subject.decode_parts(subject.encode_parts(big), 'cpu', SOURCE)
        self.assertEqual(len(restored['blob']), 9 * 1024 * 1024)

    def test_hashes_use_the_same_canonical_as_the_review(self):
        # 重算方法必須與 candidate_review 完全一致；這裡不自創序列化。
        self.assertIs(subject.canonical, review_module.canonical)
        self.build()
        review = json.loads(self.review_path.read_text(encoding='utf-8'))
        restored = subject.restore_file(self.output/'retained-base-subsets.json', self.review_path, 'base', SOURCE)
        self.assertEqual(hashlib.sha256(review_module.canonical(restored['candidate_inventory'])).hexdigest(),
                         review['inventory_sha256'])
        self.assertEqual(hashlib.sha256(review_module.canonical(restored['pure_modules'])).hexdigest(),
                         review['pure_modules_sha256'])

    def test_cpu_profile_is_accepted_with_its_own_review(self):
        self.profile = 'cpu'
        self.report['profile'] = 'cpu'
        self.provenance.write_bytes(json.dumps(self.report).encode('utf-8'))
        self.write_review()
        self.build(profile='cpu')
        self.assertTrue((self.output/'retained-cpu-subsets.json').is_file())

    def test_rejects_provenance_file_sha_mismatch(self):
        self.write_review(provenance_report_sha256='0' * 64)
        with self.assertRaisesRegex(ValueError, '^' + subject.E_PROV_SHA + '$'):
            self.build()

    def test_rejects_profile_mismatch_in_review(self):
        self.write_review(profile='cpu')
        with self.assertRaisesRegex(ValueError, '^' + subject.E_REVIEW + '$'):
            self.build()

    def test_rejects_profile_mismatch_in_provenance(self):
        self.report['profile'] = 'cpu'
        self.provenance.write_bytes(json.dumps(self.report).encode('utf-8'))
        self.write_review()
        with self.assertRaisesRegex(ValueError, '^' + subject.E_PROV_IDENTITY + '$'):
            self.build()

    def test_rejects_source_commit_other_than_expected(self):
        other = 'a' * 40
        with self.assertRaisesRegex(ValueError, '^' + subject.E_REVIEW + '$'):
            self.build(expected=other)

    def test_rejects_review_source_that_is_not_the_selected_commit(self):
        self.write_review(selection=dict(source_commit='b' * 40))
        with self.assertRaisesRegex(ValueError, '^' + subject.E_REVIEW + '$'):
            self.build()

    def test_rejects_provenance_source_commit_mismatch(self):
        self.report['source_commit'] = 'c' * 40
        self.provenance.write_bytes(json.dumps(self.report).encode('utf-8'))
        self.write_review()
        with self.assertRaisesRegex(ValueError, '^' + subject.E_PROV_IDENTITY + '$'):
            self.build()

    def test_rejects_short_or_uppercase_source_commit(self):
        for bad in (SOURCE[:39], SOURCE.upper(), SOURCE + '0', ''):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, '^' + subject.E_SOURCE + '$'):
                    subject.check_source(bad)

    def test_rejects_inventory_hash_mismatch(self):
        self.write_review(inventory_sha256='1' * 64)
        with self.assertRaisesRegex(ValueError, '^' + subject.E_INVENTORY + '$'):
            self.build()

    def test_rejects_pure_modules_hash_mismatch(self):
        self.write_review(pure_modules_sha256='2' * 64)
        with self.assertRaisesRegex(ValueError, '^' + subject.E_PURE + '$'):
            self.build()

    def test_rejects_product_approval_in_provenance(self):
        self.report['redistribution_approved'] = True
        self.provenance.write_bytes(json.dumps(self.report).encode('utf-8'))
        self.write_review()
        with self.assertRaisesRegex(ValueError, '^' + subject.E_PROV_FLAGS + '$'):
            self.build()

    def test_rejects_review_that_grants_approval(self):
        self.write_review(release_ready=True)
        with self.assertRaisesRegex(ValueError, '^' + subject.E_REVIEW + '$'):
            self.build()

    def test_rejects_overwriting_existing_output(self):
        self.build()
        with self.assertRaisesRegex(ValueError, '^' + subject.E_OUTPUT + '$'):
            self.build()


class PartTests(Fixture):
    def parts(self):
        self.build()
        return self.record()['parts']

    def test_parts_are_bounded_and_identify_the_subset(self):
        parts = self.parts()
        self.assertTrue(all(len(p['data']) <= subject.PART_SIZE for p in parts))
        self.assertEqual(sorted(p['part'] for p in parts), list(range(1, len(parts) + 1)))
        self.assertTrue(all(p['parts'] == len(parts) for p in parts))
        for line in subject.notice_lines(parts, 0):
            self.assertLessEqual(len(line.encode('utf-8')), subject.ANNOTATION_LIMIT)

    def test_notice_pages_cover_every_part_without_truncation(self):
        parts = self.parts()
        pages = (len(parts) + subject.NOTICES_PER_STEP - 1) // subject.NOTICES_PER_STEP
        lines = [line for page in range(pages) for line in subject.notice_lines(parts, page)]
        self.assertEqual(len(lines), len(parts))
        self.assertTrue(all(line.startswith('::notice title=Retained candidate provenance::') for line in lines))
        self.assertEqual(subject.notice_lines(parts, pages), [])

    def test_decode_rejects_missing_part(self):
        parts = self.parts()
        with self.assertRaisesRegex(ValueError, '^' + subject.E_PARTS + '$'):
            subject.decode_parts(parts[1:], 'base', SOURCE)

    def test_decode_rejects_duplicate_part(self):
        parts = self.parts()
        dup = list(parts) + [dict(parts[0])]
        for p in dup:
            p['parts'] = len(dup)
        with self.assertRaisesRegex(ValueError, '^' + subject.E_PARTS + '$'):
            subject.decode_parts(dup, 'base', SOURCE)

    def test_decode_rejects_inconsistent_declared_count(self):
        parts = self.parts()
        parts[0] = dict(parts[0], parts=len(parts) + 1)
        with self.assertRaisesRegex(ValueError, '^' + subject.E_PARTS + '$'):
            subject.decode_parts(parts, 'base', SOURCE)

    def test_decode_rejects_tampered_data(self):
        parts = self.parts()
        damaged = [dict(p) for p in parts]
        # 換成另一段合法 base64 字元但不是同一份 gzip，應在雜湊或解壓階段被拒絕。
        damaged[0]['data'] = 'A' * len(parts[0]['data'])
        with self.assertRaisesRegex(ValueError, '^' + subject.E_PART_HASH + '$'):
            subject.decode_parts(damaged, 'base', SOURCE)

    def test_decode_rejects_wrong_sha_declared(self):
        parts = self.parts()
        wrong = [dict(p, sha256='3' * 64) for p in parts]
        with self.assertRaisesRegex(ValueError, '^' + subject.E_PART_HASH + '$'):
            subject.decode_parts(wrong, 'base', SOURCE)

    def test_decode_rejects_profile_or_source_mismatch(self):
        parts = self.parts()
        with self.assertRaisesRegex(ValueError, '^' + subject.E_RESTORE_IDENTITY + '$'):
            subject.decode_parts(parts, 'cpu', SOURCE)
        with self.assertRaisesRegex(ValueError, '^' + subject.E_RESTORE_IDENTITY + '$'):
            subject.decode_parts(parts, 'base', 'd' * 40)

    def test_decode_rejects_empty_input(self):
        with self.assertRaisesRegex(ValueError, '^' + subject.E_PARTS + '$'):
            subject.decode_parts([], 'base', SOURCE)

    def test_restore_rejects_review_that_no_longer_matches(self):
        self.build()
        self.write_review(inventory_sha256='4' * 64)
        with self.assertRaisesRegex(ValueError, '^' + subject.E_INVENTORY + '$'):
            subject.restore_file(self.output/'retained-base-subsets.json', self.review_path, 'base', SOURCE)


class CliTests(Fixture):
    def test_annotations_are_off_by_default_even_on_actions(self):
        import io
        from contextlib import redirect_stdout
        out = io.StringIO()
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'true'}), redirect_stdout(out):
            subject.main(['--profile', 'base', '--provenance', str(self.provenance), '--review', str(self.review_path),
                          '--expected-source', SOURCE, '--output-dir', str(self.output)])
        self.assertNotIn('::notice', out.getvalue())
        self.assertIn('retained-candidate-provenance-summary', out.getvalue())

    def test_annotate_flag_prints_only_requested_page(self):
        import io
        from contextlib import redirect_stdout
        out = io.StringIO()
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'true'}), redirect_stdout(out):
            subject.main(['--profile', 'base', '--provenance', str(self.provenance), '--review', str(self.review_path),
                          '--expected-source', SOURCE, '--output-dir', str(self.output), '--annotate'])
        notices = [line for line in out.getvalue().splitlines() if line.startswith('::notice')]
        self.assertEqual(len(notices), min(subject.NOTICES_PER_STEP, len(self.record()['parts'])))

    def test_restore_cli_round_trip(self):
        self.build()
        import io
        from contextlib import redirect_stdout
        out = io.StringIO()
        with redirect_stdout(out):
            code = subject.main(['--profile', 'base', '--review', str(self.review_path), '--expected-source', SOURCE,
                                 '--restore', str(self.output/'retained-base-subsets.json')])
        self.assertEqual(code, 0)
        self.assertIn('"inventory_entries": 300', out.getvalue())


class RealReviewStructureTests(unittest.TestCase):
    """讀取庫內真實 X 審閱，確認欄位名稱與本腳本的讀取端一致；不需要真實 provenance。"""

    def test_base_and_cpu_reviews_are_accepted_for_x(self):
        for profile in ('base', 'cpu'):
            with self.subTest(profile=profile):
                review = subject.load_review(REVIEW_DIR/f'{profile}-source-review.json', profile, SOURCE)
                self.assertEqual(review['selection']['source_commit'], SOURCE)
                self.assertIs(review['accepted'], True)
                for key in ('provenance_report_sha256', 'inventory_sha256', 'pure_modules_sha256'):
                    self.assertRegex(review[key], '^[0-9a-f]{64}$')

    def test_real_review_rejects_other_profile_or_source(self):
        with self.assertRaisesRegex(ValueError, '^' + subject.E_REVIEW + '$'):
            subject.load_review(REVIEW_DIR/'base-source-review.json', 'cpu', SOURCE)
        with self.assertRaisesRegex(ValueError, '^' + subject.E_REVIEW + '$'):
            subject.load_review(REVIEW_DIR/'base-source-review.json', 'base', 'e' * 40)


if __name__ == '__main__':
    unittest.main()
