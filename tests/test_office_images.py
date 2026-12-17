"""Office 圖片獨立儲存（F3）測試：docx／pptx／xlsx 的連結、位元組、去重、開關、自動編號與掛鉤鎖定。

檔案全部在測試時合成（python-docx、python-pptx、openpyxl、Pillow 的固定位元組），不使用真實文件，不放進 repo。
vendor/markitdown 不在 venv 的 site-packages 時，本檔會把 vendor 路徑加入 sys.path（與正式執行時的套件來源相同）。
"""
import base64
import hashlib
import importlib.util
import inspect
import io
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
if importlib.util.find_spec("markitdown") is None:
    sys.path.insert(0, str(ROOT / "vendor" / "markitdown" / "src"))

from desktop_app import conversion, image_assets, office_images  # noqa: E402
from desktop_app.core import Request  # noqa: E402

RED_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFklEQVR4nGP8z8DAwMDAxMDAwMDAAAANHQEDasKb6QAAAABJRU5ErkJggg==")
BLUE_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFklEQVR4nGNkYPjPwMDAxMDAwMDAAAALHwEDmIWXfgAAAABJRU5ErkJggg==")
TINY_GIF = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,"
            b"\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00\x3b")

# 與變更前 main 的基準相同的輸入（先在 main 上產出雜湊後寫入）。順序：紅、GIF、藍、紅（重複）。
BASE_IMAGES = [RED_PNG, TINY_GIF, BLUE_PNG, RED_PNG]
BASELINE_SHA256 = {
    "docx": "43be760a8340534e8e3896c45b09d3d7973ae6d9e28a0da2ae2d9c0a40f00e35",
    "pptx": "24f1bf0641edbcf6ee81d8573bdd1cdef4ac8849d61dbbe8d108f2d6e3fff337",
    "xlsx": "7d143ee988b15cf27644a6994167ac7230ae064d5d2bf731a1cbde30157b5a0c",
}
LINK_PATTERN = re.compile(r"\]\(<([^>]+)>\)")


def build_docx(path, images):
    import docx
    document = docx.Document()
    document.add_heading("標題甲", level=1)
    for data in images:
        document.add_paragraph("段落文字")
        document.add_picture(io.BytesIO(data))
    document.save(str(path))


def build_pptx(path, images, descr=None):
    from pptx import Presentation
    from pptx.util import Inches
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    for index, data in enumerate(images):
        picture = slide.shapes.add_picture(io.BytesIO(data), Inches(0.5 + index), Inches(0.5), Inches(1), Inches(1))
        if descr is not None and index == 0:
            picture._element.nvPicPr.cNvPr.set("descr", descr)
    presentation.save(str(path))


def build_xlsx(path, images):
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XLImage
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "工作表甲"
    sheet["A1"] = "項目"
    sheet["B1"] = 1
    for index, data in enumerate(images):
        sheet.add_image(XLImage(io.BytesIO(data)), f"D{2 + index * 5}")
    workbook.save(str(path))


BUILDERS = {"docx": build_docx, "pptx": build_pptx, "xlsx": build_xlsx}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def convert(source, destination, **request_kwargs):
    """走正式路徑（convert_document）轉換，回傳實際輸出路徑。"""
    request = Request(source, destination, **request_kwargs)
    conversion.convert_document(request, lambda: None)
    return request


def convert_with_limits(source, directory, **limits):
    """直接驅動 MarkItDown 與收集器，方便指定較小的上限；回傳（文字, 收集器警告）。"""
    from markitdown import MarkItDown
    with image_assets.collecting(directory, enabled=True, **limits) as collector:
        markitdown = MarkItDown(enable_plugins=False)
        office_images.register(markitdown)
        text = markitdown.convert_local(str(source)).text_content
        warnings = list(collector.warnings)
    return text, warnings


class OfficeImageTestCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def links(self, markdown_path):
        return LINK_PATTERN.findall(Path(markdown_path).read_text(encoding="utf-8"))


