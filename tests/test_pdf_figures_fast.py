"""PDF 快速模式的向量圖表裁切（F5b）測試。

全部用 reportlab 與 Pillow 現場產生合成 PDF（不入庫、不接任何真實文件）。
涵蓋：快速模式裁切的基本行為與特徵色、連結在該頁文字之後並依視覺頂端排序、多頁逐頁附加、
表格／底線／頁首線不裁切、內嵌圖被裁切涵蓋時不重複存、無頁界時附文末並加註、Rotate 90 頁、
取消（一次性與持續，逐個 checkpoint）、偵測與內嵌圖錯誤整份丟棄、單一區域渲染失敗只略過該區域、
文件層級預算、同環境重跑一致、關閉裁切時與 F4 基準逐位元組相同。
"""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desktop_app import image_assets, pdf_images
from desktop_app.pdf_figures import NOTE_DOCUMENT_LIMIT, FigureBudget
from desktop_app.conversion import convert_document
from desktop_app.core import Cancelled, Quality, Request

from test_pdf_figures import BLUE, RED, bar_chart, feature_pixels, pie_chart, sha256_of  # noqa: E402
from test_pdf_images import BASELINE_FAST_SHA256, build_baseline_fixture  # noqa: E402

HAS_STACK = all(importlib.util.find_spec(name) for name in ("pdfplumber", "pypdfium2", "reportlab", "PIL"))

# 圓餅圖的綠色（0.1, 0.7, 0.2），與 test_pdf_figures 的繪製一致。
GREEN = (26, 179, 51)
CROP_NOTE = "已裁切 {count} 個向量圖表區域（含其中文字），正文仍保留原文字，請對照原頁。"
BODY_BEFORE = "Body paragraph text above the figure."
BODY_AFTER = "Closing body paragraph after the figure."


def write_pages(path, pages, *, rotation=0):
    """每個 page 是一個函式 draw(canvas)，各自成頁；不自動加文字，由測試自行擺放。"""
    from reportlab.pdfgen import canvas
    document = canvas.Canvas(str(path), pagesize=(595, 842))
    if rotation:
        document.setPageRotation(rotation)
    for draw in pages:
        document.setFont("Helvetica", 10)
        draw(document)
        document.showPage()
    document.save()
    return Path(path)


def link(stem, number=1):
    """圖片連結語法（與提交層的資料夾命名一致：<主檔名>_images/img-0001.png）。"""
    name = f"img-{number:04d}.png"
    return f"![{name[:-4]}](<{stem}_images/{name}>)"


def text_line(c, y, text, x=72):
    c.drawString(x, y, text)


def chart_page(*, bar_y=600, pie_y=None, body=True):
    """頂部一段正文，下方畫長條圖；若給 pie_y 再加一個圓餅圖（用來驗證依視覺頂端排序）。"""
    def draw(c):
        if body:
            text_line(c, 790, BODY_BEFORE)
        bar_chart(c, y=bar_y)
        if pie_y is not None:
            pie_chart(c, y=pie_y)
        if body:
            text_line(c, 60, BODY_AFTER)
    return draw


@unittest.skipUnless(HAS_STACK, "需要 pdfplumber、pypdfium2、reportlab 與 Pillow")
class FastFigureTestBase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def convert(self, source, *, name="快速.md", crop=True, save_images=True, checkpoint=lambda: None):
        # 各次轉換放在不同子資料夾，讓同名主檔的圖片資料夾（<主檔名>_images）互不影響，也能比對位元組。
        folder = self.root / f"run-{self.next_run()}"
        folder.mkdir()
        destination = folder / name
        convert_document(Request(source, destination, quality=Quality.FAST, save_images=save_images,
                                 crop_figures=crop), checkpoint)
        return destination

    def next_run(self):
        self.runs = getattr(self, "runs", 0) + 1
        return self.runs

    def assets_of(self, destination):
        return destination.with_name(destination.stem + "_images")

    def crops_of(self, destination):
        assets = self.assets_of(destination)
        return sorted(assets.glob("*.png")) if assets.exists() else []

    def assert_nothing_written(self, before):
        """取消或失敗後：自 before 快照以來，不得新增任何輸出 .md、圖片資料夾或暫存目錄。"""
        added = set(self.root.rglob("*")) - before
        self.assertEqual([p for p in added if p.suffix == ".md"], [])
        self.assertEqual([p for p in added if p.name.endswith("_images")], [])
        self.assertEqual([p for p in added if p.name.startswith(".conversion-")], [])


