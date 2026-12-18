"""PDF 向量圖表偵測與裁切另存（F5a）：找出以路徑繪製的圖表區域，渲染成 PNG 另存，並以圖片連結附在該頁文字之後。

責任與界線：
- 只在 save_images 與 crop_figures 皆為真時執行：精準模式的原生文字頁（pdf_pipeline.py 接線），以及快速模式
  （pdf_images.FastPdfImageConverter，F5b）。OCR 頁與整頁掃描影像不在這裡處理（F5 不做）。
- 區域內的圖表文字保留在正文，不從正文移除。因此裁切圖與正文會重複出現文字，說明文字提醒對照原頁。
- 偵測是保守規則：寧可漏抓，也不把表格、底線、頁首頁尾線、文字底色、有框文字方塊當成圖表。
- 純函式（detect_regions、resolve_embedded 等）只吃 dict 與 tuple，不依賴 PDF；PDF 讀取集中在 visual_page_data
  與 figure_page_links，方便單元測試。

座標（三套必須分清，混用會裁錯位置）：
1. pdfplumber 物件座標：MediaBox 的顯示座標（已套用 /Rotate，原點在 MediaBox 左上，y 向下）。
   pdfplumber 的 page.cropbox 在旋轉頁上會算錯（實測 /Rotate 90 時位移不正確），因此不採用。
2. pdfium 用戶空間座標：PDF 原始座標（原點左下，未旋轉）。pdfium.render 的 crop 參數以 CropBox 顯示區為準。
3. 視覺座標（本模組內所有 bbox）：原點在「CropBox 顯示區」的左上角，單位 pt，y 向下，已套用 /Rotate。
   F4 的內嵌圖排除判斷、裁切區域、渲染的 crop 量都用這一套。PageFrame 負責把 1、2 換算成 3。

PageFrame 的換算來源：只用 pdfium 讀出的 MediaBox、CropBox 與 /Rotate，不採用 pdfplumber 的 cropbox。
CropBox 超出 MediaBox 的部分，pdfium 不渲染，因此先與 MediaBox 取交集（實測與 pdfium 的渲染尺寸一致）。
"""
import bisect
import io
import math
from math import floor

# 渲染與上限（規格見 STATUS.md F5）：DPI 150、單頁 8 區、每份 300 張、最長邊 4000px、總像素 12MP。
RENDER_DPI = 150
MAX_GRAPHIC_OBJECTS = 5000
MAX_REGIONS_PER_PAGE = 8
MAX_CROPS_PER_DOCUMENT = 300
MAX_LONG_SIDE_PX = 4000
MAX_PIXELS = 12_000_000
# 每處理這麼多個圖形物件呼叫一次 checkpoint，讓取消能及時生效。
CHECKPOINT_STRIDE = 500

# 偵測規則的門檻（pt）與比例，各規則的理由寫在對應函式旁。
CLUSTER_PAD = 6
CELL = 64
LABEL_REACH = 12
LABEL_WIDTH_RATIO = 1.2
OUTER_MARGIN = 4
BACKGROUND_RATIO = 0.85
TABLE_OVERLAP = 0.5
UNDERLINE_MAX_HEIGHT = 2
UNDERLINE_GAP = 3
HEADER_BAND = 0.12
RULE_WIDTH_RATIO = 0.7
HIGHLIGHT_HEIGHT_RATIO = 1.5
MIN_SIDE = 36
MIN_AREA_RATIO = 0.02
MAX_AREA_RATIO = 0.90
MAX_TEXT_COVERAGE = 0.35
BIG_CURVE_RATIO = 0.05
EMBED_FRAME_RATIO = 0.7
EMBED_CONTAIN_RATIO = 0.9

NOTE_TOO_MANY_OBJECTS = f"本頁向量圖形物件超過 {MAX_GRAPHIC_OBJECTS} 個，已略過向量圖表偵測，請對照原頁。"
NOTE_TOO_MANY_REGIONS = (f"本頁偵測到超過 {MAX_REGIONS_PER_PAGE} 個向量圖表區域，"
                         f"只裁切面積最大的 {MAX_REGIONS_PER_PAGE} 個，請對照原頁。")
