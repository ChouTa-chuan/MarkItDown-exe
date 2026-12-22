# 大階段 C：base 乾淨機實機驗收（2026-12-22）

**範圍與狀態**：使用者在另一台 Windows 11 實機的新標準帳戶，用自建的候選 Y Setup 完成安裝、離線首次啟動、自我檢查、離線轉換、修復、移除與重開機後轉換。結果為「通過，附帶限制與觀察」。**本目錄只是證據，不關閉任何條目**：`base-clean-machine-manual` 要等使用者看過本證據並明確確認後才能改狀態（AGENTS.md「界線」）。這次與 F7e（Y 的實體 Windows 冒煙）合併成一次測試。

## 測的是什麼

- **候選**：Y ＝ `f411afaa50c3d5358b28c6ff6e5017cbd524e118`，版號 0.19.1。Setup 由使用者在自己的建置機用 `scripts/build_windows_base_setup.py` 自建（只建置、不安裝），未上傳、未簽章、未建立 Release。
- **Setup**：`MarkItDownBase-Setup-0.19.1-windows-x64.exe`，102,542,240 位元組，SHA-256 `38ed9e091bb08fe95c3b26714fd5c9a9b8cee4132135990546330c4872fed87d`，受管檔案 1773。自建位元組與 CI 不同是預期的。**不是 X′**（X′ 為 `545a82e1…2338`，沒有 F1～F6）。建置摘要節錄見 [build-only-summary-excerpt.json](build-only-summary-excerpt.json)：`build_complete: true`、無 error；略過 qt-sources-publish、cryptography-publish、windows-validation、qt-replacement、安裝／升級／復原流程（只有 CI 做，**不算通過**）。
- **與 main 的差異**：測試後 main 已前進到 F7c／F7d（`dccaafe`）。`git diff f411afa..dccaafe -- src vendor packaging pyproject.toml` 只有六個檔案：`packaging/embedded/{base,cpu}-windows.json`、`packaging/microsoft/{base,cpu}-windows.json`、`packaging/redistribution/obligations.json`（皆為登記與證據，不進安裝包），以及 `packaging/qt/6.12.0/thirdparty/catalog.json` 的 `source_commit` 一行（隨包位元組，K2 已知例外，STATUS 已記載）。所以本次 Setup 與 main 的隨包差異僅此一行；驗收仍綁定 Y。
- **機器**：實體機（技嘉 B550M 主機板），AMD Ryzen 5 3600X、RAM 63.9 GB、NVIDIA GeForce RTX 4070 SUPER（GPU 這輪不測）；Windows 11 家用版，組建 10.0.26300（**預覽組建，非公開版**，疑似 Insider）；Windows Defender 即時防護開啟；建置機與乾淨機組建號相同。
- **乾淨度**：`python` 只有 Microsoft Store 捷徑（算沒有）；`py`、`git`、`iscc`、Inno Setup、WSL 皆沒有（`wsl.exe` 為系統內建，狀態「未安裝」）。**有安裝 Visual C++ 2008～2022 執行階段（x86、x64，2015–2022 為 14.51.36231）**，所以**無法驗證 Setup 自帶執行階段、不靠系統 VC++**。本機另有 Codex 沙箱帳戶，屬開發工具痕跡但沒有 Python／Git。
- **帳戶**：新建的本機標準帳戶 `TEST`（不在管理員群組，PowerShell 非提升：`IsInRole(Administrator)` 為 False）。

## 結果

| 項目 | 結果 |
| --- | --- |
| Setup 雜湊與大小 | 與建置機相同 |
| SmartScreen／管理員提示 | 皆未出現 |
| 安裝 | 成功，1 分鐘內；`%LOCALAPPDATA%\Programs\MarkItDownBasePreview`，開始功能表有 `MarkItDown Base Preview` |
| 離線首次啟動 | 通過（見下方時間線）；介面為繁體中文；開啟 3 秒內；**無 cmd 視窗**（F1 在 Y 上實機確認）；關閉後無殘留程序（`Get-Process` 無輸出） |
| 自我檢查 | 結束碼 0、`complete: true`、`native_ocr_verified: true`，五項檢查通過（僅合成樣本、CPU）；報告 [01](base-selftest-clean-01.json)、[02](base-selftest-clean-02.json)；自我檢查期間無 cmd 視窗或對話框 |
| 4.2 原生 PDF | 通過；`01_native.md` 去掉原副檔名（F2） |
| 4.3～4.5 四語 OCR | 與 X′ 相同，見 [quality-comparison.json](quality-comparison.json) |
| 4.6 中文路徑 | 通過（輸入與輸出路徑皆含中文） |
| 4.7 重複輸出 | 通過：同檔連轉得 `名稱.md`、`名稱(1).md`、`名稱(2).md`，狀態「完成」，沒有 `FileExistsError` |
| 4.8 RAM 設定 | 通過：改手動預算與保留量後轉換成功，無逾時。本機 RAM 充足，**預算限制效果未驗證**（預算是排程用的軟性門檻，不是程式用量上限） |
| 4.9 圖片另存 | PDF 通過：918761.pdf 在精準與快速模式皆存出 18 張圖、連結 18 個；重複輸出時資料夾與連結一併改為 `名稱(1)_images`；掃描（OCR）頁精準模式不存整頁圖。**Word、PowerPoint、Excel 未測** |
| 4.10 版面裁切 | **快速模式通過**（兩個勾選＋918761.pdf：19 張＝18 內嵌＋1 裁切，註記「第 2 頁：已裁切 1 個向量圖表區域」）；**精準模式沒有裁切**（見下）；另存關閉時裁切框灰掉 |
| 修復 | 成功，設定與輸出保留 |
| 解除安裝 | 受管檔案與開始功能表移除，使用者設定與輸出保留；留下**空的** `MarkItDownBasePreview` 根資料夾（已知低優先） |
| 重開機後轉換 | 通過：重開機後保持斷網，正常開啟、轉換成功、無缺少元件訊息 |
| 對四項限制的確認 | 使用者 2026-12-22 回覆「有」：ONNX v4 繁中未達標、RAM 為軟性預算、GPU 未驗、簡中僅以公開範例驗證（記於 STATUS D 節） |

