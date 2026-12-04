"""CPU 元件「測試通道」的固定信任政策（B3-7b1）。

責任：把測試通道的公開金鑰、目錄識別、版次下限、效期上限與離線旗標集中在一處，
讓之後的匯入路徑共用同一份政策，不由目錄、環境變數或使用者設定注入金鑰。
限制：
- 本模組只含公開資料。私鑰由使用者在本機建立並存為 CI secret，不得寫進 repo。
- 公鑰由 repo 審閱後固定到基本包；指紋只供人工核對與測試，不參與驗簽。
- 本階段只宣告 offline_only 旗標，網路入口的拒絕由後續的服務層接線負責。
"""
import base64
import hashlib

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_ssh_public_key

from .catalog import TrustPolicy

# OpenSSH 公鑰兩段文字（省略註解）。只保存公開資料。
PUBLIC_KEY_OPENSSH = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDbRlUf5alq4FS3N7SbdiaNoIJkdUy4GPP7wqn+X/DJW'
# 人工核對用的 OpenSSH 格式指紋：SSH wire-format 公鑰 blob 的 SHA-256，Base64 去掉補位。
PUBLIC_KEY_FINGERPRINT = 'SHA256:WvmpCMIoCohrXB4McVTQaZfh2ePsAGEa64cbXqH761E'
KEY_ID = 'cpu-test-2026-01'
CATALOG_ID = 'markitdown-cpu-test'
POLICY_VERSION = 1
MINIMUM_REVISION = 1
# 測試通道目錄最長效期 30 天，與簽署端的上限一致。
MAX_VALIDITY_SECONDS = 30 * 24 * 60 * 60
# 測試通道只允許保留網域作為描述來源；真正的下載入口由後續階段另行拒絕。
ALLOWED_ORIGIN = 'https://example.invalid'


def _ssh_ed25519_line_parts(line):
    """拆出 OpenSSH 公鑰的演算法名稱與 Base64 blob；格式不符即拒絕。"""
    parts = line.split()
    if len(parts) < 2 or parts[0] != 'ssh-ed25519':
        raise ValueError('測試通道公鑰須為 ssh-ed25519 格式。')
    return parts[0], base64.b64decode(parts[1], validate=True)


def public_key_bytes():
    """讀入固定的 OpenSSH 公鑰，確認為 Ed25519 後導出原始 32 bytes。"""
    key = load_ssh_public_key(PUBLIC_KEY_OPENSSH.encode('ascii'))
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('測試通道公鑰不是 Ed25519。')
    return key.public_bytes(Encoding.Raw, PublicFormat.Raw)


def public_fingerprint(line=PUBLIC_KEY_OPENSSH):
    """回傳與 `ssh-keygen -lf` 相同格式的 SHA-256 指紋，可公開顯示。"""
    _, blob = _ssh_ed25519_line_parts(line)
    digest = base64.b64encode(hashlib.sha256(blob).digest()).decode('ascii').rstrip('=')
    return 'SHA256:' + digest


def policy():
    """回傳固定的測試通道信任政策。每次呼叫都建立新物件，但內容固定。"""
    return TrustPolicy(
        policy_version=POLICY_VERSION,
        catalog_id=CATALOG_ID,
        minimum_revision=MINIMUM_REVISION,
        keys={KEY_ID: public_key_bytes()},
        revoked_keys=frozenset(),
        allowed_origins=(ALLOWED_ORIGIN,),
        max_validity_seconds=MAX_VALIDITY_SECONDS,
        offline_only=True,
    )
