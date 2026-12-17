"""核心契約：轉換品質、任務狀態、請求、計畫及可辨識的錯誤類型。"""
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class Quality(str, Enum):
    FAST = "fast"
    PRECISE = "precise"


class State(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class Request:
    """不可變的單次轉換請求；路徑、品質與資源偏好一併傳入隔離程序。"""
    source: Path
    destination: Path
    quality: Quality = Quality.PRECISE
    ocr_executable: str | None = None
    ocr_data_dir: str | None = None
    device: str = "auto"
    cpu_threads: int = 1
    ocr_backend: str = "tesseract"
    vram_budget_mib: int = 768
    component_id: str | None = None
    component_version: str | None = None
    ocr_languages: tuple[str, ...] | None = None
    # 預設為明確指定的目的地（例如 CLI）：既有檔案即失敗，不自動編號，維持原語意。
    # 只有由程式決定檔名（桌面預設 `名稱.md`）時才設為真，既有同名輸出改用 `名稱(1).md` 等。
    auto_number: bool = False
    # 是否同時發布圖片資產資料夾 `<主檔名>_images`。目前沒有任何產生圖片的程式，預設關。
    save_images: bool = False
    # 是否把 PDF 精準模式偵測到的向量圖表區域裁切成 PNG 另存（F5a）。
    # 只有 save_images 也為真時才生效；save_images 為假時本欄位被忽略，輸出與原行為相同。預設關閉。
    crop_figures: bool = False


@dataclass(frozen=True)
class Plan:
    """轉換步驟與額外 RAM 估算；估算用於准入，並非記憶體硬上限。"""
    steps: tuple[str, ...]
    additional_bytes: int
    explanation: str


class UnsupportedFormat(ValueError):
    pass


class Cancelled(RuntimeError):
    pass


class ResourceDeferred(RuntimeError):
    pass


class OutputPathTooLong(ValueError):
    """輸出路徑（含 .md 或圖片資料夾）超過 Windows 一般上限，轉換前即拒絕，不截斷路徑。"""
    pass
