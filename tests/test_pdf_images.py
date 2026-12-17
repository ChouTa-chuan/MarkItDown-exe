"""PDF 內嵌圖片獨立儲存（F4）測試。

全部用合成 PDF（reportlab 與 Pillow 在測試時產生），不接任何真實文件，也不放進 repo。
涵蓋：五種擷取情況（RGB JPEG、CMYK JPEG、SMask、重複 logo、極小圖）、精準與快速模式的端到端、
自動編號後的連結、取消時釋放與清理、OCR 路由頁不存圖、關閉開關時輸出與 main 基準逐位元組相同。
"""
from io import BytesIO
import hashlib
from pathlib import Path
import importlib.util
import tempfile
import unittest
from unittest.mock import patch

from desktop_app import image_assets
from desktop_app.conversion import convert_document
from desktop_app.core import Cancelled, Quality, Request
from desktop_app import pdf_images

HAS_STACK = all(importlib.util.find_spec(name) for name in ("pdfplumber", "pypdfium2", "reportlab", "PIL"))

# 基準雜湊：在改動前以 main（6f0818e）版本的程式產生，對應下方 build_baseline_fixture 的 PDF。
# 關閉 save_images 時，精準與快速模式的輸出必須逐位元組相同（.md 內容，不含檔名）。
BASELINE_PRECISE_SHA256 = "5a2bab54092631c82049b4a8e00ab203a8d694f6032950731c4672f6b57ab9dc"
BASELINE_FAST_SHA256 = "71fe9b8d1f66299cbcfa0c30e8f566926eeecf28a6e32fb548151967f42bbaa7"


