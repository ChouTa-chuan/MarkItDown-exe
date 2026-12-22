"""F8b：裁切框邊緣截斷的回歸測試（文字片語切段、小群吸收、外緣加大、正文寬列不併入）。

全部用 reportlab 現場合成「化學式」頁（兩個六角環、上方 OH 標籤、同列的正文、中間的箭頭、右側 COOH），
不把實機的 918761.pdf 放進 repo。精準與快速兩個模式都測，並以 PNG 墨跡與版面座標雙重驗證。
"""
import importlib.util
import math
import tempfile
import unittest
from pathlib import Path

from desktop_app import pdf_figures
from desktop_app.core import Quality, Request
from desktop_app.conversion import convert_document

from test_pdf_figures import _box, _glyphs, _page, bar_chart, feature_pixels, BLUE, RED  # noqa: E402

HAS_STACK = all(importlib.util.find_spec(name) for name in ("pdfplumber", "pypdfium2", "reportlab", "PIL"))

LABEL = (128, 0, 160)   # OH、COOH 標籤的顏色（與結構的黑線區分，供 PNG 墨跡判斷）
ARROW = (255, 128, 0)   # 箭頭的顏色
BODY_BEFORE = "Body paragraph text above the figure."
BODY_AFTER = "Closing body paragraph after the figure."
BODY_ROW = "Reaction scheme text continues on the same row here and on toward the margin"
TOLERANCE = 0.5


# ---------------------------------------------------------------------------
# 純函式測試（dict 版面，不需要 PDF）
# ---------------------------------------------------------------------------

class PhraseSplitTests(unittest.TestCase):
    """文字片語切段：同列內水平間隙超過 1.5 倍字高就切開。"""

    def test_far_apart_text_on_one_row_becomes_separate_phrases(self):
        label = _glyphs(100, 116, 300, 310, pitch=8, glyph_width=7)
        body = _glyphs(300, 520, 300, 310, pitch=6, glyph_width=5)
        phrases = pdf_figures._text_lines(label + body)
        self.assertEqual(len(phrases), 2)
        self.assertEqual(phrases[0][0], 100)
        self.assertEqual(phrases[1][0], 300)

    def test_normal_word_spacing_stays_one_phrase(self):
        # 字高 10，門檻 15pt；字距 1pt 遠小於門檻，整句仍為一個片語。
        sentence = _glyphs(72, 400, 300, 310, pitch=8, glyph_width=7)
        self.assertEqual(len(pdf_figures._text_lines(sentence)), 1)

    def test_gap_threshold_is_one_and_a_half_character_heights(self):
        # 字高 10：間隙 14 不切、間隙 16 切開。
        below = [{"x0": 0, "x1": 10, "top": 0, "bottom": 10}, {"x0": 24, "x1": 34, "top": 0, "bottom": 10}]
        above = [{"x0": 0, "x1": 10, "top": 0, "bottom": 10}, {"x0": 26, "x1": 36, "top": 0, "bottom": 10}]
        self.assertEqual(len(pdf_figures._text_lines(below)), 1)
        self.assertEqual(len(pdf_figures._text_lines(above)), 2)


def _ring(cx, cy, r):
    """六角環的六條邊（每條邊是一個 line 物件，與 PDF 的線段一致）。"""
    pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
           for a in (90, 30, -30, -90, -150, 150)]
    edges = []
    for i in range(6):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % 6]
        edges.append({"x0": min(x0, x1), "x1": max(x0, x1), "top": min(y0, y1), "bottom": max(y0, y1),
                      "kind": "line", "fill": False})
    return edges


def _arrow(x0, x1, y):
    """水平箭頭：軸線加兩條頭部短線（三個 line 物件）。"""
    head = 9
    return [{"x0": x0, "x1": x1, "top": y, "bottom": y, "kind": "line", "fill": False},
            {"x0": x1 - head, "x1": x1, "top": y - 3, "bottom": y, "kind": "line", "fill": False},
            {"x0": x1 - head, "x1": x1, "top": y, "bottom": y + 3, "kind": "line", "fill": False}]


