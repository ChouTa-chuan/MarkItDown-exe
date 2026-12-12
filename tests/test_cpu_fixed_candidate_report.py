"""B3-12f4：固定候選 X 的文字報告驅動程式（scripts/cpu_fixed_candidate_report.py）的拒絕路徑與固定常數。

只測本驅動程式自身的行為：候選與審閱常數、拒絕其他候選、報告必須是新檔、輸入缺失時 fail-closed 且 publish_allowed 為 False。
不在本機重建 bundle，也不替代 hosted 的 CPU／基本包建置（那是 windows-cpu-test-catalog 工作流的責任）。
"""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import contextlib
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
REVIEW_DIR = ROOT / 'docs/development-records/runs/b3-6d3-xp-review-2026-12-12'
X = '69d3a7c4655ebf5bcea5aa8023ff6e4e118023d8'


def _load_driver():
    # 驅動程式以裸名匯入同目錄模組，因此需要把 scripts/ 暫時放進搜尋路徑。
    sys.path.insert(0, str(SCRIPTS))
    try:
        spec = importlib.util.spec_from_file_location('cpu_fixed_candidate_report_probe', SCRIPTS / 'cpu_fixed_candidate_report.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(SCRIPTS))


driver = _load_driver()


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class PinnedConstantsTest(unittest.TestCase):
    def test_candidate_is_x_and_matches_the_reviewed_base_profile_source(self):
        self.assertEqual(driver.CANDIDATE, X)

    def test_pinned_review_hashes_equal_the_files_and_the_committed_manifest(self):
        manifest = json.loads((REVIEW_DIR / 'manifest.json').read_text(encoding='utf-8'))
        listed = {row['path']: row['sha256'] for row in manifest['files']}
        for profile, name in driver.REVIEW_FILES.items():
            with self.subTest(profile=profile):
                self.assertEqual(driver.REVIEW_SHA256[profile], listed[name])
                self.assertEqual(_sha(REVIEW_DIR / name), driver.REVIEW_SHA256[profile])

    def test_reviewed_source_commit_is_x_for_both_profiles(self):
        for name in driver.REVIEW_FILES.values():
            with self.subTest(name=name):
                review = json.loads((REVIEW_DIR / name).read_text(encoding='utf-8'))
                self.assertEqual(review['selection']['source_commit'], X)
                self.assertIs(review['accepted'], True)

    def test_pinned_constants_match_the_base_test_build_source(self):
        # base_test_build 也以裸名匯入同目錄模組，需要同樣暫時放入搜尋路徑。
        sys.path.insert(0, str(SCRIPTS))
        try:
            spec = importlib.util.spec_from_file_location('base_test_build_probe2', SCRIPTS / 'base_test_build.py')
            base = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(base)
        finally:
            sys.path.remove(str(SCRIPTS))
        self.assertEqual(base.SOURCE, driver.CANDIDATE)


class RefusalTest(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = driver.main(argv)
        return code, out.getvalue(), err.getvalue()

    def args(self, tmp, **overrides):
        base = dict(candidate=X, control='a' * 40, retained=str(Path(tmp) / 'retained'),
                    cpu_bundle=str(Path(tmp) / 'cpu'), cpu_provenance=str(Path(tmp) / 'cpu.json'),
                    cpu_package=str(Path(tmp) / 'pkg'), base_bundle=str(Path(tmp) / 'base'),
                    base_provenance=str(Path(tmp) / 'base.json'), report=str(Path(tmp) / 'out' / 'report.txt'))
        base.update(overrides)
        argv = []
        for key, value in base.items():
            argv += ['--' + key.replace('_', '-'), value]
        return argv

    def test_other_candidates_are_refused_and_no_report_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = self.run_main(self.args(tmp, candidate='b17d51bc99f8402f16b99f98bbe3b3370530bc6c'))
            self.assertEqual(code, 2)
            self.assertIn('固定候選 X', err)
            self.assertFalse((Path(tmp) / 'out' / 'report.txt').exists())

    def test_control_must_be_a_full_lowercase_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = self.run_main(self.args(tmp, control='ABC'))
            self.assertEqual(code, 2)
            self.assertIn('40 位', err)

    def test_report_must_be_a_new_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'out' / 'report.txt'
            target.parent.mkdir(parents=True)
            target.write_text('old', encoding='utf-8')
            code, _, err = self.run_main(self.args(tmp))
            self.assertEqual(code, 2)
            self.assertIn('新檔案', err)
            self.assertEqual(target.read_text(encoding='utf-8'), 'old')

    def test_missing_inputs_fail_closed_and_still_write_a_text_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = self.run_main(self.args(tmp))
            self.assertEqual(code, 1)
            report = (Path(tmp) / 'out' / 'report.txt').read_text(encoding='utf-8')
            self.assertEqual(report, out)
            self.assertIn('[未通過]', report)
            self.assertNotIn('全部檢查通過', report)
            self.assertIn('publish_allowed：False', report)
            # observe 只依賴審閱目錄與登記表（兩者都在 repo 內且有效），輸入缺失不影響它；它的結果仍不能代表整體通過。
            self.assertIn('旗標觀測（cpu_test_build.observe）：', report)
            self.assertIn('整體 eligible', report)
            self.assertIn('X 的 cpu ZIP 描述檔未保存', report)


class RenderTest(unittest.TestCase):
    def test_render_lists_every_result_and_the_fixed_limits(self):
        args = type('A', (), {'control': 'b' * 40})()
        results = [('review-base', True, ''), ('bundle-cpu', False, 'E_PATHS 測試')]
        observed = dict(profiles={'base': dict(actual_vector=[False, True, True, False],
                                              expected_vector=[False, True, True, False], eligible=True,
                                              blocked_by_gate={'runtime_sbom_complete': ['x']}),
                                 'cpu': dict(actual_vector=[False, True, True, False],
                                             expected_vector=[False, True, True, False], eligible=True,
                                             blocked_by_gate={})},
                        eligible=True)
        text = driver.render(args, results, observed, dict(zip_members=741, inventory_files=740, zip_sha256='c' * 64))
        self.assertIn('1. [通過]', text)
        self.assertIn('2. [未通過] cpu bundle 重建與 X 完整 inventory 逐項對照：E_PATHS 測試', text)
        self.assertIn('未通過 1 項（bundle-cpu）', text)
        self.assertIn('差 1 個（NOTICE.txt', text)
        self.assertIn('publish_allowed：False', text)
        self.assertIn('阻擋 runtime_sbom_complete', text)

    def test_render_lists_allowed_generated_file_sizes_for_the_next_run(self):
        """12f4b：報告列出允許的生成檔差異與大小，讓下次實跑能判讀大小變化（不設沒有證據的門檻）。"""
        args = type('A', (), {'control': 'b' * 40})()
        observed = dict(profiles={}, eligible=False)
        info = dict(changed_generated=[('MarkItDownOCRWorker.exe', 1000, 1042)])
        text = driver.render(args, [('bundle-cpu', True, '')], observed, info)
        self.assertIn('允許的生成檔差異：MarkItDownOCRWorker.exe（X 1000 bytes，重建 1042 bytes）', text)


if __name__ == '__main__':
    unittest.main()
