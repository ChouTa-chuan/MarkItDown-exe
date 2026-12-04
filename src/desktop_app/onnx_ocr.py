"""選配 RapidOCR 轉接器：逐一檢查 CUDA session，避免把偵測結果當成推論成功。

識別模型有兩條路徑（B3-6b）：
- recognizer=None：沿用 RapidOCR 1.4.4 套件內的 PP-OCRv4 識別模型。這是非受管的開發用 onnx 後端，行為維持不變。
- recognizer=V6Paths：受管 CPU worker 使用的官方 PP-OCRv6 small ONNX 與外部字表。
  只驗證 det、cls（套件內原有檔）與 v6 兩檔，不驗證 v4 rec；B3-6d 從 CPU ZIP 移除 v4 rec 後，這條路徑不會因此失效。
  雜湊採串流計算、沒有大小上限，因為 v6 ONNX 約 21 MB，超過 models.digest() 的 16 MiB 上限。
"""
from dataclasses import dataclass
import gc
import hashlib
from importlib import metadata
from pathlib import Path

from .core import Cancelled
from .models import digest

V4_REC_NAME = "ch_PP-OCRv4_rec_infer.onnx"
MODEL_HASHES = {
    "ch_PP-OCRv4_det_infer.onnx": "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9",
    V4_REC_NAME: "48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b",
    "ch_ppocr_mobile_v2.0_cls_infer.onnx": "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
}

# PP-OCRv6 small 固定值。與 packaging/ocr-models/ppocrv6-small-rec.json 必須一致，
# tests/test_onnx_ocr.py 會逐項比對，避免兩處數字悄悄分岔。
V6_ONNX_NAME = "ppocrv6-small-rec.onnx"
V6_ONNX_BYTES = 21159378
V6_ONNX_SHA256 = "5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634"
V6_KEYS_NAME = "ppocrv6-small-rec-keys.txt"
V6_KEYS_LINES = 18708
V6_KEYS_BYTES = 74947
V6_KEYS_SHA256 = "b5f2bfe2bdd9448429e3e82b51c789775d9b42f2403d082b00662eb77e401c5d"
# RapidOCR 讀入字表時會自行加上 CTC blank 與空白，因此 CTC 輸出類別數是字表行數加 2。
V6_CTC_CLASSES = V6_KEYS_LINES + 2

V4_NOTICE = "ONNX OCR 結果請核對，模型可能不涵蓋所有繁體字形。"
# 不寫成準確度保證：固定樣本通過不代表真實掃描全部正確。
V6_NOTICE = "受管 CPU OCR（PP-OCRv6 small 識別）結果請核對。"
BLOCK = 1024 * 1024


@dataclass(frozen=True)
class V6Paths:
    """受管 CPU 識別模型的兩個檔案路徑。

    位置由呼叫端（worker）決定，這裡只負責驗證與把路徑交給 RapidOCR。
    """

    onnx: Path
    keys: Path


def stream_digest(path):
    """串流計算大小與 SHA-256，沒有大小上限（models.digest() 上限為 16 MiB，v6 不適用）。"""
    size = 0
    hasher = hashlib.sha256()
    with Path(path).open("rb") as source:
        while block := source.read(BLOCK):
            size += len(block)
            hasher.update(block)
    return size, hasher.hexdigest()


def verify_v6_files(paths):
    """驗證 v6 ONNX 與字表的存在、大小與 SHA-256。任何不符都拒絕，不退回 v4。"""
    checks = (
        (paths.onnx, V6_ONNX_BYTES, V6_ONNX_SHA256, "ONNX"),
        (paths.keys, V6_KEYS_BYTES, V6_KEYS_SHA256, "字表"),
    )
    for path, expected_bytes, expected_sha, label in checks:
        if not Path(path).is_file():
            raise RuntimeError(f"PP-OCRv6 {label}缺檔：{Path(path).name}")
        size, sha = stream_digest(path)
        if size != expected_bytes:
            raise RuntimeError(f"PP-OCRv6 {label}大小不符，拒絕載入。")
        if sha != expected_sha:
            raise RuntimeError(f"PP-OCRv6 {label}完整性驗證失敗，拒絕載入。")


def verify_models(recognizer=None):
    import rapidocr_onnxruntime
    if metadata.version("rapidocr-onnxruntime") != "1.4.4":
        raise RuntimeError("ONNX OCR 僅驗證 rapidocr-onnxruntime 1.4.4，請使用鎖定版本。")
    directory = Path(rapidocr_onnxruntime.__file__).parent / "models"
    for name, expected in MODEL_HASHES.items():
        # 使用 v6 時不驗證 v4 rec；其餘套件內檔案（det、cls）仍照常驗證。
        if recognizer is not None and name == V4_REC_NAME:
            continue
        if digest(directory/name) != expected:
            raise RuntimeError(f"ONNX OCR 模型完整性驗證失敗：{name}")
    if recognizer is not None:
        verify_v6_files(recognizer)


def check_ctc_classes(engine):
    """確認模型輸出類別數與 RapidOCR 讀入的字元表都等於字表行數加 2。

    字表與模型不成對時，文字會被錯位解碼而且仍看似正常，所以直接拒絕，不產生結果。
    """
    classes = engine.text_rec.session.session.get_outputs()[0].shape[-1]
    characters = len(engine.text_rec.postprocess_op.character)
    if type(classes) is not int or classes != V6_CTC_CLASSES or characters != V6_CTC_CLASSES:
        raise RuntimeError("PP-OCRv6 字表與模型輸出類別數不符，拒絕使用。")


