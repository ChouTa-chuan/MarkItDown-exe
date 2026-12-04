"""基本包的測試通道建置輸入（B3-7b1-3）。

責任：把環境變數 MARKITDOWN_BASE_CHANNEL 解析成唯一合法的值，並對應到 build profile 的 test_channel 欄位。
- 未設定或空字串：正式基本包，profile 記為 none，測試政策模組必須被排除。
- cpu-test：測試版基本包，profile 記為 cpu-test，測試政策模組必須收錄。
- 其他任何值直接失敗，不退回成正式建置，避免拼錯的輸入悄悄產生錯誤的包。
只用標準庫，因為 packaging/base.spec 與 prepare_base_assets.py 都要匯入它。
"""
import os

ENV_NAME = 'MARKITDOWN_BASE_CHANNEL'
CHANNELS = {'': 'none', 'cpu-test': 'cpu-test'}
TEST_MODULE = 'desktop_app.components.test_channel'
TEST_MODULE_PATH = 'src/desktop_app/components/test_channel.py'


def parse(value):
    """把環境變數的原始字串轉成 profile 的值；只接受 '' 與 'cpu-test'，其餘丟出 ValueError。"""
    if value is None:
        value = ''
    if not isinstance(value, str) or value not in CHANNELS:
        raise ValueError(f'{ENV_NAME} 只接受空值或 cpu-test，收到的值不合法。')
    return CHANNELS[value]


def from_environment(environ=None):
    """讀取建置輸入；未設定時為正式建置。"""
    environ = os.environ if environ is None else environ
    return parse(environ.get(ENV_NAME))


def excluded_modules(channel):
    """正式建置要從 PyInstaller 排除的測試模組；測試版建置不排除。"""
    return () if channel == 'cpu-test' else (TEST_MODULE,)
