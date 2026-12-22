"""桌面檔案清單與輸出位置的純邏輯（不依賴 Qt）。

責任：決定每個檔案實際寫到哪個資料夾（F8c 輸出欄留空時存回來源資料夾），以及移除列時保留哪些列。
設計原因：Qt 視窗在無顯示環境下較難測試，把規則抽成純函式，視窗只負責把選取列轉成索引再呼叫這裡。
"""
from pathlib import Path

from .conversion import default_destination


def destination_for(directory, source):
    """回傳單一檔案的預設輸出路徑（去掉原副檔名加 .md）。

    directory 為 None（輸出欄留空）時，結果放在該來源檔所在的資料夾，每個檔案各自決定。
    directory 有值時所有檔案都放進該資料夾，與原本行為相同。
    同名既有檔案不在這裡處理：提交層以排他建立自動換號（見 conversion._publish）。
    """
    source = Path(source)
    base = Path(directory) if directory is not None else source.parent
    return default_destination(base, source)


def remaining_rows(count, removed):
    """回傳要保留的列索引（升冪）。

    count 是目前列數；removed 是要移除的列索引。超出範圍的索引與重複項會被忽略，
    呼叫端因此不需要先自行過濾選取結果。
    """
    drop = {row for row in removed if 0 <= row < count}
    return [row for row in range(count) if row not in drop]