class FastCropBehaviourTests(FastFigureTestBase):
    def test_bar_chart_is_cropped_once_and_keeps_its_colours(self):
        source = write_pages(self.root / "bar.pdf", [chart_page()])
        destination = self.convert(source, name="bar.md")
        crops = self.crops_of(destination)
        self.assertEqual(len(crops), 1)
        self.assertGreater(feature_pixels(crops[0], BLUE), 0)
        self.assertGreater(feature_pixels(crops[0], RED), 0)
        text = destination.read_text(encoding="utf-8")
        self.assertIn(CROP_NOTE.format(count=1), text)
        self.assertNotIn("內嵌圖片已另存；向量圖表", text)

    def test_crop_link_follows_the_page_text_before_it(self):
        source = write_pages(self.root / "order.pdf", [chart_page()])
        destination = self.convert(source, name="order.md")
        text = destination.read_text(encoding="utf-8")
        self.assertIn(link("order"), text)
        self.assertLess(text.index(BODY_BEFORE), text.index(link("order")))

    def test_two_charts_on_one_page_are_ordered_by_visual_top(self):
        # 長條圖在上（視覺頂端較小）、圓餅圖在下；連結應依視覺頂端排序，而不是依繪製順序。
        source = write_pages(self.root / "two.pdf", [chart_page(bar_y=600, pie_y=300)])
        destination = self.convert(source, name="two.md")
        crops = self.crops_of(destination)
        self.assertEqual(len(crops), 2)
        self.assertGreater(feature_pixels(crops[0], RED), 0)
        self.assertGreater(feature_pixels(crops[1], GREEN), 0)
        text = destination.read_text(encoding="utf-8")
        first = text.index(link("two", 1))
        second = text.index(link("two", 2))
        self.assertLess(first, second)

    def test_each_page_gets_its_own_links_after_its_text(self):
        def plain_page(c):
            text_line(c, 790, "Second page body without any picture.")

        source = write_pages(self.root / "multi.pdf", [chart_page(), plain_page, chart_page(bar_y=500)])
        destination = self.convert(source, name="multi.md")
        self.assertEqual(len(self.crops_of(destination)), 2)
        text = destination.read_text(encoding="utf-8")
        pages = text.split("\f")
        self.assertEqual(len(pages), 3)
        self.assertIn(link("multi", 1), pages[0])
        self.assertNotIn("img-", pages[1])
        self.assertIn(link("multi", 2), pages[2])
        self.assertLess(pages[0].index(BODY_BEFORE), pages[0].index(link("multi", 1)))

    def test_document_budget_is_shared_across_pages(self):
        source = write_pages(self.root / "budget.pdf", [chart_page(), chart_page()])
        with patch("desktop_app.pdf_figures.MAX_CROPS_PER_DOCUMENT", 1):
            destination = self.convert(source, name="budget.md")
        self.assertEqual(len(self.crops_of(destination)), 1)
        self.assertIn(NOTE_DOCUMENT_LIMIT, destination.read_text(encoding="utf-8"))


class FastNonFigureTests(FastFigureTestBase):
    def assert_no_crop(self, draw, *, name):
        source = write_pages(self.root / f"{name}.pdf", [draw])
        destination = self.convert(source, name=f"{name}.md")
        self.assertEqual(self.crops_of(destination), [], msg=name)
        self.assertNotIn("已裁切", destination.read_text(encoding="utf-8"))

    def test_ruled_table_produces_no_crop(self):
        def table(c):
            text_line(c, 790, BODY_BEFORE)
            for row in range(5):
                c.line(100, 500 + row * 30, 420, 500 + row * 30)
            for column in range(5):
                c.line(100 + column * 80, 500, 100 + column * 80, 620)
            for row in range(4):
                for column in range(4):
                    c.drawString(110 + column * 80, 512 + row * 30, "cell")

        self.assert_no_crop(table, name="table")

    def test_underlined_links_produce_no_crop(self):
        def links(c):
            text_line(c, 790, BODY_BEFORE)
            for row in range(4):
                y = 600 - row * 30
                c.drawString(72, y, "Link text that is underlined for reference")
                c.line(72, y - 1, 300, y - 1)

        self.assert_no_crop(links, name="underline")

    def test_isolated_header_rule_produces_no_crop(self):
        def header(c):
            c.line(40, 815, 555, 815)
            text_line(c, 790, BODY_BEFORE)

        self.assert_no_crop(header, name="header")


