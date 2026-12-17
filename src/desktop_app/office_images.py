"""Office 文件（docx／pptx／xlsx）的圖片獨立儲存（F3）。

設計重點：
- 不修改 vendor/markitdown。vendor 的三個轉換器提供 `_image_to_html` 掛鉤：子類別覆寫後，
  圖片位元組會交給我們，我們把它存進 image_assets 收集器，再回傳 HTML 片段（內含連結）。
- 只在 `Request.save_images` 為真時由 conversion.py 呼叫 `register()`，把子類別註冊到該次的
  MarkItDown 實例，優先權高於內建同類轉換器。開關關閉時完全不註冊，輸出與原本逐位元組相同。
- 收集器透過 contextvar 取得（`image_assets.current()`），不靠參數傳遞，因為 vendor 轉換器
  是第三方程式，無法替它們加參數。

已查證的 vendor 掛鉤（markitdown 0.1.9，見 vendor/markitdown/UPSTREAM.json）：
- DocxConverter._image_to_html(image_stream, stream_info, **kwargs) -> Optional[str]
  由 mammoth 的 convert_image 經 converter_utils/docx/_images.py 呼叫；回傳 None 保留原生表示。
  mammoth 不會把圖片的 alt 文字傳給掛鉤，因此 docx 的連結 alt 只能用收集器預設值。
- PptxConverter._image_to_html（同簽章）由 _convert_picture_to_markdown 呼叫。該方法在
  呼叫掛鉤前會計算 alt（cNvPr 的 descr），子類別透過覆寫該私有方法暫存 alt，這是唯一能取得 alt 的位置。
- XlsxConverter._image_to_html（同簽章）由 converter_utils/_xlsx_images.py 的 to_html 呼叫，
  圖片依工作表順序放在該工作表表格之後；xlsx 不會傳 alt，使用預設值。

連結寫法：掛鉤回傳的是 HTML，會經 markdownify 轉成 Markdown。收集器回傳的是
`![名稱](<佔位…名稱>)`，我們把目的地放進 HTML 的 src 屬性（以 `<...>` 包住），markdownify
對屬性值不做轉義，因此提交層替換佔位後得到的仍是合法的 `<...>` 連結目的地。
"""
import html
import re
from typing import Any, BinaryIO, Optional

from markitdown._markitdown import PRIORITY_SPECIFIC_FILE_FORMAT
from markitdown.converters import DocxConverter, PptxConverter, XlsxConverter

from . import image_assets
from .core import Cancelled

# 比內建轉換器（PRIORITY_SPECIFIC_FILE_FORMAT）更早被嘗試；註冊時再以插入順序保證同優先權時也居前。
OFFICE_IMAGE_PRIORITY = PRIORITY_SPECIFIC_FILE_FORMAT - 1.0

# 收集器回傳的連結格式：`![名稱](<目的地>)`。解析出目的地，alt 由我們自己決定。
_LINK_PATTERN = re.compile(r"^!\[.*\]\(<(?P<target>.*)>\)$", re.DOTALL)
# 這些格式的檢視器支援度差，原樣保存但要提醒使用者。
_LIMITED_VIEWER_EXTENSIONS = frozenset({"emf", "wmf", "svg"})
_LIMITED_VIEWER_WARNING = ("EMF、WMF、SVG 圖片原樣保存、未轉檔；許多 Markdown 檢視器無法顯示這類圖片。"
                           "SVG 來源不明時請不要用瀏覽器直接開啟。")


def detect_extension(data: bytes, mimetype: Optional[str]) -> Optional[str]:
    """依檔頭判斷圖片格式；認不出時回傳 None，交由呼叫端改用來源的 content-type。

    不信任檔名：來源若是 docx 內部的 part，檔名可能是任意字串，格式以檔頭為準。
    """
    head = data[:16]
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if head.startswith(b"BM"):
        return "bmp"
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return "tif"
    if head.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    # EMF 的簽章 " EMF" 位於偏移 40；WMF 有可放置標頭（D7 CD C6 9A）與一般標頭兩種。
    if data[40:44] == b" EMF":
        return "emf"
    if head.startswith((b"\xd7\xcd\xc6\x9a", b"\x01\x00\x09\x00")):
        return "wmf"
    text = data[:4096].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if text.startswith(b"<svg") or (text.startswith(b"<?xml") and b"<svg" in text):
        return "svg"
    return None


def _extension_for(data: bytes, stream_info) -> str:
    """回傳交給收集器的副檔名：先看檔頭，認不出再用來源 content-type。"""
    detected = detect_extension(data, getattr(stream_info, "mimetype", None))
    if detected is not None:
        return detected
    return getattr(stream_info, "mimetype", None) or ""


