"""PDF 內嵌圖片的獨立儲存（F4）：取出頁面上的影像物件，交給圖片收集器，回傳要放進 Markdown 的連結。

責任與界線：
- 只做「取出影像位元組並寫入收集器」。輸出資料夾與檔名由提交層決定（見 image_assets、conversion）。
- 只處理 PDF 內嵌的影像物件（pdfium 的 image page object）。向量圖表、以路徑繪製的圖形抓不到，
  這是已知限制；啟用「裁切向量圖表」時由 pdf_figures（F5a 精準、F5b 快速）偵測並裁切，未啟用時維持這段說明。有保存圖片的頁面會以「註」說明，這類說明不計入品質提醒數。
- 精準模式（pdf_pipeline.py）與快速模式（MarkItDown 的 pdfminer 路徑，見 FastPdfImageConverter）共用同一套取出規則。

使用的套件：pypdfium2（取影像與解碼）、pdfplumber（只讀影像字典的 SMask／Decode 等旗標）、Pillow（PNG 編碼）。
刻意不用 PyMuPDF（AGPL）、不新增相依套件。

取出規則（設計原因寫在各函式旁）：
1. 直接存 JPEG 的條件，須全部成立：唯一複合過濾器是 DCTDecode；頁面沒有 SMask 或非預設 Decode；
   色彩空間為 RGB 或灰階；JPEG 標頭的通道數與色彩空間一致。任一不成立就走點陣路徑。
2. 其他情況（CMYK／ICC、有遮罩、Flate 等）：交給 pdfium 解碼成點陣。CMYK 由 pdfium 轉成 RGB，不自行反相。
   已以合成的 CMYK JPEG 驗證顏色正確；Adobe 反相 JPEG 與 ICC 色彩管理未另行實測，列為已知限制。
   頁面有遮罩或非預設 Decode 時改用 render 模式，套用遮罩與變換；全不透明時丟掉 alpha 存 RGB。輸出 PNG。
3. JBIG2、CCITT、JPX 等 pdfium 能解碼的編碼同樣走第 2 點；pdfium 解碼失敗時略過該張並加註。
   選擇「略過並加註」而不是「依 bbox 渲染頁面裁切」：bbox 裁切會把文字與向量圖形一起切進來，品質更差且更慢。
4. 過小的裝飾圖略過：像素寬或高小於 24，或版面面積小於頁面面積的 0.5%。
5. 同頁內相同連結只保留一次；跨頁相同內容由收集器的 sha256 去重（例如每頁重複的 logo 只存一份）。
6. 同頁大量細長圖（長寬比 6 以上，至少 8 張）疑似掃描被切成多條：仍逐張保存，只加註，不嘗試拼接。
7. 連結排序用「視覺上的頂端座標」：依 /Rotate（0／90／180／270）把影像邊界換算到顯示座標，
   避免旋轉頁的圖片順序錯亂。換算方式已與 pdfplumber 的 top 比對驗證。

逐頁、逐張處理：每張寫入收集器後立即釋放 pdfium 物件與 PIL 影像，不把整份文件的圖片留在記憶體。
取消：每張影像前後都呼叫 checkpoint；pdfium 頁面與物件在 finally 中關閉。快速模式的 MarkItDown 會吞掉
轉換器內丟出的例外，因此取消在包裝器內攔下、記旗標，由 conversion.py 在轉換後再拋出（見 raise_if_cancelled）。

記憶體（快速模式）：包裝器持有整份 PDF 位元組供 pdfium 與 pdfplumber 使用；MarkItDown 的 PdfConverter 另會
讀出一份複本。兩份在快速轉換期間同時存在，PDF 越大峰值越高；這是 MarkItDown 上游的做法，本模組不另外拆解。
"""
import io

# 過小裝飾圖的門檻（見模組說明第 4 點）。
MIN_PIXELS = 24
MIN_AREA_RATIO = 0.005
# 細長圖警告的門檻（見第 6 點）。
SLIVER_RATIO = 6
SLIVER_WARN_COUNT = 8