class FragmentAbsorptionTests(unittest.TestCase):
    """小群（箭頭、斷開的鍵）距已接受區域 24pt 內才併入；不做區域對區域的合併。"""

    def ring_box(self):
        regions, _ = pdf_figures.detect_regions(_page(_ring(170, 360, 60)))
        self.assertEqual(len(regions), 1)
        return regions[0]["box"]

    def test_arrow_fifteen_points_from_a_structure_joins_its_region(self):
        ring = _ring(170, 360, 60)                 # 六角環核心約 x 118–222、y 300–420
        arrow = _arrow(237, 282, 360)              # 與環（核心右緣 x=222）相距 15pt：> 12pt 的聚類門檻、< 24pt 的吸收門檻
        regions, _ = pdf_figures.detect_regions(_page(ring + arrow))
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0]["members"], len(ring) + len(arrow))
        box = regions[0]["box"]
        self.assertLessEqual(box[0], 237)
        self.assertGreaterEqual(box[2], 282)

    def test_arrow_beyond_reach_is_left_out(self):
        ring = _ring(170, 360, 60)
        arrow = _arrow(262, 307, 360)              # 與環相距 40pt，超過 24pt
        regions, _ = pdf_figures.detect_regions(_page(ring + arrow))
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0]["members"], len(ring))
        self.assertEqual(regions[0]["box"], self.ring_box())

    def test_arrow_thirty_points_away_is_left_out(self):
        # 40.04pt 的測試無法攔住「ABSORB_REACH 改成 40」的突變，這裡用明確的 30pt（> 24pt、< 40pt）。
        ring = _ring(170, 360, 60)
        ring_right = max(edge["x1"] for edge in ring)
        arrow = _arrow(ring_right + 30, ring_right + 75, 360)   # 與環核心右緣的間距正好 30pt
        regions, _ = pdf_figures.detect_regions(_page(ring + arrow))
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0]["members"], len(ring))
        self.assertEqual(regions[0]["box"], self.ring_box())

    def test_text_paragraph_twenty_points_away_is_not_absorbed(self):
        # 純文字區：兩條相連的線（10pt 間距，外擴後相交成同一群）穿過的無框文字，字元覆蓋率高、
        # 大小在 1.5 倍限制內，距環約 20pt。文字區永遠不吸收；若讓它可吸收，正文段落會被帶進圖的裁切框。
        # 注意：兩條線若相距超過 12pt 會各自成群、面積為零，就不走覆蓋率判斷，測試失去意義。
        ring = _ring(170, 360, 60)
        ring_right = max(edge["x1"] for edge in ring)
        left = ring_right + 20
        text_rules = [{"x0": left, "x1": left + 58, "top": 350, "bottom": 350, "kind": "line", "fill": False},
                      {"x0": left, "x1": left + 58, "top": 360, "bottom": 360, "kind": "line", "fill": False}]
        chars = _glyphs(left, left + 58, 352, 362, pitch=8, glyph_width=7)
        regions, _ = pdf_figures.detect_regions(_page(ring + text_rules, chars))
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0]["members"], len(ring))
        self.assertEqual(regions[0]["box"], self.ring_box())

    def test_absorption_that_would_exceed_the_area_limit_is_refused(self):
        # 直接驗證 _absorb_fragments：已接受區域約 0.39 頁面，小群併入後框會超過 90%，必須放棄吸收。
        # 小群與區域核心相距 20pt（< 24pt）、最長邊 750 ≤ 1.5 × 660，只有面積上限會擋下它。
        width, height = 600, 800
        page_area = width * height
        core = (40, 40, 300, 700)
        accepted_box = pdf_figures._figure_box(core, width, height, [])
        accepted = [{"core": core, "members": [], "region": pdf_figures._region_dict(accepted_box, [])}]
        fragment = ((320, 40, 600, 790), [])
        pdf_figures._absorb_fragments(accepted, [fragment], width, height, [], page_area, lambda: None)
        self.assertEqual(accepted[0]["core"], core)
        self.assertEqual(accepted[0]["region"]["box"], accepted_box)
        self.assertEqual(accepted[0]["region"]["members"], 0)

    def test_long_rule_near_a_figure_is_not_absorbed(self):
        # 長線的最長邊超過區域核心最長邊的 1.5 倍，不吸收，避免把區域撐開。
        ring = _ring(170, 360, 60)
        rule = [{"x0": 60, "x1": 460, "top": 440, "bottom": 440, "kind": "line", "fill": False}]  # 與環相距 20pt
        regions, _ = pdf_figures.detect_regions(_page(ring + rule))
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0]["members"], len(ring))
        self.assertEqual(regions[0]["box"], self.ring_box())

    def test_framed_text_next_to_a_figure_is_never_absorbed(self):
        ring = _ring(170, 360, 60)
        frame = [_box(240, 340, 300, 380, "rect", fill=False)]   # 與環相距 18pt，在吸收距離內
        chars = _glyphs(244, 296, 350, 370, pitch=8, glyph_width=6)
        regions, _ = pdf_figures.detect_regions(_page(ring + frame, chars))
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0]["members"], len(ring))
        self.assertEqual(regions[0]["box"], self.ring_box())

    def test_two_separate_charts_stay_two_regions_even_with_an_arrow_between(self):
        # 兩組長條相距 40pt，中間的箭頭與兩側各相距 14pt：箭頭只併入其中一個，兩個區域不合併。
        chart_a = [_box(100 + i * 35, 500 - h, 130 + i * 35, 500) for i, h in enumerate([60, 110, 80])]
        chart_b = [_box(240 + i * 35, 500 - h, 270 + i * 35, 500) for i, h in enumerate([60, 110, 80])]
        arrow = _arrow(214, 226, 450)
        regions, _ = pdf_figures.detect_regions(_page(chart_a + chart_b + arrow))
        self.assertEqual(len(regions), 2)
        self.assertEqual(sorted(region["members"] for region in regions), [3, 6])
        # 兩個區域各自只包含自己那組長條，沒有被合併成一張。
        for region in regions:
            bars_inside = [bar for bar in chart_a + chart_b if inside(bar, region["box"])]
            self.assertEqual(len(bars_inside), 3)
            self.assertTrue(all(bar in chart_a for bar in bars_inside) or all(bar in chart_b for bar in bars_inside))


