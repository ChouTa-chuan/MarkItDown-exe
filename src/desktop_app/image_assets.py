"""圖片獨立儲存的共用基礎（F3a）：收集器、佔位格式、路徑安全寫法與請求期間的存取點。

使用方式（給 F3 Office 子類別與 F4 PDF 流程）：
- 只在請求期間呼叫 `current()`。它回傳當前請求的 ImageCollector；`save_images` 為假時回傳 None，
  此時必須維持原行為（不輸出圖片連結）。
- 取得圖片位元組後呼叫 `collector.add(data, extension)`。回傳值是要放進 Markdown 的圖片語法
  （`![img-0001](<佔位…img-0001.png>)`），由呼叫端原樣放進文字；回傳 None 代表未收集（超過上限、
  已關閉或空白圖片），呼叫端應略過該圖片連結，不要中斷轉換。
- 不要改寫、轉義或拆開佔位字串；它之後由提交層替換成真正的相對路徑。

為什麼用 contextvar 而非參數：Office 轉換器（markitdown 的 DocxConverter 等）是第三方程式，
無法替它們傳入新參數；contextvar 讓同一執行緒內的任何子類別都能取得目前請求的收集器。
工作程序（spawn）中 convert_document 與轉換器在同一執行緒執行，跨程序只傳 Request，
收集器不需要序列化。取消或例外時 `collecting` 的 finally 會重設 contextvar 並清除暫存資產。

為什麼用佔位而非最終路徑：最終資料夾名稱（`名稱_images` 或自動編號後的 `名稱(1)_images`）
要到提交時才決定，轉換器產生文字時還不知道。因此文字先寫入不會出現在正常內容的佔位，
提交層每個候選名稱都串流替換一次（見 image_assets.rewrite_placeholder），不把整份 .md 讀進記憶體。

佔位格式：`\\x01ASSETDIR-<每次收集器隨機產生的 16 位十六進位>\\x01/`。
- 控制字元 \\x01 不會出現在 Office XML 解析後的正常文字，也不會被 markdownify 轉義（測試驗證）。
- 隨機部分讓文件內容恰好含有 \\x01ASSETDIR 的機率趨近於零，且不同請求互不相干。
- 佔位只含 \\x01、英文字母、數字與連字號，不含任何 Markdown 特殊字元。

連結寫法（提交時替換）：目錄名稱中的 `%`、`#`、`?`、`<`、`>`、`\\` 與控制字元以百分比編碼，
整個目的地包在 `<...>` 內，因此空白、括號與中文都合法。依 CommonMark 規範，`<...>` 形式的
連結目的地可含空白與未跨越的括號，且 `<`、`>`、換行不得出現在其中；`#`、`?` 在一般目的地中會被
當成片段與查詢字串，所以必須編碼。Windows 檔名本來就不能含 `<>\\`，這些字元只會來自其他平台。

上限（可由建構參數覆寫；目前由程式常數提供，之後若要改為設定檔選項，由 F6 把值傳入 `collecting`）：
- 單張 50 MiB、總計 512 MiB、張數 2000。超過任一上限時收集器關閉（closed），之後的 add 一律回傳 None，
  並在 warnings 記一筆說明；已收集的圖片照常提交，不丟例外中斷轉換。
- 相同位元組（sha256）只存一份，後續呼叫回傳同一個連結，不佔用張數與容量。
- 副檔名轉小寫、去掉開頭點號；不在允許清單內者存為 `.bin` 並記錄警告。
- 收集器不解析任何格式；它只負責去重、命名、暫存與上限。

執行緒：contextvar 不會自動傳入新執行緒。若轉換器在自己開的執行緒內取圖，必須明確把收集器
（取得自呼叫端的 `current()`）傳入該執行緒，並在該執行緒內以 `collecting`／直接呼叫 add；
否則該執行緒看到的 `current()` 是 None。

暫存位置：與輸出 .md 同一個資料夾（同磁碟，提交時才能以 os.replace 搬移），名稱以 `.conversion-assets-`
開頭。第一張圖片加入時才建立，沒有圖片就不會出現任何資料夾。
"""
import contextlib
import contextvars
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import tempfile

# 預設上限；集中在這裡，方便之後由設定檔（F6）覆寫。
MAX_IMAGE_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_IMAGES = 2000