# 說明文字前綴：圖片相關的「註」不計入品質提醒數，與文字的「⚠ 提醒」區分。
NOTE_PREFIX = "註"
# 已知限制：向量圖表不是影像物件，抓不到；只在有保存圖片的頁面註明。啟用裁切（F5a）時改由 pdf_figures 說明。
VECTOR_NOTE = "內嵌圖片已另存；向量圖表（非影像物件）不會被擷取，請對照原頁。"
_JPEG_SOF_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def image_failure_note(error) -> str:
    """圖片擷取整體失敗時的說明文字（精準與快速共用）。"""
    return f"圖片擷取失敗（{type(error).__name__}），本頁或本文件的內嵌圖片已略過，文字照常輸出。"


def needs_render(plumber_images) -> bool:
    """頁面上的影像是否需要 render 模式（套用遮罩與解碼陣列）。

    以「頁」為單位保守判斷：只要有任一張帶 SMask／Mask、Decode 非預設，或讀不到影像屬性，
    該頁所有影像都走 render 模式。為什麼不逐張比對 pdfium 與 pdfplumber 的座標：兩者的座標原點與
    CropBox 處理不同，比對容易錯位；保守地走 render 最多多輸出 PNG，不會丟失遮罩或反相。
    """
    for image in plumber_images:
        stream = image.get("stream")
        if stream is None:
            return True
        attrs = getattr(stream, "attrs", None) or {}
        if "SMask" in attrs or "Mask" in attrs:
            return True
        if not _is_default_decode(attrs.get("Decode")):
            return True
    return False


def _is_default_decode(value) -> bool:
    """Decode 缺少或為預設值（每個分量為 0 到 1）時回傳真；無法解讀的一律視為非預設。"""
    if value is None:
        return True
    try:
        numbers = [float(item) for item in value]
    except (TypeError, ValueError):
        return False
    return len(numbers) > 0 and len(numbers) % 2 == 0 and all(
        numbers[i] == 0 and numbers[i + 1] == 1 for i in range(0, len(numbers), 2))


def _jpeg_components(data):
    """從 JPEG 的 SOF 標頭讀出通道數（1 灰階、3 YCbCr／RGB、4 CMYK）；讀不到回傳 None。"""
    index, size = 2, len(data)
    while index + 4 <= size:
        if data[index] != 0xFF:
            return None
        marker = data[index + 1]
        if marker == 0xFF:
            index += 1
            continue
        if marker == 0xD9:
            return None
        if marker in (0x01, 0xD8) or 0xD0 <= marker <= 0xD7:
            index += 2
            continue
        if marker in _JPEG_SOF_MARKERS:
            return data[index + 9] if index + 9 < size else None
        index += 2 + int.from_bytes(data[index + 2:index + 4], "big")
    return None


def _expected_plain_components(obj):
    """若影像可直接存 JPEG（只有 DCTDecode、色彩空間為 RGB 或灰階），回傳應有的通道數；否則 None。"""
    from pypdfium2 import raw as pdfium_c
    if obj.get_filters(skip_simple=True) != ["DCTDecode"]:
        return None
    colorspace = obj.get_metadata().colorspace
    if colorspace == pdfium_c.FPDF_COLORSPACE_DEVICERGB:
        return 3
    if colorspace == pdfium_c.FPDF_COLORSPACE_DEVICEGRAY:
        return 1
    return None


def _encode(obj, render: bool):
    """回傳（位元組, 副檔名）。pdfium 無法解碼時會拋出 PdfiumError，由呼叫端加註。"""
    if not render:
        expected = _expected_plain_components(obj)
        if expected is not None:
            data = bytes(obj.get_data(decode_simple=True))
            # 標頭必須是 JPEG 且通道數與色彩空間一致；否則退回點陣路徑，不冒險原樣輸出。
            if data[:2] == b"\xff\xd8" and _jpeg_components(data) == expected:
                return data, "jpg"
    bitmap = obj.get_bitmap(render=render)
    try:
        # to_pil 可能與 pdfium 緩衝區共用記憶體，必須在 bitmap 關閉前複製。
        image = bitmap.to_pil().copy()
    finally:
        # 已複製像素，關閉外部位圖（pdfium 配置的緩衝區）是安全的；pypdfium2 關閉此類位圖時會寫警告，
        # 每張圖都寫會污染記錄，因此這裡關閉警告。
        bitmap.warn_on_close = False
        bitmap.close()
    try:
        if image.mode == "RGBA" and image.getextrema()[3] == (255, 255):
            # 所有像素都不透明時不保留 alpha，檔案較小且與多數閱讀器一致。
            converted = image.convert("RGB")
            image.close()
            image = converted
        elif image.mode not in ("RGB", "RGBA", "L"):
            converted = image.convert("RGBA" if "A" in image.getbands() else "RGB")
            image.close()
            image = converted
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue(), "png"
    finally:
        image.close()