class FrameLabelTests(unittest.TestCase):
    """標籤與正文的併入規則（片語盒）。"""

    def test_short_label_above_a_figure_joins_the_frame(self):
        ring = _ring(170, 360, 60)
        label = _glyphs(160, 176, 284, 294, pitch=8, glyph_width=7)   # 離環頂約 6pt，寬度遠小於圖寬
        regions, _ = pdf_figures.detect_regions(_page(ring, label))
        self.assertEqual(len(regions), 1)
        self.assertLessEqual(regions[0]["box"][1], 284)

    def test_full_width_body_line_at_label_height_is_not_absorbed(self):
        ring = _ring(170, 360, 60)
        body = _glyphs(72, 540, 286, 296, pitch=6, glyph_width=4)     # 整行正文，約 468pt，與標籤同高
        regions, _ = pdf_figures.detect_regions(_page(ring, body))
        self.assertEqual(len(regions), 1)
        box = regions[0]["box"]
        self.assertGreater(box[1], 286)                 # 框頂沒有被撐到正文列
        self.assertLess(box[2] - box[0], 0.5 * 600)     # 框寬不撐到頁寬
        regions_ring_only, _ = pdf_figures.detect_regions(_page(ring))
        self.assertEqual(box, regions_ring_only[0]["box"])


# ---------------------------------------------------------------------------
# PDF 端到端（精準與快速）
# ---------------------------------------------------------------------------

