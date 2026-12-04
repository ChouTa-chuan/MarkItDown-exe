# C08：元件管理介面

程式 **0.6.0**、架構 **0.4**，2026-11-07（台北）。完成桌面的「選配元件管理」，新導入 **6/12（C01／C02／C05／C06／C07／C08）**，既有基線 **19/25**。驗收範圍為 Linux Qt 離屏與真正 frozen CPU 元件；Windows／GPU、正式發行來源與 C09／C10 仍待後續。

## 操作與狀態

從主視窗按「選配元件管理」。列表顯示元件名稱／版本、必要或選配、下載與解壓容量、授權、觀察狀態、目前啟用／前一版本；下方顯示來源、平台、能力、RAM／VRAM／磁碟估算及原因。

| 操作 | 行為與界限 |
| --- | --- |
| 重新讀取本機狀態 | 不連網、不執行健康推論；過去 ready 顯示「上次健康通過（使用前重驗）」 |
| 匯入簽章目錄 | 限大小受限的一般檔案，拒絕連結／FIFO；必須由應用程式固定信任根核准，不匯入使用者提供的金鑰 |
| 更新線上目錄 | 只按明確按鈕才連線到可信程式配置的固定 URL；沿用 C05 簽章、版次、到期與來源限制 |
| 下載並安裝 | C05 可恢復下載／快取 → SHA-256 → C06 staging、健康與交易啟用；不逐檔詢問 |
| 匯入包檔並安裝 | 只接受目前核准描述對應的 ZIP／archive，使用原有離線驗證與交易流程 |
| 重新檢查健康 | 重新驗檔及真實可信探針，保持 active 不變；取消須保留取消狀態 |
| 修復／啟用／回復 | 使用 C06 的所有權、鎖、相容性、反向依賴及真實健康檢查；不強制切換不相容版本 |
| 查看授權原文 | 在共享維護鎖下核對授權檔大小／SHA-256，再以純文字顯示前 256 KiB；完整原文隨包保存 |
| 移除 | 需一次確認；必要元件不提供移除，後端仍檢查依賴、未知／改動資料與使用中鎖 |
| 恢復未完成維護 | 明確呼叫既有交易恢復，不擅自刪除來源不明資料 |

到期或撤回的目錄不授予執行／安裝／修復權；仍列出已受管舊版本，以便查看經核對的授權或安全移除。相同版本目錄不同內容、已見版次倒退及未知來源仍由 C05 拒絕；此處沿用 C05 的目前程序版次記憶與有效快取重驗，未宣稱增加抗本機磁碟回滾的永久信任儲存。

**目前未發布正式元件目錄及發行金鑰。** 正式包與一般桌面的預設服務沒有信任來源，會清楚顯示「正式選配元件目錄尚未提供」，停用目錄匯入／更新與未核准安裝；正式包不內建測試通道的公鑰或政策，也不讓使用者輸入任意來源繞過驗證。唯一的例外是 `cpu-test` 測試版基本包，它內建測試通道的固定公鑰，目錄只能由下節的測試簽署流程產生（`.github/workflows/windows-cpu-test-catalog.yml`，只在 main 的手動執行簽署，見 [B3-7b2 證據](development-records/runs/b3-7b2-workflow-2026-12-04/README.md)）。既有基本轉換、OCR 設定及舊模型管理繼續使用。測試將短效的臨時信任政策注入相同程式路徑，私鑰只在記憶體，這不等於正式服務已上線。

### CPU 元件測試通道（B3-7b1-3）

測試版基本包以建置輸入 `MARKITDOWN_BASE_CHANNEL=cpu-test` 產生；未設定或空值為正式包，其他值建置失敗。正式包由 `packaging/base.spec` 排除 `desktop_app.components.test_channel`，測試版才收錄並要求該模組存在。建置 profile 的 `test_channel` 欄位記錄同一個值，`scripts/check_test_channel_isolation.py` 在驗收前核對凍結成品：正式包不得含測試模組或公鑰的原始 32 bytes、Base64 或 OpenSSH 形式；測試包必須含兩者，且 profile 與建置輸入一致。檢查只讀取原始碼文字，不匯入測試模組。

掃描範圍：真實的 PyInstaller 凍結包把 PYZ 放在主程式內嵌的 CArchive（PKG）中，磁碟上沒有獨立 `.pyz`。

