"""F6 圖片另存與版面裁切選項的純邏輯：桌面與命令列共用，不依賴 Qt。

責任與限制：
- 只決定「選項要不要啟用」與「命令列旗標如何與已存設定合併」，不產生圖片、不寫檔。
- 裁切（F5）是獨立開關，且只在圖片另存開啟時生效；裁切設定本身仍會被保存，
  只是不影響輸出，這樣使用者關掉另存再打開時，先前的裁切選擇會保留。
- Request 端也有同樣的保護（save_images 為假時忽略 crop_figures），這裡的檢查是介面與命令列的第一道把關。
"""


def save_checkbox_enabled(*, busy: bool) -> bool:
    """轉換進行中不允許改圖片選項；閒置時可以改。"""
    return not busy


def crop_checkbox_enabled(*, save_checked: bool, busy: bool) -> bool:
    """裁切只在「另存圖片」勾選且閒置時可以改，對應需求中的灰掉規則。"""
    return bool(save_checked) and not busy


def cli_figure_flags(saved_save: bool, saved_crop: bool,
                     arg_save: bool | None, arg_crop: bool | None) -> tuple[bool, bool]:
    """合併已存設定與命令列旗標（None 表示未給旗標，沿用已存設定）。

    明確給了 --crop-figures 卻沒有有效的圖片另存時直接拒絕，避免使用者以為裁切已生效。
    僅由已存設定帶入的裁切值則靜默忽略，與桌面灰掉的行為一致。
    """
    save = saved_save if arg_save is None else arg_save
    crop = saved_crop if arg_crop is None else arg_crop
    if arg_crop is True and not save:
        raise ValueError('--crop-figures 必須與 --save-images 一起使用；單獨使用沒有作用。')
    return save, crop
