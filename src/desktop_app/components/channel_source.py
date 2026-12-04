"""B3-7b1-3：依內建建置 profile 決定桌面與 CLI 的元件來源，是否啟用離線測試通道。

責任：
- 正式建置、原始碼執行與非 Windows 一律回傳 None，即沒有測試來源，與 B3-7b1-2 以前的行為相同。
- 只有 Windows 凍結應用程式、且內建 profile 明確宣告 cpu-test 時，才建立測試通道的 TrustedSource。

限制與設計原因：
- 測試政策模組以字串動態匯入，不寫成 import 陳述式。這樣 PyInstaller 的靜態分析在正式建置時
  不會收錄它；收錄與排除由 packaging/base.spec 的 excludes／hiddenimports 與
  scripts/check_test_channel_isolation.py 共同核對。
- 來源只來自凍結的內建 profile。環境變數、使用者設定與匯入的目錄都不能新增金鑰或 URL。
- 政策仍經 ManagedContext 傳給轉換子程序，spawn／pickle 路徑與原本相同。
"""
import importlib
import sys

from .management import ComponentManagement, TrustedSource

TEST_CHANNEL_MODULE = 'desktop_app.components.test_channel'
DECLARED_NONE = 'none'
DECLARED_CPU_TEST = 'cpu-test'


def declared_channel(profile):
    """讀取 profile 的 test_channel 欄位。沒有 profile 或舊 profile 沒有此欄位時視為 none；未知值拒絕。"""
    if profile is None:
        return DECLARED_NONE
    value = profile.get('test_channel', DECLARED_NONE)
    if value not in (DECLARED_NONE, DECLARED_CPU_TEST):
        raise ValueError('建置 profile 的測試通道宣告不合法。')
    return value


def _load_profile():
    from ..build_profile import load_profile
    return load_profile()


def default_source(*, frozen=None, platform=None, load=None):
    """回傳預設的可信來源：只有凍結的 Windows 應用程式且 profile 宣告 cpu-test 時才不是 None。

    frozen、platform、load 為測試用注入點；正式呼叫不傳參數。
    """
    frozen = bool(getattr(sys, 'frozen', False)) if frozen is None else frozen
    platform = sys.platform if platform is None else platform
    if not frozen or platform != 'win32':
        return None
    profile = (load or _load_profile)()
    if declared_channel(profile) != DECLARED_CPU_TEST:
        return None
    try:
        module = importlib.import_module(TEST_CHANNEL_MODULE)
    except ImportError as exc:
        # cpu-test 建置必須收錄測試模組；缺少時明確失敗，不退回成沒有測試來源的服務。
        raise RuntimeError('已宣告測試通道，但建置缺少測試政策模組。') from exc
    return TrustedSource(module.policy(), catalog_url=None)


def management_service(directory, *, settings=None):
    """桌面與 CLI 的預設元件服務工廠；與 ComponentManagement 相同的呼叫方式，只多帶入測試來源。"""
    return ComponentManagement(directory, source=default_source(), settings=settings)