class FastEmbeddedImageTests(FastFigureTestBase):
    def jpeg(self, name, size=(60, 60), color=(40, 160, 90)):
        from PIL import Image
        path = self.root / name
        Image.new("RGB", size, color).save(path, quality=95)
        return path

    def test_picture_inside_a_chart_is_covered_by_the_crop_and_not_saved_twice(self):
        picture = self.jpeg("inside.jpg")

        def chart(c):
            text_line(c, 790, BODY_BEFORE)
            bar_chart(c)
            c.drawImage(str(picture), 160, 385, 60, 60)

        source = write_pages(self.root / "inside.pdf", [chart])
        destination = self.convert(source, name="inside.md")
        assets = self.assets_of(destination)
        self.assertEqual(sorted(p.name for p in assets.iterdir()), ["img-0001.png"])

    def test_picture_in_a_frame_is_kept_as_f4_and_no_crop_is_made(self):
        picture = self.jpeg("frame.jpg", size=(190, 140))

        def framed(c):
            c.line(100, 400, 300, 400)
            c.line(100, 400, 100, 550)
            c.line(300, 400, 300, 550)
            c.line(100, 550, 300, 550)
            c.drawImage(str(picture), 105, 405, 190, 140)

        source = write_pages(self.root / "frame.pdf", [framed])
        destination = self.convert(source, name="frame.md")
        self.assertEqual(sorted(p.name for p in self.assets_of(destination).iterdir()), ["img-0001.jpg"])
        self.assertNotIn("已裁切", destination.read_text(encoding="utf-8"))


class FastRotationAndFallbackTests(FastFigureTestBase):
    def test_rotated_page_is_cropped_with_its_colours(self):
        # 旋轉 90 時顯示寬度為 595pt（直立頁），圖表的原始 y 座標需落在 595 以內，否則會畫到頁外。
        source = write_pages(self.root / "rot.pdf", [chart_page(bar_y=300, body=False)], rotation=90)
        destination = self.convert(source, name="rot.md")
        crops = self.crops_of(destination)
        self.assertEqual(len(crops), 1)
        self.assertGreater(feature_pixels(crops[0], BLUE), 0)
        self.assertGreater(feature_pixels(crops[0], RED), 0)

    def test_without_page_boundaries_crops_go_to_the_end_with_a_note(self):
        source = write_pages(self.root / "plain.pdf", [chart_page(), chart_page(bar_y=500)])
        plain = "Whole document without form feeds.\n\nSecond line."

        class FakeInner:
            def accepts(self, file_stream, stream_info, **kwargs):
                return True

            def convert(self, file_stream, stream_info, **kwargs):
                from markitdown import DocumentConverterResult
                return DocumentConverterResult(markdown=plain)

        from desktop_app import image_assets
        collector = image_assets.ImageCollector(self.root)
        converter = pdf_images.FastPdfImageConverter(collector, lambda: None, inner=FakeInner(), crop_figures=True)
        with open(source, "rb") as handle:
            result = converter.convert(handle, None)
        self.assertTrue(result.markdown.startswith(plain))
        self.assertIn("未保留頁邊界", result.markdown)
        self.assertIn(CROP_NOTE.format(count=1), result.markdown)
        self.assertIn("img-0001", result.markdown)
        # 兩頁的 PDF 在無頁界文字下：裁切連結與說明一起附在文末，數量只算一張（只有一個區域）。
        self.assertEqual(result.markdown.count("img-0001"), 2)
        collector.discard()


class FastFailureTests(FastFigureTestBase):
    def test_detection_error_discards_images_and_keeps_text_with_a_note(self):
        picture = Path(self.root / "p.jpg")
        from PIL import Image
        Image.new("RGB", (60, 60), (10, 10, 10)).save(picture, quality=95)

        def page(c):
            c.drawImage(str(picture), 72, 600, 60, 60)
            bar_chart(c)
            text_line(c, 790, BODY_BEFORE)

        source = write_pages(self.root / "detect.pdf", [page, chart_page()])
        with patch("desktop_app.pdf_figures.detect_regions", side_effect=RuntimeError("boom")):
            destination = self.convert(source, name="detect.md")
        text = destination.read_text(encoding="utf-8")
        self.assertIn(BODY_BEFORE, text)
        self.assertIn("圖片擷取失敗（RuntimeError）", text)
        self.assertNotIn("![img-", text)
        self.assertFalse(self.assets_of(destination).exists())
        self.assertEqual(list(self.root.rglob(".conversion-*")), [])

    def test_render_error_skips_only_that_region(self):
        source = write_pages(self.root / "render.pdf", [chart_page(bar_y=600, pie_y=300)])
        calls = {"n": 0}
        from desktop_app import pdf_figures
        original = pdf_figures._render_crop

        def flaky(renderer, index, frame, region, checkpoint):
            calls["n"] += 1
            if calls["n"] == 1:
                raise ValueError("render")
            return original(renderer, index, frame, region, checkpoint)

        with patch("desktop_app.pdf_figures._render_crop", side_effect=flaky):
            destination = self.convert(source, name="render.md")
        self.assertEqual(len(self.crops_of(destination)), 1)
        text = destination.read_text(encoding="utf-8")
        self.assertIn("ValueError", text)
        self.assertIn(BODY_BEFORE, text)