def _visual_top(page_box, rotation, left, bottom, right, top):
    """把影像的用戶空間邊界換算成顯示座標的頂端（由上往下的距離，與 pdfplumber 的 top 同義）。

    page_box 為 CropBox（l, b, r, t）。顯示座標依 /Rotate：
    0 頂端在 y 最大處；90 頂端在 x 最小處；180 頂端在 y 最小處；270 頂端在 x 最大處。
    取四個角的最小值即為頂端。
    """
    box_left, box_bottom, box_right, box_top = page_box
    corners = [(x, y) for x in (left, right) for y in (bottom, top)]
    if rotation == 90:
        values = [x - box_left for x, _ in corners]
    elif rotation == 180:
        values = [y - box_bottom for _, y in corners]
    elif rotation == 270:
        values = [box_right - x for x, _ in corners]
    else:
        values = [box_top - y for _, y in corners]
    return min(values)


def page_image_entries(pdfium_doc, index, plumber_images, collector, checkpoint, covered=None):
    """取出第 index 頁（從 0 起算）的內嵌圖片，回傳（依視覺頂端排序的 (頂端, 圖片語法) 列表, 說明列表, 是否有圖）。

    covered：可選判斷函式，輸入 pdfium 用戶空間的邊界 (left, bottom, right, top)；回傳真者本張不存，
    留給版面裁切（F5a，見 pdf_figures）。必須在寫入收集器之前判斷，否則會留下無人引用的孤兒圖。
    說明列表只放「註」性質的文字，不含 VECTOR_NOTE，由呼叫端決定是否加入。
    呼叫端負責在 pdfium 與 pdfplumber 物件上的外層錯誤處理。
    """
    from pypdfium2 import PdfiumError
    from pypdfium2 import raw as pdfium_c
    page = pdfium_doc[index]
    render = needs_render(plumber_images)
    found = []
    notes = []
    slivers = 0
    try:
        page_box = page.get_cropbox()
        rotation = page.get_rotation()
        box_w = page_box[2] - page_box[0]
        box_h = page_box[3] - page_box[1]
        page_area = max(box_w * box_h, 1)
        for obj in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE]):
            try:
                checkpoint()
                left, bottom, right, top = obj.get_bounds()
                width, height = max(right - left, 0), max(top - bottom, 0)
                if width * height < MIN_AREA_RATIO * page_area:
                    continue
                px_w, px_h = obj.get_px_size()
                if px_w < MIN_PIXELS or px_h < MIN_PIXELS:
                    continue
                if covered is not None and covered(left, bottom, right, top):
                    continue
                if width and height and (width / height >= SLIVER_RATIO or height / width >= SLIVER_RATIO):
                    slivers += 1
                try:
                    data, extension = _encode(obj, render)
                except PdfiumError:
                    filters = "、".join(obj.get_filters()) or "未知"
                    notes.append(f"有一張 {filters} 編碼的內嵌圖片無法解碼，已略過。")
                    continue
                checkpoint()
                link = collector.add(data, extension)
                # 收集器可能已因上限而關閉（回傳 None）；其警告已由收集器記錄，這裡只略過該連結。
                if link is not None and all(link != known for _, known in found):
                    found.append((_visual_top(page_box, rotation, left, bottom, right, top), link))
            finally:
                obj.close()
    finally:
        page.close()
    if slivers >= SLIVER_WARN_COUNT:
        notes.append(f"同頁有 {slivers} 張細長圖，疑似掃描被切成多條拼接；已逐張保存，未拼接，請對照原頁。")
    found.sort(key=lambda item: item[0])
    return found, notes, bool(found)


