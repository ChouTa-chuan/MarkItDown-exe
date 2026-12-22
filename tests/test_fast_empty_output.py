"""快速模式空輸出偵測（F8a）測試。

快速模式不做 OCR，掃描檔或純影像 PDF 抽不出文字。規格：
- 無文字且沒有另存圖片：標失敗、不產生任何輸出（沒有 .md、.conversion-* 暫存、_images 資料夾），訊息建議改用精準模式。
- 無文字但有另存圖片：標完成，摘要警告「只另存了 N 張圖片」，輸出只剩圖片連結。
- 取消優先：圖片階段被取消時仍拋 Cancelled，不改拋新例外。
- 非 PDF 與有文字的 PDF 行為不變。

全部用 reportlab 與 Pillow 現場合成檔案，不入庫、不接任何真實文件。
快速路徑的整體流程走 application.Runner（真的啟動工作程序），與桌面版相同的狀態與訊息來源。
"""
import functools
import importlib.util
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desktop_app import cli
from desktop_app.application import Runner
from desktop_app.conversion import NoTextExtracted, _markdown_has_text, convert_document
from desktop_app.core import Cancelled, Quality, Request, State
from desktop_app.resources import MIB, Policy, Snapshot

from test_pdf_images import BASELINE_FAST_SHA256, build_baseline_fixture, sha256_of, write_pdf  # noqa: E402

HAS_STACK = all(importlib.util.find_spec(name) for name in ("pdfplumber", "pypdfium2", "reportlab", "PIL"))
# 失敗訊息必須讓使用者知道改用精準模式；警告摘要同樣要提到精準模式。
PRECISE_HINT = "精準"
WARNING_HEAD = "快速模式沒有取得任何文字"


def roomy():
    """固定的充裕快照，避免測試依賴本機當下的記憶體狀態（與 test_output_commit 相同做法）。"""
    return Snapshot(8192*MIB, 4096*MIB, 100*MIB)


def fast_runner():
    return Runner(Policy(budget=1024*MIB, reserve=0), read_snapshot=roomy, poll_seconds=0.01, max_resource_wait=1)


def write_scanned_pdf(folder, name):
    """一頁只有一張整頁圖片、沒有任何文字層：模擬掃描檔。圖片用漸層避免被當成單一色塊略過。"""
    from PIL import Image
    picture = folder / f"{name}-scan.png"
    Image.linear_gradient("L").resize((400, 400)).convert("RGB").save(picture)
    return write_pdf(folder / f"{name}.pdf", [lambda c: c.drawImage(str(picture), 0, 0, 595, 842)])


def write_blank_pdf(folder, name):
    """一頁空白，沒有文字也沒有圖片。"""
    return write_pdf(folder / f"{name}.pdf", [lambda c: None])


