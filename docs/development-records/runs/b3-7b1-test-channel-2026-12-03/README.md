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

## B3-7b1-3：入口接線、對話框、診斷與打包隔離（基底 `b71256a`）

### 做了什麼

- **入口接線**：`desktop.py` 的 `manage_components` 與 `start`、`cli.py` 的受管 CPU 分支，統一改用 `components/channel_source.management_service`。正式路徑不靜態匯入 `test_channel`（以測試掃描 `src/` 原始碼確認）；`component_service_factory` 注入點保留。
- **測試通道來源**：`channel_source.default_source()` 只在「凍結執行 + Windows + 建置設定宣告 `cpu-test`」三者同時成立時，以 `importlib.import_module` 動態載入 `test_channel`，並回傳 `TrustedSource(module.policy(), catalog_url=None)`。環境變數與設定檔無法加入金鑰或網址。
- **元件對話框**（`component_dialog.py`）：
  - 測試通道模式顯示「CPU 元件測試通道」標籤，含目錄狀態、版次、到期與說明訊息。
  - 停用「下載並安裝」「修復此版本」「更新線上目錄」。
  - 新增「重設損毀的測試目錄」，僅在狀態為 `corrupt` 時啟用；按下後以警告對話框確認（預設「否」），說明重設會降低回滾保護、版次下限回到內建最小值。
  - 保留「匯入目錄」「匯入套件並安裝」「移除」。
  - 目錄狀態由 `ManagementThread` 在背景執行緒讀取（`channel` 訊號於 `result` 之後發出），主執行緒不讀磁碟。
- **公開狀態 API**：`ComponentManagement.catalog_status()` 回傳 `CatalogStatus(state, message, revision, expires_at)`，state 為 `unavailable`、`absent`、`valid`、`expired`、`unusable`、`corrupt`。`corrupt` 的訊息為 `CORRUPT_MESSAGE`（指示使用者到元件管理執行「重設損毀的測試目錄」）。過期目錄的版次與到期時間只在簽章與版本檢查通過後，由 `CatalogExpiredError` 攜帶，`observe_saved` 的回傳行為不變。
- **診斷**（`diagnostics.py`）：只輸出公開欄位，包含 `catalog_id`、`key_id`、`policy_version`、`minimum_revision`、SHA256 指紋、狀態、版次與到期時間。不輸出私鑰、簽章、本機路徑。`--component-dir` 只用於查詢狀態。
- **建置設定**：`build-profile.json` 新增選填欄位 `test_channel`（`none` 或 `cpu-test`，缺省視為 `none`），`build_profile.load_profile` 驗證其值。
- **打包隔離**：
  - `scripts/base_channel.py`（標準庫）：讀取 `MARKITDOWN_BASE_CHANNEL`，只接受空字串（`none`）或 `cpu-test`，其他值拋出 `ValueError`。`excluded_modules()` 在 `none` 時排除 `desktop_app.components.test_channel`。
  - `packaging/base.spec`：`none` 排除測試模組；`cpu-test` 要求測試模組檔案存在並加入 hiddenimports；建置設定的 `test_channel` 必須與輸入一致。
  - `scripts/prepare_base_assets.py` 把通道寫入 `build-profile.json`。
  - `scripts/check_test_channel_isolation.py`（新）：掃描建置成品（PYZ TOC 與原始位元組、zip 成員、loose 檔案、`python-modules.json`），檢查公開金鑰的 32 位元組原始值、base64 字串與 OpenSSH 公鑰行。正式包不得出現測試模組或金鑰；`cpu-test` 必須同時有模組與金鑰；建置設定必須與輸入一致。金鑰由原始碼文字以正規表示式取得，不匯入模組。PYZ 讀取失敗一律視為不通過（fail closed）。報告只含相對路徑。
  - 接線：`scripts/run_windows_base_ci.py` 於 `build_verified` 之後、`windows-validation` 之前執行隔離檢查；`scripts/base_test_build.py` 的 `collect()` 以 `expected='none'` 執行檢查。兩者都沒有新增公開報告檔（`REPORT_NAMES` 白名單不變）。