NOTE_DOCUMENT_LIMIT = f"本文件向量圖表裁切已達 {MAX_CROPS_PER_DOCUMENT} 張上限，之後的區域未裁切，請對照原頁。"
NOTE_CROP_FAILED = "向量圖表區域裁切失敗（{name}），已略過該區域，請對照原頁。"
NOTE_CROPPED = "已裁切 {count} 個向量圖表區域（含其中文字），正文仍保留原文字，請對照原頁。"


class FigureBudget:
    """整份文件的裁切張數預算（每份文件一個，不跨文件）。"""

    def __init__(self, limit=None):
        self.limit = MAX_CROPS_PER_DOCUMENT if limit is None else limit
        self.used = 0
        self.warned = False

    def exhausted(self):
        return self.used >= self.limit


# ---------------------------------------------------------------------------
# 座標換算
# ---------------------------------------------------------------------------

def _display(mediabox, rotation, x, y):
    """把用戶空間的點換成 MediaBox 顯示座標（原點左上、y 向下、已套用 /Rotate）。

    公式以 pdfium 渲染結果逐一驗證（0／90／270 含 MediaBox 非零原點的情形）。
    """
    x0, y0, x1, y1 = mediabox
    if rotation == 90:
        return (y - y0, x - x0)
    if rotation == 180:
        return (x1 - x, y - y0)
    if rotation == 270:
        return (y1 - y, x1 - x)
    return (x - x0, y1 - y)


def _normal(box):
    x0, x1 = sorted((box[0], box[2]))
    y0, y1 = sorted((box[1], box[3]))
    return (x0, y0, x1, y1)


class PageFrame:
    """把 PDF 座標換算成視覺座標（CropBox 顯示區左上角為原點）。

    為什麼不直接用 pdfplumber 的 page.cropbox：旋轉頁上它的位移會算錯；這裡只用 pdfium 的原始邊界。
    """

    def __init__(self, mediabox, cropbox, rotation):
        self.mediabox = _normal(mediabox)
        self.rotation = int(rotation) % 360
        crop = _normal(cropbox)
        # pdfium 只渲染 CropBox 與 MediaBox 的交集；交集為空時退回 MediaBox。
        box = (max(crop[0], self.mediabox[0]), max(crop[1], self.mediabox[1]),
               min(crop[2], self.mediabox[2]), min(crop[3], self.mediabox[3]))
        if box[2] <= box[0] or box[3] <= box[1]:
            box = self.mediabox
        self.cropbox = box
        corners = [_display(self.mediabox, self.rotation, x, y)
                   for x in (box[0], box[2]) for y in (box[1], box[3])]
        self.offset_x = min(point[0] for point in corners)
        self.offset_top = min(point[1] for point in corners)
        self.width = max(point[0] for point in corners) - self.offset_x
        self.height = max(point[1] for point in corners) - self.offset_top

    def user_box(self, left, bottom, right, top):
        """用戶空間邊界（pdfium 的 get_bounds 格式）→ 視覺座標 (x0, top, x1, bottom)。"""
        points = [_display(self.mediabox, self.rotation, x, y) for x in (left, right) for y in (bottom, top)]
        xs = [point[0] - self.offset_x for point in points]
        tops = [point[1] - self.offset_top for point in points]
        return (min(xs), min(tops), max(xs), max(tops))

    def plumber_box(self, x0, top, x1, bottom):
        """pdfplumber 的顯示座標（MediaBox 原點）→ 視覺座標。"""
        return (x0 - self.offset_x, top - self.offset_top, x1 - self.offset_x, bottom - self.offset_top)


# ---------------------------------------------------------------------------
# 幾何小工具（box 皆為 (x0, top, x1, bottom)）
# ---------------------------------------------------------------------------

def _area(box):
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def _intersection(a, b):
    return (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))