@unittest.skipUnless(HAS_STACK, "需要 pdfplumber、pypdfium2、reportlab 與 Pillow")
class FastEmptyOutputTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.out = self.root / "out"
        self.out.mkdir()

    def listing(self):
        """輸出資料夾的所有項目（含暫存與圖片資料夾）；失敗時必須為空。"""
        return sorted(os.listdir(self.out))

    def test_scanned_pdf_without_saved_images_fails_and_leaves_no_output(self):
        source = write_scanned_pdf(self.root, "scan")
        outcome = fast_runner().run(Request(source, self.out / "掃描.md", quality=Quality.FAST, save_images=False))
        self.assertEqual(outcome.state, State.FAILED, outcome.message)
        self.assertIn(PRECISE_HINT, outcome.message)
        self.assertIn("NoTextExtracted", outcome.message)
        self.assertIsNone(outcome.output_path)
        self.assertEqual(self.listing(), [])

    def test_scanned_pdf_with_saved_image_completes_with_warning_and_only_image_link(self):
        source = write_scanned_pdf(self.root, "scan")
        outcome = fast_runner().run(Request(source, self.out / "掃描.md", quality=Quality.FAST, save_images=True))
        self.assertEqual(outcome.state, State.COMPLETED, outcome.message)
        self.assertIn(WARNING_HEAD, outcome.message)
        self.assertIn("1 張圖片", outcome.message)
        self.assertIn(PRECISE_HINT, outcome.message)
        text = outcome.output_path.read_text(encoding="utf-8")
        # 輸出只剩圖片連結（與 F4 的連結格式一致），沒有文字。
        self.assertIn("![img-0001](<掃描_images/img-0001.png>)", text)
        self.assertFalse(_markdown_has_text(text))
        self.assertEqual(sorted(os.listdir(self.out / "掃描_images")), ["img-0001.png"])
        self.assertEqual(sorted(os.listdir(self.out)), ["掃描.md", "掃描_images"])

    def test_blank_pdf_without_saved_images_fails_like_a_scanned_one(self):
        source = write_blank_pdf(self.root, "blank")
        outcome = fast_runner().run(Request(source, self.out / "空白.md", quality=Quality.FAST, save_images=False))
        self.assertEqual(outcome.state, State.FAILED, outcome.message)
        self.assertIn(PRECISE_HINT, outcome.message)
        self.assertEqual(self.listing(), [])

    def test_blank_pdf_with_save_images_on_still_fails_because_no_image_was_saved(self):
        source = write_blank_pdf(self.root, "blank")
        outcome = fast_runner().run(Request(source, self.out / "空白.md", quality=Quality.FAST, save_images=True))
        self.assertEqual(outcome.state, State.FAILED, outcome.message)
        self.assertIn(PRECISE_HINT, outcome.message)
        self.assertEqual(self.listing(), [])

    def test_text_pdf_fast_output_is_byte_identical_and_has_no_warning(self):
        source = build_baseline_fixture(self.root / "fixture.pdf")
        destination = self.out / "快速.md"
        summary = convert_document(Request(source, destination, quality=Quality.FAST, save_images=False),
                                   lambda: None)
        self.assertIsNone(summary)
        self.assertEqual(sha256_of(destination), BASELINE_FAST_SHA256)
        self.assertEqual(self.listing(), ["快速.md"])

    def test_cancel_wins_at_every_checkpoint_on_an_image_only_pdf(self):
        # 先數出完整轉換經過的檢查點，再逐一在該點取消；每一次都必須是 Cancelled，不能是空輸出例外。
        source = write_scanned_pdf(self.root, "cancel")
        calls = 0

        def count():
            nonlocal calls
            calls += 1

        convert_document(Request(source, self.out / "基準.md", quality=Quality.FAST, save_images=True), count)
        total = calls
        self.assertGreater(total, 3)
        for stop in range(1, total + 1):
            seen = 0

            def checkpoint(stop=stop):
                nonlocal seen
                seen += 1
                if seen == stop:
                    raise Cancelled()

            name = f"取消{stop}.md"
            with self.assertRaises(Cancelled):
                convert_document(Request(source, self.out / name, quality=Quality.FAST, save_images=True), checkpoint)
            # 基準那一次的成功輸出（含圖片資料夾）保留；取消的每一次都不能再多出任何項目。
            self.assertEqual(self.listing(), ["基準.md", "基準_images"], f"取消點 {stop} 留下了輸出或暫存")

    def test_cli_fast_scanned_pdf_exits_one_and_prints_the_failure(self):
        source = write_scanned_pdf(self.root, "cli")
        stdout = io.StringIO()
        runner = functools.partial(Runner, read_snapshot=roomy, poll_seconds=0.01)
        with patch("sys.argv", ["cli", str(source), str(self.out / "結果.md"), "--quality", "fast"]), \
             patch("desktop_app.cli.Runner", runner), patch("sys.stdout", stdout):
            code = cli.main()
        self.assertEqual(code, 1)
        printed = stdout.getvalue()
        self.assertIn("failed: NoTextExtracted", printed)
        self.assertIn(PRECISE_HINT, printed)
        self.assertEqual(self.listing(), [])

    def test_empty_text_file_in_fast_mode_still_writes_its_output_without_warning(self):
        source = self.root / "empty.txt"
        source.write_text("", encoding="utf-8")
        destination = self.out / "空.md"
        # 非 PDF 不做空輸出判定：照舊寫出（0 位元組），不拋例外，也不附警告。
        self.assertIsNone(convert_document(Request(source, destination, quality=Quality.FAST, save_images=False),
                                           lambda: None))
        self.assertEqual(destination.read_bytes(), b"")
        self.assertEqual(self.listing(), ["空.md"])

    @unittest.skipUnless(importlib.util.find_spec("mammoth") and importlib.util.find_spec("docx"),
                         "需要 python-docx 與 mammoth（markitdown[docx]）")
    def test_empty_docx_in_fast_mode_still_writes_its_output_without_error(self):
        import docx
        source = self.root / "empty.docx"
        docx.Document().save(str(source))
        destination = self.out / "空.md"
        # 與空文字檔相同：非 PDF 照舊寫出，不因為沒有文字而失敗。
        self.assertIsNone(convert_document(Request(source, destination, quality=Quality.FAST, save_images=False),
                                           lambda: None))
        self.assertTrue(destination.is_file())
        self.assertEqual(self.listing(), ["空.md"])

    def test_markdown_text_detection_ignores_only_links_notes_and_blank_lines(self):
        self.assertFalse(_markdown_has_text(""))
        self.assertFalse(_markdown_has_text("\f\n   \n\f"))
        self.assertFalse(_markdown_has_text("![img-0001](<報告_images/img-0001.png>)\n\n> 註：第 1 頁：x\n\n"))
        self.assertFalse(_markdown_has_text("\f![img-0001](<a_images/img-0001.png>)\f"))
        self.assertTrue(_markdown_has_text("![img-0001](<a_images/img-0001.png>)\n\n正文"))
        self.assertTrue(_markdown_has_text("> 註：第 1 頁：x\n\n第一句"))

    def test_no_text_extracted_is_a_runtime_error_not_a_cancellation(self):
        # 取消必須走 Cancelled 分支（工作程序回報 cancelled），空輸出則是 failed；兩者不能混淆。
        self.assertTrue(issubclass(NoTextExtracted, RuntimeError))
        self.assertFalse(issubclass(NoTextExtracted, Cancelled))