def page_image_links(pdfium_doc, index, plumber_images, collector, checkpoint):
    """原有介面：回傳（依視覺頂端排序的圖片語法列表, 說明列表）；有圖時加上 VECTOR_NOTE。

    快速模式與未啟用版面裁切的精準模式使用；行為與 F4 完全相同。
    """
    entries, notes, found = page_image_entries(pdfium_doc, index, plumber_images, collector, checkpoint)
    if found:
        notes.append(VECTOR_NOTE)
    return [link for _, link in entries], notes


def safe_page_links(pdfium_doc, index, plumber_images, collector, checkpoint):
    """page_image_links 的安全外殼：本頁圖片擷取出錯只加註、略過本頁圖片，不讓整份文件轉換失敗。

    取消（Cancelled）必須原樣往外拋。
    """
    from .core import Cancelled
    try:
        return page_image_links(pdfium_doc, index, plumber_images, collector, checkpoint)
    except Cancelled:
        raise
    except Exception as error:  # 故意寬鬆：任何擷取錯誤只影響圖片，文字照常輸出。
        return [], [image_failure_note(error)]


class FastPdfImageConverter:
    """快速模式的 PDF 包裝器：先讓 MarkItDown 的 PdfConverter 轉換，再把每頁圖片連結附在該頁文字後。

    為什麼包一層而不改 vendor：vendored MarkItDown 是上游程式，依規定不修改；包裝器只在 conversion.py
    註冊（且只在收集器啟用時），其餘格式與關閉時的路徑完全不變。

    錯誤規則（MarkItDown 會吞掉此處的例外並改用 PdfConverter，所以必須在這裡處理）：
    - 取消：攔下並記 cancelled 旗標，回傳不附圖片的結果；conversion.py 轉換後呼叫 raise_if_cancelled 再拋出。
    - 其他例外：丟棄本文件已收集的圖片（不留孤兒資料夾），回傳原文字並加註一條說明。
    頁邊界：pdfminer 路徑以換頁字元（\\f）分隔各頁，可以逐頁附加；表單頁路徑（pdfplumber）沒有頁邊界，
    此時退而求其次把所有圖片連結附在文末，並在文中註明。
    """

    def __init__(self, collector, checkpoint, inner=None, crop_figures=False):
        # inner 預設為 MarkItDown 的 PdfConverter；測試可注入替身。
        self._inner = inner
        self._collector = collector
        self._checkpoint = checkpoint
        # 向量圖表裁切（F5b）：只有 crop_figures 為真時每份文件建立一個 FigureBudget，並改走 pdf_figures。
        self._crop_figures = crop_figures
        self.cancelled = False

    def raise_if_cancelled(self):
        """轉換器回傳後由 conversion.py 呼叫：若圖片階段被取消，在此重新拋出 Cancelled。"""
        if self.cancelled:
            from .core import Cancelled
            raise Cancelled()

    def _pdf_converter(self):
        # 延後匯入：註冊時不需要 markitdown 套件的內部結構（測試替身的 MarkItDown 也能註冊）。
        if self._inner is not None:
            return self._inner
        from markitdown.converters import PdfConverter
        return PdfConverter()

    def accepts(self, file_stream, stream_info, **kwargs):
        return self._pdf_converter().accepts(file_stream, stream_info, **kwargs)

    def convert(self, file_stream, stream_info, **kwargs):
        from markitdown import DocumentConverterResult
        from .core import Cancelled
        data = file_stream.read()
        result = self._pdf_converter().convert(io.BytesIO(data), stream_info, **kwargs)
        budget = None
        if self._crop_figures:
            from .pdf_figures import FigureBudget
            # 每次轉換（每份文件）一個預算，與精準模式相同。
            budget = FigureBudget()
        try:
            page_blocks = _fast_page_blocks(data, self._collector, self._checkpoint, budget)
        except Cancelled:
            self.cancelled = True
            return result
        except Exception as error:  # 故意寬鬆：圖片階段任何錯誤都不能讓文字轉換失敗或被換成無說明的結果。
            self._collector.discard()
            return DocumentConverterResult(markdown=result.markdown + "\n\n> " + NOTE_PREFIX + "：" +
                                           image_failure_note(error) + "\n\n")
        if not any(links or notes for links, notes in page_blocks):
            return result
        blocks = []
        for number, (links, notes) in enumerate(page_blocks, 1):
            lines = [f"> {NOTE_PREFIX}：第 {number} 頁：{note}\n\n" for note in notes]
            if links:
                lines.append("\n\n".join(links) + "\n\n")
            blocks.append("".join(lines))
        markdown = result.markdown
        pieces = markdown.split("\f")
        # pdfminer 在每頁文字後都寫一個換頁字元，因此最後會多出一個空段；先移除，之後再原樣補回。
        trailing = len(pieces) == len(page_blocks) + 1 and pieces[-1] == ""
        if trailing:
            pieces.pop()
        if len(pieces) == len(page_blocks):
            joined = []
            for piece, block in zip(pieces, blocks):
                joined.append(piece.rstrip("\n") + "\n\n" + block if block else piece)
            markdown = "\f".join(joined) + ("\f" if trailing else "")
        else:
            # 沒有頁邊界（表單頁路徑）：所有頁的內容附在文末，並註明，不猜測頁面位置。
            markdown = (markdown + "\n\n> " + NOTE_PREFIX + "：快速模式未保留頁邊界，以下圖片與說明依頁序附於文末，請對照原頁。\n\n"
                        + "".join(blocks))
        return DocumentConverterResult(markdown=markdown)


