# 乾淨機測試手冊（base，另一台電腦）

2026-12-16 整理。對象：使用者另一台「娛樂用電腦」，當作 base 的乾淨機測試。這份手冊可單獨拿去用，不必再讀 repo。上位文件是 [clean-machine-acceptance.md](clean-machine-acceptance.md)（說明為什麼要做、要收回什麼）。

**範圍**：只測 base（基本包）。cpu 選配元件目前沒有簽署的目錄，無法測，這次不做。
**重要**：日常機的冒煙測試**不算**乾淨機驗收（那台有 Python、Git、VS Build Tools、WSL）。這次測的結果，才能拿去申請關閉 `base-clean-machine-manual`。

---

## 0. 要先準備的東西

| 項目 | 說明 |
| --- | --- |
| Setup 檔 | `MarkItDownBase-Setup-0.19.1-windows-x64.exe`（在日常機 `D:\TOOL\TEST\out-base2\setup\OUTPUT\`）。大小應為 **102,476,166 bytes**，SHA-256 應為 **`545a82e10e779c15d68ea6bbc624a5da28ad1614cd838dc6492a093c453e2338`** |
| 搬運方式 | 建議用隨身碟。若用雲端，只放你自己的私人空間、不要開公開連結、測完刪除。這個 Setup 沒有簽章，也還沒有完成再散布的審查，**不要分享給別人** |
| 測試檔 | 日常機的「PDF測試樣本」資料夾（原生 PDF、繁中、英文、日文、韓文各一份）。用同一批檔案，才能和日常機的結果對照。**不要把你的真實文件放進 repo 或貼給我** |
| 這份手冊 | 印出來或開在另一個視窗，邊測邊填第 7 節的記錄表 |

這個 Setup 是 X′ 候選的內容，**不含** F1 修正，所以啟動時會有一個黑色 cmd 視窗，這是已知現象，不算失敗，但請記錄。

---

## 1. 確認這台電腦夠乾淨

目的：確認結果不是被你裝過的開發工具影響。在**這台電腦**的 PowerShell（一般權限就好）貼上：

```powershell
python --version
py --version
git --version
where.exe iscc
wsl --status
Get-ItemProperty HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*,HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\* | Where-Object { $_.DisplayName -match 'Visual C\+\+|Python|Git|Inno|Visual Studio' } | Select-Object DisplayName, DisplayVersion
[System.Environment]::OSVersion.VersionString
(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB
Get-CimInstance Win32_VideoController | Select-Object Name
```

觀察點與判定：

- `python`、`py`、`git`、`iscc` 都應該找不到（出現「無法辨識」或開啟 Microsoft Store 才算沒有）。有的話，**先記錄**，再決定要不要換機器或換帳戶；不要為了測試去解除安裝。
- 「Visual C++」有沒有裝：兩種都有價值，請記錄。沒裝最好（能驗證 Setup 自帶執行階段），但不是失敗條件。
- 記錄 Windows 組建號（要 10.0.18362 以上，否則 Setup 會拒絕安裝）、RAM、顯示卡（有 NVIDIA 也記一下，這輪不測 GPU）。
- 防毒軟體：記錄是 Windows Defender 還是第三方；第三方防毒可能攔截未簽章的 Setup，被攔要記錄攔截訊息，不要關防毒。
- 帳戶類型：用**標準使用者**安裝。若這台只有管理員帳戶，請新增一個標準帳戶（設定 → 帳戶 → 其他使用者）。

---

## 2. 安裝（標準帳戶）

1. 切到標準帳戶，把 Setup 放到桌面或下載資料夾。
2. 核對雜湊：

```powershell
Get-FileHash "$env:USERPROFILE\Desktop\MarkItDownBase-Setup-0.19.1-windows-x64.exe" -Algorithm SHA256
(Get-Item "$env:USERPROFILE\Desktop\MarkItDownBase-Setup-0.19.1-windows-x64.exe").Length
```

   **必須**與第 0 節完全相同，不同就停止，不要安裝。
3. 雙擊執行，用預設路徑。

觀察點：

- 有沒有 SmartScreen 警告（日常機沒出現）。出現「未知的發行者」是預期，可以選「其他資訊 → 仍要執行」，記錄即可。
- 有沒有要求管理員密碼（**不應該有**；有的話記為不通過）。
- 安裝畫面是英文（正常）；安裝用時；是否成功結束。
- 安裝到 `%LOCALAPPDATA%\Programs\MarkItDownBasePreview`，開始功能表有 `MarkItDown Base Preview`。

---

## 3. 自我檢查

```powershell
& "$env:LOCALAPPDATA\Programs\MarkItDownBasePreview\MarkItDownBase.exe" --self-test --report "$env:USERPROFILE\Desktop\base-selftest-clean-01.json"
echo $LASTEXITCODE
```

- 報告檔名必須是**新的**，檔案已存在會被拒絕。
- 結束碼 `0` 正常，`1` 有檢查失敗，`3` 安裝未完成。
- 打開報告，確認 `complete` 是 `true`，`native_ocr_verified` 是 `true`。把整份 JSON 貼回來。

---

## 4. 離線轉換（斷網後做）

斷網：拔網路線、關 Wi-Fi，並確認瀏覽器打不開網頁。**第一次啟動就要在斷網下**。

| # | 項目 | 做法 | 觀察點 |
| --- | --- | --- | --- |
| 4.1 | 離線啟動 | 開始功能表開 `MarkItDown Base Preview` | 能開、介面是繁體中文；會有黑色 cmd 視窗（已知）；開啟用時 |
| 4.2 | 原生 PDF | 加入原生 PDF，輸出到新資料夾，轉換 | 完成；輸出的 .md 內容與原文一致 |
| 4.3 | 繁中＋英文 OCR | 用預設語言轉繁中、英文掃描檔 | 完成；輸出開頭有 `source-ocr-languages`；繁中有少數字誤認屬已知（例如「臺」可能被認錯） |
| 4.4 | 日文 | 語言選「日文」再轉日文檔 | 日文內容應大致正確（日常機：選日文後只有標點與空白差異）；**用預設語言轉日文會是亂碼，這是已知，不是失敗** |
| 4.5 | 韓文 | 語言選「韓文」再轉韓文檔 | 日常機有少數字誤認（아홉→아롭），記錄你看到的 |
| 4.6 | 中文路徑 | 把檔案放在含中文與空格的資料夾，檔名也含中文，輸出到另一個中文資料夾 | 轉換成功、輸出檔在預期位置 |
| 4.7 | 重複輸出 | 同一個檔案、同一個輸出資料夾再轉一次 | 日常機狀態會顯示「失敗」並出現 `FileExistsError` 訊息，**這是目前的行為（不覆寫）**，記錄是否相同 |
| 4.8 | RAM 設定 | 在設定中改 RAM 規劃並轉一份檔 | 設定能改、轉換仍能完成。若看到「等待逾時」，記錄當時可用 RAM（工作管理員） |

**記錄時間**：每個 OCR 檔轉換用了多久（約略即可）。這台電腦的 RAM 大小不同，結果對 RAM 預算的判斷有幫助。

**比對品質**：日常機的結果（字元錯誤率）是 繁中 10.0%（混合解碼 6.8%）、英文 0%、日文（選日文）約 0%、韓文（選韓文）約 11.5%。你不必算數字，只要寫「相同／更好／更差」與哪一頁哪一行有差異。

---

## 5. 修復與移除

1. **修復**：重新執行**同一個**Setup，一路預設。觀察：能完成、設定與資料保留（設定值還在、輸出檔還在）。
2. **解除安裝**：設定 → 應用程式 → `MarkItDown Base Preview` → 解除安裝。觀察：
   - 安裝目錄內的程式檔移除。
   - 開始功能表項目消失。
   - 你的設定與輸出檔保留。
   - 日常機會留下一個**空的** `MarkItDownBasePreview` 資料夾，這是已知小問題，記錄是否相同。
3. 若要再做重開機項目，請先重新安裝一次（見第 6 節）。

---

## 6. 重開機後轉換（日常機沒測，這次一定要做）

1. 確認 Setup 已安裝（若第 5 節已解除安裝，就重新安裝）。
2. **重新開機**。
3. 斷網下開啟程式，完成一次轉換（原生 PDF 即可）。
4. 觀察：能正常開啟、轉換成功、沒有跳出缺少元件的訊息。

---

## 7. 結果記錄表（填完貼回來）

每一項寫「通過／未通過」加一行備註。**不要附真實文件內容或含私人資訊的截圖**。

```
機器：Windows 版本與組建號＿＿＿ CPU＿＿＿ RAM＿＿＿ 實機／VM＿＿＿ 顯示卡＿＿＿
帳戶類型：標準／管理員＿＿＿ 防毒：＿＿＿ 是否有 Python／Git／Visual C++＿＿＿
Setup：檔名＿＿＿ 大小＿＿＿ SHA-256 相符：是／否

第 1 節 機器夠乾淨：＿＿＿（有哪些開發工具）
第 2 節 安裝：SmartScreen＿＿＿ 管理員提示＿＿＿ 用時＿＿＿ 安裝路徑與開始功能表＿＿＿
第 3 節 自我檢查：結束碼＿＿＿ complete＿＿＿ （貼 JSON）
第 4.1 離線啟動＿＿＿ 4.2 原生 PDF＿＿＿ 4.3 繁中英文 OCR＿＿＿ 4.4 日文＿＿＿ 4.5 韓文＿＿＿
第 4.6 中文路徑＿＿＿ 4.7 重複輸出＿＿＿ 4.8 RAM 設定＿＿＿ 各 OCR 用時＿＿＿
第 5 節 修復＿＿＿ 解除安裝＿＿＿（殘留資料夾？）
第 6 節 重開機後轉換＿＿＿
其他觀察（黑色視窗、異常訊息、卡頓）：＿＿＿
```

另外請回覆你對下列限制的確認（日常機測試時你已確認過，乾淨機要再確認一次）：ONNX v4 繁中未達標、RAM 為軟性預算、GPU 未驗、簡中僅以公開範例驗證。

---

## 8. 注意事項

- 不要為了通過而安裝 Python、Visual C++ 或關閉防毒；遇到問題就停下，記下原本的狀態。
- 失敗時保留原始畫面文字或錯誤訊息，比截圖整個桌面好。
- 收到結果後，協調者會只在 repo 存小型證據目錄（README、manifest、報告 JSON），再請你決定是否關閉 `base-clean-machine-manual`。**這次結果不會自動關閉任何驗收項目。**
- 這份測試的 Setup 是 X′ 內容。F1（無 cmd 視窗）與之後的圖片儲存，要等新候選 Y 另行驗證。
