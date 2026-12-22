"""PDF 向量圖表偵測與裁切另存（F5a）測試。

全部用 reportlab 與 Pillow 現場產生合成 PDF（不入庫、不接任何真實文件）。
涵蓋：純函式的偵測規則（不需要 PDF）、PDF 端到端的圖表與排除情形、旋轉與 CropBox 的像素正確性、
內嵌圖的取捨、數量上限與加註、取消（持續與一次性）與失敗降級、收集器上限、同環境重跑的一致性、
以及關閉裁切時與 F4 輸出逐位元組相同。
"""
import hashlib
from pathlib import Path
import importlib.util
import tempfile
import unittest
from unittest.mock import patch

from desktop_app import image_assets, pdf_figures
from desktop_app.conversion import convert_document
from desktop_app.core import Cancelled, Quality, Request
from desktop_app.pdf_figures import FigureBudget, PageFrame

HAS_STACK = all(importlib.util.find_spec(name) for name in ("pdfplumber", "pypdfium2", "reportlab", "PIL"))

# 關閉裁切時必須與 main（F4 合併後）的輸出一致；與 test_pdf_images 的基準雜湊同一份夾具。
BASELINE_PRECISE_SHA256 = "5a2bab54092631c82049b4a8e00ab203a8d694f6032950731c4672f6b57ab9dc"
# 只開 save_images（F4）時的精準模式輸出，在 origin/main（e5cb994）上以同一夾具實測取得。
F4_SAVE_IMAGES_PRECISE_SHA256 = "6c774c2fd13385c4896820ceec0674ca69db172e3669b866f8827970a4ca4901"

BLUE = (26, 102, 230)
RED = (255, 0, 0)