class FastCancellationTests(FastFigureTestBase):
    def run_counting_checkpoints(self, source):
        calls = 0

        def count():
            nonlocal calls
            calls += 1

        self.convert(source, name="baseline.md", checkpoint=count)
        return calls

    def test_cancel_at_every_checkpoint_leaves_no_output_or_staging(self):
        source = write_pages(self.root / "cancel.pdf", [chart_page(), chart_page(bar_y=500)])
        total = self.run_counting_checkpoints(source)
        self.assertGreater(total, 10)
        for stop in range(1, total + 1):
            seen = 0

            def one_shot(stop=stop):
                nonlocal seen
                seen += 1
                if seen == stop:
                    raise Cancelled()

            before = set(self.root.rglob("*"))
            with self.assertRaises(Cancelled):
                self.convert(source, name=f"one-{stop}.md", checkpoint=one_shot)
            self.assert_nothing_written(before)

    def test_persistent_cancel_after_each_point_also_leaves_nothing(self):
        source = write_pages(self.root / "persist.pdf", [chart_page(), chart_page(bar_y=500)])
        total = self.run_counting_checkpoints(source)
        for stop in range(1, total + 1):
            seen = 0

            def persistent(stop=stop):
                nonlocal seen
                seen += 1
                if seen >= stop:
                    raise Cancelled()

            before = set(self.root.rglob("*"))
            with self.assertRaises(Cancelled):
                self.convert(source, name=f"persist-{stop}.md", checkpoint=persistent)
            self.assert_nothing_written(before)

    def test_cancel_inside_the_renderer_propagates_in_fast_mode(self):
        source = write_pages(self.root / "tables.pdf", [chart_page()])

        def stop_in_render(renderer, index, frame, region, checkpoint):
            raise Cancelled()

        before = set(self.root.rglob("*"))
        with patch("desktop_app.pdf_figures._render_crop", side_effect=stop_in_render):
            with self.assertRaises(Cancelled):
                self.convert(source, name="tables.md")
        self.assert_nothing_written(before)


class FastTableLookupCheckpointTests(unittest.TestCase):
    """find_tables 前後各有一個取消檢查點（不需要 PDF，直接以替身驗證呼叫順序）。

    移除任一個 checkpoint，事件順序就會改變而使本測試失敗。
    """

    def test_find_tables_is_bracketed_by_checkpoints_before_figure_detection(self):
        events = []

        class FakePlumberPage:
            def find_tables(self):
                events.append("find")
                return []

        def checkpoint():
            events.append("cp")

        def fake_figures(*args, **kwargs):
            events.append("figure")
            return [], []

        with patch("desktop_app.pdf_figures.figure_page_links", side_effect=fake_figures):
            pdf_images._fast_page_links(None, 0, FakePlumberPage(), None, checkpoint, FigureBudget())
        self.assertEqual(events, ["cp", "find", "cp", "figure"])


class FastDeterminismAndBaselineTests(FastFigureTestBase):
    def test_same_input_gives_the_same_markdown_and_crop_bytes(self):
        source = write_pages(self.root / "same.pdf", [chart_page(bar_y=600, pie_y=300)])
        first = self.convert(source, name="same.md")
        second = self.convert(source, name="same.md")
        self.assertEqual(sha256_of(first), sha256_of(second))
        for a, b in zip(self.crops_of(first), self.crops_of(second)):
            self.assertEqual(sha256_of(a), sha256_of(b))

    def test_switch_off_output_matches_the_main_fast_baseline(self):
        source = build_baseline_fixture(self.root / "fixture.pdf")
        off = self.convert(source, name="off.md", crop=False, save_images=False)
        self.assertEqual(sha256_of(off), BASELINE_FAST_SHA256)
        with_crop_no_images = self.convert(source, name="nimg.md", crop=True, save_images=False)
        self.assertEqual(sha256_of(with_crop_no_images), BASELINE_FAST_SHA256)

    def test_crop_on_fixture_without_vector_charts_keeps_the_f4_output(self):
        source = build_baseline_fixture(self.root / "fixture.pdf")
        f4_only = self.convert(source, name="same.md", crop=False, save_images=True)
        cropped = self.convert(source, name="same.md", crop=True, save_images=True)
        self.assertEqual(sha256_of(f4_only), sha256_of(cropped))


if __name__ == "__main__":
    unittest.main()