def gpu_admission(report, budget_mib):
    if "CUDAExecutionProvider" not in report.providers:
        return False, "目前套件沒有 CUDAExecutionProvider。"
    if len(report.gpus) != 1:
        return False, "目前 CUDA 路由僅支援可查詢的單張 NVIDIA 顯卡。"
    if report.gpus[0].free_mib < budget_mib + 128:
        return False, "可用顯示記憶體不足預算及 128 MiB 保留量。"
    return True, "CUDA 准入通過；仍須建立並驗證推論 session。"


class OnnxOCR:
    def __init__(self, device="cpu", threads=1, vram_budget_mib=768,
                 checkpoint=lambda: None, progress=lambda text: None, recognizer=None):
        if recognizer is not None and not isinstance(recognizer, V6Paths):
            raise ValueError("recognizer 只接受 None（v4）或 V6Paths（v6）。")
        self.checkpoint = checkpoint
        self.progress = progress
        self.requested_device = device
        self.threads = threads
        self.recognizer = recognizer
        self.engine = None
        self.actual_device = "cpu"
        self.notice = V4_NOTICE if recognizer is None else V6_NOTICE
        if device not in ("auto", "cpu", "gpu"):
            raise ValueError("不支援的裝置。")
        if type(vram_budget_mib) is not int or vram_budget_mib < 192:
            raise ValueError("ONNX GPU 記憶體預算至少 192 MiB。")
        verify_models(recognizer)
        use_cuda = False
        if device != "cpu":
            from .devices import probe_devices
            use_cuda, reason = gpu_admission(probe_devices(), vram_budget_mib)
            if not use_cuda:
                if device == "gpu":
                    raise RuntimeError(reason)
                progress("自動選擇 CPU：" + reason)
        self.checkpoint()
        self._create(threads)
        if use_cuda:
            failed = False
            try:
                options = {"device_id": 0, "gpu_mem_limit": vram_budget_mib*1024**2//3,
                           "arena_extend_strategy": "kSameAsRequested"}
                self._activate_cuda(options)
                self.actual_device = "cuda"
            except Cancelled:
                self.close()
                raise
            except Exception:
                if device == "gpu":
                    self.close()
                    raise RuntimeError("CUDA 初始化失敗；未自動改用 CPU。") from None
                failed = True
            if failed:
                # 先離開例外範圍，避免 traceback 保留 CUDA session，影響回退時的資源釋放。
                self.close()
                self.checkpoint()  # 建立 CPU 後端前，重新經過父程序 RAM 准入與回壓。
                progress("CUDA 初始化失敗；通過 RAM checkpoint 後建立 CPU 後端。")
                self._create(threads)
        progress("ONNX session：" + ("CUDA 優先，尚待本頁推論" if self.actual_device == "cuda" else "CPU"))

    def _activate_cuda(self, options):
        for session in self.sessions():
            self.checkpoint()
            session.set_providers([("CUDAExecutionProvider", options), "CPUExecutionProvider"])
            session.disable_fallback()
            if session.get_providers()[0] != "CUDAExecutionProvider":
                raise RuntimeError("CUDA session 未啟用，拒絕隱藏的 CPU 回退。")

    def _create(self, threads):
        from rapidocr_onnxruntime import RapidOCR
        options = dict(intra_op_num_threads=threads, inter_op_num_threads=1,
                       det_use_cuda=False, cls_use_cuda=False, rec_use_cuda=False)
        if self.recognizer is not None:
            # 明確傳入 v6 路徑，確保不會使用套件預設的 v4 識別模型。
            options.update(rec_model_path=str(self.recognizer.onnx), rec_keys_path=str(self.recognizer.keys))
        self.engine = RapidOCR(**options)
        if self.recognizer is not None:
            try:
                check_ctc_classes(self.engine)
            except RuntimeError:
                self.close()
                raise

    def sessions(self):
        return (self.engine.text_det.infer.session, self.engine.text_cls.infer.session,
                self.engine.text_rec.session.session)

    def recognize(self, image):
        import numpy as np
        self.checkpoint()
        failed = False
        # 先取得 RGB，再依 ndarray 介面轉 BGR；後續前處理由 RapidOCR 負責。
        try:
            with image.convert("RGB") as rgb:
                result, _ = self.engine(np.asarray(rgb)[:, :, ::-1].copy())
        except Cancelled:
            raise
        except Exception:
            if self.actual_device != "cuda" or self.requested_device != "auto":
                raise
            failed = True
        if failed:
            self.close()
            self.checkpoint()
            self.progress("CUDA 推論失敗；經 RAM checkpoint 後改用 CPU，本頁最多重試一次。")
            self._create(self.threads)
            self.actual_device = "cpu"
            with image.convert("RGB") as rgb:
                result, _ = self.engine(np.asarray(rgb)[:, :, ::-1].copy())
        self.checkpoint()
        if self.actual_device == "cuda":
            if any(session.get_providers()[0] != "CUDAExecutionProvider" for session in self.sessions()):
                raise RuntimeError("推論後發現 CUDA provider 已改變。")
            self.progress("本頁 ONNX 推論完成：CUDA 優先（部分算子可能由 CPU 執行）。")
        else:
            self.progress("本頁 ONNX 推論完成：CPU。")
        rows = result or []
        text = "\n".join(str(row[1]) for row in rows)
        warning = self.notice
        if any(float(row[2]) < 0.8 for row in rows):
            warning += " 部分文字的模型分數偏低。"
        return text, warning

    def close(self):
        self.engine = None
        gc.collect()
