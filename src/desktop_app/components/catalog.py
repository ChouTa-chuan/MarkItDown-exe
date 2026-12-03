"""驗證受信任 Ed25519 目錄；信任根由應用程式提供，網路資料不能新增金鑰。"""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import base64
import hashlib
import json
from types import MappingProxyType
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .contracts import ComponentSpec, ContractError, Signature, _name

MAX_CATALOG_BYTES = 1024 * 1024


class CatalogError(ValueError):
    """目錄來源、簽章、時間或契約未通過，不得提供給下載／執行服務。"""


# 下列子類別讓呼叫端能分辨「目錄本身是否損毀」與「目錄合法但目前不能使用」。
# 沒有列出的 CatalogError（簽章錯、解析失敗、schema、來源或容量不符）一律視為損毀。
class CatalogExpiredError(CatalogError):
    """目錄已過期；只能用來設定拒絕門檻，不能授權安裝、修復或新的 worker 租約。

    簽章與版次檢查已通過後才會丟出，因此可附上版次與到期時間供介面顯示；
    這些欄位只用於顯示，不影響任何授權判斷。
    """
    def __init__(self, message, *, revision=None, expires_at=None):
        super().__init__(message)
        self.revision = revision
        self.expires_at = expires_at


class CatalogRevokedError(CatalogError):
    """目錄由已撤銷的金鑰簽署。"""


class CatalogRollbackError(CatalogError):
    """版次低於政策下限、低於已見版次，或同版次內容不同。"""


class CatalogNotYetValidError(CatalogError):
    """發行時間超過時鐘誤差容許值，仍在未來。"""


class CatalogValidityError(CatalogError):
    """有效期間超過信任政策的上限。"""


def canonical_json(value):
    """簽署格式固定為 UTF-8／排序鍵／無空白；拒絕非 JSON 浮點常數。"""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CatalogError('目錄包含重複 JSON 欄位。')
        result[key] = value
    return result


def source_origin(url):
    if not isinstance(url, str) or len(url) > 4096 or any(char.isspace() or ord(char) < 32 for char in url):
        raise CatalogError('元件來源 URL 無效。')
    try:
        parsed = urlsplit(url)
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or parsed.fragment or parsed.port not in (None, 443)):
            raise CatalogError('元件來源須為不含帳密的 HTTPS 預設連接埠。')
        return 'https://' + parsed.hostname.lower()
    except ValueError as exc:
        raise CatalogError('元件來源 URL 無效。') from exc


@dataclass(frozen=True)
class TrustPolicy:
    """應用程式固定信任根及來源；輪替由新版政策加入金鑰，撤銷立即優先。"""
    policy_version: int
    catalog_id: str
    minimum_revision: int
    keys: object
    revoked_keys: frozenset[str]
    allowed_origins: tuple[str, ...]
    max_download_bytes: int = 4 * 1024**3
    max_unpacked_bytes: int = 64 * 1024**3
    # 目錄 expires_at 減 issued_at 的上限（秒）；None 表示不額外限制，舊政策維持原行為。
    max_validity_seconds: int | None = None
    # 只允許離線匯入的通道。本欄位只宣告政策；網路入口的拒絕由後續的服務層接線負責。
    offline_only: bool = False

    def __post_init__(self):
        _name(self.catalog_id)
        if (type(self.policy_version) is not int or self.policy_version < 1 or
                type(self.minimum_revision) is not int or self.minimum_revision < 1):
            raise CatalogError('信任政策版本無效。')
        keys = dict(self.keys)
        if not 0 < len(keys) <= 16 or not isinstance(self.revoked_keys, frozenset):
            raise CatalogError('信任金鑰清單無效。')
        for key_id, value in keys.items():
            _name(key_id)
            if not isinstance(value, bytes) or len(value) != 32:
                raise CatalogError('Ed25519 公鑰須為 32 bytes。')
        for key_id in self.revoked_keys:
            _name(key_id)
        if (not isinstance(self.allowed_origins, tuple) or not 0 < len(self.allowed_origins) <= 16
                or any(source_origin(value) != value or urlsplit(value).path for value in self.allowed_origins)):
            raise CatalogError('來源白名單須為固定 HTTPS origin。')
        for value in (self.max_download_bytes, self.max_unpacked_bytes):
            if type(value) is not int or not 0 < value <= 2**40:
                raise CatalogError('信任政策容量上限無效。')
        if self.max_validity_seconds is not None and (
                type(self.max_validity_seconds) is not int or not 0 < self.max_validity_seconds <= 2**31):
            raise CatalogError('信任政策目錄效期上限無效。')
        if type(self.offline_only) is not bool:
            raise CatalogError('信任政策離線旗標無效。')
        object.__setattr__(self, 'keys', MappingProxyType(keys))

    def check_url(self, url):
        if source_origin(url) not in self.allowed_origins:
            raise CatalogError('來源或重新導向不在應用程式核准的 HTTPS 白名單。')

    def __reduce__(self):
        """僅供可信本機 spawn 傳遞公鑰政策；重建時仍執行完整契約驗證。"""
        return (type(self),(self.policy_version,self.catalog_id,self.minimum_revision,dict(self.keys),
                self.revoked_keys,self.allowed_origins,self.max_download_bytes,self.max_unpacked_bytes,
                self.max_validity_seconds,self.offline_only))


