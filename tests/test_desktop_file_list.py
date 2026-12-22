"""F8c 桌面介面小項的純邏輯測試（不需要 Qt）。

涵蓋：
- 輸出欄留空時每個檔案存回自己的來源資料夾（file_list.destination_for）。
- 移除列時保留的索引（file_list.remaining_rows）。
- 精準模式摘要在另存圖片且有 OCR 頁時附上提示（conversion.precise_summary）。
- 來源資料夾不可寫入時，輸出路徑失敗訊息清楚、不崩潰（application.Runner 在啟動工作程序前就失敗）。

所有檔案都在暫存資料夾現場建立，不接任何真實文件。
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desktop_app.conversion import OCR_IMAGE_NOTE, precise_summary
from desktop_app.core import Request
from desktop_app.file_list import destination_for, remaining_rows


class DestinationForTests(unittest.TestCase):
    def test_blank_output_saves_next_to_each_source(self):
        # 輸出欄留空（None）：每個檔案各自存回來源資料夾，去掉原副檔名加 .md。
        with tempfile.TemporaryDirectory() as root:
            first = Path(root, "甲", "報告.pdf")
            second = Path(root, "乙", "說明.docx")
            self.assertEqual(destination_for(None, first), Path(root, "甲", "報告.md"))
            self.assertEqual(destination_for(None, second), Path(root, "乙", "說明.md"))

    def test_explicit_directory_keeps_original_behavior(self):
        # 指定輸出資料夾時所有檔案都放進去，與留空前的行為相同。
        with tempfile.TemporaryDirectory() as root:
            out = Path(root, "輸出")
            self.assertEqual(destination_for(out, Path(root, "甲", "a.b.pdf")), out / "a.b.md")
            self.assertEqual(destination_for(out, Path(root, "乙", "報告.txt")), out / "報告.md")

    def test_dotted_name_keeps_inner_dots(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(destination_for(None, Path(root, "a.b.pdf")), Path(root, "a.b.md"))


class RemainingRowsTests(unittest.TestCase):
    def test_removes_selected_rows_and_keeps_order(self):
        self.assertEqual(remaining_rows(4, [0, 2]), [1, 3])

    def test_duplicates_and_out_of_range_are_ignored(self):
        self.assertEqual(remaining_rows(3, [1, 1, 7, -1]), [0, 2])

    def test_empty_removal_keeps_everything(self):
        self.assertEqual(remaining_rows(2, []), [0, 1])

    def test_empty_list_stays_empty(self):
        self.assertEqual(remaining_rows(0, [0]), [])


class PreciseSummaryTests(unittest.TestCase):
    # 只用 route 與 warnings 兩個欄位，與 pdf_pipeline 產生的 report 結構一致。
    native = {"route": "native", "warnings": []}
    ocr = {"route": "ocr", "warnings": ["OCR 結果需核對；圖表、公式與原始版面尚未完整還原。"]}

    def test_summary_text_without_images_is_unchanged(self):
        summary = precise_summary([self.native, self.ocr], save_images=False)
        self.assertEqual(summary, "逐頁分析 2 頁，OCR 1 頁，品質提醒 1 項。")
        self.assertNotIn(OCR_IMAGE_NOTE, summary)

    def test_images_on_with_ocr_page_appends_note(self):
        summary = precise_summary([self.native, self.ocr], save_images=True)
        self.assertTrue(summary.startswith("逐頁分析 2 頁，OCR 1 頁，品質提醒 1 項。"))
        self.assertTrue(summary.endswith(OCR_IMAGE_NOTE))
        # 用字與快速模式的掃描檔警告一致：「若為掃描檔請…」。
        self.assertIn("若為掃描檔請", OCR_IMAGE_NOTE)

    def test_images_on_without_ocr_page_has_no_note(self):
        # 全部是原生文字頁時，OCR 頁不存在，不需要提示。
        summary = precise_summary([self.native, self.native], save_images=True)
        self.assertEqual(summary, "逐頁分析 2 頁，OCR 0 頁，品質提醒 0 項。")

    def test_empty_document_has_no_note(self):
        self.assertEqual(precise_summary([], save_images=True), "逐頁分析 0 頁，OCR 0 頁，品質提醒 0 項。")


class ReadOnlySourceFolderTests(unittest.TestCase):
    """來源資料夾不可寫入（預設輸出位置）時，應在啟動工作程序前清楚失敗。"""

    def test_unwritable_default_folder_fails_with_clear_message(self):
        from desktop_app.application import Runner
        from desktop_app.settings import Settings
        with tempfile.TemporaryDirectory() as root:
            source = Path(root, "來源.txt")
            source.write_text("內容", encoding="utf-8")
            request = Request(source, destination_for(None, source), auto_number=True)
            # 以 os.access 模擬唯讀資料夾；analyze 在啟動工作程序前就檢查，因此不需要真的寫入保護。
            with patch("desktop_app.conversion.os.access", return_value=False):
                outcome = Runner(Settings().policy()).run(request)
            self.assertEqual(outcome.state.value, "failed")
            self.assertIn("輸出資料夾不可寫入", outcome.message)
            self.assertIn(root, outcome.message)
            # 失敗時不得留下任何輸出。
            self.assertFalse(Path(root, "來源.md").exists())


if __name__ == "__main__":
    unittest.main()