def _fast_page_links(doc, index, plumber_page, collector, checkpoint, budget):
    """快速模式單頁的圖片連結與說明。budget 為 None 時走 F4 原有路徑（輸出與 F4 逐位元組相同）。

    budget 有值（F5b）時改走 pdf_figures.figure_page_links：先以 find_tables 取得表格區域供排除
    （精準模式的同一個函式，取得表格 bbox 的成本較高，因此前後各設一個取消檢查點），
    並以 strict=True 讓偵測或內嵌圖的錯誤交給包裝器整份處理（丟棄圖片、保留文字、加註）。
    取消的延遲上限：find_tables 本身無法中斷，取消最多延後到本頁 find_tables 結束（實測 80×60 格線約 0.4 秒）。
    """
    if budget is None:
        return page_image_links(doc, index, plumber_page.images, collector, checkpoint)
    from .pdf_figures import figure_page_links
    checkpoint()
    table_boxes = [table.bbox for table in plumber_page.find_tables()]
    checkpoint()
    return figure_page_links(doc, index, plumber_page, table_boxes, collector, checkpoint, budget, strict=True)


def _fast_page_blocks(data, collector, checkpoint, budget=None):
    """逐頁取出圖片；pdfium 與 pdfplumber 各開一次，無論成敗都關閉。回傳每頁（連結列表, 說明列表）。

    budget 為 None 時只附內嵌圖（F4）；有值時同時裁切向量圖表（F5b，見 _fast_page_links）。
    這裡的任何例外（包含讀取 pdfplumber 的影像清單）都交給呼叫端的外層處理，不在此吞掉。
    """
    import pdfplumber
    import pypdfium2
    results = []
    doc = pypdfium2.PdfDocument(data)
    try:
        with pdfplumber.open(io.BytesIO(data)) as plumber:
            for index, plumber_page in enumerate(plumber.pages):
                checkpoint()
                try:
                    # 這裡不做逐頁吞錯：快速模式任一頁出錯都由包裝器整體處理（丟棄已收集圖片），
                    # 避免「某頁圖片已寫入、連結卻沒寫進 Markdown」的孤兒資料夾。
                    results.append(_fast_page_links(doc, index, plumber_page, collector, checkpoint, budget))
                finally:
                    plumber_page.close()
    finally:
        doc.close()
    return results


def register_fast_pdf_images(markitdown, collector, checkpoint, crop_figures=False):
    """在該次 MarkItDown 實例註冊 PDF 包裝器並回傳它（conversion.py 需要它的 raise_if_cancelled）。

    優先於 PdfConverter：priority 數值越小越先嘗試，PdfConverter 為 0.0。
    只由 conversion.py 在收集器啟用時呼叫；其他格式不受影響。crop_figures 為真時同時裁切向量圖表（F5b）。
    """
    converter = FastPdfImageConverter(collector, checkpoint, crop_figures=crop_figures)
    markitdown.register_converter(converter, priority=-1.0)
    return converter