- **主程式**：名稱由 build profile 的 `native_ocr_integrated` 決定（真為 `MarkItDownBase`，假為 `MarkItDownBaseCore`，與 `packaging/base.spec` 的 name 規則相同，測試會核對 spec 文字）。主程式必須存在、帶 PyInstaller cookie、且 CArchive 可解析，否則拒絕。
- **封存**：只有帶 PyInstaller cookie 的 PE／ELF 才以 `CArchiveReader` 打開；開不了（含損毀）即拒絕。PKG 內 typecode `z` 的 PYZ 逐一解出模組掃描（以產生器逐條進行），其他條目解出後掃描。
- **非封存的 exe**：沒有 cookie 的 `.exe` 或 ELF（例如隨包的 `tesseract.exe`）不是 PyInstaller 封存，只做位元組掃描；命中公鑰的任何形式仍視為洩漏。
- **獨立 `.pyz`、zip 成員與 loose 檔案**：照常掃描。
- **公鑰形式**：`openssh_line`、原始 32 bytes、以及 Base64（原始與 SSH wire blob）在前置 0／1／2 個位元組的三種分組偏移下，取頭尾不穩定字元之外的中段比對（`key_forms_found` 只報告形式名稱）。
- **失敗規則**：主程式缺失、無 cookie、無法解析，或封存與 PYZ 掃到 0 個，都拒絕；報告以 `carchive_files_scanned`、`pyz_archives_scanned` 等欄位標明範圍。

PyInstaller 由 `packaging/requirements-*.txt` 鎖定（6.22.3），檢查不新增依賴。**仍需 hosted Windows 驗證**：（1）以真實 Windows 建置成品執行檢查（主程式 `MarkItDownBase.exe` 的 CArchive 解析）；（2）Windows 包內非 PyInstaller 的 `.exe`（`tesseract.exe` 等）只做位元組掃描，實機包內的實際命中結果；（3）`run_windows_base_ci.py` 的 `test-channel-isolation` 步驟在 hosted Windows 上的結果；（4）PyInstaller 在 Windows PE 上的 cookie 位置與 `CArchiveReader` 的行為（目前只在 Linux ELF 驗證）。本機只以合成的 CArchive 與 Linux 上以 PyInstaller 6.22.3 實際凍結的樣本（審查者提供，未入庫）驗證。**限制**：本檢查防的是誤混入，不防刻意去除 cookie；壓縮在無 cookie 檔案內的內容無法掃描。其他防線是 `base.spec` 的 excludes（無通道時排除測試模組）與 `python-modules.json` 的模組名稱檢查。

**通道值流向（b2 接口）**：workflow 只需在 job 層設定環境變數 `MARKITDOWN_BASE_CHANNEL`（`''` 或 `cpu-test`，其他值失敗）。讀取者：`scripts/prepare_base_assets.py` 的 `main()` 透過 `base_channel.from_environment()` 取得通道，寫入 build-profile.json 的 `test_channel`；`packaging/base.spec` 於 PyInstaller 執行時以同一函式決定排除或收錄測試模組；`scripts/run_windows_base_ci.py` 的 `test-channel-isolation` 步驟以 `base_channel.from_environment()` 傳入 `--channel`（子程序繼承環境）；`scripts/base_test_build.py` 固定以 `expected='none'` 核對（測試建置為正式包）。

- **誰會啟用**：只有 Windows 凍結應用程式、且 profile 宣告 `cpu-test`，桌面與 CLI 的預設來源才會是固定的測試政策（`components/channel_source.py`）。原始碼執行與正式包都沒有測試來源。環境變數、設定檔與匯入的目錄都不能新增金鑰或 URL。
- **介面**：對話框上方顯示「CPU 元件測試通道」、目錄狀態、版次與到期時間。「下載並安裝」、「修復此版本」、「更新線上目錄」停用；「匯入簽章目錄」、「匯入包檔並安裝」、「移除此版本」與授權查看維持可用。
- **重設損毀的測試目錄**：只在目錄狀態為「已損毀」時可用，並以警告確認；取消時不會有任何檔案變動。確認後損毀檔移到隔離檔名，防回滾下限降回基本包內建值，之後需重新匯入最新簽章目錄。
- **狀態來源**：`ComponentManagement.catalog_status()` 回傳 `unavailable`、`absent`、`valid`、`expired`、`unusable`、`corrupt` 與可顯示的說明。版次與到期時間只在簽章已驗證後提供，介面與診斷都只用這個公開物件，不解析訊息。
- **診斷**：`diagnostics` 的 `test_channel` 欄位只列宣告、通道 ID、金鑰 ID、政策版次、最低版次、公鑰指紋 `SHA256:…`、狀態、版次與到期時間，不列路徑、私鑰或簽章內容。
- **已知限制**：`unusable` 的「尚未生效」與「被撤銷金鑰簽署」目錄不設拒絕門檻（版次不記入已見版次），因為防時鐘竄改不在本機保存的範圍內。效期超過目前上限的舊目錄仍會設定門檻，只是不能授權使用。三者都不授權安裝、修復或新的 OCR 租約。

