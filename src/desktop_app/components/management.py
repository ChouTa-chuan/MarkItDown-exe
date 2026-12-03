"""C08 桌面用服務：固定信任來源、背景操作、可重驗狀態與既有交易 API 的橋接。"""
from dataclasses import dataclass
from datetime import timezone
from importlib import metadata
import os
from pathlib import Path
import platform
import stat
import tempfile
import time
from threading import Event

from ..capabilities import HostContext, incompatibility
from ..component_workers.binding import CPUWorkerBinding
from ..component_workers import geos_replacement as geos
from ..core import Cancelled
from ..settings import Settings
from .archives import sync_directory
from .catalog import (CatalogError, CatalogExpiredError, CatalogNotYetValidError, CatalogRevokedError,
                      CatalogRollbackError, CatalogValidityError, CatalogVerifier, MAX_CATALOG_BYTES, TrustPolicy)
from .contracts import ComponentState, ComponentSpec, Version
from .downloads import DownloadService
from .lifecycle import ComponentManager
from .lifecycle_store import LifecycleError
from .locks import file_lock
from .network import OfflineOnlyError, fetch_catalog
from .registry import ComponentRegistry, RegistryError, _chain, _plain, verify_file

# 離線測試通道的目錄「不可被移回」的判定：這些不是損毀，只是目前不能授權使用的合法目錄。
# 其餘 CatalogError（簽章錯、解析失敗、schema、來源或容量不符）一律視為損毀，需明確重設。
NONDAMAGE_ERRORS = (CatalogExpiredError, CatalogRevokedError, CatalogRollbackError,
                    CatalogNotYetValidError, CatalogValidityError)
# 損毀訊息只在這裡定義，介面按鈕名稱與拒絕訊息共用同一詞彙。
CORRUPT_MESSAGE = '已保存的測試目錄損毀，已停止匯入與受管 OCR；請到元件管理執行「重設損毀的測試目錄」後重新匯入。'


@dataclass(frozen=True)
class CatalogStatus:
    """介面與診斷共用的唯讀目錄狀態（B3-7b1-3）。

    只含可公開顯示的欄位：狀態、可直接顯示的繁中說明、版次與到期時間（UTC）。
    版次與到期時間只在簽章已驗證後才提供，損毀或未驗證時為 None。
    不含路徑、金鑰、簽章原文；介面不得為了取得狀態而讀私有方法或解析訊息。
    state 取值：unavailable（此來源沒有離線測試通道）、absent、valid、expired、unusable、corrupt。
    """
    state: str
    message: str
    revision: int | None = None
    expires_at: str | None = None


def catalog_file_name(policy=None):
    """目錄檔名由政策導出：離線測試通道用獨立檔名，開發 fixture（非離線政策）維持原檔名。"""
    if policy is not None and policy.offline_only:
        return f'component-catalog-{policy.catalog_id}-v{policy.policy_version}.json'
    return 'component-catalog.json'


def _utc_text(moment):
    """到期時間轉成與目錄內容相同格式的 UTC 文字；沒有時間就回傳 None。"""
    if moment is None:
        return None
    return moment.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


@dataclass(frozen=True)
class TrustedSource:
    """只由可信應用程式／發行設定提供；使用者匯入的目錄不能新增金鑰或 URL。"""
    policy: TrustPolicy
    catalog_url: str | None = None

    def __post_init__(self):
        if not isinstance(self.policy, TrustPolicy):
            raise ValueError('目錄來源缺少可信政策。')
        if self.catalog_url is not None:
            self.policy.check_url(self.catalog_url)


@dataclass(frozen=True)
class ComponentRow:
    spec: ComponentSpec
    state: str
    reason: str
    owned: bool
    approved: bool
    compatible: bool
    active: bool
    previous: bool


@dataclass(frozen=True)
class ManagementResult:
    rows: tuple[ComponentRow, ...]
    state: str
    message: str
    document: str | None = None


