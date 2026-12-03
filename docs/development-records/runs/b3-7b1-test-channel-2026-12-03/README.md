# B3-7b1 CPU 測試通道：信任政策、驗證器與服務層限制

2026-12-03（台北）。依 [B3-7 設計](../b3-7-cpu-channel-design-2026-11-24/README.md)，分支 `claude/b3-7b1-impl`，基底 `main` `b3c3c04`。B3-7b1-1 已提交為 `2e6bffc`（進度頁 `5c902f4`）。**B3-7b1-2 未提交、未推送、未建 Release 或 tag、未觸發任何 workflow。** 本目錄只記錄摘要；原始日誌留在 scratchpad，不入 repo。

## B3-7b1-1：信任政策與驗證器（`2e6bffc`）

- **`components/test_channel.py`（新增）**：固定 OpenSSH 公鑰（`load_ssh_public_key` 讀入、確認為 Ed25519、導出 32 bytes）、可公開顯示的指紋函式、`catalog_id`、`key_id`、版次下限 1、效期上限 30 天、允許來源 `https://example.invalid`、`offline_only=True`。只含公開資料。
- **`TrustPolicy`**：新增 `max_validity_seconds`（預設 `None`）與 `offline_only`（預設 `False`），`__reduce__` 同步帶上，型別驗證。
- **`CatalogVerifier`**：效期上限檢查；新增 `observe_saved`，與 `load` 共用 `_verify`，允許已過期目錄只設拒絕門檻。
- 指紋 `SHA256:WvmpCMIoCohrXB4McVTQaZfh2ePsAGEa64cbXqH761E` 已獨立核對。

## B3-7b1-2：服務層離線限制與已見版次

### 做了什麼

- **`components/network.py`**：新增 `OfflineOnlyError` 與 `require_online(policy)`。`fetch_catalog` 在建立請求前檢查；`opener_for` 在離線政策下回傳會拒絕的 opener（服務物件仍可建立，離線匯入需要它；實際請求一律被擋）。
- **`components/downloads.py`**：`DownloadService.download` 在任何檔案、鎖或 opener 呼叫之前檢查離線政策，注入的 opener 也不例外。`import_offline`、包檔 SHA-256、C06 staging 與健康探針未改。
- **`components/catalog.py`**：新增 `CatalogExpiredError`、`CatalogRevokedError`、`CatalogRollbackError`、`CatalogNotYetValidError`、`CatalogValidityError`，都是 `CatalogError` 的子類別，既有 `assertRaises(CatalogError)` 行為不變。新增 `reset_high_water()`。`observe_saved` 不套用效期上限（見下方設計決定 3）。
- **`components/management.py`**：
  - 目錄檔名由政策導出：離線測試通道為 `component-catalog-markitdown-cpu-test-v1.json`，開發 fixture 仍為 `component-catalog.json`（`catalog_file_name`）。
  - 離線通道的 `run()` 在操作開頭拒絕 `catalog_online`、`install`、`repair`，未發出任何請求。
  - `catalog_file` 匯入前先依保存檔同步已見版次；保存檔損毀時阻擋匯入。
  - 新增 `_saved_status`、`_offline_catalog`、`_reset_catalog` 與 `reset_catalog` 操作。
  - 開發 fixture 的 `catalog_file` 路徑保留原本的 `try _catalog() except CatalogError: pass`。
- **`component_workers/managed.py`**：未修改。`ManagedOCRSession` 透過 `ComponentManagement._catalog()` 取目錄，因此自動套用同一套狀態與阻擋；OCR 路徑不呼叫任何網路入口（已 grep 確認，網路入口只在 `management.run` 內）。

### 設計決定