- **規則**：不觸發任何 workflow，不改 B1b 公開流程、`PUBLIC_UPLOAD_ENABLED`、b17d51 參考。`redistribution_gates.py` 未修改。

### 審查項目處理（b1-2 複查）

1. **離線防線測試**：改為斷言精確訊息 `OfflineOnlyError: 此測試通道只允許離線匯入；線上目錄、下載安裝與下載修復已停用。`，並 patch `management.fetch_catalog` 與 `DownloadService.download`，確認兩者未被呼叫。
2. **同一實例替換失敗後的 rev2 匯入**：新增 `test_failed_replace_leaves_no_residual_high_water_on_same_instance`。
3. **公開 `catalog_status()`**：見上。`CatalogStatusTests` 7 項。
4. **不可用的未生效與已撤銷情形**：`observe_saved` 對「尚未生效」與「已撤銷」的目錄不設門檻。超過效期上限但仍有效的情形會設門檻，但不授權安裝。此規則已寫入本節與 `docs/component-management.md`。
5. **with 陳述式格式**：新增與修改的測試中，冒號後接續的 with 陳述式已改為分行。

### 新增與修改的測試

- `tests/test_channel_wiring.py`（新，20 項）：輸入值解析、`channel_source` 的條件與設定欺騙、pickle、正式路徑無靜態匯入（正規表示式掃描）、`base.spec` 文字檢查、CI 步驟順序、`base_test_build` 檢查接線、`desktop`／`cli` 使用 `management_service`。
- `tests/test_test_channel_isolation.py`（新，21 項）：以 `ZlibArchiveWriter` 合成 PYZ，涵蓋 zip、loose 檔案、只在 manifest 出現的模組、profile 一致性、損毀 PYZ、CLI 報告不含絕對路徑、既有報告拒絕覆寫、從環境變數取得預設通道。含合成反例。
- `tests/test_component_channel_dialog.py`（新，6 項，Qt offscreen）：通道標籤與網路動作停用、正式對話框無通道控制項、重設只在 `corrupt` 時啟用、取消不改檔案也不建立新工作、確認後隔離並重新啟用匯入、`expired` 時阻擋安裝與重設。
- `tests/test_channel_diagnostics.py`（新，6 項）：正式包只宣告 none、cpu-test 只輸出公開欄位、指紋等於 `SHA256:WvmpCMIoCohrXB4McVTQaZfh2ePsAGEa64cbXqH761E`、狀態來自服務、輸出不含路徑／金鑰／簽章、未知宣告被拒絕。
- `tests/test_component_test_channel.py`：新增 `ObserveSavedStateTests` 3 項（撤銷、未生效不設門檻；超上限設門檻但不授權）。現 31 項。
- `tests/test_component_channel_service.py`：新增 `test_failed_replace_leaves_no_residual_high_water_on_same_instance` 與 `CatalogStatusTests` 7 項；離線防線測試改為精確訊息。現 22 項。
- `tests/test_build_profile.py`：新增 `test_test_channel_declaration_is_optional_and_validated`。
- `tests/test_base_test_build.py`：collect 成功測試 patch `isolation_check.check_bundle`，因合成成品沒有建置設定。
- `EXPECTED_TESTS`：1043 → 1108（`.github/workflows/linux-regression.yml`）。

### 驗證結果

| 項目 | 結果 |
| --- | --- |
| **最終 mixed（工作樹，基底 `b71256a`，EXPECTED_TESTS 1108）** | run 1108、passed 1107、預期失敗 1（`test_onnx_ocr.OnnxIntegrationTests.test_traditional_chinese_quality_known_gap`）、failures 0、errors 0、skipped 0、accepted |
| **最終 isolated** | 68 模組、run 1108、passed 1107、預期失敗 1、全部退出碼 0、accepted |
| 本階段直接相關模組 | 含 `test_channel_wiring`、`test_test_channel_isolation`、`test_component_channel_dialog`、`test_channel_diagnostics`、`test_base_test_build`、`test_build_profile` 在內的模組皆通過（併入上列 mixed 與 isolated） |