ALLOWED_EXTENSIONS = frozenset({"png", "jpg", "jpeg", "gif", "bmp", "tif", "tiff", "webp", "svg", "emf", "wmf"})
FALLBACK_EXTENSION = "bin"
# 常見的 MIME 子類型別名，例如 image/svg+xml、image/x-emf。
EXTENSION_ALIASES = {"svg+xml": "svg", "x-emf": "emf", "x-wmf": "wmf", "x-png": "png"}

STAGING_PREFIX = ".conversion-assets-"
_PLACEHOLDER_HEAD = "\x01ASSETDIR-"
_PLACEHOLDER_TAIL = "\x01/"
_LINK_UNSAFE = {"%": "%25", "#": "%23", "?": "%3F", "&": "%26", "<": "%3C", ">": "%3E", "\\": "%5C"}
_CHUNK = 64 * 1024

_CURRENT = contextvars.ContextVar("image_collector", default=None)


def normalize_extension(extension) -> tuple[str, bool]:
    """回傳（正規化副檔名, 是否在允許清單內）。不在清單內的一律回傳 bin。"""
    value = str(extension or "").strip().lower().lstrip(".")
    if "/" in value:
        value = value.rsplit("/", 1)[-1]
    value = EXTENSION_ALIASES.get(value, value)
    if value in ALLOWED_EXTENSIONS:
        return value, True
    return FALLBACK_EXTENSION, False


def folder_link_prefix(folder_name: str) -> str:
    """回傳資料夾名稱在 Markdown 目的地中的寫法（含結尾斜線），用來替換佔位。

    外層的 `<` 與 `>` 已由 add() 的連結語法提供；這裡只編碼名稱本身：
    特殊字元與控制字元做百分比編碼，中文與空白保留可讀。
    """
    parts = []
    for char in folder_name:
        if char in _LINK_UNSAFE:
            parts.append(_LINK_UNSAFE[char])
        elif ord(char) < 32:
            parts.append("%%%02X" % ord(char))
        else:
            parts.append(char)
    return "".join(parts) + "/"


class ImageCollector:
    """單次請求的圖片收集器：去重、命名、暫存與上限。不解析任何文件格式。"""

    def __init__(self, directory, *, max_image_bytes=MAX_IMAGE_BYTES, max_total_bytes=MAX_TOTAL_BYTES,
                 max_images=MAX_IMAGES):
        self.directory = Path(directory)
        self.max_image_bytes = max_image_bytes
        self.max_total_bytes = max_total_bytes
        self.max_images = max_images
        # 每個收集器自己的隨機佔位，避免不同請求或文件內容意外相同。
        self.placeholder = f"{_PLACEHOLDER_HEAD}{secrets.token_hex(8)}{_PLACEHOLDER_TAIL}"
        self.count = 0
        self.total_bytes = 0
        self.warnings: list[str] = []
        self.closed = False
        self._by_digest: dict[str, str] = {}
        self._staged: Path | None = None
        self._discarded = False

    def add(self, data: bytes, extension: str) -> str | None:
        """收集一張圖片，回傳要放進 Markdown 的圖片語法；未收集時回傳 None。"""
        if self._discarded:
            return None
        digest = hashlib.sha256(data).hexdigest() if data else None
        # 已收集過的相同內容先於上限檢查回傳原連結：超限後仍可引用既有圖片，只有新圖片才會被拒絕。
        existing = self._by_digest.get(digest) if digest is not None else None
        if existing is not None:
            return existing
        if self.closed:
            return None
        if not data:
            self.warnings.append("有一張空白圖片，已略過。")
            return None
        if len(data) > self.max_image_bytes:
            return self._stop(f"單張圖片 {len(data)} 位元組超過 {self.max_image_bytes} 位元組的上限")
        if self.count >= self.max_images:
            return self._stop(f"圖片張數超過 {self.max_images} 張的上限")
        if self.total_bytes + len(data) > self.max_total_bytes:
            return self._stop(f"圖片總量超過 {self.max_total_bytes} 位元組的上限")
        ext, allowed = normalize_extension(extension)
        if not allowed:
            self.warnings.append(f"圖片格式 {str(extension)!r} 不在允許清單內，已存為 .{FALLBACK_EXTENSION}。")
        name = f"img-{self.count + 1:04d}.{ext}"
        staged = self._ensure_staged()
        # 'xb' 排他建立；同名檔不會被覆寫（名稱由計數產生，正常不會衝突）。
        with open(staged / name, "xb") as handle:
            handle.write(data)
        self.count += 1
        self.total_bytes += len(data)
        link = f"![{Path(name).stem}](<{self.placeholder}{name}>)"
        self._by_digest[digest] = link
        return link

    @property
    def staged_dir(self) -> Path | None:
        """暫存資產目錄；沒有圖片時為 None，提交層據此不建立 `<主檔名>_images`。"""
        return self._staged if self.count else None

    def discard(self):
        """清除暫存資產；可重複呼叫。之後 add 一律回傳 None。"""
        self._discarded = True
        if self._staged is not None:
            shutil.rmtree(self._staged, ignore_errors=True)
            self._staged = None

    def _stop(self, reason: str):
        self.closed = True
        self.warnings.append(f"{reason}，之後的圖片未收集，文字內容照常輸出。")
        return None

    def _ensure_staged(self) -> Path:
        if self._staged is None:
            # 輸出資料夾可能尚未建立（轉換器先於提交層執行），這裡先建立；失敗時由 discard 清除暫存。
            self.directory.mkdir(parents=True, exist_ok=True)
            self._staged = Path(tempfile.mkdtemp(prefix=STAGING_PREFIX, dir=self.directory))
        return self._staged