def write_scheme(path, *, body_row=True):
    """合成化學式頁：OH 在左環上方，箭頭在中間，COOH 在右環的右上頂點；同列（OH 的列）有正文。"""
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    c.setFont("Helvetica", 10)
    c.drawString(72, 790, BODY_BEFORE)
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(1)
    for cx in (170, 400):
        pts = [(cx + 50 * math.cos(math.radians(a)), 470 + 50 * math.sin(math.radians(a)))
               for a in (90, 30, -30, -90, -150, 150)]
        for i in range(6):
            c.line(pts[i][0], pts[i][1], pts[(i + 1) % 6][0], pts[(i + 1) % 6][1])
        # 雙鍵：環內平行於一條邊的短線。
        c.line(pts[2][0] * 0.2 + cx * 0.8, pts[2][1] * 0.2 + 470 * 0.8,
               pts[3][0] * 0.2 + cx * 0.8, pts[3][1] * 0.2 + 470 * 0.8)
    c.setStrokeColorRGB(1, 0.5, 0)
    c.setLineWidth(1.5)
    c.line(232, 470, 340, 470)
    c.line(340, 470, 331, 476)
    c.line(340, 470, 331, 464)
    c.setLineWidth(1)
    c.setFillColorRGB(0.5, 0, 0.627)
    c.setFont("Helvetica", 10)
    c.drawCentredString(170, 526, "OH")
    c.drawString(452, 492, "COOH")
    if body_row:
        c.setFillColorRGB(0, 0, 0)
        c.setFont("Helvetica", 9)
        c.drawString(240, 526, BODY_ROW)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica", 10)
    c.drawString(72, 250, BODY_AFTER)
    c.showPage()
    c.save()
    return Path(path)


def visual_regions(path):
    """與快速／精準路徑相同的換算與偵測，回傳 (區域列表, 視覺座標的物件, 視覺座標的字元)。"""
    import pdfplumber
    import pypdfium2
    pdf = pypdfium2.PdfDocument(str(path))
    try:
        page = pdf[0]
        frame = pdf_figures.PageFrame(page.get_mediabox(), page.get_cropbox(), page.get_rotation())
        page.close()
    finally:
        pdf.close()
    with pdfplumber.open(str(path)) as plumber:
        data = pdf_figures.visual_page_data(plumber.pages[0], frame, [])
    regions, _ = pdf_figures.detect_regions(data)
    return regions, data["objects"], data["chars"]


def inside(item, box):
    return (item["x0"] >= box[0] - TOLERANCE and item["top"] >= box[1] - TOLERANCE
            and item["x1"] <= box[2] + TOLERANCE and item["bottom"] <= box[3] + TOLERANCE)


def contained_by_some(item, regions):
    return any(inside(item, region["box"]) for region in regions)