預期失敗為既有的 ONNX 繁體品質缺口，不是品質通過。

### 突變驗證

每組突變只做指定替換，跑相關模組，結束後還原並核對位元組相同（`restored_identical`）。

| 突變 | 內容 | 結果 |
| --- | --- | --- |
| M1 | 隔離檢查忽略金鑰命中（`key_present = bool(hits)` 改為 `False`） | 失敗 5 項 |
| M2 | 工廠無條件建立測試來源 | 失敗 2 項 |
| M3 | 對話框在非 `corrupt` 狀態也啟用重設 | 失敗 7 項 |
| M4 | 建置設定的 `test_channel` 宣告不檢查 | 失敗 2 項 |

### 限制與未做的事

- 未在 Windows 或 hosted Windows 驗證；本機未執行 PyInstaller 建置，隔離檢查以合成 PYZ 測試。
- 未實機啟動 `spawn` 子程序；子程序路徑沿用父程序已驗證的 `ManagedOCRSession._start`。
- 未修改 `redistribution_gates.py`，因此 gates 未新增「產品層級測試通道」檢查。
- 未修改 `verify_runtime`；執行期不檢查通道宣告。
- 未觸發 CI workflow、未建立 Release、tag 或發行。
- 未提交、未推送；`source_commit` 先寫基底 `b71256a`，提交後由協調者更新。
- 沒有列出任何私鑰、secret 或使用者文件。

## B3-7b1-4：隔離檢查改掃內嵌 CArchive（查驗必須修正，基底 `9870cf7`）

查驗者用 PyInstaller 6.22.3 實際凍結小包（含一個內含公鑰行的模組）發現：真實凍結包沒有獨立 `.pyz` 檔，PYZ 嵌在可執行檔的 CArchive（PKG）內，原始位元組搜尋看不到公鑰（PYZ 條目經 zlib 壓縮）。b1-3 的檢查只掃磁碟上的 `*.pyz`，因此對真實 cpu-test 包會誤判為「缺少公鑰」，對正式包的「公鑰不得出現」規則也形同無效。測試當時是以 `ZlibArchiveWriter` 寫獨立 `PYZ-00.pyz` 放進 `_internal`，與真實佈局不同，所以沒有被發現。

### 修正方式

- **CArchive 掃描**（`scripts/check_test_channel_isolation.py`）：
  - 凡是 `.exe`，或帶 MZ／ELF 標頭且含 PyInstaller cookie 的檔案，都以 `PyInstaller.archive.readers.CArchiveReader` 打開。
  - PKG 中 typecode 為 `z` 的條目以 `open_embedded_archive` 開啟為 PYZ，再逐一解出模組（`extract(name, raw=True)`）掃描模組名稱、公鑰原始 32 bytes、Base64、OpenSSH 行。
  - PKG 的其他條目用 `extract(name)` 解出後同樣掃描。
  - 獨立 `*.pyz`、zip 成員與 loose 檔案的串流掃描保留。
- **失敗規則（fail closed）**：
  - `.exe` 不是可解析的 CArchive，拒絕。
  - 內嵌 PYZ 或 PKG 條目無法解出，拒絕。
  - PyInstaller 無法匯入，拒絕。
  - 掃到 0 個 CArchive，或 0 個 PYZ（含獨立與內嵌），拒絕。
  - `check_bundle` 在掃描失敗時仍回傳報告（已掃描的計數保留），不讓例外穿過 CLI 或建置流程。