class LinkResolutionTests(OfficeImageTestCase):
    def check_links_resolve(self, fmt):
        source = self.root / f"synthetic.{fmt}"
        BUILDERS[fmt](source, BASE_IMAGES)
        output = self.root / f"{fmt}報告.md"
        convert(source, output, save_images=True)
        targets = self.links(output)
        self.assertEqual(len(targets), len(BASE_IMAGES), targets)
        originals = {sha256(RED_PNG), sha256(TINY_GIF), sha256(BLUE_PNG)}
        for target in targets:
            path = self.root / unquote(target)
            self.assertTrue(path.is_file(), f"連結找不到實際檔案：{target}")
            self.assertIn(sha256(path.read_bytes()), originals, f"位元組與原圖不同：{target}")
        return output, targets

    def test_docx_links_point_to_files_with_original_bytes(self):
        output, targets = self.check_links_resolve("docx")
        self.assertEqual(targets[0], "docx報告_images/img-0001.png")
        self.assertEqual(targets[1], "docx報告_images/img-0002.gif")

    def test_pptx_links_point_to_files_with_original_bytes(self):
        self.check_links_resolve("pptx")

    def test_xlsx_links_point_to_files_with_original_bytes(self):
        self.check_links_resolve("xlsx")

    def test_identical_images_are_stored_once_and_share_one_link(self):
        source = self.root / "synthetic.docx"
        build_docx(source, BASE_IMAGES)
        output = self.root / "去重.md"
        convert(source, output, save_images=True)
        targets = self.links(output)
        self.assertEqual(targets[3], targets[0])
        folder = self.root / "去重_images"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["img-0001.png", "img-0002.gif", "img-0003.png"])

    def test_auto_number_moves_links_to_the_numbered_folder(self):
        source = self.root / "簡報.pptx"
        build_pptx(source, BASE_IMAGES)
        (self.root / "簡報.md").write_text("既有輸出", encoding="utf-8")
        convert(source, self.root / "簡報.md", save_images=True, auto_number=True)
        numbered = self.root / "簡報(1).md"
        self.assertEqual(self.links(numbered)[0], "簡報(1)_images/img-0001.png")
        self.assertEqual(len(self.links(numbered)), len(BASE_IMAGES))
        self.assertTrue((self.root / "簡報(1)_images" / "img-0001.png").is_file())
        self.assertEqual((self.root / "簡報.md").read_text(encoding="utf-8"), "既有輸出")
        self.assertFalse((self.root / "簡報_images").exists())


class SwitchOffTests(OfficeImageTestCase):
    def test_switch_off_output_is_byte_identical_to_main_baseline(self):
        for fmt, expected in BASELINE_SHA256.items():
            with self.subTest(fmt=fmt):
                source = self.root / f"synthetic.{fmt}"
                BUILDERS[fmt](source, BASE_IMAGES)
                output = self.root / f"off-{fmt}.md"
                convert(source, output, save_images=False)
                self.assertEqual(sha256(output.read_bytes()), expected)
                self.assertFalse((self.root / f"off-{fmt}_images").exists())

    def test_switch_off_does_not_register_office_converters(self):
        with patch.object(office_images, "register") as register:
            source = self.root / "synthetic.docx"
            build_docx(source, BASE_IMAGES)
            convert(source, self.root / "off.md", save_images=False)
        register.assert_not_called()