def _union(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def _expand(box, pad):
    return (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)


def _touches(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def _box_of(item):
    return (item["x0"], item["top"], item["x1"], item["bottom"])


def _center_inside(item, box):
    cx = (item["x0"] + item["x1"]) / 2
    cy = (item["top"] + item["bottom"]) / 2
    return box[0] <= cx <= box[2] and box[1] <= cy <= box[3]


def _covered_fraction(item, box):
    """物件被 box 覆蓋的比例。零面積物件（水平或垂直線）以長度計算，線的端點需落在 box 的對應範圍內。"""
    obj = _box_of(item)
    inter = _intersection(obj, box)
    width, height = obj[2] - obj[0], obj[3] - obj[1]
    ix, iy = max(0.0, inter[2] - inter[0]), max(0.0, inter[3] - inter[1])
    if width > 0 and height > 0:
        return ix * iy / (width * height)
    if height == 0 and width > 0:
        return ix / width if box[1] <= obj[1] <= box[3] else 0.0
    if width == 0 and height > 0:
        return iy / height if box[0] <= obj[0] <= box[2] else 0.0
    return 1.0 if box[0] <= obj[0] <= box[2] and box[1] <= obj[1] <= box[3] else 0.0


class _CharIndex:
    """依 top 排序的字元索引，讓「某高度帶內的字」可以二分搜尋，避免每個物件都掃描全部字元。"""

    def __init__(self, chars):
        self.chars = sorted(chars, key=lambda char: char["top"])
        self.tops = [char["top"] for char in self.chars]
        self.max_height = max((char["bottom"] - char["top"] for char in self.chars), default=0)

    def band(self, top, bottom):
        """回傳字元 top 可能落在 [top, bottom] 內的候選（呼叫端再以字元中心精確判斷）。"""
        lo = bisect.bisect_left(self.tops, top - self.max_height)
        hi = bisect.bisect_right(self.tops, bottom)
        return self.chars[lo:hi]


# ---------------------------------------------------------------------------
# 偵測（純函式）
# ---------------------------------------------------------------------------

def _is_background(obj, page_area):
    """面積達頁面 85% 以上的物件是頁面底色或邊框，不是圖表。"""
    return _area(_box_of(obj)) >= BACKGROUND_RATIO * page_area


def _is_underline(obj, index):
    """水平且很薄的物件，上方 3pt 內有一列字、且與字的水平重疊過半，判為底線（含超連結底線）。"""
    height = obj["bottom"] - obj["top"]
    width = obj["x1"] - obj["x0"]
    if height > UNDERLINE_MAX_HEIGHT or width < 3 * height or width <= 0:
        return False
    # 字元在同一列上不重疊，因此把上方各字的水平重疊長度相加，與線寬比較（單一字元永遠不足以覆蓋半條長底線）。
    covered = 0.0
    for char in index.band(obj["top"] - UNDERLINE_GAP, obj["top"] + 0.5):
        if obj["top"] - UNDERLINE_GAP <= char["bottom"] <= obj["top"] + 0.5:
            covered += max(0.0, min(char["x1"], obj["x1"]) - max(char["x0"], obj["x0"]))
    return covered >= 0.5 * width


def _is_header_rule_candidate(obj, width, height):
    """頁首或頁尾的全寬細線；是否真的是分隔線還要看它是否孤立（見 _drop_isolated_rules）。"""
    thickness = obj["bottom"] - obj["top"]
    if thickness > UNDERLINE_MAX_HEIGHT or obj["x1"] - obj["x0"] < RULE_WIDTH_RATIO * width:
        return False
    return obj["bottom"] <= HEADER_BAND * height or obj["top"] >= (1 - HEADER_BAND) * height


def _is_text_highlight(obj, index):
    """薄的填色矩形內含字：文字底色（螢光筆、表格列底色），不是圖表。"""
    if obj["kind"] != "rect" or not obj["fill"]:
        return False
    inside = [char for char in index.band(obj["top"], obj["bottom"]) if _center_inside(char, _box_of(obj))]
    if not inside:
        return False
    char_height = max(char["bottom"] - char["top"] for char in inside)
    return (obj["bottom"] - obj["top"]) <= HIGHLIGHT_HEIGHT_RATIO * char_height


def _drop_isolated_rules(candidates, others):
    """孤立的頁首頁尾細線才丟棄；若它與其他圖形物件在 12pt 內相連，視為圖表的一部分保留。"""
    kept = []
    for rule in candidates:
        box = _expand(_box_of(rule), LABEL_REACH)
        if any(_touches(box, _box_of(other)) for other in others):
            kept.append(rule)
    return kept


def _text_lines(chars):
    """把字元依垂直中心分組成文字列（用於軸標與圖例的寬度判斷）。啟發式：中心距離小於字高一半即同列。"""
    lines = []
    for char in sorted(chars, key=lambda item: (item["top"] + item["bottom"]) / 2):
        center = (char["top"] + char["bottom"]) / 2
        height = max(char["bottom"] - char["top"], 1e-6)
        box = (char["x0"], char["top"], char["x1"], char["bottom"])
        if lines and center - lines[-1]["center"] <= 0.5 * height:
            line = lines[-1]
            line["center"] = center
            line["box"] = _union(line["box"], box)
        else:
            lines.append({"center": center, "box": box})
    return [line["box"] for line in lines]


def _cluster(objects, checkpoint):
    """把物件聚成區域：各物件外擴 6pt，相交即合併，反覆進行直到不再變化（用網格分桶避免 O(n²)）。

    回傳 [(核心邊界, 成員列表)]；核心邊界是未外擴的成員聯集。
    """
    items = [{"core": _box_of(obj), "members": [obj]} for obj in objects]
    while True:
        checkpoint()
        boxes = [_expand(item["core"], CLUSTER_PAD) for item in items]
        grid = {}
        for number, box in enumerate(boxes):
            for gx in range(floor(box[0] / CELL), floor(box[2] / CELL) + 1):
                for gy in range(floor(box[1] / CELL), floor(box[3] / CELL) + 1):
                    grid.setdefault((gx, gy), []).append(number)
        parent = list(range(len(items)))

        def find(node):
            while parent[node] != node:
                parent[node] = parent[parent[node]]
                node = parent[node]
            return node

        merged = False
        pairs = 0
        for numbers in grid.values():
            for position, first in enumerate(numbers):
                for second in numbers[position + 1:]:
                    # 密集區的配對可能很多，每 CHECKPOINT_STRIDE 次配對就讓取消生效。
                    pairs += 1
                    if pairs % CHECKPOINT_STRIDE == 0:
                        checkpoint()
                    if _touches(boxes[first], boxes[second]):
                        root_a, root_b = find(first), find(second)
                        if root_a != root_b:
                            parent[root_b] = root_a
                            merged = True
        if not merged:
            return [(item["core"], item["members"]) for item in items]
        groups = {}
        for number in range(len(items)):
            groups.setdefault(find(number), []).append(number)
        new_items = []
        for numbers in groups.values():
            core = items[numbers[0]]["core"]
            members = []
            for number in numbers:
                core = _union(core, items[number]["core"])
                members.extend(items[number]["members"])
            new_items.append({"core": core, "members": members})
        items = new_items


def _evaluate_cluster(core, members, width, height, index, lines):
    """判斷一個聚類是否為圖表；是則回傳區域（視覺座標），否則回傳 None。"""
    page_area = max(width * height, 1e-9)
    core_area = _area(core)
    if core_area <= 0:
        return None
    # 單一矩形裡裝著字：有框文字方塊，不是圖表。
    if len(members) == 1 and members[0]["kind"] == "rect" and any(
            _center_inside(char, core) for char in index.band(core[1], core[3])):
        return None
    curves = sum(member["kind"] == "curve" for member in members)
    # 至少 3 個圖形物件；或含曲線且面積夠大（單一折線或曲線圖）。
    if not (len(members) >= 3 or (curves >= 1 and core_area >= BIG_CURVE_RATIO * page_area)):
        return None
    # 框內字元面積過多就是文字區，不是圖表。
    text_area = sum(_area((char["x0"], char["top"], char["x1"], char["bottom"]))
                    for char in index.band(core[1], core[3]) if _center_inside(char, core))
    if text_area / core_area >= MAX_TEXT_COVERAGE:
        return None
    box = core
    core_width = core[2] - core[0]
    for line in lines:
        # 軸標與圖例：12pt 內、寬度不超過圖寬 1.2 倍的文字列併入。較寬的文字列是正文，不併入。
        if _touches(_expand(core, LABEL_REACH), line) and (line[2] - line[0]) <= LABEL_WIDTH_RATIO * core_width:
            box = _union(box, line)
    box = _expand(box, OUTER_MARGIN)
    box = (max(0.0, box[0]), max(0.0, box[1]), min(width, box[2]), min(height, box[3]))
    if box[2] - box[0] < MIN_SIDE or box[3] - box[1] < MIN_SIDE:
        return None
    ratio = _area(box) / page_area
    if not MIN_AREA_RATIO <= ratio <= MAX_AREA_RATIO:
        return None
    return {"box": box, "top": box[1], "members": len(members), "curves": curves}


def detect_regions(page, checkpoint=lambda: None):
    """偵測一頁的向量圖表區域。

    page：dict，鍵為 width、height（視覺座標的頁面大小）、objects（rect／line／curve 的 dict，含 x0、x1、top、
    bottom、kind、fill）、chars（x0、x1、top、bottom、text）、tables（(x0, top, x1, bottom) 列表，表格與無框線表格）。
    回傳 (區域列表, 說明列表)。區域為 dict：box（視覺座標）、top、members、curves；依 top 排序，最多 8 個。
    圖形物件超過 5000 個時整頁略過偵測，只回傳說明。
    """
    width, height = page["width"], page["height"]
    objects = page["objects"]
    if len(objects) > MAX_GRAPHIC_OBJECTS:
        return [], [NOTE_TOO_MANY_OBJECTS]
    page_area = max(width * height, 1e-9)
    index = _CharIndex(page["chars"])
    tables = page["tables"]
    kept = []
    header_candidates = []
    for number, obj in enumerate(objects):
        if number % CHECKPOINT_STRIDE == 0:
            checkpoint()
        if _is_background(obj, page_area):
            continue
        if any(_covered_fraction(obj, table) >= TABLE_OVERLAP for table in tables):
            continue
        if _is_underline(obj, index):
            continue
        if _is_text_highlight(obj, index):
            continue
        if _is_header_rule_candidate(obj, width, height):
            header_candidates.append(obj)
            continue
        kept.append(obj)
    # 頁首頁尾細線：與其他保留物件相連才算圖表的一部分；孤立者丟棄。
    kept.extend(_drop_isolated_rules(header_candidates, kept))
    lines = _text_lines(page["chars"])
    regions = []
    for core, members in _cluster(kept, checkpoint):
        checkpoint()
        region = _evaluate_cluster(core, members, width, height, index, lines)
        if region is not None:
            regions.append(region)
    notes = []
    if len(regions) > MAX_REGIONS_PER_PAGE:
        notes.append(NOTE_TOO_MANY_REGIONS)
        regions = sorted(regions, key=lambda region: -_area(region["box"]))[:MAX_REGIONS_PER_PAGE]
    regions.sort(key=lambda region: (region["box"][1], region["box"][0]))
    return regions, notes


def resolve_embedded(regions, images):
    """內嵌圖與區域的取捨：內嵌圖佔區域面積 70% 以上（相框類）時放棄裁切，沿用 F4 的內嵌圖。

    images 為視覺座標的內嵌圖邊界列表。回傳保留的區域列表。
    """
    kept = []
    for region in regions:
        area = _area(region["box"])
        covered = sum(_area(_intersection(region["box"], image)) for image in images)
        if area > 0 and covered / area >= EMBED_FRAME_RATIO:
            continue
        kept.append(region)
    return kept


def embedded_covered_by(regions):
    """回傳判斷函式：內嵌圖（視覺座標）有 90% 以上落在任一保留區域內時為真，此圖由裁切涵蓋，F4 不另存。"""
    boxes = [region["box"] for region in regions]

    def covered(box):
        area = _area(box)
        if area <= 0:
            return False
        return any(_area(_intersection(box, region)) >= EMBED_CONTAIN_RATIO * area for region in boxes)
    return covered


# ---------------------------------------------------------------------------
# PDF 讀取與渲染（需要 pdfplumber、pypdfium2）
# ---------------------------------------------------------------------------

def graphic_object_count(page):
    """pdfplumber 頁面上的圖形物件數（矩形、線、曲線），用來在建立資料前判斷是否超過上限。"""
    return len(page.rects) + len(page.lines) + len(page.curves)


def visual_page_data(page, frame, table_boxes):
    """把 pdfplumber 頁面的圖形、字元、內嵌圖與表格轉成 detect_regions 需要的視覺座標 dict。"""
    objects = []
    for kind, attribute in (("rect", "rects"), ("line", "lines"), ("curve", "curves")):
        for item in getattr(page, attribute):
            x0, top, x1, bottom = frame.plumber_box(item["x0"], item["top"], item["x1"], item["bottom"])
            objects.append({"x0": x0, "top": top, "x1": x1, "bottom": bottom, "kind": kind,
                            "fill": bool(item.get("fill"))})
    chars = []
    for char in page.chars:
        x0, top, x1, bottom = frame.plumber_box(char["x0"], char["top"], char["x1"], char["bottom"])
        chars.append({"x0": x0, "top": top, "x1": x1, "bottom": bottom, "text": char.get("text", "")})
    images = [frame.plumber_box(image["x0"], image["top"], image["x1"], image["bottom"]) for image in page.images]
    tables = [frame.plumber_box(*box) for box in table_boxes]
    return {"width": frame.width, "height": frame.height, "objects": objects, "chars": chars,
            "images": images, "tables": tables}


def _render_crop(renderer, index, frame, region, checkpoint):
    """把區域渲染成 PNG 位元組。只配置裁切後的大小（pdfium 的 crop 參數），超過上限時自動降倍率。"""
    box = region["box"]
    width_pt, height_pt = box[2] - box[0], box[3] - box[1]
    scale = RENDER_DPI / 72
    longest = max(width_pt, height_pt) * scale
    if longest > MAX_LONG_SIDE_PX:
        scale *= MAX_LONG_SIDE_PX / longest
    pixels = width_pt * height_pt * scale * scale
    if pixels > MAX_PIXELS:
        scale *= math.sqrt(MAX_PIXELS / pixels)
    # pdfium 的 crop 是「從各邊內縮的量」（左、下、右、上），視覺座標的 y 向下，因此下邊的內縮量為 H - bottom。
    crop = (box[0], frame.height - box[3], frame.width - box[2], box[1])
    checkpoint()
    page = renderer[index]
    try:
        bitmap = page.render(scale=scale, crop=crop, may_draw_forms=False)
        try:
            # to_pil 可能與 pdfium 緩衝區共用記憶體，必須在關閉位圖前複製（與 F4 的做法相同）。
            image = bitmap.to_pil().copy()
        finally:
            bitmap.close()
        checkpoint()
        try:
            if image.mode not in ("RGB", "L"):
                converted = image.convert("RGB")
                image.close()
                image = converted
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            return buffer.getvalue()
        finally:
            image.close()
    finally:
        page.close()


def figure_page_links(renderer, index, plumber_page, table_boxes, collector, checkpoint, budget, *, strict=False):
    """一頁的圖片連結（F4 內嵌圖與本頁裁切區域合併，依視覺頂端排序）與說明列表。

    錯誤規則：
    - Cancelled 原樣外拋（取消必須能中斷整個轉換）。
    - 偵測整體出錯：本頁不裁切、加註，F4 內嵌圖照常保存（排除判斷退回 None）。
    - 單一區域渲染失敗：略過該區域、加註，其他區域照常。
    - F4 內嵌圖失敗：沿用 F4 的外殼行為（本頁圖片略過、加註，文字照常輸出）。
    - strict=True（快速模式，F5b）：偵測與內嵌圖的任何非取消錯誤原樣外拋，由呼叫端（包裝器）整份丟棄圖片、
      保留原文字並加註；快速模式沒有逐頁降級，以免「部分頁面已寫入圖片、連結卻未附上」。
      單一區域渲染失敗仍只略過該區域（與精準模式一致）。
    說明中的「註」不計入品質提醒，與 F4 相同。
    """
    from .core import Cancelled
    from .pdf_images import VECTOR_NOTE, image_failure_note, page_image_entries
    notes = []
    regions = []
    frame = None
    try:
        pdf_page = renderer[index]
        try:
            frame = PageFrame(pdf_page.get_mediabox(), pdf_page.get_cropbox(), pdf_page.get_rotation())
        finally:
            pdf_page.close()
        # 先數物件：超過上限就不建整頁的 dict 複本，直接略過並加註。
        if graphic_object_count(plumber_page) > MAX_GRAPHIC_OBJECTS:
            notes.append(NOTE_TOO_MANY_OBJECTS)
        else:
            data = visual_page_data(plumber_page, frame, table_boxes)
            checkpoint()
            regions, detect_notes = detect_regions(data, checkpoint)
            notes.extend(detect_notes)
            regions = resolve_embedded(regions, data["images"])
    except Cancelled:
        raise
    except Exception as error:  # 故意寬鬆：偵測錯誤只影響本頁裁切，內嵌圖照常保存（strict 時交給呼叫端整體處理）。
        if strict:
            raise
        regions = []
        notes.append(f"向量圖表偵測失敗（{type(error).__name__}），本頁未裁切，內嵌圖片照常保存。")
    # 先渲染裁切、後存內嵌圖：只有真的裁切成功的區域，才讓其中的內嵌圖由裁切涵蓋；裁切失敗時內嵌圖照常保存。
    crops = []
    failure_names = []
    rendered = []
    for region in regions:
        checkpoint()
        if budget.exhausted():
            if not budget.warned:
                notes.append(NOTE_DOCUMENT_LIMIT)
                budget.warned = True
            break
        try:
            png = _render_crop(renderer, index, frame, region, checkpoint)
        except Cancelled:
            raise
        except Exception as error:  # 故意寬鬆：單一區域失敗只略過該區域，並記下例外類型。
            failure_names.append(type(error).__name__)
            continue
        link = collector.add(png, "png")
        # 收集器已關閉或超限時回傳 None；其警告已由收集器記錄，這裡只略過該連結。
        if link is None:
            continue
        budget.used += 1
        crops.append((region["top"], link))
        rendered.append(region)
    covered = embedded_covered_by(rendered) if rendered and frame is not None else None
    covered_user = _user_space_predicate(frame, covered) if covered is not None else None
    try:
        entries, image_notes, found = page_image_entries(renderer, index, plumber_page.images, collector,
                                                         checkpoint, covered=covered_user)
    except Cancelled:
        raise
    except Exception as error:  # 與 F4 外殼相同：本頁內嵌圖略過、加註，文字照常（strict 時交給呼叫端整體處理）。
        if strict:
            raise
        entries, image_notes, found = [], [image_failure_note(error)], False
    notes.extend(image_notes)
    if crops:
        notes.append(NOTE_CROPPED.format(count=len(crops)))
    elif found:
        notes.append(VECTOR_NOTE)
    for name in dict.fromkeys(failure_names):
        notes.append(NOTE_CROP_FAILED.format(name=name))
    combined = sorted(entries + crops, key=lambda item: item[0])
    return [link for _, link in combined], notes


def _user_space_predicate(frame, covered):
    """把視覺座標的判斷函式包成 pdfium 用戶空間邊界的版本（F4 的 covered 參數使用用戶空間）。"""
    def check(left, bottom, right, top):
        return covered(frame.user_box(left, bottom, right, top))
    return check