- **報告欄位**：`schema_version` 升為 2，新增 `pyz_archives_scanned`、`pyz_modules_scanned`、`carchive_files_scanned`、`carchive_entries_scanned`、`loose_files_scanned`。`evidence` 只含相對路徑（例如 `a3!PYZ.pyz!pkg.keymod`）。
- **PyInstaller 在 CI 的可用性**：`packaging/requirements-linux.txt` 與 `requirements-windows.txt` 都鎖定 `pyinstaller==6.22.3`，`linux-regression.yml` 以 `--require-hashes` 安裝該檔；Windows 基本包建置也會安裝。檢查腳本沿用同一套 reader，**沒有新增依賴，未修改鎖檔**。
- **真實樣本**：審查者提供的凍結樣本以 `--channel cpu-test` 執行後，公鑰在 `PYZ.pyz!pkg.keymod` 中被找到（`key_present=true`）；缺少測試模組名稱是樣本本身的特性，不是檢查錯誤。以 `--channel none` 執行則因 profile 宣告不符與公鑰存在而拒絕。
- **對話框（reviewer 建議 b）**：`ManagementThread.run` 把 `catalog_status()` 包在 try 中；失敗時發出狀態訊息，`channel` 送出 `None`，對話框顯示「無法讀取目錄狀態」且不啟用重設；`QThread.finished` 仍會正常發出。
- **診斷（reviewer 建議 a）**：`diagnostics.channel_report_section` 改用 `channel_source.TEST_CHANNEL_MODULE` 常數動態匯入，不再以字面量寫在 diagnostics 內（仍依賴 `packaging/base.spec` 的 excludes 排除）。
- **workflow 設定**（reviewer 建議 c）：b2 會在 job 層設定 `MARKITDOWN_BASE_CHANNEL=cpu-test`，本階段未處理。

### 測試與突變

- `tests/test_test_channel_isolation.py`：改為以 `CArchiveWriter` 寫出 `MZ`／ELF 標頭加 PKG 的合成可執行檔（PKG 內含 typecode `z` 的 PYZ），共 34 項（原 21 項）。涵蓋：
  - 正式包含測試模組名稱、Base64、OpenSSH、原始 32 bytes 於內嵌 PYZ 或 PKG 普通條目時被拒。
  - 無副檔名的 ELF 可執行檔仍被掃描。
  - cpu-test 缺模組或缺公鑰被拒。
  - 內嵌 PYZ 損毀被拒。
  - `.exe` 不是 CArchive、或 CArchive cookie 被破壞被拒。
  - 0 個 PYZ、0 個 CArchive 被拒。
  - 獨立 `.pyz` 仍被掃描。
  - cookie 常數與 PyInstaller 的 `_COOKIE_MAGIC_PATTERN` 相等。
  - `_readers` 失敗時封閉式拒絕。
- `tests/test_component_channel_dialog.py`：新增 `test_failed_background_status_read_shows_message_and_keeps_dialog_usable`（+1 項）。
- **不加入 PyInstaller 整合測試**：CI 雖有 PyInstaller，但每次建置會拖慢 linux-regression 並依賴 bootloader 行為；依查驗者指示，真實凍結驗證記為需 hosted Windows 驗證。
- `EXPECTED_TESTS`：1108 → 1122（`.github/workflows/linux-regression.yml`）。

突變（最終程式，每組只做一處替換，跑 `test_test_channel_isolation`、`test_component_channel_dialog`、`test_channel_wiring`、`test_channel_diagnostics`、`test_component_channel_service`，結束後還原並核對位元組相同）：

| 突變 | 內容 | 結果 |
| --- | --- | --- |
| M1 | 隔離檢查忽略金鑰命中（`key_present = False`） | 失敗 11 項 |
| M2 | 工廠無條件建立測試來源 | 失敗 2 項 |
| M3 | 對話框非 `corrupt` 也可重設 | 失敗 8 項 |
| M4 | profile 宣告不與建置輸入比對 | 失敗 2 項 |
| M5（新） | 略過 CArchive 掃描（`if False:`） | 失敗 13 項 |
| M6（新） | 內嵌 PYZ 解析失敗時略過而不拒絕（`continue`） | 失敗 1 項 |
| M7（新） | 掃描範圍為零（0 個 CArchive）不拒絕 | 失敗 1 項 |

`restored_identical`：三個被突變的檔案均與快照位元組相同。

### 回歸