1. **已見版次的唯一來源是保存檔。** `_saved_status` 每次先 `reset_high_water()` 退回政策下限，再依檔案重建。因此失敗的匯入、取消或另一程序的寫入都不會留下錯誤的記憶體高水位；重啟後的新實例也由檔案決定。
2. **狀態分類**（`_saved_status` 的回傳值）：

   | 狀態 | 條件 | 授權安裝／修復／OCR 租約 | 設門檻 | 阻擋匯入 | 可重設 |
   | --- | --- | --- | --- | --- | --- |
   | absent | 無保存檔 | 否 | 否 | 否 | 否 |
   | valid | 通過全部檢查 | 是 | 是 | 否 | 否 |
   | expired | 只因已過期無法通過 | 否 | 是（只設門檻） | 否 | 否 |
   | unusable | 撤銷、低於下限、效期超過上限、尚未生效 | 否 | 可能（能通過 observe 者） | 否 | 否 |
   | corrupt | 其他任何 `CatalogError`：簽章錯、未知 key_id、解析失敗、schema、政策通道或版本不符、來源或容量不符 | 否 | 否 | **是** | **是** |

   損毀的判定是「不屬於五個子類別」，而不是靠訊息字串。
3. **效期調降後的舊目錄不視為損毀。** 政策上限下調後，舊保存檔可能超過新上限。`observe_saved` 不套用效期上限（只設門檻），因此已見版次不會因此遺失；`load`（授權）仍拒絕，狀態為 `unusable`，不阻擋匯入。這是對 b1-1 的行為調整：b1-1 的 `observe_saved` 會拒絕超過上限的目錄，現在只拒絕不可信的內容。時鐘誤差規則不變：`observe_saved` 仍拒絕發行時間超過 5 分鐘的目錄。
4. **過期目錄只設門檻，不授權。** 過期後可以匯入較高版次；離線安裝、修復與 OCR 租約都被拒絕；授權查看與安全移除仍可用。
5. **損毀處理與重設。**
   - 損毀時阻擋匯入與受管 OCR，直到明確執行 `reset_catalog`。一般匯入、過期與健康檢查失敗都不會自動重設。
   - 重設只在保存檔確定為 `corrupt` 時執行，且依序：
     - 在 management lock（由 `run` 持有）之下；
     - 以非阻塞排他鎖取得 lifecycle lock，有 OCR 租約或其他程序維護即拒絕；
     - 有未完成維護日誌即拒絕；
     - 以非阻塞排他鎖取得 worker guard（`worker-use.lock`），有 worker 讀取即拒絕。
   - 通過後壞檔改名為 `component-catalog-…json.damaged-<時間>-<奈秒>` 保留位元組，不刪除，也不動已安裝內容、登錄與受管檔案。
   - 重設後保存檔不存在，高水位回到政策的 `minimum_revision`。
6. **鎖與順序。**
   - 所有管理操作在 `management.lock`（排他）下執行。
   - 寫入順序：`_saved_status` 同步高水位 → 新目錄完整重驗 → 寫暫存檔並 fsync → `os.replace` 原子替換 → 同步目錄。
   - 取消或失敗都在替換前發生，因此保存檔不變；高水位不另存，所以不需要回滾記憶體。
   - `ManagedOCRSession` 不持 management lock，只讀保存檔；原子替換保證它讀到舊檔或新檔之一的完整內容。它的 `_catalog()` 同樣做同步，但只在記憶體中操作，不寫檔。
   - 既有的鎖語意（lifecycle lock 的共享租約、worker 的共享 guard、`ComponentBusy` 不強制解鎖）未改。
7. **離線防線三層**：`run()` 入口拒絕；`download()`、`fetch_catalog()`、`opener_for()` 在請求前拒絕。突變 M1 同時移除 `run()` 入口與 `network.py` 的兩處檢查，測試失敗；但沒有逐層單獨移除，因此不能證明每一層各自獨立有效（見突變結果）。
8. **開發 fixture 不變。** 非離線政策走原路徑，過期目錄仍不設門檻（`test_development_fixture_expired_catalog_keeps_previous_behavior` 釘住此行為）。

### 新增測試

