"""混合回歸 driver 的接受條件；使用合成結果，不遞迴執行整個測試集。

B3-6b：預期失敗必須是空清單。以前唯一允許的 ONNX 繁中預期失敗已移除，任何預期失敗都不再被接受。
"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.suite import _ErrorHolder

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import run_mixed_regression as subject


def Sample():
    """回傳合成的 TestCase 實例；類別定義在函式內，避免被 discovery 當成真正的測試。"""
    class Synthetic(unittest.TestCase):
        def runTest(self):
            pass
    return Synthetic()


def expected_failure():
    """合成一個預期失敗；即使名稱像舊的 ONNX 缺口，也必須被拒絕。"""
    case = Sample()
    case.id = lambda: 'test_onnx_ocr.OnnxIntegrationTests.test_traditional_chinese_quality_known_gap'
    return case


def result(run, expected=False, **parts):
    value = unittest.TestResult()
    value.testsRun = run
    if expected:
        value.expectedFailures.append((expected_failure(), 'trace'))
    for name, items in parts.items():
        getattr(value, name).extend(items)
    return value


class SummaryTests(unittest.TestCase):
    def test_exact_count_without_expected_failures_is_accepted(self):
        summary = subject.summarize(result(5), 5)
        self.assertTrue(summary['accepted'])
        self.assertEqual((summary['run'], summary['passed']), (5, 5))

    def test_count_skip_and_any_expected_failure_are_rejected(self):
        self.assertFalse(subject.summarize(result(4), 5)['accepted'])
        self.assertFalse(subject.summarize(result(5, skipped=[(Sample(), 'no tool')]), 5)['accepted'])
        self.assertFalse(subject.summarize(result(5, expected=True), 5)['accepted'])
        self.assertFalse(subject.summarize(result(5, unexpectedSuccesses=[Sample()]), 5)['accepted'])

    def test_former_known_gap_is_no_longer_allowed_as_expected_failure(self):
        summary = subject.summarize(result(5, expected=True), 5)
        self.assertEqual(summary['expected_failures'], [expected_failure().id()])
        self.assertFalse(summary['accepted'])

    def test_load_errors_are_reported_separately_and_never_counted_as_passed(self):
        summary = subject.summarize(result(5, errors=[(_ErrorHolder('setUpClass (x.Y)'), 'trace'),
                                                      (Sample(), 'trace')]), 5)
        self.assertFalse(summary['accepted'])
        self.assertEqual(summary['load_errors'], ['setUpClass (x.Y)'])
        self.assertEqual(len(summary['errors']), 1)
        # 5 個執行中只有 1 個方法錯誤；載入錯誤不扣減也不計為通過，因此 passed 為 4。
        self.assertEqual(summary['passed'], 4)

    def test_cli_refuses_existing_output_before_running_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'result.json'
            output.write_text('kept')
            done = subprocess.run([sys.executable, subject.__file__, '--expected-count', '1', '--output', str(output)],
                                  capture_output=True, timeout=60)
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual(output.read_text(), 'kept')


if __name__ == '__main__':
    unittest.main()