def _clean_alt(alt: Optional[str]) -> str:
    """alt 放進 Markdown 方括號內。方括號、反斜線與反引號一律替換成空白（不跳脫，直接移除）。

    - 方括號會提早結束 alt；反斜線若在結尾會跳脫緊接的 `]`，使連結失效；
    - 反引號會被 Markdown 視為程式碼區段，可能吞掉之後的連結。
    沒有可用 alt 時回傳空字串。
    """
    if not alt:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"[\[\]\\`]", " ", alt)).strip()


def store_image(image_stream: BinaryIO, stream_info, alt: Optional[str] = None) -> Optional[str]:
    """把圖片收集進目前請求的收集器，回傳要交給 HTML 轉換的片段；不收集時回傳 None（保留原生表示）。

    回傳的片段是 `<img alt=… src="<佔位…>">`，之後由 markdownify 轉成 Markdown 連結。
    收集器不存在（不在收集請求期間）或超過上限（回傳 None）時都回到 vendor 的原生行為。
    """
    collector = image_assets.current()
    if collector is None:
        return None
    try:
        data = image_stream.read()
        extension = _extension_for(data, stream_info)
        link = collector.add(data, extension)
        if link is None:
            return None
        return _html_for_link(collector, link, extension, alt)
    except Cancelled:
        raise
    except Exception as error:
        # 掛鉤內的失敗若往外拋，vendor 的 MarkItDown 會吞掉它並改用內建轉換器，導致連結全部消失。
        # 因此這裡只讓這一張圖退回原生表示，記警告，其他圖片照常收集，整份轉換不中斷。
        collector.warnings.append(f"有一張圖片無法收集，該處保留原生表示：{error}")
        return None


def _html_for_link(collector, link: str, extension: str, alt: Optional[str]) -> str:
    """把收集器回傳的連結轉成掛鉤的 HTML 片段；連結格式不符時丟出 RuntimeError，由 store_image 記警告。"""
    if image_assets.normalize_extension(extension)[0] in _LIMITED_VIEWER_EXTENSIONS \
            and _LIMITED_VIEWER_WARNING not in collector.warnings:
        collector.warnings.append(_LIMITED_VIEWER_WARNING)
    match = _LINK_PATTERN.match(link)
    if match is None:
        # 收集器的連結格式由 image_assets 決定；格式改變時此處必須跟著改，測試會鎖住這一點。
        raise RuntimeError("image_assets 的連結格式已改變，office_images 需要同步更新。")
    target = match.group("target")
    # alt 沒有來源文字時使用收集器的預設名稱（例如 img-0001）。
    alt_text = _clean_alt(alt) or _default_alt(link)
    alt_attr = html.escape(alt_text, quote=True)
    src_attr = html.escape("<" + target + ">", quote=True)
    return f'<img alt="{alt_attr}" src="{src_attr}">'


def _default_alt(link: str) -> str:
    """收集器預設 alt 是檔名去掉副檔名（`![img-0001](…)` 中的 img-0001）。"""
    return link[2:link.index("]")]


class OfficeDocxConverter(DocxConverter):
    """docx：mammoth 的 convert_image 經掛鉤呼叫；mammoth 不傳 alt，使用預設名稱。"""

    def _image_to_html(self, image_stream: BinaryIO, stream_info, **kwargs: Any) -> Optional[str]:
        return store_image(image_stream, stream_info)


class OfficePptxConverter(PptxConverter):
    """pptx：掛鉤拿不到 alt（cNvPr 的 descr），因此覆寫 _convert_picture_to_markdown 暫存它。"""

    def __init__(self):
        super().__init__()
        self._alt_hint: Optional[str] = None

    def _convert_picture_to_markdown(self, shape, **kwargs):
        try:
            self._alt_hint = shape._element._nvXxPr.cNvPr.attrib.get("descr", "")
        except Exception:
            self._alt_hint = ""
        try:
            return super()._convert_picture_to_markdown(shape, **kwargs)
        finally:
            self._alt_hint = None

    def _image_to_html(self, image_stream: BinaryIO, stream_info, **kwargs: Any) -> Optional[str]:
        return store_image(image_stream, stream_info, alt=self._alt_hint)


class OfficeXlsxConverter(XlsxConverter):
    """xlsx：掛鉤不傳 alt；圖片依工作表順序由 vendor 放在該表格之後。"""

    def _image_to_html(self, image_stream: BinaryIO, stream_info, **kwargs: Any) -> Optional[str]:
        return store_image(image_stream, stream_info)


def register(markitdown) -> None:
    """把三個子類別註冊到這次的 MarkItDown 實例。只在收集器啟用時由 conversion.py 呼叫。"""
    markitdown.register_converter(OfficeDocxConverter(), priority=OFFICE_IMAGE_PRIORITY)
    markitdown.register_converter(OfficePptxConverter(), priority=OFFICE_IMAGE_PRIORITY)
    markitdown.register_converter(OfficeXlsxConverter(), priority=OFFICE_IMAGE_PRIORITY)