- `tests/test_component_test_channel.py`：B3-7b1-1 的 22 項，加上 B3-7b1-2 的 6 項（時鐘誤差的 5 分鐘邊界、`observe_saved` 與 `load` 的邊界一致、`observe_saved` 的版次倒退、各拒絕原因的子類別、超過上限的目錄只設門檻）。
- `tests/test_component_channel_service.py`（新增，14 項）：
  - 檔名導出；重啟後低版次被拒；過期保存檔設門檻且不授權，授權查看與移除仍可用；跨程序同版次不同內容被拒、同內容允許。
  - 損毀阻擋匯入與 OCR 租約直到重設；重設後下限回到 `minimum_revision`；未損毀時重設被拒；有 worker 租約、lifecycle 共享鎖或維護日誌時重設被拒。
  - 取消與替換失敗保留保存檔，同一實例重試不被殘留高水位擋住。
  - 離線通道拒絕線上目錄、安裝與修復，且注入的 opener 未被呼叫。
  - `download`、`fetch_catalog`、`opener_for` 在注入 opener 時也不發出請求。
  - 受管 OCR 的 `_start` 在離線通道、目錄有效時只停在租約前，沒有任何 `urllib` 開啟呼叫。
  - 離線匯入、授權查看、過期後移除可用、過期後安裝被拒。
  - 開發 fixture 的既有行為。

限制：spawn 子程序的路徑未另外啟動子程序實測；以 `ManagedOCRSession._start`（與子程序使用同一段程式）在父程序驗證，並以 grep 確認 OCR 路徑不呼叫網路入口。

## 驗證結果

| 項目 | 結果 |
| --- | --- |
| B3-7b1-1 起點（`5c902f4`，b1-1 最終回歸，同一程式樹） | mixed：run 1023、passed 1022、預期失敗 1、accepted；isolated：63 模組、run 1023、accepted |
| B3-7b1-2 相關模組（提交前，scratchpad venv 的 Python） | `test_component_test_channel`、`test_component_channel_service`、`test_components`、`test_component_downloads`、`test_component_management`、`test_component_lifecycle`、`test_managed_conversion`、`test_component_migration`、`test_component_workers`、`test_cpython_components`、`test_embedded_components` 共 324 項，OK。系統 Python 缺相依套件時會出現匯入錯誤，不列為結果 |
| **最終 mixed（提交前工作樹，EXPECTED_TESTS 1043）** | run 1043、passed 1042、預期失敗 1、failures 0、errors 0、skipped 0、accepted |
| **最終 isolated** | 64 模組、run 1043、passed 1042、預期失敗 1、全部退出碼 0、accepted |
| `test_history_index` | 文件重建後通過 |

預期失敗為既有的 `test_onnx_ocr.OnnxIntegrationTests.test_traditional_chinese_quality_known_gap`，不是品質通過。

## 突變驗證

每組突變只做指定替換，跑 `test_component_test_channel`、`test_component_channel_service`、`test_component_management`、`test_component_downloads`，結束後還原並核對位元組相同。

| 突變 | 內容 | 結果 |
| --- | --- | --- |
| M1 | 拿掉 `run()` 入口、`require_online`、`opener_for` 三層離線防線 | 失敗 2 項（注入 opener 的不呼叫測試、離線拒絕測試） |
| M2 | 損毀的保存檔改判為 `unusable`（不阻擋） | 失敗 3 項（損毀阻擋、重設拒絕、重設下限） |
| M3 | 重設改取 worker guard 的共享鎖 | 失敗 1 項（worker 租約拒絕重設） |
| M4 | 時鐘誤差歸零（5 分鐘改 0） | 錯誤 2 項（5 分鐘邊界測試） |
| M5 | 重設不檢查維護日誌 | 失敗 1 項（維護日誌拒絕重設） |

M1 的失敗項來自 `network`（注入 opener 的測試）與 `management`（離線安裝／修復的測試）兩層；`downloads.py` 的入口檢查沒有被任何突變單獨移除，其覆蓋僅來自 `test_injected_opener_is_never_called_by_download_fetch_or_opener_paths` 的直接呼叫，未另行突變驗證。

## 限制與未做的事

- 沒有 Windows 或 hosted Windows 驗證；`offline_only` 的接線到桌面、CLI、診斷屬 b1-3。
- 保存檔仍可被本機使用者刪除或回滾，這在設計中已列為限制；本機紀錄無法防止刻意竄改。
- 仍在提交前的工作樹上驗證；提交後 `source_commit` 由協調者更新。
- 沒有列出任何私鑰、secret 或使用者文件。
