"""子程序無視窗旗標：所有由基本包啟動的外部程式都必須經過這裡取得 creationflags。

責任：統一提供 Windows 的 CREATE_NO_WINDOW。
原因：base.spec 改為 console=False 後，基本包本身是 GUI 子系統、沒有主控台；
Windows 替「console 子系統」的子程序（tesseract、nvidia-smi、選配 ocr-worker）
另建主控台時會跳出可見的黑色 cmd 視窗。只有 CREATE_NO_WINDOW 能阻止，
且它不影響已由 PIPE／檔案指定的 stdin、stdout、stderr。
限制：非 Windows 沒有此概念，回傳 0；本模組只提供旗標，不驗證子程序實際沒有視窗，
那只能在 Windows 實機或 hosted CI 驗證。
"""
import subprocess
import sys


def no_window_flags(platform=sys.platform):
    """回傳可直接放進 creationflags 的值；Windows 為 CREATE_NO_WINDOW，其他平台為 0。

    platform 參數只供測試模擬，正式呼叫一律使用預設值。
    """
    if platform != 'win32':
        return 0
    return subprocess.CREATE_NO_WINDOW


def merged_creationflags(existing=0, platform=sys.platform):
    """呼叫點已有 creationflags 時使用：以位元 OR 合併，不覆蓋既有旗標。"""
    return existing | no_window_flags(platform)