class ImageHandlingTests(OfficeImageTestCase):
    def test_pptx_alt_text_from_picture_description_becomes_link_alt(self):
        source = self.root / "alt.pptx"
        build_pptx(source, [RED_PNG], descr="示意圖 [甲]")
        text, _ = convert_with_limits(source, self.root)
        self.assertIn("![示意圖 甲](", text)

    def test_limited_viewer_formats_are_stored_unchanged_and_warned(self):
        emf = b"\x01\x00\x00\x00" + b"\x00" * 36 + b" EMF" + b"\x00" * 32
        wmf = b"\xd7\xcd\xc6\x9a" + b"\x00" * 40
        svg = b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"/>'
        with image_assets.collecting(self.root, enabled=True) as collector:
            links = [office_images.store_image(io.BytesIO(data), _Info(mimetype=None)) for data in (emf, wmf, svg)]
            staged = collector.staged_dir
            names = sorted(p.name for p in staged.iterdir())
            contents = {p.name: p.read_bytes() for p in staged.iterdir()}
            warnings = list(collector.warnings)
        self.assertEqual(names, ["img-0001.emf", "img-0002.wmf", "img-0003.svg"])
        self.assertEqual(contents["img-0001.emf"], emf)
        self.assertEqual(contents["img-0003.svg"], svg)
        self.assertTrue(all(link and "<" in link for link in links))
        self.assertEqual(sum("EMF、WMF、SVG" in w for w in warnings), 1)

    def test_detection_uses_file_header_then_content_type(self):
        self.assertEqual(office_images.detect_extension(RED_PNG, None), "png")
        self.assertEqual(office_images.detect_extension(TINY_GIF, None), "gif")
        self.assertEqual(office_images.detect_extension(b"\xff\xd8\xff\xe0rest", None), "jpg")
        self.assertIsNone(office_images.detect_extension(b"not an image", None))
        with image_assets.collecting(self.root, enabled=True) as collector:
            office_images.store_image(io.BytesIO(b"unknown bytes"), _Info(mimetype="image/webp"))
            self.assertIn("img-0001.webp", [p.name for p in collector.staged_dir.iterdir()])

    def test_over_limit_images_do_not_fail_the_conversion(self):
        source = self.root / "limit.pptx"
        build_pptx(source, [RED_PNG, TINY_GIF, BLUE_PNG])
        text, warnings = convert_with_limits(source, self.root, max_images=1)
        self.assertEqual(len(LINK_PATTERN.findall(text)), 1)
        self.assertIn("Picture2.jpg", text)
        self.assertTrue(any("圖片張數超過" in w for w in warnings))

    def test_store_image_outside_a_request_returns_none(self):
        self.assertIsNone(office_images.store_image(io.BytesIO(RED_PNG), _Info(mimetype="image/png")))

    def test_link_format_change_falls_back_to_native_with_a_warning(self):
        with image_assets.collecting(self.root, enabled=True) as collector:
            with patch.object(collector.__class__, "add", return_value="不是連結"):
                self.assertIsNone(office_images.store_image(io.BytesIO(RED_PNG), _Info(mimetype="image/png")))
            warnings = list(collector.warnings)
        self.assertTrue(any("連結格式已改變" in w for w in warnings), warnings)


class FailureIsolationTests(OfficeImageTestCase):
    """掛鉤或提交層失敗時：不影響其他圖片、不留下孤兒資料夾。"""

    def run_with_failing_add(self, fail_on, source, output):
        original = image_assets.ImageCollector.add
        calls = []

        def flaky(collector, data, extension):
            calls.append(1)
            if fail_on == "all" or len(calls) == fail_on:
                raise OSError("模擬的寫入失敗")
            return original(collector, data, extension)

        messages = []
        request = Request(source, output, save_images=True)
        with patch.object(image_assets.ImageCollector, "add", flaky):
            conversion.convert_document(request, lambda: None, messages.append)
        return messages

    def test_hook_exception_keeps_other_images_and_warns(self):
        source = self.root / "isolate.pptx"
        build_pptx(source, BASE_IMAGES)
        output = self.root / "隔離.md"
        messages = self.run_with_failing_add(2, source, output)
        text = output.read_text(encoding="utf-8")
        targets = self.links(output)
        self.assertEqual(targets, ["隔離_images/img-0001.png", "隔離_images/img-0002.png", "隔離_images/img-0001.png"])
        self.assertIn("Picture2.jpg", text)
        self.assertEqual(sorted(p.name for p in (self.root / "隔離_images").iterdir()), ["img-0001.png", "img-0002.png"])
        self.assertTrue(any("無法收集" in m for m in messages), messages)

    def test_all_hook_failures_leave_no_asset_folder(self):
        source = self.root / "allfail.pptx"
        build_pptx(source, BASE_IMAGES)
        output = self.root / "全失敗.md"
        self.run_with_failing_add("all", source, output)
        self.assertEqual(self.links(output), [])
        self.assertIn("Picture1.jpg", output.read_text(encoding="utf-8"))
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["allfail.pptx", "全失敗.md"])

    def test_placeholder_check_streams_across_blocks(self):
        path = self.root / "probe.md"
        path.write_text("前文甲乙丙後文", encoding="utf-8")
        with patch.object(image_assets, "_CHUNK", 2):
            self.assertTrue(image_assets.file_contains(path, "甲乙丙"))
            self.assertFalse(image_assets.file_contains(path, "丙丁"))