def sha256_of(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def bar_chart(c, x=150, y=380, color=BLUE):
    """三個藍色長條加一個紅色長條（同一群，聚類為一個圖表），附座標軸與軸標。"""
    c.setFillColorRGB(*[v / 255 for v in color])
    for i, height in enumerate([60, 110, 80]):
        c.rect(x + i * 50, y, 30, height, fill=1, stroke=0)
    c.setFillColorRGB(1, 0, 0)
    c.rect(x + 150, y, 30, 90, fill=1, stroke=0)
    c.setStrokeColorRGB(0, 0, 0)
    c.line(x - 10, y, x + 190, y)
    c.line(x - 10, y, x - 10, y + 130)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica", 8)
    for i, label in enumerate(["Q1", "Q2", "Q3", "Q4"]):
        c.drawString(x + i * 50, y - 12, label)


def line_chart(c, x=120, y=400):
    c.setStrokeColorRGB(0.9, 0.1, 0.1)
    c.setLineWidth(2)
    path = c.beginPath()
    path.moveTo(x, y)
    for i, value in enumerate([10, 70, 40, 120, 90, 150]):
        path.lineTo(x + i * 30, y + value)
    c.drawPath(path, stroke=1, fill=0)
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(1)
    c.line(x, y, x + 170, y)
    c.line(x, y, x, y + 170)


def pie_chart(c, x=200, y=450):
    c.setFillColorRGB(0.1, 0.7, 0.2)
    c.wedge(x - 70, y - 70, x + 70, y + 70, 0, 150, fill=1, stroke=0)
    c.setFillColorRGB(0.9, 0.6, 0.0)
    c.wedge(x - 70, y - 70, x + 70, y + 70, 150, 60, fill=1, stroke=0)
    c.setFillColorRGB(0.5, 0.1, 0.8)
    c.wedge(x - 70, y - 70, x + 70, y + 70, 210, 150, fill=1, stroke=0)


def form_chart(c):
    """圖表以 Form XObject 繪製（pdfplumber 必須展開後仍看得到它的物件）。"""
    c.beginForm("chart1", 0, 0, 595, 842)
    bar_chart(c)
    c.endForm()
    c.doForm("chart1")


def write_pdf(path, draw, *, rotation=0, cropbox=None, body=True, pagesize=(595, 842)):
    from reportlab.pdfgen import canvas
    document = canvas.Canvas(str(path), pagesize=pagesize)
    if rotation:
        document.setPageRotation(rotation)
    if cropbox:
        document.setCropBox(cropbox)
    document.setFont("Helvetica", 10)
    if body:
        document.drawString(72, 790, "Body paragraph text above the figure, which stays in the body.")
    draw(document)
    if body:
        document.drawString(72, 250, "Closing body paragraph after the figure.")
    document.showPage()
    document.save()
    return Path(path)


def _color_mask(image, rgb, tolerance=40):
    """回傳與目標色相近的遮罩（255 為相近）。用乘法合併三個通道的遮罩，等同逐像素的 AND。"""
    from PIL import ImageChops
    bands = image.convert("RGB").split()
    masks = [band.point(lambda value, target=target: 255 if abs(value - target) <= tolerance else 0)
             for band, target in zip(bands, rgb)]
    return ImageChops.multiply(ImageChops.multiply(masks[0], masks[1]), masks[2])


def feature_pixels(path, rgb, tolerance=40):
    from PIL import Image
    with Image.open(path) as image:
        return _color_mask(image, rgb, tolerance).histogram()[255]


def feature_bbox(image, rgb, tolerance=40):
    return _color_mask(image, rgb, tolerance).getbbox()


@unittest.skipUnless(HAS_STACK, "需要 pdfplumber、pypdfium2、reportlab 與 Pillow")
class FigureTestBase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def convert(self, source, *, name="結果.md", crop=True, save_images=True, checkpoint=lambda: None):
        destination = self.root / name
        convert_document(Request(source, destination, quality=Quality.PRECISE, save_images=save_images,
                                 crop_figures=crop), checkpoint)
        return destination

    def assets_of(self, destination):
        return destination.with_name(destination.stem + "_images")

    def crops_of(self, destination):
        assets = self.assets_of(destination)
        return sorted(assets.glob("*.png")) if assets.exists() else []


class FigureRequestTests(unittest.TestCase):
    def test_crop_figures_defaults_to_off(self):
        request = Request(Path("a.pdf"), Path("a.md"))
        self.assertFalse(request.crop_figures)


class PageFrameTests(unittest.TestCase):
    """純座標換算：不需要實際渲染，只驗證公式的邊界情形（pdfium 的實際對照見整合測試）。"""

    def test_cropbox_corners_map_to_the_visual_frame_for_every_rotation(self):
        for rotation in (0, 90, 180, 270):
            frame = PageFrame((0, 0, 300, 400), (40, 50, 260, 330), rotation)
            corners = [frame.user_box(x, y, x, y) for x in (40, 260) for y in (50, 330)]
            self.assertAlmostEqual(min(c[0] for c in corners), 0)
            self.assertAlmostEqual(min(c[1] for c in corners), 0)
            width = 220 if rotation in (0, 180) else 280
            height = 280 if rotation in (0, 180) else 220
            self.assertAlmostEqual(frame.width, width)
            self.assertAlmostEqual(frame.height, height)

    def test_cropbox_outside_mediabox_is_clipped_like_pdfium(self):
        frame = PageFrame((0, 0, 300, 400), (50, 40, 350, 260), 0)
        self.assertAlmostEqual(frame.width, 250)
        self.assertAlmostEqual(frame.height, 220)

    def test_plumber_and_user_space_agree_for_a_point(self):
        # pdfplumber 的顯示座標（MediaBox 原點）與用戶空間換算必須一致，否則裁切位置會錯。
        frame = PageFrame((0, 0, 300, 400), (50, 40, 350, 260), 90)
        plumber = frame.plumber_box(200, 100, 250, 150)
        user = frame.user_box(100, 200, 150, 250)
        self.assertEqual(tuple(round(v, 6) for v in plumber), tuple(round(v, 6) for v in user))


class DetectionRuleTests(unittest.TestCase):
    """偵測規則的純函式測試：用 dict 直接描述頁面，不需要 PDF。"""

    def obj(self, x0, top, x1, bottom, kind="rect", fill=True):
        return {"x0": x0, "top": top, "x1": x1, "bottom": bottom, "kind": kind, "fill": fill}

    def chars(self, *boxes):
        return [{"x0": x0, "top": top, "x1": x1, "bottom": bottom, "text": "x"} for x0, top, x1, bottom in boxes]

    def page(self, objects, chars=(), tables=(), width=600, height=800):
        return {"width": width, "height": height, "objects": list(objects), "chars": list(chars),
                "images": [], "tables": list(tables)}

    def bars(self, x=100, y=400):
        return [self.obj(x + i * 50, y, x + i * 50 + 30, y + h) for i, h in enumerate([60, 110, 80, 140])]

    def test_bar_group_is_one_region_with_axis_labels(self):
        labels = self.chars((100, 412, 108, 420), (150, 412, 158, 420))
        objects = self.bars() + [self.obj(90, 400, 300, 401, "line", False)]
        regions, notes = pdf_figures.detect_regions(self.page(objects, labels))
        self.assertEqual(len(regions), 1)
        self.assertEqual(notes, [])

    def test_polyline_with_one_curve_and_large_area_is_a_figure(self):
        curve = self.obj(100, 300, 400, 500, "curve", False)
        axes = [self.obj(90, 500, 410, 501, "line", False), self.obj(90, 290, 91, 510, "line", False)]
        regions, _ = pdf_figures.detect_regions(self.page([curve] + axes))
        self.assertEqual(len(regions), 1)

    def test_full_page_background_is_ignored(self):
        background = self.obj(0, 0, 600, 800)
        axis = self.obj(90, 400, 360, 401, "line", False)
        regions, _ = pdf_figures.detect_regions(self.page([background, axis] + self.bars()))
        self.assertEqual(len(regions), 1)
        self.assertLess(regions[0]["box"][2] - regions[0]["box"][0], 500)

    def test_grid_inside_a_table_is_removed(self):
        grid = [self.obj(72, 500 + i * 20, 400, 501 + i * 20, "line", False) for i in range(6)]
        grid += [self.obj(72 + j * 80, 500, 73 + j * 80, 600, "line", False) for j in range(5)]
        regions, _ = pdf_figures.detect_regions(self.page(grid, tables=[(72, 500, 400, 600)]))
        self.assertEqual(regions, [])

    def test_full_width_header_rule_is_removed_when_isolated(self):
        rule = self.obj(30, 40, 570, 41, "line", False)
        regions, _ = pdf_figures.detect_regions(self.page([rule]))
        self.assertEqual(regions, [])

    def test_framed_text_box_is_not_a_figure(self):
        frame = self.obj(72, 480, 372, 600, "rect", False)
        text = self.chars(*[(82, 500 + i * 18, 360, 510 + i * 18) for i in range(5)])
        regions, _ = pdf_figures.detect_regions(self.page([frame], text))
        self.assertEqual(regions, [])

    def test_too_many_objects_skip_detection_with_a_note(self):
        # 上限在測試內縮成 50，避免突變成極大值時此測試建立上億個物件而耗盡記憶體；
        # 真正的上限 5000 由 SpecConstantTests 用字面值檢查。
        with patch.object(pdf_figures, "MAX_GRAPHIC_OBJECTS", 50):
            objects = [self.obj(10, 10, 20, 20, "line", False) for _ in range(51)]
            regions, notes = pdf_figures.detect_regions(self.page(objects))
        self.assertEqual(regions, [])
        self.assertEqual(notes, [pdf_figures.NOTE_TOO_MANY_OBJECTS])

    def test_more_than_eight_regions_keeps_the_largest_and_notes_it(self):
        objects = []
        for number in range(9):
            size = 130 + number * 5
            x = 20 + (number % 3) * 280
            y = 20 + (number // 3) * 260
            objects += [self.obj(x, y, x + size, y + size), self.obj(x + 5, y, x + 6, y + size, "line", False),
                        self.obj(x, y + size - 1, x + size, y + size, "line", False)]
        regions, notes = pdf_figures.detect_regions(self.page(objects, width=900, height=800))
        self.assertEqual(len(regions), pdf_figures.MAX_REGIONS_PER_PAGE)
        self.assertEqual(notes, [pdf_figures.NOTE_TOO_MANY_REGIONS])

    def test_tiny_group_below_minimum_size_is_not_a_figure(self):
        small = [self.obj(100, 100, 110, 110), self.obj(112, 100, 122, 110), self.obj(124, 100, 134, 110)]
        regions, _ = pdf_figures.detect_regions(self.page(small))
        self.assertEqual(regions, [])

    def test_embedded_image_filling_most_of_a_frame_is_handed_back_to_f4(self):
        region = {"box": (100, 100, 300, 250), "top": 100, "members": 4, "curves": 0}
        self.assertEqual(pdf_figures.resolve_embedded([region], [(105, 105, 295, 245)]), [])
        self.assertEqual(pdf_figures.resolve_embedded([region], [(120, 120, 140, 140)]), [region])

    def test_embedded_image_inside_a_kept_region_is_covered(self):
        covered = pdf_figures.embedded_covered_by([{"box": (100, 100, 300, 250)}])
        self.assertTrue(covered((120, 120, 160, 160)))
        self.assertFalse(covered((280, 240, 340, 300)))

    def test_budget_is_exhausted_at_its_limit(self):
        budget = FigureBudget(limit=2)
        budget.used = 2
        self.assertTrue(budget.exhausted())



def _box(x0, top, x1, bottom, kind="rect", fill=True):
    return {"x0": x0, "top": top, "x1": x1, "bottom": bottom, "kind": kind, "fill": fill}


def _glyphs(x0, x1, top, bottom, pitch, glyph_width):
    """沿水平方向排列的字元框（只給偵測用，不需要真的文字）。"""
    result = []
    x = x0
    while x + glyph_width <= x1:
        result.append({"x0": x, "x1": x + glyph_width, "top": top, "bottom": bottom, "text": "x"})
        x += pitch
    return result


def _page(objects, chars=(), tables=(), width=600, height=800):
    return {"width": width, "height": height, "objects": list(objects), "chars": list(chars),
            "images": [], "tables": list(tables)}


class SpecConstantTests(unittest.TestCase):
    """規格數值以字面寫出：常數被改掉時，這裡會直接失敗（行為測試另由 patch 驗證）。"""

    def test_limits_and_render_settings_match_the_specification(self):
        self.assertEqual(pdf_figures.RENDER_DPI, 150)
        self.assertEqual(pdf_figures.MAX_GRAPHIC_OBJECTS, 5000)
        self.assertEqual(pdf_figures.MAX_REGIONS_PER_PAGE, 8)
        self.assertEqual(pdf_figures.MAX_CROPS_PER_DOCUMENT, 300)
        self.assertEqual(pdf_figures.MAX_LONG_SIDE_PX, 4000)
        self.assertEqual(pdf_figures.MAX_PIXELS, 12_000_000)
        self.assertEqual(pdf_figures.CHECKPOINT_STRIDE, 500)
        self.assertEqual(FigureBudget().limit, 300)


class RuleStrengthTests(unittest.TestCase):
    """每條排除規則都有一組輸入：規則生效時不成圖；規則失效（突變）時這組輸入會形成區域。"""

    def assert_no_region(self, objects, chars=(), **kwargs):
        regions, _ = pdf_figures.detect_regions(_page(objects, chars, **kwargs))
        self.assertEqual(regions, [])

    def test_underline_rows_under_text_are_removed(self):
        objects, chars = [], []
        for row in range(4):
            top = 500 + row * 10
            objects.append(_box(72, top, 552, top + 1, "line", False))
            chars += _glyphs(72, 552, top - 5, top - 1, pitch=5, glyph_width=3)
        self.assert_no_region(objects, chars)

    def test_text_highlight_rows_are_removed_when_they_carry_text(self):
        objects, chars = [], []
        for row in range(4):
            top = 500 + row * 10
            objects.append(_box(72, top, 472, top + 12))
            chars += _glyphs(72, 472, top + 1.5, top + 10.5, pitch=10, glyph_width=3)
        self.assert_no_region(objects, chars)

    def test_stacked_isolated_header_rules_are_removed(self):
        objects = [_box(30, y, 570, y + 1, "line", False) for y in (10, 20, 30, 40, 50)]
        self.assert_no_region(objects)

    def test_text_dense_group_of_filled_rects_is_not_a_figure(self):
        objects, chars = [], []
        for x in (100, 210, 320):
            objects.append(_box(x, 300, x + 100, 400))
            for row in range(7):
                top = 300 + row * 14 + 2
                chars += _glyphs(x, x + 100, top, top + 10, pitch=14, glyph_width=10)
        self.assert_no_region(objects, chars)

    def test_axis_label_just_below_the_axis_joins_the_figure(self):
        objects = [_box(100 + i * 50, 300 - height, 130 + i * 50, 300) for i, height in enumerate([60, 110, 80])]
        objects.append(_box(90, 300, 330, 301, "line", False))
        labels = _glyphs(100, 230, 308, 314, pitch=8, glyph_width=4)
        regions, _ = pdf_figures.detect_regions(_page(objects, labels))
        self.assertEqual(len(regions), 1)
        self.assertGreaterEqual(regions[0]["box"][3], 314)

    def test_gap_of_ten_points_merges_groups_only_with_the_cluster_pad(self):
        objects = [_box(100, 300, 160, 360), _box(170, 300, 230, 360),
                   _box(100, 370, 160, 430), _box(170, 370, 230, 430)]
        regions, _ = pdf_figures.detect_regions(_page(objects))
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0]["members"], 4)

    def test_large_curve_is_a_figure_and_a_curve_below_five_percent_is_not(self):
        regions, _ = pdf_figures.detect_regions(_page([_box(100, 300, 400, 500, "curve", False)]))
        self.assertEqual(len(regions), 1)
        self.assert_no_region([_box(100, 300, 300, 400, "curve", False)])

    def test_narrow_group_is_rejected_by_minimum_side(self):
        # 外緣 8pt（F8b 由 4 調整）後，核心寬 18 → 外框寬 34 < 36，仍低於最小邊長；原先的寬 20 已達 36，不再適用。
        narrow = [_box(100, 100, 118, 230), _box(100, 240, 118, 370), _box(100, 380, 118, 510)]
        self.assert_no_region(narrow)
        wide = [_box(100, 100, 160, 230), _box(100, 240, 160, 370), _box(100, 380, 160, 510)]
        regions, _ = pdf_figures.detect_regions(_page(wide))
        self.assertEqual(len(regions), 1)

    def test_region_box_is_the_figure_plus_an_eight_point_margin(self):
        # 三根柱子間距 5pt（聚類可合併），核心框 (100, 400, 200, 510)，外加 8pt 外緣（F8b 由 4 調整）後應為 (92, 392, 208, 518)。
        objects = [_box(100, 400, 130, 460), _box(135, 400, 165, 510), _box(170, 400, 200, 480)]
        regions, _ = pdf_figures.detect_regions(_page(objects))
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0]["box"], (92, 392, 208, 518))

    def test_region_just_below_two_percent_of_the_page_is_rejected(self):
        # 核心 44×140，外加 8pt 外緣後 60×156 = 9360，約 1.9%（頁面 600×800），仍低於 2%。
        short = [_box(100, 100, 112, 240), _box(116, 100, 128, 240), _box(132, 100, 144, 240)]
        self.assert_no_region(short)

    def test_region_just_above_two_percent_of_the_page_is_kept(self):
        # 同樣的寬度，高度加到 208 後外框 60×224 = 13440，約 2.7%，應保留。
        tall = [_box(100, 100, 112, 300), _box(116, 100, 128, 300), _box(132, 100, 144, 300)]
        regions, _ = pdf_figures.detect_regions(_page(tall))
        self.assertEqual(len(regions), 1)

    def test_region_covering_over_ninety_percent_of_the_page_is_rejected(self):
        # 兩欄各自都不到 85%（不會被當背景），但聚類後外緣框約 96.5%，超過 90% 上限。
        wide = [_box(10, 10, 300, 790), _box(310, 10, 590, 790), _box(20, 20, 30, 30)]
        self.assert_no_region(wide)

    def test_region_of_sixty_percent_of_the_page_is_kept(self):
        # 同樣結構、高度降到 500 後約 61%，應保留，證明拒絕來自面積上限而非其他規則。
        columns = [_box(10, 10, 300, 500), _box(310, 10, 590, 500), _box(20, 20, 30, 30)]
        regions, _ = pdf_figures.detect_regions(_page(columns))
        self.assertEqual(len(regions), 1)

    def test_dense_clustering_calls_checkpoints_inside_the_pair_loop(self):
        objects = [_box(100 + i % 20, 100 + i // 20, 103 + i % 20, 103 + i // 20) for i in range(600)]
        calls = []
        pdf_figures.detect_regions(_page(objects), lambda: calls.append(1))
        self.assertGreaterEqual(len(calls), 50)

    def test_cancel_raised_inside_the_pair_loop_propagates(self):
        objects = [_box(100 + i % 20, 100 + i // 20, 103 + i % 20, 103 + i // 20) for i in range(600)]
        count = {"calls": 0}

        def stop_inside_pairs():
            count["calls"] += 1
            if count["calls"] == 60:
                raise Cancelled()

        with self.assertRaises(Cancelled):
            pdf_figures.detect_regions(_page(objects), stop_inside_pairs)
        self.assertEqual(count["calls"], 60)


class FigureDetectionPdfTests(FigureTestBase):
    """PDF 端到端：圖表應各裁切一張，非圖表應零張。"""

    def assert_one_crop_with_text_in_body(self, draw, *, name):
        source = write_pdf(self.root / f"{name}.pdf", draw)
        destination = self.convert(source, name=f"{name}.md")
        crops = self.crops_of(destination)
        self.assertEqual(len(crops), 1, msg=name)
        text = destination.read_text(encoding="utf-8")
        self.assertIn("Body paragraph text above the figure", text)
        self.assertIn("已裁切 1 個向量圖表區域（含其中文字），正文仍保留原文字，請對照原頁。", text)
        self.assertNotIn("內嵌圖片已另存；向量圖表", text)
        return crops[0]

    def test_bar_chart_is_cropped_and_keeps_its_colors(self):
        crop = self.assert_one_crop_with_text_in_body(lambda c: bar_chart(c), name="bar")
        self.assertGreater(feature_pixels(crop, BLUE), 500)
        self.assertGreater(feature_pixels(crop, RED), 500)

    def test_line_chart_is_cropped(self):
        crop = self.assert_one_crop_with_text_in_body(lambda c: line_chart(c), name="line")
        self.assertGreater(feature_pixels(crop, (230, 26, 26), tolerance=60), 50)

    def test_pie_chart_is_cropped_with_its_three_slices(self):
        crop = self.assert_one_crop_with_text_in_body(lambda c: pie_chart(c), name="pie")
        self.assertGreater(feature_pixels(crop, (26, 178, 51)), 500)
        self.assertGreater(feature_pixels(crop, (230, 153, 0)), 200)

    def test_form_xobject_chart_is_cropped(self):
        crop = self.assert_one_crop_with_text_in_body(lambda c: form_chart(c), name="form")
        self.assertGreater(feature_pixels(crop, BLUE), 500)

    def test_grid_table_produces_no_crop(self):
        def grid(c):
            for i in range(6):
                c.line(72, 500 + i * 20, 400, 500 + i * 20)
            for j in range(5):
                c.line(72 + j * 80, 500, 72 + j * 80, 600)
            for i in range(5):
                for j in range(4):
                    c.drawString(80 + j * 80, 505 + i * 20, f"{i}{j}")
        self.assert_no_crop(grid, name="grid")

    def test_underlined_links_produce_no_crop(self):
        def links(c):
            for i in range(6):
                c.drawString(72, 500 + i * 20, "Link text underlined here")
                c.line(72, 498 + i * 20, 200, 498 + i * 20)
        self.assert_no_crop(links, name="links")

    def test_full_page_background_with_text_produces_no_crop(self):
        def background(c):
            c.setFillColorRGB(0.97, 0.97, 0.9)
            c.rect(0, 0, 595, 842, fill=1, stroke=0)
            c.setFillColorRGB(0, 0, 0)
            for i in range(10):
                c.drawString(72, 600 - i * 14, "Ordinary paragraph line on a tinted page background.")
        self.assert_no_crop(background, name="background")

    def test_header_rule_produces_no_crop(self):
        def header(c):
            c.line(30, 800, 565, 800)
        self.assert_no_crop(header, name="header")

    def test_framed_text_box_produces_no_crop(self):
        def box(c):
            c.rect(72, 480, 300, 120, fill=0, stroke=1)
            for i in range(5):
                c.drawString(82, 580 - i * 18, f"Boxed sentence number {i} inside a frame.")
        self.assert_no_crop(box, name="box")

    def assert_no_crop(self, draw, *, name):
        source = write_pdf(self.root / f"{name}.pdf", draw)
        destination = self.convert(source, name=f"{name}.md")
        self.assertEqual(self.crops_of(destination), [], msg=name)
        self.assertNotIn("已裁切", destination.read_text(encoding="utf-8"))

    def test_crop_is_off_by_default_and_ignored_without_save_images(self):
        source = write_pdf(self.root / "off.pdf", lambda c: bar_chart(c))
        off = self.convert(source, name="off.md", crop=False)
        on_without_images = self.convert(source, name="on-no-images.md", crop=True, save_images=False)
        self.assertEqual(sha256_of(off), sha256_of(on_without_images))
        self.assertFalse(self.assets_of(on_without_images).exists())


class RotationAndCropBoxTests(FigureTestBase):
    """旋轉與 CropBox：裁切的像素必須與同一頁完整渲染的對應位置逐像素吻合（容差很小）。"""

    def assert_crop_matches_full_render(self, source, destination):
        from PIL import Image, ImageChops, ImageStat
        import pypdfium2
        crops = self.crops_of(destination)
        self.assertEqual(len(crops), 1)
        crop = Image.open(crops[0]).convert("RGB")
        document = pypdfium2.PdfDocument(str(source))
        page = document[0]
        bitmap = page.render(scale=150 / 72)
        full = bitmap.to_pil().convert("RGB")
        bitmap.close()
        page.close()
        document.close()
        full_red = feature_bbox(full, RED)
        crop_red = feature_bbox(crop, RED)
        self.assertIsNotNone(full_red)
        self.assertIsNotNone(crop_red)
        offset_x, offset_y = full_red[0] - crop_red[0], full_red[1] - crop_red[1]
        self.assertGreaterEqual(offset_x, 0)
        self.assertGreaterEqual(offset_y, 0)
        self.assertLessEqual(offset_x + crop.width, full.width)
        self.assertLessEqual(offset_y + crop.height, full.height)
        window = full.crop((offset_x, offset_y, offset_x + crop.width, offset_y + crop.height))
        mean = sum(ImageStat.Stat(ImageChops.difference(window, crop)).mean) / 3
        self.assertLess(mean, 2.0)
        # 紅色位置在裁切內的偏移與完整渲染一致（容差 2px）。
        self.assertLessEqual(abs((full_red[0] - offset_x) - crop_red[0]), 2)
        self.assertLessEqual(abs((full_red[1] - offset_y) - crop_red[1]), 2)

    def test_crop_pixels_match_the_page_for_every_rotation(self):
        for rotation in (0, 90, 180, 270):
            with self.subTest(rotation=rotation):
                source = write_pdf(self.root / f"rot{rotation}.pdf", lambda c: bar_chart(c), rotation=rotation)
                destination = self.convert(source, name=f"rot{rotation}.md")
                self.assert_crop_matches_full_render(source, destination)

    def test_crop_pixels_match_the_page_with_a_cropbox_for_every_rotation(self):
        for rotation in (0, 90, 270):
            with self.subTest(rotation=rotation):
                source = write_pdf(self.root / f"cb{rotation}.pdf", lambda c: bar_chart(c), rotation=rotation,
                                   cropbox=(60, 40, 500, 760))
                destination = self.convert(source, name=f"cb{rotation}.md")
                self.assert_crop_matches_full_render(source, destination)


def write_raw_pdf(path, content, *, mediabox, cropbox=None, rotate=0):
    """手寫最小 PDF：用來控制 MediaBox 非零原點的情形（reportlab 無法直接設定）。內容為一頁。"""
    def box(values):
        return "[" + " ".join(str(v) for v in values) + "]"
    body = content.encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        ("<< /Type /Page /Parent 2 0 R /MediaBox " + box(mediabox)
         + (" /CropBox " + box(cropbox) if cropbox else "")
         + f" /Rotate {rotate} /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>").encode("latin-1"),
        b"<< /Length " + str(len(body)).encode() + b" >>\nstream\n" + body + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, payload in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + payload + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    Path(path).write_bytes(bytes(out))
    return Path(path)


    def test_mediabox_with_nonzero_origin_and_cropbox_matches_the_page(self):
        # MediaBox 原點為 (20, 30)，CropBox 再縮小；裁切仍須與完整渲染逐像素吻合。
        content = ("0.1 0.4 0.9 rg 150 380 30 60 re f 200 380 30 110 re f 250 380 30 80 re f "
                   "1 0 0 rg 300 380 30 90 re f 0 0 0 RG 140 380 m 340 380 l S 140 380 m 140 510 l S "
                   "BT /F1 10 Tf 72 790 Td (Body text above the figure.) Tj ET")
        for rotate in (0, 90, 270):
            with self.subTest(rotate=rotate):
                source = write_raw_pdf(self.root / f"raw{rotate}.pdf", content, mediabox=(20, 30, 615, 872),
                                       cropbox=(60, 70, 520, 800), rotate=rotate)
                destination = self.convert(source, name=f"raw{rotate}.md")
                self.assert_crop_matches_full_render(source, destination)


class EmbeddedImageInteractionTests(FigureTestBase):
    def jpeg(self, name, size=(60, 60), color=(40, 160, 90)):
        from PIL import Image
        path = self.root / name
        Image.new("RGB", size, color).save(path, quality=95)
        return path

    def test_picture_inside_a_chart_is_covered_by_the_crop_and_not_saved_twice(self):
        picture = self.jpeg("inside.jpg")

        def chart(c):
            bar_chart(c)
            c.drawImage(str(picture), 160, 385, 60, 60)

        source = write_pdf(self.root / "inside.pdf", chart)
        destination = self.convert(source, name="inside.md")
        assets = self.assets_of(destination)
        self.assertEqual(sorted(p.name for p in assets.iterdir()), ["img-0001.png"])

    def test_picture_inside_a_chart_is_kept_by_f4_when_its_crop_fails(self):
        picture = self.jpeg("kept.jpg")

        def chart(c):
            bar_chart(c)
            c.drawImage(str(picture), 160, 385, 60, 60)

        source = write_pdf(self.root / "kept.pdf", chart)
        with patch("desktop_app.pdf_figures._render_crop", side_effect=RuntimeError("render")):
            destination = self.convert(source, name="kept.md")
        self.assertEqual(sorted(p.name for p in self.assets_of(destination).iterdir()), ["img-0001.jpg"])

    def test_picture_in_a_frame_is_kept_by_f4_and_no_crop_is_made(self):
        picture = self.jpeg("frame.jpg", size=(190, 140))

        def framed(c):
            c.line(100, 400, 300, 400)
            c.line(100, 400, 100, 550)
            c.line(300, 400, 300, 550)
            c.line(100, 550, 300, 550)
            c.drawImage(str(picture), 105, 405, 190, 140)

        source = write_pdf(self.root / "frame.pdf", framed)
        destination = self.convert(source, name="frame.md")
        assets = self.assets_of(destination)
        self.assertEqual(sorted(p.name for p in assets.iterdir()), ["img-0001.jpg"])
        self.assertNotIn("已裁切", destination.read_text(encoding="utf-8"))


class LimitAndFailureTests(FigureTestBase):
    def test_more_than_eight_charts_on_one_page_crop_eight_and_note_it(self):
        def many(c):
            for row in range(3):
                for column in range(3):
                    bar_chart(c, x=40 + column * 250, y=60 + row * 340)

        source = write_pdf(self.root / "many.pdf", many, pagesize=(800, 1100))
        destination = self.convert(source, name="many.md")
        self.assertEqual(len(self.crops_of(destination)), 8)
        text = destination.read_text(encoding="utf-8")
        self.assertIn(pdf_figures.NOTE_TOO_MANY_REGIONS, text)
        self.assertIn("已裁切 8 個向量圖表區域", text)

    def test_detection_error_keeps_f4_images_and_adds_a_note(self):
        from PIL import Image
        picture = self.root / "photo.png"
        Image.new("RGB", (80, 80), (10, 20, 200)).save(picture)

        def photo(c):
            c.drawImage(str(picture), 72, 500, 120, 120)

        source = write_pdf(self.root / "photo.pdf", photo)
        with patch("desktop_app.pdf_figures.detect_regions", side_effect=RuntimeError("boom")):
            destination = self.convert(source, name="photo.md")
        self.assertEqual(len(list(self.assets_of(destination).iterdir())), 1)
        self.assertIn("向量圖表偵測失敗（RuntimeError）", destination.read_text(encoding="utf-8"))

    def test_render_error_skips_one_region_and_keeps_the_text(self):
        source = write_pdf(self.root / "render.pdf", lambda c: bar_chart(c))
        with patch("desktop_app.pdf_figures._render_crop", side_effect=RuntimeError("render")):
            destination = self.convert(source, name="render.md")
        self.assertEqual(self.crops_of(destination), [])
        text = destination.read_text(encoding="utf-8")
        self.assertIn("向量圖表區域裁切失敗（RuntimeError）", text)
        self.assertIn("Body paragraph text above the figure", text)

    def test_collector_refusing_the_crop_leaves_no_dangling_link(self):
        source = write_pdf(self.root / "refused.pdf", lambda c: bar_chart(c))
        original = image_assets.ImageCollector.add

        def refuse_png(self, data, extension):
            if extension == "png":
                return None
            return original(self, data, extension)

        with patch.object(image_assets.ImageCollector, "add", refuse_png):
            destination = self.convert(source, name="refused.md")
        self.assertNotIn("![img-", destination.read_text(encoding="utf-8"))
        self.assertFalse(self.assets_of(destination).exists())


    def test_document_budget_constant_limits_crops_and_adds_one_note(self):
        def three(c):
            for column in range(3):
                bar_chart(c, x=40 + column * 250, y=400)

        source = write_pdf(self.root / "three.pdf", three, pagesize=(800, 1100))
        with patch.object(pdf_figures, "MAX_CROPS_PER_DOCUMENT", 2):
            destination = self.convert(source, name="three.md")
        self.assertEqual(len(self.crops_of(destination)), 2)
        text = destination.read_text(encoding="utf-8")
        self.assertEqual(text.count(pdf_figures.NOTE_DOCUMENT_LIMIT), 1)

    def test_too_many_objects_is_checked_before_building_the_page_data(self):
        from desktop_app import image_assets as assets

        class FakePage:
            rects = [None] * (pdf_figures.MAX_GRAPHIC_OBJECTS + 1)
            lines = []
            curves = []
            images = []
            chars = []

        source = write_pdf(self.root / "fake.pdf", lambda c: c.drawString(72, 700, "x"))
        import pypdfium2
        document = pypdfium2.PdfDocument(str(source))
        try:
            with assets.collecting(self.root, enabled=True) as collector, \
                    patch.object(pdf_figures, "visual_page_data", side_effect=AssertionError("built")) as built:
                links, notes = pdf_figures.figure_page_links(document, 0, FakePage(), [], collector,
                                                             lambda: None, FigureBudget())
        finally:
            document.close()
        self.assertEqual(links, [])
        self.assertEqual(notes, [pdf_figures.NOTE_TOO_MANY_OBJECTS])
        built.assert_not_called()

    def test_crop_failure_note_names_the_exception_type(self):
        source = write_pdf(self.root / "named.pdf", lambda c: bar_chart(c))
        with patch("desktop_app.pdf_figures._render_crop", side_effect=ValueError("x")):
            destination = self.convert(source, name="named.md")
        self.assertIn("向量圖表區域裁切失敗（ValueError）", destination.read_text(encoding="utf-8"))


class CancellationTests(FigureTestBase):
    def run_counting_checkpoints(self, source):
        calls = 0

        def count():
            nonlocal calls
            calls += 1

        self.convert(source, name="baseline.md", checkpoint=count)
        return calls

    def test_cancel_at_every_checkpoint_leaves_no_output_or_staging(self):
        source = write_pdf(self.root / "cancel.pdf", lambda c: bar_chart(c))
        total = self.run_counting_checkpoints(source)
        self.assertGreater(total, 10)
        for stop in range(1, total + 1):
            seen = 0

            def one_shot(stop=stop):
                nonlocal seen
                seen += 1
                if seen == stop:
                    raise Cancelled()

            name = f"one-{stop}.md"
            with self.assertRaises(Cancelled):
                self.convert(source, name=name, checkpoint=one_shot)
            self.assertFalse((self.root / name).exists())
            self.assertFalse((self.root / f"one-{stop}_images").exists())
            self.assertEqual(list(self.root.glob(".conversion-*")), [])

    def test_persistent_cancel_after_each_point_also_leaves_nothing(self):
        source = write_pdf(self.root / "persist.pdf", lambda c: bar_chart(c))
        total = self.run_counting_checkpoints(source)
        for stop in range(1, total + 1):
            seen = 0

            def persistent(stop=stop):
                nonlocal seen
                seen += 1
                if seen >= stop:
                    raise Cancelled()

            name = f"persist-{stop}.md"
            with self.assertRaises(Cancelled):
                self.convert(source, name=name, checkpoint=persistent)
            self.assertFalse((self.root / name).exists())
            self.assertFalse((self.root / f"persist-{stop}_images").exists())
            self.assertEqual(list(self.root.glob(".conversion-*")), [])

    def test_cancel_inside_the_renderer_propagates(self):
        source = write_pdf(self.root / "render-cancel.pdf", lambda c: bar_chart(c))
        with patch("desktop_app.pdf_figures._render_crop", side_effect=Cancelled()):
            with self.assertRaises(Cancelled):
                self.convert(source, name="render-cancel.md")
        self.assertEqual(list(self.root.glob("*_images")), [])
        self.assertEqual(list(self.root.glob(".conversion-*")), [])


class DeterminismAndBaselineTests(FigureTestBase):
    def test_same_input_gives_the_same_markdown_and_crop_bytes(self):
        source = write_pdf(self.root / "twice.pdf", lambda c: bar_chart(c))
        first = self.convert(source, name="same.md")
        again = self.root / "again"
        again.mkdir()
        second = again / "same.md"
        convert_document(Request(source, second, quality=Quality.PRECISE, save_images=True, crop_figures=True),
                         lambda: None)
        self.assertEqual(sha256_of(first), sha256_of(second))
        self.assertEqual(sha256_of(self.crops_of(first)[0]),
                         sha256_of(self.assets_of(second).joinpath("img-0001.png")))

    def test_switch_off_output_matches_the_main_baseline(self):
        from test_pdf_images import build_baseline_fixture
        source = build_baseline_fixture(self.root / "fixture.pdf")
        destination = self.convert(source, name="off.md", crop=False, save_images=False)
        self.assertEqual(sha256_of(destination), BASELINE_PRECISE_SHA256)

    def test_save_images_only_matches_f4_output_on_the_fixture(self):
        from test_pdf_images import build_baseline_fixture
        source = build_baseline_fixture(self.root / "fixture.pdf")
        destination = self.convert(source, name="precise.md", crop=False)
        self.assertEqual(sha256_of(destination), F4_SAVE_IMAGES_PRECISE_SHA256)

    def test_crop_on_fixture_without_vector_charts_keeps_the_f4_output(self):
        from test_pdf_images import build_baseline_fixture
        source = build_baseline_fixture(self.root / "fixture.pdf")
        destination = self.convert(source, name="precise.md", crop=True)
        self.assertEqual(sha256_of(destination), F4_SAVE_IMAGES_PRECISE_SHA256)


class VectorNoteTests(FigureTestBase):
    def test_vector_note_text_is_unchanged_when_cropping_is_off(self):
        from desktop_app import pdf_images
        self.assertEqual(pdf_images.VECTOR_NOTE, "內嵌圖片已另存；向量圖表（非影像物件）不會被擷取，請對照原頁。")
        from PIL import Image
        picture = self.root / "note.png"
        Image.new("RGB", (80, 80), (10, 20, 200)).save(picture)

        def page(c):
            bar_chart(c)
            c.drawImage(str(picture), 400, 600, 100, 100)

        source = write_pdf(self.root / "note.pdf", page)
        destination = self.convert(source, name="note.md", crop=False)
        text = destination.read_text(encoding="utf-8")
        self.assertIn(pdf_images.VECTOR_NOTE, text)
        self.assertNotIn("已裁切", text)
        # 關閉裁切時只有 F4 的那張內嵌圖（圖表不另存）。
        self.assertEqual(sorted(p.name for p in self.assets_of(destination).iterdir()), ["img-0001.png"])
        cropped = self.convert(source, name="note-crop.md", crop=True)
        cropped_text = cropped.read_text(encoding="utf-8")
        self.assertNotIn(pdf_images.VECTOR_NOTE, cropped_text)
        self.assertIn("已裁切 1 個向量圖表區域", cropped_text)
        self.assertEqual(sorted(p.name for p in self.assets_of(cropped).iterdir()), ["img-0001.png", "img-0002.png"])


class BodyAndSummaryTests(FigureTestBase):
    """確認：裁切不會把圖表文字從正文移除，也不改變品質提醒的摘要。"""

    def test_quality_summary_is_unchanged_by_cropping(self):
        source = write_pdf(self.root / "summary.pdf", lambda c: bar_chart(c))
        off = convert_document(Request(source, self.root / "s-off.md", save_images=True, crop_figures=False),
                               lambda: None)
        on = convert_document(Request(source, self.root / "s-on.md", save_images=True, crop_figures=True),
                              lambda: None)
        self.assertEqual(off, on)
        self.assertIn("Q1", (self.root / "s-on.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