| 項目 | 結果 |
| --- | --- |
| 混合（工作樹，基底 `9870cf7`，EXPECTED_TESTS 1122） | run 1122、passed 1121、預期失敗 1（`test_onnx_ocr.OnnxIntegrationTests.test_traditional_chinese_quality_known_gap`）、failures 0、errors 0、skipped 0、accepted |
| 逐模組隔離 | 68 模組、run 1122、passed 1121、預期失敗 1、全部子程序退出碼 0、accepted |

預期失敗為既有的 ONNX 繁體品質缺口，不是品質通過。

### 仍需 hosted Windows 驗證

- 以真實 Windows 建置成品（`MarkItDownBase.exe`，PyInstaller 6.22.3）執行 `check_test_channel_isolation.py`，確認 MZ 標頭與 CArchive 解析。
- `windows-validation` 與 `run_windows_base_ci.py` 的 `test-channel-isolation` 步驟在 hosted Windows 上的實際結果。
- cpu-test 建置的真實包：公鑰與模組出現於內嵌 PYZ，正式包沒有。
- 本機沒有 Windows；spawn 子程序未另行啟動實測，沿用既有結論。
- gates、`verify_runtime` 未修改。

## B3-7b1-5：主程式規則、非封存 exe、Base64 偏移與 PYZ 逐模組失敗（查驗必須修正 M1'，基底 `029e665c7632406ae6f0a89d354b080fc712eaaa`）

查驗者指出：`is_carchive_candidate` 對所有 `.exe` 一律視為封存，但基本包的 `tesseract.exe`（`prepare_bundled_ocr.py` 收入 `desktop_app/data/native/bin/`）不是 PyInstaller 封存；開不了即拒絕，真實 Windows 包會失敗。b1-4 的測試把這行為當預期，所以沒被發現。

### 修正規則

- **cookie 判斷**：只有「帶 PyInstaller cookie」的 `.exe` 或 PE／ELF 才以 `CArchiveReader` 打開，開失敗（含損毀）即拒絕。沒有 cookie 的 `.exe` 或 ELF（例如 `tesseract.exe`）不是封存，只做 loose 位元組掃描；公鑰的 bytes、Base64、OpenSSH 字串命中仍視為洩漏。
- **主程式規則**：主程式名稱由 build profile 的 `native_ocr_integrated` 決定，與 `packaging/base.spec` 的 `name = 'MarkItDownBase' if profile['native_ocr_integrated'] else 'MarkItDownBaseCore'` 相同（`main_executable_name`；測試核對 spec 文字，spec 本身未改）。主程式必須存在、帶 cookie、可解析，否則拒絕（訊息：`主程式缺失：…`、`主程式不是 PyInstaller 封存（沒有 cookie）：…`、`可執行封存無法解析：…`）。報告新增 `main_executable`。
- **保留的規則**：`carchive_files_scanned == 0` 與 `pyz_archives_scanned == 0` 仍拒絕。
- **(a) PYZ 模組失敗**：`_pyz_items` 逐一解出模組；任何模組資料無法解出即丟出 `PYZ 模組無法解出：…`，不靜默略過。
- **(b) 記憶體**：PYZ 模組改為產生器逐條掃描，不一次把整個 PYZ 放進記憶體。
- **(c) Base64 偏移**：選擇「實作」而非改為範圍限制。公鑰的原始 32 bytes 與 SSH wire blob 各以前置 0／1／2 個位元組產生 Base64 中段（去掉頭尾不穩定字元）；報告的 `key_forms_found` 只列形式名稱（`raw_key_base64`、`blob_base64`）。測試以 offset 0–2（前後各 0–2 個位元組的組合）逐一嵌入，皆被命中。理由：成本低（三組字串），且嵌入位置由外層 Base64 的分組決定，無法保證在 0 偏移。
- **(d)**：progress.json 與 manifest 的 `source_commit`／`base_commit` 使用 40 字元完整 hash。
- **(f) 通道值流向**：`scripts/base_channel.py` 的 `ENV_NAME = 'MARKITDOWN_BASE_CHANNEL'` 是唯一的讀取點，經 `from_environment()` 取得：
  - `scripts/prepare_base_assets.py` 的 `main()` 以 `channel=base_channel.from_environment()` 傳入 `prepare()`，寫入 build-profile.json 的 `test_channel`（所以 reviewer 搜不到字面量 `BASE_CHANNEL`，它是透過 `base_channel` 模組讀取）。
  - `packaging/base.spec` 第 24 行於 PyInstaller 執行時以同一函式決定排除或收錄測試模組。
  - `scripts/run_windows_base_ci.py` 的 `test-channel-isolation` 步驟以 `--channel base_channel.from_environment()` 傳入（子程序繼承環境）。
  - `scripts/base_test_build.py` 固定以 `expected='none'` 核對（測試建置為正式包）。
  - **b2 接口**：workflow 只需在 job 層設定 `MARKITDOWN_BASE_CHANNEL`（`''` 或 `cpu-test`，其他值建置失敗）；上述四個步驟讀取它，不需要其他參數。