## 模組責任與背景流程

| 模組 | 責任 |
| --- | --- |
| `component_dialog.py` | 元件列表、明細、動作與取消、進度、純文字授權及關閉保護 |
| `ManagementThread` | QThread 背景呼叫服務；狀態／結果回 Qt 主執行緒，下載進度最多約每 0.1 秒一次，避免事件佇列堆積 |
| `components/management.py` | 固定 `TrustedSource`、有界目錄快取、主機版本、動作調度、狀態摘要與錯誤隔離 |
| `components/lifecycle.py` | 新增 `check_health()`，用共享維護鎖重驗指定版本，保持 active 不變 |
| `component_workers/binding.py` | 將原生 worker 取消傳回 `Cancelled`，避免能力解析把取消誤記為不健康 |
| `desktop.py` | 主視窗入口、目前資源設定、批次時停用管理入口、父視窗關閉保護 |
| `packaging/desktop.spec` | 帶入專案 metadata，讓打包後可取得實際主程式版本；本輪未重建主程式或 Windows 安裝包 |

檔案、網路、雜湊與原生健康檢查都在背景。每個操作使用自己的取消事件，同一資料根以核心管理鎖互斥；實際元件維護仍由 C06／C07 的租約／guard 保護。列表在共享維護鎖下讀取，失敗／取消後重新讀真實登錄，不以樂觀 UI 宣告成功。

操作中停用重複動作並保留取消。Esc、關閉管理視窗或父視窗都先要求取消，等待背景程序與交易收尾，沒有使用 `QThread.terminate()`。單次網路讀取仍受既有 10 秒等待界限；RAM 為軟性預算，原生呼叫透過 C07 取消／逾時邊界處理。

按鈕是使用者對當次操作的明確要求，不改寫設定 v6 的偏好、OCR 後端或自動下載欄位。元件啟用不會改變現有文件的 OCR 選擇；程式 0.8.0 已由 [C10](managed-conversion.md)接上精準 PDF，須明確選擇受管 CPU 後端；原生／空白頁不要求 OCR 元件。C08 不建立帳號、外掛商店、常駐服務或顯卡驅動安裝功能。

## 驗收

- 新增 **23 項**服務／Qt 測試，使用真實 Ed25519、ZIP、SQLite、核心鎖與 UI。涵蓋目錄／特殊檔拒絕、原檔保留、明確下載與快取、維護、健康不切 active、目錄到期／撤回、必要元件／使用中保護、純文字授權、取消、主視窗設定及基本文字轉換隔離。HTTP 與合成健康故障 fixture 明確分開，非 Windows／GPU 或 OCR 品質證據。
- C08 **152/152**：新 23 項＋C05–C07 的 115 項＋既有桌面／說明 14 項，0 跳過。
- 全專案 **367 項：366 通過、1 既有 ONNX 繁體品質預期失敗、0 跳過**。
- 額外真正 Qt＋frozen CPU 視窗驗收 **9/9**：匯入短效簽章目錄、實際包安裝、安裝期間 UI heartbeat、真實 CPU 健康、原始授權、原生健康取消與程序退出、取消後重新健康成功、確認移除及基本文字轉換。PATH 留空，控制程序不 import ONNX／RapidOCR；只代入選檔／確認結果，未替換交易、模型、IPC 或原生推論。沿用 C07 同一個 SHA-256 的開發 ZIP，沒有重建或發布元件。
- 最終及初始失敗日誌、新視窗與進度畫面、舊紀錄完整性及 SHA-256 見[本輪紀錄](development-records/runs/c08-2026-11-07/README.md)。沒有新增依賴或修改原鎖定／授權原文。

重跑服務／Qt 回歸（完整環境沿用原鎖定依賴與固定模型）：

```bash
python -m pip install --no-deps --no-build-isolation .
QT_QPA_PLATFORM=offscreen python scripts/check_component_acceptance.py --check C08 --report /tmp/c08-acceptance.json
QT_QPA_PLATFORM=offscreen python scripts/check_component_ui_acceptance.py --package-directory /tmp/c07-package --output /tmp/c08-ui
TESSDATA_PREFIX=<verified model directory> QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```

原生元件先按 [C07 重建說明](component-workers.md)準備；實際安裝與健康可能需數十秒。這些是 Linux 自動化證據，不是 Windows 真人操作驗收。下一段為 C09 首次啟動與基本引擎設定；C03／C04 Windows 原生／profile、C10 自動路由與 C11／C12 實機門檻保持未完成。