@unittest.skipUnless(HAS_STACK, "需要 pdfplumber、pypdfium2、reportlab 與 Pillow")
class ChemistryPageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def convert(self, source, quality, name):
        folder = self.root / name
        folder.mkdir()
        destination = folder / f"{name}.md"
        convert_document(Request(source, destination, quality=quality, save_images=True, crop_figures=True),
                         lambda: None)
        return destination

    def crops_of(self, destination):
        assets = destination.with_name(destination.stem + "_images")
        return sorted(assets.glob("*.png")) if assets.exists() else []

    def check_geometry_and_ink(self, source, destination):
        regions, objects, chars = visual_regions(source)
        self.assertGreaterEqual(len(regions), 1)
        # OH 與 COOH 的每個字元都必須落在某個區域內（不被切半）。同列的正文在 x≥240，不會被下面的範圍選到。
        oh = [char for char in chars if 300 < char["top"] < 330 and 150 < char["x0"] < 190]
        cooh = [char for char in chars if 330 < char["top"] < 360 and 440 < char["x0"] < 490]
        self.assertEqual(len(oh), 2)
        self.assertEqual(len(cooh), 4)
        for char in oh + cooh:
            self.assertTrue(contained_by_some(char, regions), msg=char["text"])
        # 箭頭三條線都必須落在某個區域內。
        arrow = [obj for obj in objects if obj["kind"] == "line" and 225 <= obj["x0"] and obj["x1"] <= 345
                 and 355 <= obj["top"] <= 385]
        self.assertGreaterEqual(len(arrow), 3)
        for obj in arrow:
            self.assertTrue(contained_by_some(obj, regions))
        # PNG 墨跡：OH 所在區域的裁切圖有標籤色；COOH 與箭頭所在區域的裁切圖有標籤色與箭頭色。
        crops = self.crops_of(destination)
        self.assertEqual(len(crops), len(regions))
        oh_index = next(i for i, region in enumerate(regions) if inside(oh[0], region["box"]))
        cooh_index = next(i for i, region in enumerate(regions) if inside(cooh[0], region["box"]))
        self.assertGreater(feature_pixels(crops[oh_index], LABEL), 0)
        self.assertGreater(feature_pixels(crops[cooh_index], LABEL), 0)
        self.assertGreater(feature_pixels(crops[cooh_index], ARROW), 0)
        return regions

    def test_precise_mode_keeps_oh_cooh_and_arrow_inside_the_crops(self):
        source = write_scheme(self.root / "scheme.pdf")
        destination = self.convert(source, Quality.PRECISE, "precise")
        text = destination.read_text(encoding="utf-8")
        self.assertIn("COOH", text)            # 原生文字路徑：標籤以文字保留，而非 OCR
        self.assertIn(BODY_BEFORE, text)
        self.check_geometry_and_ink(source, destination)

    def test_fast_mode_keeps_oh_cooh_and_arrow_inside_the_crops(self):
        source = write_scheme(self.root / "scheme_fast.pdf")
        destination = self.convert(source, Quality.FAST, "fast")
        self.assertIn("COOH", destination.read_text(encoding="utf-8"))
        self.check_geometry_and_ink(source, destination)

    def test_same_row_body_text_does_not_change_the_frames(self):
        with_body = write_scheme(self.root / "with_body.pdf", body_row=True)
        without_body = write_scheme(self.root / "without_body.pdf", body_row=False)
        regions_with, _, _ = visual_regions(with_body)
        regions_without, _, _ = visual_regions(without_body)
        self.assertEqual([region["box"] for region in regions_with],
                         [region["box"] for region in regions_without])
        # 整行正文不併入框，框寬也不撐到頁寬。
        for region in regions_with:
            self.assertLess(region["box"][2] - region["box"][0], 300)

    def test_two_bar_charts_forty_points_apart_stay_two_crops_in_precise_mode(self):
        from reportlab.pdfgen import canvas
        path = self.root / "two_bars.pdf"
        c = canvas.Canvas(str(path), pagesize=(595, 842))
        c.setFont("Helvetica", 10)
        bar_chart(c, x=150, y=400)
        bar_chart(c, x=390, y=400)           # 第一組右緣 340、第二組左緣 380：相距 40pt
        c.showPage()
        c.save()
        destination = self.convert(path, Quality.PRECISE, "two_bars")
        self.assertEqual(len(self.crops_of(destination)), 2)
        regions, _, _ = visual_regions(path)
        self.assertEqual(len(regions), 2)
        crops = self.crops_of(destination)
        self.assertGreater(feature_pixels(crops[0], RED), 0)
        self.assertGreater(feature_pixels(crops[1], BLUE), 0)


class SpecLabelTests(unittest.TestCase):
    def test_outer_margin_and_absorb_constants_match_the_decision(self):
        # 規格數值字面寫出（F8b 使用者決定）：外緣 8pt、吸收距離 24pt；改動時這裡會直接失敗。
        self.assertEqual(pdf_figures.OUTER_MARGIN, 8)
        self.assertEqual(pdf_figures.ABSORB_REACH, 24)
        self.assertEqual(pdf_figures.LINE_GAP_RATIO, 1.5)
        self.assertEqual(pdf_figures.ABSORB_SIZE_RATIO, 1.5)


if __name__ == "__main__":
    unittest.main()