### 測試與突變

- `tests/test_test_channel_isolation.py`：34 → 45 項（+11）。新增：
  - `MainExecutableTests`：spec 文字核對、Core 主程式、主程式缺失、主程式 cookie 欄位損壞（長度欄位超出檔案，PyInstaller 拒絕）。
  - `NonArchiveExecutableTests`：帶非封存 `tesseract.exe` 的正式包與 cpu-test 包被接受；非封存 exe 內含公鑰的 OpenSSH／Base64／原始 bytes 形式被拒；非封存 exe 不會被 `open_carchive` 開啟。
  - `PyzModuleFailureTests`：PYZ 目錄正常、某模組資料區損毀 → 拒絕。
  - `KeyAlignmentTests`：Base64 公鑰在偏移 0–2 的組合下皆被命中。
  - `test_exe_without_carchive_is_rejected` 改為 `test_main_exe_that_is_not_archive_is_rejected`（主程式不是封存才拒絕）。
  - `test_elf_executable_without_suffix_is_scanned` 改為非主程式的 ELF 封存（`helper-bin`）仍被掃描。
- `EXPECTED_TESTS`：1122 → 1133。

突變（每組只改一處，跑 `test_test_channel_isolation`，結束後還原並核對位元組相同）：

| 突變 | 內容 | 結果 |
| --- | --- | --- |
| M8 | 非封存 exe 一律視為封存（`return True`） | 失敗 6 項 |
| M9 | 略過主程式檢查 | 失敗 3 項 |
| M6 | PYZ 模組解出失敗時 `return` 而非拒絕 | 失敗 1 項 |
| M10 | 公鑰 Base64 只比對第一個偏移 | 失敗 13 項（第三次複查實測；coder 原記 7 項） |

`restored_identical`：True。

### 回歸

| 項目 | 結果 |
| --- | --- |
| 混合（工作樹，基底 `029e665`，EXPECTED_TESTS 1133） | run 1133、passed 1132、預期失敗 1（`test_onnx_ocr.OnnxIntegrationTests.test_traditional_chinese_quality_known_gap`）、failures 0、errors 0、skipped 0、accepted |
| 逐模組隔離 | 68 模組、run 1133、passed 1132、預期失敗 1、全部子程序退出碼 0、accepted |

預期失敗為既有的 ONNX 繁體品質缺口，不是品質通過。

### 仍需 hosted Windows 驗證

- 真實 Windows 建置成品的主程式 `MarkItDownBase.exe`（PyInstaller 6.22.3）的 CArchive 解析。
- Windows 包內非 PyInstaller 的 `.exe`（`tesseract.exe` 等）只做位元組掃描，實機包內的實際命中結果。
- `run_windows_base_ci.py` 的 `test-channel-isolation` 步驟在 hosted Windows 上的結果。
- cpu-test 真實包：公鑰與模組出現於內嵌 PYZ；正式包沒有。
- 本機沒有 Windows；spawn 子程序未另行實測。gates、`verify_runtime` 未修改。