def current() -> ImageCollector | None:
    """目前請求的收集器；save_images 為假或不在請求期間時為 None。"""
    return _CURRENT.get()


@contextlib.contextmanager
def collecting(directory, *, enabled: bool, **limits):
    """請求期間設定收集器；結束時（成功、取消或失敗）一律重設 contextvar 並清除暫存。

    enabled 為假時 yield None，轉換維持原行為。
    """
    if not enabled:
        yield None
        return
    collector = ImageCollector(directory, **limits)
    token = _CURRENT.set(collector)
    try:
        yield collector
    finally:
        _CURRENT.reset(token)
        collector.discard()


def file_contains(path, needle: str) -> bool:
    """串流檢查檔案文字是否含有 needle；跨區塊的部分以尾端重疊保留，不把整份檔讀進記憶體。

    提交層用它確認圖片佔位真的出現在最終 .md 中：掛鉤失敗或被跳過時，文字可能完全沒有連結，
    此時不應提交圖片資料夾（否則會變成無人引用的孤兒資料夾）。
    """
    keep = len(needle) - 1
    carry = ""
    with open(path, encoding="utf-8", newline="") as reader:
        while True:
            block = reader.read(_CHUNK)
            if not block:
                return False
            buffer = carry + block
            if needle in buffer:
                return True
            carry = buffer[-keep:] if keep > 0 else ""


def rewrite_placeholder(source, target, placeholder: str, replacement: str):
    """把 source 串流複製到新建立的 target，並把每個佔位換成 replacement。

    逐塊讀寫，記憶體只多保留不超過「佔位長度減一」的尾端。切點只會落在結尾的不完整佔位前，
    所以完整的佔位一定在同一塊內被替換，不會被切成兩半。
    target 以排他方式建立（mode 'x'），不覆寫既有檔案。
    """
    keep = len(placeholder) - 1
    first = placeholder[0]
    carry = ""
    with open(source, encoding="utf-8", newline="") as reader, \
            open(target, "x", encoding="utf-8", newline="") as writer:
        while True:
            block = reader.read(_CHUNK)
            if not block:
                break
            buffer = carry + block
            # 完整的佔位可以直接替換；只有結尾可能是「不完整的佔位」，它的起點必落在最後 keep 個字元之內，
            # 且剩下的部分恰是佔位的前綴。找到最早的這種起點就在那裡切開，其餘留給下一塊。
            cut = len(buffer)
            for start in range(max(0, len(buffer) - keep), len(buffer)):
                if buffer[start] == first and placeholder.startswith(buffer[start:]):
                    cut = start
                    break
            writer.write(buffer[:cut].replace(placeholder, replacement))
            carry = buffer[cut:]
        writer.write(carry.replace(placeholder, replacement))
        writer.flush()
        os.fsync(writer.fileno())