def sha256_of(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_baseline_fixture(path):
    """與產生基準雜湊時完全相同的合成 PDF：兩頁文字、一張 200x120 RGB 圖、一張 8x8 小圖。"""
    from PIL import Image
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader

    def png(size, color):
        buffer = BytesIO()
        Image.new("RGB", size, color).save(buffer, format="PNG")
        buffer.seek(0)
        return ImageReader(buffer)

    document = canvas.Canvas(str(path))
    document.drawString(72, 760, "Alpha report heading")
    document.drawString(72, 740, "First native paragraph of the synthetic fixture.")
    document.drawImage(png((200, 120), (200, 30, 30)), 72, 560, width=200, height=120)
    document.drawString(72, 520, "Caption after the first picture.")
    document.showPage()
    document.drawString(72, 760, "Second page text without any picture.")
    document.drawImage(png((8, 8), (0, 0, 0)), 72, 700, width=8, height=8)
    document.drawString(72, 680, "Tiny decorative mark above this line.")
    document.showPage()
    document.save()
    return Path(path)


def write_pdf(path, pages):
    """pages 為 callable 列表，每個 callable 接收 canvas 並繪製一頁。"""
    from reportlab.pdfgen import canvas
    document = canvas.Canvas(str(path))
    for draw in pages:
        draw(document)
        document.showPage()
    document.save()
    return Path(path)


@unittest.skipUnless(HAS_STACK, "需要 pdfplumber、pypdfium2、reportlab 與 Pillow")
class PdfImageTestBase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def convert(self, source, quality=Quality.PRECISE, *, name="結果.md", save_images=True, auto_number=False,
                checkpoint=lambda: None):
        destination = self.root / name
        convert_document(Request(source, destination, quality=quality, save_images=save_images,
                                 auto_number=auto_number), checkpoint)
        return destination

    def assets_of(self, destination):
        return destination.with_name(destination.stem + "_images")

    def jpeg(self, name, mode, color, size=(64, 64)):
        from PIL import Image
        path = self.root / name
        Image.new(mode, size, color).save(path, quality=95)
        return path

    def png(self, name, image):
        path = self.root / name
        image.save(path)
        return path


class PdfImageRuleTests(PdfImageTestBase):
    def test_plain_rgb_jpeg_is_stored_as_original_jpeg(self):
        picture = self.jpeg("rgb.jpg", "RGB", (20, 160, 60))
        source = write_pdf(self.root / "rgb.pdf", [lambda c: c.drawImage(str(picture), 72, 600, 120, 120)])
        destination = self.convert(source)
        assets = self.assets_of(destination)
        self.assertEqual(sorted(p.name for p in assets.iterdir()), ["img-0001.jpg"])
        self.assertTrue((assets / "img-0001.jpg").read_bytes().startswith(b"\xff\xd8"))
        self.assertIn("![img-0001](<結果_images/img-0001.jpg>)", destination.read_text(encoding="utf-8"))

    def test_cmyk_jpeg_is_converted_to_rgb_png_with_correct_colors(self):
        from PIL import Image
        # CMYK(0, 255, 0, 0) 是洋紅，RGB 約為 (236, 0, 140)；PDF 內嵌 CMYK JPEG 必須由 pdfium 轉成 RGB，不反相。
        picture = self.jpeg("cmyk.jpg", "CMYK", (0, 255, 0, 0))
        source = write_pdf(self.root / "cmyk.pdf", [lambda c: c.drawImage(str(picture), 72, 600, 120, 120)])
        destination = self.convert(source)
        output = self.assets_of(destination) / "img-0001.png"
        with Image.open(output) as image:
            self.assertIn(image.mode, ("RGB", "RGBA"))
            red, green, blue = image.convert("RGB").getpixel((image.width // 2, image.height // 2))[:3]
        self.assertAlmostEqual(red, 236, delta=24)
        self.assertLess(green, 40)
        self.assertAlmostEqual(blue, 140, delta=24)

    def test_smask_is_applied_so_transparent_pixels_stay_transparent(self):
        from PIL import Image
        picture = Image.new("RGBA", (64, 64), (0, 0, 255, 0))
        picture.paste((255, 0, 0, 255), (0, 0, 32, 64))
        path = self.png("mask.png", picture)
        source = write_pdf(self.root / "mask.pdf",
                           [lambda c: c.drawImage(str(path), 72, 600, 120, 120, mask="auto")])
        destination = self.convert(source)
        output = self.assets_of(destination) / "img-0001.png"
        with Image.open(output) as image:
            self.assertEqual(image.mode, "RGBA")
            opaque = image.getpixel((8, 32))
            transparent = image.getpixel((48, 32))
        self.assertEqual(opaque[3], 255)
        self.assertEqual(opaque[0], 255)
        self.assertEqual(transparent[3], 0)

    def test_repeated_logo_on_every_page_is_stored_once_and_linked_each_page(self):
        from PIL import Image
        logo = self.png("logo.png", Image.new("RGB", (120, 60), (10, 90, 200)))

        def page(c):
            c.drawImage(str(logo), 72, 700, 120, 60)
            c.drawString(72, 680, "Page with a repeated logo.")

        source = write_pdf(self.root / "logo.pdf", [page, page, page])
        destination = self.convert(source)
        assets = self.assets_of(destination)
        self.assertEqual(sorted(p.name for p in assets.iterdir()), ["img-0001.png"])
        text = destination.read_text(encoding="utf-8")
        self.assertEqual(text.count("![img-0001](<結果_images/img-0001.png>)"), 3)

    def test_tiny_decorative_images_are_skipped_without_assets_folder(self):
        from PIL import Image
        mark = self.png("mark.png", Image.new("RGB", (8, 8), (0, 0, 0)))
        source = write_pdf(self.root / "tiny.pdf", [lambda c: (c.drawImage(str(mark), 72, 700, 8, 8),
                                                              c.drawString(72, 680, "Text only."))])
        destination = self.convert(source)
        self.assertFalse(self.assets_of(destination).exists())
        self.assertNotIn("![img-", destination.read_text(encoding="utf-8"))

    def test_small_area_image_is_skipped_even_when_pixels_are_large(self):
        from PIL import Image
        # 像素足夠（300x300）但版面上只有 3x3 pt，面積小於頁面 0.5%，屬裝飾圖。
        dot = self.png("dot.png", Image.new("RGB", (300, 300), (1, 2, 3)))
        source = write_pdf(self.root / "dot.pdf", [lambda c: (c.drawImage(str(dot), 72, 700, 3, 3),
                                                              c.drawString(72, 680, "Text only."))])
        destination = self.convert(source)
        self.assertFalse(self.assets_of(destination).exists())

    def test_sliver_strips_warn_but_are_saved_without_stitching(self):
        from PIL import Image
        strips = [self.png(f"strip{i}.png", Image.new("RGB", (240, 30), (i * 20, 0, 0))) for i in range(8)]

        def page(c):
            for index, strip in enumerate(strips):
                c.drawImage(str(strip), 72, 700 - index * 30, 240, 30)

        destination = self.convert(write_pdf(self.root / "strips.pdf", [page]))
        self.assertEqual(len(list(self.assets_of(destination).iterdir())), 8)
        self.assertIn("細長圖", destination.read_text(encoding="utf-8"))

    def test_undecodable_image_is_skipped_with_warning_and_text_kept(self):
        from PIL import Image
        from pypdfium2 import PdfiumError
        path = self.png("ok.png", Image.new("RGB", (64, 64), (5, 5, 5)))
        source = write_pdf(self.root / "bad.pdf", [lambda c: (c.drawImage(str(path), 72, 600, 64, 64),
                                                              c.drawString(72, 580, "Still readable."))])
        with patch.object(pdf_images, "_encode", side_effect=PdfiumError("unsupported")):
            destination = self.convert(source)
        text = destination.read_text(encoding="utf-8")
        self.assertIn("無法解碼", text)
        self.assertIn("Still readable.", text)
        self.assertFalse(self.assets_of(destination).exists())


class PdfImageModeTests(PdfImageTestBase):
    def test_precise_link_follows_page_text_in_vertical_order(self):
        source = build_baseline_fixture(self.root / "fixture.pdf")
        destination = self.convert(source)
        text = destination.read_text(encoding="utf-8")
        link = "![img-0001](<結果_images/img-0001.png>)"
        self.assertIn(link, text)
        self.assertLess(text.index("Caption after the first picture."), text.index(link))
        self.assertLess(text.index(link), text.index("<!-- source-page: 2"))
        self.assertTrue((self.assets_of(destination) / "img-0001.png").is_file())

    def test_fast_mode_attaches_links_to_their_page(self):
        source = build_baseline_fixture(self.root / "fixture.pdf")
        destination = self.convert(source, Quality.FAST)
        text = destination.read_text(encoding="utf-8")
        link = "![img-0001](<結果_images/img-0001.png>)"
        self.assertIn(link, text)
        self.assertLess(text.index("Caption after the first picture."), text.index(link))
        self.assertLess(text.index(link), text.index("Second page text"))
        self.assertTrue((self.assets_of(destination) / "img-0001.png").is_file())

    def test_fast_mode_without_page_boundaries_falls_back_to_end_with_note(self):
        source = build_baseline_fixture(self.root / "fixture.pdf")
        plain = "Whole document without form feeds.\n\nSecond line."

        class FakeInner:
            def accepts(self, file_stream, stream_info, **kwargs):
                return True

            def convert(self, file_stream, stream_info, **kwargs):
                from markitdown import DocumentConverterResult
                return DocumentConverterResult(markdown=plain)

        collector = image_assets.ImageCollector(self.root)
        converter = pdf_images.FastPdfImageConverter(collector, lambda: None, inner=FakeInner())
        with open(source, "rb") as handle:
            result = converter.convert(handle, None)
        self.assertTrue(result.markdown.startswith(plain))
        self.assertIn("未保留頁邊界", result.markdown)
        self.assertIn("img-0001", result.markdown)
        collector.discard()

    def test_switch_off_output_is_byte_identical_to_main_baseline(self):
        source = build_baseline_fixture(self.root / "fixture.pdf")
        precise = self.convert(source, Quality.PRECISE, save_images=False)
        fast = self.convert(source, Quality.FAST, name="快速.md", save_images=False)
        self.assertEqual(sha256_of(precise), BASELINE_PRECISE_SHA256)
        self.assertEqual(sha256_of(fast), BASELINE_FAST_SHA256)
        self.assertEqual([p.name for p in self.root.iterdir() if p.name.endswith("_images")], [])

    def test_switch_on_with_text_only_pdf_matches_switch_off_output(self):
        source = write_pdf(self.root / "text.pdf", [lambda c: c.drawString(72, 700, "Only text here.")])
        for quality in (Quality.PRECISE, Quality.FAST):
            off = self.convert(source, quality, name=f"off-{quality.value}.md", save_images=False)
            on = self.convert(source, quality, name=f"on-{quality.value}.md", save_images=True)
            self.assertEqual(off.read_bytes(), on.read_bytes())
            self.assertFalse(self.assets_of(on).exists())

    def test_ocr_routed_page_does_not_save_a_page_image(self):
        from PIL import Image
        scan = self.png("scan.png", Image.new("L", (600, 600), 255))

        def page(c):
            c.drawImage(str(scan), 0, 0, 600, 800)

        source = write_pdf(self.root / "scan.pdf", [page])
        with patch("desktop_app.pdf_pipeline._run_ocr", return_value=("掃描文字", None)):
            destination = self.convert(source)
        text = destination.read_text(encoding="utf-8")
        self.assertIn("route: ocr", text)
        self.assertNotIn("![img-", text)
        self.assertFalse(self.assets_of(destination).exists())

    def test_auto_numbering_moves_links_and_folder_together(self):
        picture = self.jpeg("auto.jpg", "RGB", (50, 50, 200))
        source = write_pdf(self.root / "auto.pdf", [lambda c: c.drawImage(str(picture), 72, 600, 120, 120)])
        existing = self.root / "結果.md"
        existing.write_text("既有輸出", encoding="utf-8")
        self.convert(source, auto_number=True)
        numbered = self.root / "結果(1).md"
        self.assertTrue(numbered.is_file())
        self.assertEqual(existing.read_text(encoding="utf-8"), "既有輸出")
        self.assertTrue((self.root / "結果(1)_images" / "img-0001.jpg").is_file())
        self.assertIn("![img-0001](<結果(1)_images/img-0001.jpg>)", numbered.read_text(encoding="utf-8"))
        self.assertFalse((self.root / "結果_images").exists())

    def test_cancel_at_every_checkpoint_leaves_no_output_or_staging(self):
        picture = self.jpeg("cancel.jpg", "RGB", (9, 9, 9))
        source = write_pdf(self.root / "cancel.pdf",
                           [lambda c: (c.drawImage(str(picture), 72, 600, 120, 120), c.drawString(72, 580, "x"))])
        calls = 0

        def count():
            nonlocal calls
            calls += 1

        self.convert(source, name="baseline.md", checkpoint=count)
        total = calls
        self.assertGreater(total, 3)
        for stop in range(1, total + 1):
            seen = 0

            def checkpoint(stop=stop):
                nonlocal seen
                seen += 1
                if seen == stop:
                    raise Cancelled()

            name = f"cancel-{stop}.md"
            with self.assertRaises(Cancelled):
                self.convert(source, name=name, checkpoint=checkpoint)
            self.assertFalse((self.root / name).exists())
            self.assertFalse((self.root / f"cancel-{stop}_images").exists())
            self.assertEqual(list(self.root.glob(".conversion-*")), [])

    def test_cancel_releases_pdfium_page_and_objects(self):
        closed = []

        class FakeObject:
            def get_bounds(self):
                return (72, 600, 192, 720)

            def get_px_size(self):
                return (64, 64)

            def close(self):
                closed.append("object")

        class FakePage:
            def get_size(self):
                return (595, 842)

            def get_cropbox(self):
                return (0, 0, 595, 842)

            def get_rotation(self):
                return 0

            def get_objects(self, filter=None):
                yield FakeObject()

            def close(self):
                closed.append("page")

        class FakeDoc:
            def __getitem__(self, index):
                return FakePage()

        def stop():
            raise Cancelled()

        collector = image_assets.ImageCollector(self.root)
        with self.assertRaises(Cancelled):
            pdf_images.page_image_links(FakeDoc(), 0, [], collector, stop)
        self.assertEqual(closed, ["object", "page"])
        collector.discard()

    def test_page_error_is_a_warning_not_a_failure_but_cancel_propagates(self):
        collector = image_assets.ImageCollector(self.root)
        with patch.object(pdf_images, "page_image_links", side_effect=RuntimeError("boom")):
            links, warnings = pdf_images.safe_page_links(None, 0, [], collector, lambda: None)
        self.assertEqual(links, [])
        self.assertIn("RuntimeError", warnings[0])
        with patch.object(pdf_images, "page_image_links", side_effect=Cancelled()):
            with self.assertRaises(Cancelled):
                pdf_images.safe_page_links(None, 0, [], collector, lambda: None)
        collector.discard()

    def test_render_detection_is_conservative(self):
        class Stream:
            def __init__(self, attrs):
                self.attrs = attrs

        self.assertFalse(pdf_images.needs_render([{"stream": Stream({"Filter": "DCTDecode"})}]))
        self.assertTrue(pdf_images.needs_render([{"stream": Stream({"SMask": 4})}]))
        self.assertTrue(pdf_images.needs_render([{"stream": None}]))
        self.assertTrue(pdf_images.needs_render([{"stream": Stream({"Decode": [1, 0, 1, 0, 1, 0]})}]))
        self.assertFalse(pdf_images.needs_render([{"stream": Stream({"Decode": [0, 1, 0, 1, 0, 1]})}]))


class PdfImageReviewFixTests(PdfImageTestBase):
    """第二輪查驗的修正：快速模式取消、快速模式圖片階段失敗不留孤兒資料夾、精準模式 pdfium 失敗、
    品質提醒數不受圖片說明影響、旋轉頁排序、JPEG 通道數判斷。"""

    def test_fast_mode_cancel_is_honored_and_converter_runs_at_most_once(self):
        from markitdown.converters import PdfConverter
        source = build_baseline_fixture(self.root / "fixture.pdf")
        calls = 0

        def count():
            nonlocal calls
            calls += 1

        self.convert(source, Quality.FAST, name="baseline.md", checkpoint=count)
        total = calls
        self.assertGreater(total, 3)
        original = PdfConverter.convert
        for mode in ("persistent", "once"):
            for stop in range(1, total + 1):
                seen = 0
                runs = []

                def checkpoint(stop=stop, mode=mode):
                    nonlocal seen
                    seen += 1
                    if seen == stop or (mode == "persistent" and seen > stop):
                        raise Cancelled()

                def spy(converter, *args, **kwargs):
                    runs.append(1)
                    return original(converter, *args, **kwargs)

                name = f"fast-{mode}-{stop}.md"
                with patch.object(PdfConverter, "convert", spy):
                    with self.assertRaises(Cancelled):
                        self.convert(source, Quality.FAST, name=name, checkpoint=checkpoint)
                self.assertLessEqual(len(runs), 1, f"{mode}/{stop} 讓 PdfConverter 執行了 {len(runs)} 次")
                self.assertFalse((self.root / name).exists())
                self.assertFalse(self.assets_of(self.root / name).exists())
                self.assertEqual(list(self.root.glob(".conversion-*")), [])

    def test_fast_image_stage_error_discards_collected_images_and_keeps_text(self):
        from PIL import Image
        first = self.png("one.png", Image.new("RGB", (64, 64), (200, 0, 0)))
        second = self.png("two.png", Image.new("RGB", (64, 64), (0, 0, 200)))

        def page(c):
            c.drawImage(str(first), 72, 600, 64, 64)
            c.drawImage(str(second), 200, 600, 64, 64)
            c.drawString(72, 580, "Words stay.")

        source = write_pdf(self.root / "two.pdf", [page])
        real = pdf_images._encode
        calls = []

        def flaky(obj, render):
            calls.append(1)
            if len(calls) == 2:
                raise RuntimeError("second image failed")
            return real(obj, render)

        with patch.object(pdf_images, "_encode", side_effect=flaky):
            destination = self.convert(source, Quality.FAST)
        text = destination.read_text(encoding="utf-8")
        self.assertIn("Words stay.", text)
        self.assertIn("圖片擷取失敗", text)
        self.assertNotIn("![img-", text)
        self.assertFalse(self.assets_of(destination).exists())
        self.assertEqual(list(self.root.glob(".conversion-*")), [])

    def test_precise_renderer_failure_keeps_text_and_adds_note(self):
        source = build_baseline_fixture(self.root / "fixture.pdf")
        with patch("pypdfium2.PdfDocument", side_effect=RuntimeError("pdfium down")):
            destination = self.convert(source)
        text = destination.read_text(encoding="utf-8")
        self.assertIn("Alpha report heading", text)
        self.assertIn("> 註：第 1 頁：圖片擷取失敗", text)
        self.assertNotIn("![img-", text)
        self.assertFalse(self.assets_of(destination).exists())

    def test_image_notes_do_not_change_quality_count(self):
        source = build_baseline_fixture(self.root / "fixture.pdf")
        off = convert_document(Request(source, self.root / "off.md", save_images=False), lambda: None)
        on = convert_document(Request(source, self.root / "on.md", save_images=True), lambda: None)
        self.assertIn("品質提醒 0 項", off)
        self.assertEqual(off, on)
        self.assertIn("> 註：第 1 頁：內嵌圖片已另存", (self.root / "on.md").read_text(encoding="utf-8"))

    def test_rotated_page_orders_links_by_visual_top(self):
        from PIL import Image
        from reportlab.pdfgen import canvas
        red = self.png("red.png", Image.new("RGB", (64, 64), (255, 0, 0)))
        blue = self.png("blue.png", Image.new("RGB", (64, 64), (0, 0, 255)))

        def build(name, rotation):
            document = canvas.Canvas(str(self.root / name), pagesize=(400, 600))
            document.setPageRotation(rotation)
            document.drawImage(str(red), 50, 50, 60, 60)      # 用戶空間左下
            document.drawImage(str(blue), 300, 500, 60, 60)   # 用戶空間右上
            document.save()
            return self.root / name

        def colours_in_order(destination):
            text = destination.read_text(encoding="utf-8")
            names = [part.split("<")[1].split(">")[0] for part in text.split("![img-")[1:]]
            order = []
            for name in names:
                path = destination.with_name(destination.stem + "_images") / Path(name).name
                with Image.open(path) as image:
                    red_channel, _, blue_channel = image.convert("RGB").getpixel((32, 32))
                order.append("red" if red_channel > blue_channel else "blue")
            return order

        # /Rotate 90：顯示頂端對應用戶空間的左邊，紅圖（x=50）應在藍圖（x=300）之前。
        rotated = self.convert(build("rot90.pdf", 90), name="r90.md")
        self.assertEqual(colours_in_order(rotated), ["red", "blue"])
        # /Rotate 0：同一批圖反過來，藍圖在上方。
        upright = self.convert(build("rot0.pdf", 0), name="r0.md")
        self.assertEqual(colours_in_order(upright), ["blue", "red"])

    def test_jpeg_channel_count_is_read_from_the_frame_header(self):
        from PIL import Image
        expected = {"L": 1, "RGB": 3, "CMYK": 4}
        for mode, components in expected.items():
            buffer = BytesIO()
            Image.new(mode, (16, 16)).save(buffer, format="JPEG")
            self.assertEqual(pdf_images._jpeg_components(buffer.getvalue()), components, mode)
        self.assertIsNone(pdf_images._jpeg_components(b"not a jpeg at all"))