def _time(value):
    if not isinstance(value, str) or len(value) != 20 or not value.endswith('Z'):
        raise CatalogError('目錄時間須為 UTC YYYY-MM-DDTHH:MM:SSZ。')
    try:
        return datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise CatalogError('目錄時間無效。') from exc


@dataclass(frozen=True)
class VerifiedCatalog:
    catalog_id: str
    revision: int
    digest: str
    components: tuple[ComponentSpec, ...]
    envelope: bytes
    # 已驗證目錄的到期時間（UTC），只供介面顯示。
    expires_at: datetime | None = None

    def component(self, component_id, version):
        matches = [item for item in self.components if item.key == (component_id, str(version))]
        if not matches:
            raise CatalogError('可信目錄內沒有指定的元件版本。')
        return matches[0]


class CatalogVerifier:
    def __init__(self, policy, clock=lambda: datetime.now(timezone.utc)):
        self.policy = policy
        self.clock = clock
        self._highest_revision = policy.minimum_revision
        self._highest_payload_hash = None

    def reset_high_water(self):
        """把已見版次退回政策下限。只由呼叫端在持有服務層鎖時使用；本身不讀寫檔案。"""
        self._highest_revision = self.policy.minimum_revision
        self._highest_payload_hash = None

    def load(self, envelope):
        """每次重新驗證；不信任呼叫端自行建立的 VerifiedCatalog 物件。

        只有通過全部檢查、且在有效期間內的目錄，才會更新已見版次並回傳可授權安裝的物件。
        """
        return self._verify(envelope, accept_expired=False)

    def observe_saved(self, envelope):
        """用已保存的目錄設定拒絕門檻（重啟後仍防回滾）。

        與 load 使用同一套簽章、通道、政策版本、撤銷與內容驗證，唯一差別是允許已過期的目錄。
        成功時只更新已見的最高版次與其 canonical payload 的 SHA-256，不回傳任何可授權安裝或執行的物件；
        已過期的目錄因此不能用來安裝、修復或啟動 worker。
        """
        self._verify(envelope, accept_expired=True)
        return None

    def _verify(self, envelope, *, accept_expired):
        """load 與 observe_saved 共用的驗證流程。

        accept_expired 只放寬「已過期」這一項判斷；其餘（含尚未生效的時鐘誤差）兩者相同。
        任何一步失敗都不會改變已見版次，只有全部通過才提交新的高水位。
        """
        if isinstance(envelope, VerifiedCatalog):
            envelope = envelope.envelope
        if not isinstance(envelope, bytes) or not 0 < len(envelope) <= MAX_CATALOG_BYTES:
            raise CatalogError('目錄超過大小限制或格式無效。')
        try:
            raw = json.loads(envelope, object_pairs_hook=unique_object)
            if not isinstance(raw, dict) or set(raw) != {'payload', 'signature'}:
                raise CatalogError('目錄封套欄位無效。')
            signature = Signature(**raw['signature'])
            if signature.key_id in self.policy.revoked_keys:
                raise CatalogRevokedError('目錄簽章金鑰已撤銷。')
            if signature.key_id not in self.policy.keys:
                raise CatalogError('目錄簽章金鑰未受信任。')
            payload = raw['payload']
            public = Ed25519PublicKey.from_public_bytes(self.policy.keys[signature.key_id])
            public.verify(base64.b64decode(signature.value, validate=True), canonical_json(payload))
            if not isinstance(payload, dict) or set(payload) != {
                    'schema_version', 'catalog_id', 'revision', 'trust_policy_version', 'issued_at', 'expires_at', 'components'}:
                raise CatalogError('目錄 payload 欄位無效。')
            if (type(payload['schema_version']) is not int or payload['schema_version'] != 1
                    or payload['catalog_id'] != self.policy.catalog_id
                    or type(payload['trust_policy_version']) is not int
                    or payload['trust_policy_version'] != self.policy.policy_version):
                raise CatalogError('目錄 schema、識別或信任政策版本不符。')
            revision = payload['revision']
            if type(revision) is not int:
                raise CatalogError('目錄版次無效。')
            if revision < self.policy.minimum_revision:
                raise CatalogRollbackError('拒絕低於最低版本（信任政策下限）的目錄。')
            if revision < self._highest_revision:
                raise CatalogRollbackError('拒絕低於最低版本或本次已見版本的目錄。')
            issued, expires = _time(payload['issued_at']), _time(payload['expires_at'])
            # 效期上限只約束「授權安裝」的目錄；已保存目錄只設門檻時不套用，
            # 否則政策調降上限後，舊目錄會被誤當損毀而遺失已見版次。
            if (not accept_expired and self.policy.max_validity_seconds is not None
                    and (expires - issued).total_seconds() > self.policy.max_validity_seconds):
                raise CatalogValidityError('目錄有效期超過信任政策上限。')
            now = self.clock()
            if now.tzinfo is None or not issued < expires:
                raise CatalogError('目錄有效期間無效。')
            if issued > now + timedelta(minutes=5):
                raise CatalogNotYetValidError('目錄尚未生效（發行時間超過時鐘誤差容許值）。')
            if not accept_expired and expires <= now:
                raise CatalogExpiredError('目錄已過期。', revision=revision, expires_at=expires)
            items = payload['components']
            if not isinstance(items, list) or not 0 < len(items) <= 256:
                raise CatalogError('元件目錄數量無效。')
            specs = tuple(ComponentSpec.from_dict(item) for item in items)
            if len({item.key for item in specs}) != len(specs):
                raise CatalogError('目錄含重複元件版本。')
            for spec in specs:
                self.policy.check_url(spec.source_url)
                if spec.download_bytes > self.policy.max_download_bytes or spec.unpacked_bytes > self.policy.max_unpacked_bytes:
                    raise CatalogError('元件容量超過信任政策上限。')
            payload_hash = hashlib.sha256(canonical_json(payload)).hexdigest()
            if revision == self._highest_revision and self._highest_payload_hash not in (None, payload_hash):
                raise CatalogRollbackError('相同目錄版本不能替換成不同內容。')
            self._highest_revision = revision
            self._highest_payload_hash = payload_hash
            if accept_expired:
                return None
            return VerifiedCatalog(payload['catalog_id'], revision, hashlib.sha256(envelope).hexdigest(), specs, envelope,
                                   expires_at=expires)
        except CatalogError:
            raise
        except (ValueError, TypeError, KeyError, RecursionError, InvalidSignature) as exc:
            raise CatalogError('目錄簽章或內容驗證失敗。') from exc