### 離線首次啟動的時間線（建置機與乾淨機本地時間，UTC+8）

由乾淨機的網路事件紀錄（`Microsoft-Windows-NetworkProfile/Operational` 10000 連線／10001 斷線）、檔案建立時間與報告時間推算：

| 時間 | 事件 |
| --- | --- |
| 16:46 | `TEST` 第一次登入 |
| 17:21 | 安裝完成（`Programs` 資料夾建立） |
| 17:24 | 斷網 |
| 19:23 | 連網 |
| 19:34:55 | 斷網 |
| 19:35:09 | 自我檢查報告 01 建立（斷網後 14 秒；為第一次記錄到的啟動） |
| 19:39:50～19:43:29 | 短暫連網 |
| 19:43:54 | 報告 02（斷網後 25 秒） |

**限制**：沒有程式啟動日誌可直接證明安裝後到 19:35 之間未啟動過程式；間接證據是 `%LOCALAPPDATA%` 下沒有程式自建的使用者資料夾，且 17:24 至 19:23 為斷網。報告 02 的首次嘗試（結束碼 2）是因報告 01 已存在而被程式拒絕（`Report already exists`），不是故障。

## 品質（與 X′ 比較）

字元錯誤率與 2026-12-15（X′）相同：繁中預設語言 10.0%（混合 6.7%）、英文 0%、日文（選 jpn）0%、韓文（選 kor）11.5%（混合 19.2%）。Y 這次沒有保留預設語言下的日、韓輸出，不重測，X′ 的預設語言結果仍為亂碼（71.2%、111.3%）。每份 1 頁合成樣本，粗略指標。

## 精準模式沒有裁切：為什麼

918761.pdf 唯一偵測到向量圖表的是第 2 頁；精準模式把第 2 頁判成 OCR 頁（輸出檔頭 `route: ocr`），而 F5a 的設計是 OCR 頁不做裁切；快速模式不做 OCR，第 2 頁當文字頁，所以能裁。此原因是由程式碼與輸出推斷，並在 Linux 以同一份 PDF 重現快速模式（19 張、已裁切 1）；**精準模式的裁切在 Windows 上沒有正面成功的案例**（需要「文字頁上有向量圖表」的 PDF）。裁切結果是真的圖表（化學反應式），但**範圍被截斷**（上方 OH 標示被切半、右側結構未完整入鏡），符合說明書「裁切可能不完整或誤判」。

## 使用者回饋與新觀察（未排程，不屬本次通過條件）

- 輸出資料夾預設不是來源資料夾（舊項再提）。
- 檔案清單不能用 Delete 鍵移除，也沒有右鍵選單。
- 預覽區不能手動清除、沒有紀錄可留存（程式在按「開始轉換」時會自動清空預覽）。
- 介面對「另存圖片不適用掃描（OCR）頁」沒有提示；精準模式對文字頁可存圖，對掃描頁不存。
- **快速模式轉掃描 PDF 時輸出是 0 位元組的空檔，狀態卻是「完成」，沒有警告**（02～05 四份皆如此）；快速模式勾另存圖片時，掃描頁會把整頁當圖存成 `img-0001.jpg`，與說明書「掃描頁不存整頁圖」（指精準模式 OCR 頁）容易混淆。
- 公開論文 PDF（918761）在精準與快速模式的輸出都缺少詞間空白（來源 PDF 文字層本身無空白），非本次範圍。

## 未做、未驗與限制

- 未測：Word／PowerPoint／Excel 圖片另存（4.9）、cpu 選配元件、GPU、Windows 10、第三方防毒、一般公開版 Windows 11（本機為預覽組建）、精準模式的裁切成功案例、RAM 不足逾時（本機 64 GB）。
- 這是**單一台**機器、單一標準帳戶；有 VC++ 執行階段；預覽組建。結果不能推論到其他機器。
- 安裝／升級／復原流程與 Qt 替換驗收只有 CI 做，本機建置略過。
- 結果表來自使用者貼回的文字與截圖；原始截圖、樣本、輸出與 Setup 不存入 repo，只存 [SHA-256](sample-and-output-hashes.json)。截圖含使用者的帳號與資料夾路徑，不保存。

## 不存入 repo 的東西

Setup、建置原檔與日誌、使用者的截圖、樣本 PDF 與轉換輸出（01～05 為 GPT 產生的合成檔；918761.pdf 為公開的開放存取論文）。