def local_host():
    architecture = platform.machine().lower()
    architecture = {'amd64':'x86_64', 'aarch64':'arm64'}.get(architecture, architecture)
    return HostContext(platform.system().lower(), architecture,
                       Version.parse(metadata.version('markitdown-desktop')), Version.parse('1.0.0'))


class ComponentManagement:
    """每次操作重驗目錄；只讀列表不執行健康探針，也不把過去 ready 當成現在可用。"""
    def __init__(self, directory, *, source=None, settings=None, host=None, health_checks=None, opener=None):
        self.directory = Path(directory).absolute()
        self.source = source
        if source is not None and not isinstance(source, TrustedSource):
            raise ValueError('不接受未驗證的元件來源設定。')
        self.settings = settings or Settings()
        self.host = host or local_host()
        self.verifier = CatalogVerifier(source.policy) if source else None
        # 測試／可信程式可注入固定探針；目錄檔不能決定要執行的 Python／shell。
        self.health_checks = dict(health_checks or {})
        self.opener = opener
        # 目錄檔路徑由政策導出；離線測試通道的已見版次以這個保存檔為準。
        self.catalog_path = self.directory/catalog_file_name(source.policy if source else None)
        self._offline = bool(source is not None and source.policy.offline_only)
        self.registry_path = self.directory/'component-state'

    def _read_catalog_file(self, path):
        path = Path(path).absolute(); _chain(path); info = _plain(path)
        # 拒絕 FIFO／裝置，避免選入特殊檔後阻塞讀取與取消。
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_CATALOG_BYTES:
            raise CatalogError('目錄須為大小受限的一般檔案。')
        with path.open('rb') as source:
            raw = source.read(MAX_CATALOG_BYTES+1)
        if not 0 < len(raw) <= MAX_CATALOG_BYTES:
            raise CatalogError('目錄檔超過大小限制或為空。')
        return raw

    def conversion_context(self):
        """交給同一應用程式的 spawn 子程序；只攜帶固定公鑰政策，不攜帶回呼／私鑰。"""
        from ..component_workers.managed import ManagedContext
        return ManagedContext(str(self.directory), None if self.source is None else self.source.policy,
                              self.settings.geos_replacement_enabled)

    def _catalog(self):
        if self.verifier is None:
            raise CatalogError('正式選配元件目錄尚未提供；基本轉換與原模型管理仍可使用。')
        if not self.catalog_path.exists():
            raise CatalogError('請先匯入受信任簽章目錄，或明確更新目錄。')
        if self._offline:
            return self._offline_catalog()
        return self.verifier.load(self._read_catalog_file(self.catalog_path))

    def _offline_catalog(self):
        """離線測試通道讀取可授權使用的目錄；只有 valid 才回傳，其餘狀態都以明確的中文錯誤拒絕。"""
        status, catalog, error = self._saved_status()
        if status == 'valid':
            return catalog
        if status == 'corrupt':
            raise CatalogError(CORRUPT_MESSAGE)
        if status == 'expired':
            raise CatalogExpiredError('測試通道目錄已過期；已安裝元件仍可查看與移除，匯入新的簽章目錄後才能安裝或使用。')
        raise error

    def catalog_status(self):
        """唯讀取得離線測試通道的目錄狀態，供介面與診斷顯示。

        只讀保存檔、不寫檔、不授權任何操作。會同步記憶體中的已見版次，
        與 OCR 路徑相同，因此可在 management lock 外呼叫；原子替換保證讀到完整的舊檔或新檔。
        非離線來源直接回傳 unavailable，不讀磁碟。
        """
        if not self._offline:
            return CatalogStatus('unavailable', '此元件來源沒有離線測試通道狀態。')
        status, catalog, error = self._saved_status()
        if status == 'valid':
            return CatalogStatus('valid', '目錄有效，可授權安裝與使用。', catalog.revision, _utc_text(catalog.expires_at))
        if status == 'expired':
            return CatalogStatus('expired', '目錄已過期：已安裝元件仍可查看與移除；匯入新的簽章目錄後才能安裝或使用。',
                                 getattr(error, 'revision', None), _utc_text(getattr(error, 'expires_at', None)))
        if status == 'unusable':
            # 不可用的原因訊息由本模組的固定中文字串產生，不含本機路徑。
            return CatalogStatus('unusable', str(error))
        if status == 'corrupt':
            return CatalogStatus('corrupt', CORRUPT_MESSAGE)
        return CatalogStatus('absent', '尚未匯入簽章目錄；匯入後才能查看版次與到期日。')

    def _saved_status(self):
        """讀取離線測試通道的保存目錄，並同步已見版次。回傳 (狀態, 可用目錄或 None, 錯誤或 None)。

        狀態：absent 無檔；valid 可授權使用；expired 已過期，只設拒絕門檻；
        unusable 合法但目前不能使用（撤銷、低於下限、效期超過上限、尚未生效），也只設門檻；
        corrupt 損毀，阻擋匯入與受管 OCR，直到明確重設。

        高水位的唯一來源是保存檔：每次呼叫先退回政策下限，再依檔案重建，
        所以失敗的匯入或另一程序的寫入都不會讓記憶體殘留錯誤的版次。
        呼叫端必須在 management lock 之下（或為只讀的 OCR 路徑）使用；本身不寫檔。
        """
        self.verifier.reset_high_water()
        if not self.catalog_path.exists():
            return 'absent', None, CatalogError('請先匯入受信任簽章目錄，或明確更新目錄。')
        try:
            raw = self._read_catalog_file(self.catalog_path)
        except (OSError, ValueError, CatalogError, RegistryError) as exc:
            return 'corrupt', None, exc
        try:
            return 'valid', self.verifier.load(raw), None
        except CatalogError as exc:
            if not isinstance(exc, NONDAMAGE_ERRORS):
                return 'corrupt', None, exc
            status = 'expired' if isinstance(exc, CatalogExpiredError) else 'unusable'
            try:
                self.verifier.observe_saved(raw)
            except CatalogError as blocked:
                if not isinstance(blocked, NONDAMAGE_ERRORS):
                    return 'corrupt', None, blocked
            return status, None, exc

    def _reset_catalog(self, manager):
        """重設損毀的測試通道目錄。呼叫端已持有 management lock。

        只在保存檔確定損毀，且沒有未完成維護、也沒有 worker 讀取時執行：
        先以非阻塞排他鎖取得 lifecycle lock 與 worker guard，任一被佔用即拒絕（不強制解鎖）。
        壞檔改名移到隔離檔名保留位元組，不刪除；重設後高水位退回政策下限。
        """
        if not self._offline:
            raise ValueError('只有離線測試通道目錄需要重設。')
        if self._saved_status()[0] != 'corrupt':
            raise CatalogError('已保存的目錄未損毀，不需要重設。')
        with file_lock(manager.lock_path, exclusive=True):
            if manager.store.journals():
                raise LifecycleError('有未完成維護，請先恢復後再重設。')
            with file_lock(manager.worker_guard_path, exclusive=True):
                quarantine = self.catalog_path.with_name(
                    f'{self.catalog_path.name}.damaged-{time.strftime("%Y%m%dT%H%M%S")}-{time.time_ns()}')
                os.replace(self.catalog_path, quarantine)
                sync_directory(self.directory)
                self.verifier.reset_high_water()
        return '已隔離損毀的測試目錄；請重新匯入最新的簽章目錄。'

    def _save_catalog(self, catalog, check):
        check(); self.verifier.load(catalog)
        _chain(self.catalog_path)
        if self.catalog_path.exists(): _plain(self.catalog_path)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.directory, prefix='.catalog-', delete=False) as output:
                temporary = Path(output.name); output.write(catalog.envelope); output.flush(); os.fsync(output.fileno())
            check(); self.verifier.load(catalog)
            os.replace(temporary, self.catalog_path); sync_directory(self.directory)
        finally:
            if temporary is not None: temporary.unlink(missing_ok=True)

    def _services(self, cancel, check):
        registry = ComponentRegistry(self.registry_path)
        binding = CPUWorkerBinding(registry.directory/'.locks/worker-use.lock', self.settings.policy(),
                                   cpu_threads=self.settings.cpu_threads, cancel=cancel, data_directory=self.directory,
                                   geos_replacement_enabled=self.settings.geos_replacement_enabled)
        health = {'onnx.cpu.health':binding.health, **self.health_checks}
        manager = ComponentManager(registry, self.verifier, self.host, health, checkpoint=check)
        return registry, manager

    def _snapshot(self, registry, manager):
        # 不能在另一個 C06 交易搬移／提交的中間狀態產生可操作列表。
        with file_lock(manager.lock_path, exclusive=False):
            return self._snapshot_locked(registry, manager)

    def _snapshot_locked(self, registry, manager):
        approved = {}; note = ''
        try:
            approved = {spec.key:spec for spec in self._catalog().components}
        except (OSError, ValueError) as exc:
            note = str(exc)
        active = manager.store.active(); specs = dict(approved)
        # 目錄撤回／到期仍列出受管舊版本，允許安全移除，不授予執行或修復權。
        for key in manager.store.owned_keys():
            record = registry.get(*key)
            if record is not None: specs.setdefault(key, record.spec)
        rows = []
        for key, spec in sorted(specs.items(), key=lambda item:(item[0][0], item[1].version), reverse=True):
            record = registry.get(*key); owned = manager.store.owned(spec) is not None
            allowed = key in approved and approved[key] == spec
            reason = incompatibility(spec, self.host)
            state = record.state.value if record else 'missing'
            detail = record.reason if record else '尚未安裝。'
            if not allowed: state, detail = 'unapproved', note or '目前簽章目錄未核准此版本。'
            elif reason: state, detail = 'incompatible', reason
            elif record is not None and record.spec != spec: state, detail = 'corrupt', '登錄描述與目錄不符。'
            elif state == 'ready':
                state = 'unchecked'
                previous = ' 上次結果：' + detail if any(
                    label in detail for label in (geos.LABEL, geos.NOT_ENABLED)) else ''
                detail = '上次健康通過，使用前須重新驗證。' + previous
            current, previous = active.get(spec.component_id, (None, None))
            rows.append(ComponentRow(spec, state, detail, owned, allowed, reason is None,
                                     str(spec.version)==current, str(spec.version)==previous))
        return tuple(rows), note

    def _license(self, registry, manager, spec, check):
        with file_lock(manager.lock_path, exclusive=False):
            if manager.store.journals(): raise RuntimeError('有未完成維護，請先恢復。')
            manager._owned_spec(*spec.key)
            declared = next(item for item in spec.files if item.path==spec.license_path)
            path = registry.installation_path(spec)/spec.license_path
            verify_file(path, declared.size, declared.sha256, check)
            with path.open('rb') as source: raw = source.read(256*1024+1)
            truncated = len(raw)>256*1024
            return raw[:256*1024].decode('utf-8', errors='replace') + ('\n\n〔畫面僅顯示前 256 KiB，完整原文隨元件保存〕' if truncated else '')

    def run(self, operation, key=None, path=None, *, cancel=None, status=lambda message:None,
            progress=lambda received,total:None):
        """只在背景呼叫。相同資料根的視窗以核心鎖互斥；失敗後仍重讀真實登錄。"""
        cancel = cancel if cancel is not None else Event()
        def check():
            if cancel.is_set(): raise Cancelled('元件操作已取消；基本功能不受影響。')
        try:
            with file_lock(self.registry_path/'.locks/management.lock', exclusive=True):
                registry, manager = self._services(cancel, check)
                state, message, document = 'completed', '已更新本機狀態；未執行健康檢查。', None
                try:
                    check()
                    # 離線測試通道在服務層拒絕所有會走網路的操作；介面即使誤觸也不會發出請求。
                    if self._offline and operation in ('catalog_online','install','repair'):
                        raise OfflineOnlyError('此測試通道只允許離線匯入；線上目錄、下載安裝與下載修復已停用。')
                    if operation == 'refresh': pass
                    elif operation in ('catalog_file','catalog_online'):
                        if self._offline:
                            # 先依保存檔同步已見版次；損毀時阻擋匯入，直到明確重設。
                            if self._saved_status()[0] == 'corrupt':
                                raise CatalogError(CORRUPT_MESSAGE)
                        else:
                            if self.verifier is None: self._catalog()
                            # 同一服務先讀已保存目錄，保留 C05 的版次／同版摘要檢查。
                            if self.catalog_path.exists():
                                try: self._catalog()
                                except CatalogError: pass  # 到期不能阻擋明確取得新的有效目錄。
                        status('正在驗證簽章目錄…')
                        if operation=='catalog_file': catalog=self.verifier.load(self._read_catalog_file(path))
                        else:
                            if not self.source.catalog_url: raise CatalogError('此發行設定未提供線上目錄。')
                            catalog=fetch_catalog(self.source.catalog_url,self.verifier,opener=self.opener,checkpoint=check)
                        self._save_catalog(catalog,check); message='簽章目錄已驗證；尚未下載或安裝元件。'
                    elif operation == 'recover':
                        status('正在恢復未完成的維護…')
                        manager.recover()
                        message='維護恢復檢查完成。'
                    elif operation == 'reset_catalog':
                        # 只在明確的使用者操作下執行；一般匯入、過期或健康檢查失敗都不會自動重設。
                        message = self._reset_catalog(manager)
                    else:
                        if not isinstance(key, tuple) or len(key)!=2: raise ValueError('請先選擇元件版本。')
                        if operation in ('remove','license'):
                            spec=manager._owned_spec(*key)
                        else: spec=self._catalog().component(*key)
                        if operation in ('install','repair','offline'):
                            if incompatibility(spec,self.host): raise ValueError(incompatibility(spec,self.host))
                            if spec.health_check not in manager.health_checks: raise ValueError('此版本尚無可信健康探針，未下載。')
                            download=DownloadService(self.directory/'component-cache',self.verifier,registry,opener=self.opener)
                            status('正在取得並驗證元件包檔…')
                            if operation=='offline': cached=download.import_offline(self._catalog(),*key,path,cancel=cancel,checkpoint=check)
                            else: cached=download.download(self._catalog(),*key,cancel=cancel,checkpoint=check,progress=progress)
                            check(); status('正在交易安裝與健康檢查；大型元件可能需要較久…')
                            manager.install(self._catalog(),*key,cached.path,repair=operation=='repair',cancel=cancel)
                            message='元件已驗證並啟用；轉換會依目前 OCR 後端與版本選擇使用。'
                        elif operation=='health':
                            status('正在重驗檔案與健康…'); manager.check_health(self._catalog(),*key,cancel=cancel)
                            message='健康檢查通過；使用時仍會重新驗證。'
                            record = registry.get(*key)
                            if record is not None and any(
                                label in record.reason for label in (geos.LABEL, geos.NOT_ENABLED)
                            ):
                                message += ' ' + record.reason
                        elif operation=='activate':
                            manager.activate(self._catalog(),*key,cancel=cancel); message='所選版本已驗證並啟用。'
                        elif operation=='rollback':
                            manager.rollback(self._catalog(),spec.component_id,cancel=cancel); message='已驗證並回復前一版本。'
                        elif operation=='remove':
                            manager.remove(*key,cancel=cancel); message='所選受管版本已移除，其他資料保留。'
                        elif operation=='license':
                            document=self._license(registry,manager,spec,check); message='已驗證授權檔，以下顯示原文。'
                        else: raise ValueError('不支援的元件管理操作。')
                except Cancelled as exc: state, message='cancelled',str(exc)
                except Exception as exc: state, message='failed',f'{type(exc).__name__}: {exc}'
                try: rows, note=self._snapshot(registry,manager)
                except Exception as exc: rows, note=(),f'狀態讀取失敗：{type(exc).__name__}: {exc}'
                if operation=='refresh' and note: message=note
                if note and not rows and state=='completed' and operation!='refresh': message+=' '+note
                return ManagementResult(rows,state,message,document)
        except Exception as exc:
            return ManagementResult((),'failed',f'{type(exc).__name__}: {exc}')