class AltAndLimitTests(OfficeImageTestCase):
    def test_trailing_backslash_in_alt_keeps_the_link_valid(self):
        source = self.root / "bs.pptx"
        build_pptx(source, [RED_PNG], descr="末尾反斜線\\")
        text, _ = convert_with_limits(source, self.root)
        self.assertIn("![末尾反斜線](<", text)
        self.assertEqual(len(LINK_PATTERN.findall(text)), 1)

    def test_backticks_in_alt_are_removed(self):
        source = self.root / "bt.pptx"
        build_pptx(source, [RED_PNG], descr="代碼`x`圖")
        text, _ = convert_with_limits(source, self.root)
        self.assertNotIn("`", text)
        self.assertIn("![代碼 x 圖](<", text)
        self.assertEqual(len(LINK_PATTERN.findall(text)), 1)

    def test_docx_over_limit_keeps_truncated_data_uri_and_warns(self):
        source = self.root / "limit.docx"
        build_docx(source, BASE_IMAGES)
        text, warnings = convert_with_limits(source, self.root, max_images=1)
        self.assertEqual(len(LINK_PATTERN.findall(text)), 2)  # 第一張與重複的第四張
        self.assertIn("data:image/gif;base64", text)
        self.assertTrue(any("圖片張數超過" in w for w in warnings))


class HookContractTests(unittest.TestCase):
    """鎖住 vendor 掛鉤介面；vendor 升級時若簽章或類別改變，這裡會失敗並指出原因。"""

    def test_vendor_classes_expose_the_hooks_we_override(self):
        from markitdown.converters import DocxConverter, PptxConverter, XlsxConverter
        for base, subclass in [(DocxConverter, office_images.OfficeDocxConverter),
                               (PptxConverter, office_images.OfficePptxConverter),
                               (XlsxConverter, office_images.OfficeXlsxConverter)]:
            with self.subTest(base=base.__name__):
                self.assertTrue(hasattr(base, "_image_to_html"),
                                "vendor 缺少 _image_to_html 掛鉤，請檢查 office_images 的掛鉤做法")
                self.assertIsNot(subclass._image_to_html, base._image_to_html)
                parameters = list(inspect.signature(base._image_to_html).parameters)
                self.assertEqual(parameters[:3], ["self", "image_stream", "stream_info"],
                                 "vendor 掛鉤簽章改變，請同步更新 office_images")

    def test_pptx_alt_hook_point_exists(self):
        from markitdown.converters import PptxConverter
        self.assertTrue(hasattr(PptxConverter, "_convert_picture_to_markdown"),
                        "vendor 缺少 _convert_picture_to_markdown，pptx 的 alt 暫存無效")

    def test_docx_image_adapter_still_exists(self):
        from markitdown.converter_utils.docx._images import _DocxImages
        self.assertTrue(callable(_DocxImages.convert_image))

    def test_register_uses_priority_above_builtin_converters(self):
        from markitdown import MarkItDown, PRIORITY_SPECIFIC_FILE_FORMAT
        markitdown = MarkItDown(enable_plugins=False)
        office_images.register(markitdown)
        registered = [r for r in markitdown._converters if isinstance(
            r.converter, (office_images.OfficeDocxConverter, office_images.OfficePptxConverter,
                          office_images.OfficeXlsxConverter))]
        self.assertEqual(len(registered), 3)
        self.assertTrue(all(r.priority < PRIORITY_SPECIFIC_FILE_FORMAT for r in registered))


class _Info:
    """測試用 StreamInfo 替身，只提供 office_images 會讀取的欄位。"""

    def __init__(self, mimetype):
        self.mimetype = mimetype


if __name__ == "__main__":
    unittest.main()
