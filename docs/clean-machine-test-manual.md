# 乾淨機測試手冊（base，另一台電腦）

2026-12-16 整理，2026-12-21 改為候選 Y，2026-12-24 改為候選 Z。對象：使用者另一台「娛樂用電腦」，當作 base 的乾淨機測試。這份手冊可單獨拿去用，不必再讀 repo。上位文件是 [clean-machine-acceptance.md](clean-machine-acceptance.md)（說明為什麼要做、要收回什麼）。

**範圍**：只測 base（基本包）。cpu 選配元件目前沒有簽署的目錄，無法測，這次不做。
**重要**：日常機的冒煙測試**不算**乾淨機驗收（那台有 Python、Git、VS Build Tools、WSL）。這次測的結果，才能當作乾淨機證據。
**版本**：以**候選 Z** 為準。Z 是 commit `adee77e6ddb569de5444ba299319e82885da7652`，固定分支 `claude/f8z-adee77e`，程式版本 1.0.0，安裝程式檔名 `MarkItDownBase-Setup-1.0.0-windows-x64.exe`。**建置時一律使用 Z 的 SHA 或固定分支 `claude/f8z-adee77e`，不要用 `main`**（`main` 的 Qt 目錄內容與 Z 不同，建出來的安裝程式不是 Z）。

**Y → Z 的差異（給你看結果時對照用）**

| 項目 | Y（2026-12-22，已完成的紀錄） | Z（這次） |
| --- | --- | --- |
| 來源 | `f411afaa…`，版號 0.19.1，Preview 時代 | `adee77e…`，版號 1.0.0，去掉 Preview |
| 安裝程式 | `MarkItDownBase-Setup-0.19.1-windows-x64.exe` | `MarkItDownBase-Setup-1.0.0-windows-x64.exe` |
| 安裝位置 | `%LOCALAPPDATA%\Programs\MarkItDownBasePreview` | `%LOCALAPPDATA%\Programs\MarkItDownBase` |
| 開始功能表 | `MarkItDown Base Preview` | `MarkItDown Base` |
| 安裝程式身分 | 舊 AppId | 新 AppId，與舊 Preview **並存、互不升級** |
| 已驗過的功能 | F1～F6（啟動不彈 cmd、重複輸出自動編號、輸出檔名去副檔名、圖片另存、版面裁切開關） | Y 的 F1～F6，加上 F8a（快速模式空輸出偵測）、F8b（裁切框完整度）、F8c（檔案清單與介面小項） |
| CPU 元件 | 1.0.1 | 1.0.2（不影響 base 測試） |

Y 的結果只作對照，**不能拿來核對 Z**。Z 的 Setup 要由你用 Z 的來源自己建置，雜湊會不同於任何舊紀錄。

---

## 0. 要先準備的東西

> **去 Preview 後的命名與並存**：程式名稱去掉 Preview，安裝位置、開始功能表與安裝程式身分都換新，與舊 Preview 測試版（`MarkItDownBasePreview`／`MarkItDown Base Preview`）**並存、互不升級**。舊 Preview 版不會被 1.0.0 取代，需自行到「設定 → 應用程式」解除安裝（見第 6.1 節）。設定與元件資料的位置由程式名稱決定，兩版目前**共用**同一份（`%LOCALAPPDATA%\MarkItDownDesktop\MarkItDownDesktop\`，內含 `settings.json`）。文中提到的 `MarkItDownBasePreview`、`MarkItDown Base Preview` 與 0.19.1 檔名，是 Preview 時代的路徑與檔名，只用於對照舊紀錄。

| 項目 | 說明 |
| --- | --- |
| Setup 檔 | 你用 Z 自建的 `MarkItDownBase-Setup-1.0.0-windows-x64.exe`。建置步驟見 [build-manual-clean-machine.md](build-manual-clean-machine.md)，輸出在 `<output>\setup\`。**建置後把 `Get-FileHash` 的結果記在第 7 節**（大小與 SHA-256 會因建置環境而不同，這是正常的）。**不要**使用 `545A82E1…2338`（舊的 X′），也不要使用 Y 的 0.19.1 檔（`38ED9E…`） |
| 建置摘要 | `<output>\reports\build-only-summary.json`。其中的 commit 必須是 `adee77e6ddb569de5444ba299319e82885da7652`，不是 `main` 的任何 SHA。不含真實文件，可貼回 |
| 搬運方式 | 建議用隨身碟。若用雲端，只放你自己的私人空間、不要開公開連結、測完刪除。這個 Setup 沒有簽章，也還沒有完成再散布的審查，**不要分享給別人** |
| 測試包 | 從 repo 的 `docs/development-records/runs/f8-clean-machine-kit-2026-12-24/` 下載下表的 7 個檔案，以及 `manifest.json`，放在同一個資料夾（例如桌面的 `kit`）。**下載位置**：F8d 合併前在分支 `claude/f8d-kit`，合併後在 `main` 的同一路徑。**下載的是測試包，不是 Z 的程式來源**（程式來源是固定分支 `claude/f8z-adee77e`，見第 0 節上方的建置說明）。**不需要 Python**。這些全是自製的合成檔，不含任何真實文件 |
| 918761.pdf | 你手上的公開論文 PDF（開放存取）。**只在 4.12 使用**，SHA-256 應以 `929eca0a` 開頭；不要把它放進 repo 或貼給我 |
| 日常機的測試樣本 | 「PDF測試樣本」資料夾（原生 PDF、繁中、英文、日文、韓文各一份）。用同一批檔案，才能和日常機的結果對照。**不要把你的真實文件放進 repo 或貼給我** |
| 這份手冊 | 印出來或開在另一個視窗，邊測邊填第 7 節的記錄表 |

**測試包雜湊（核對用）**：下表數字來自 `manifest.json`。用第 2 節的指令核對，**不同就停止，不要用這批檔案測試**。

| 檔名 | 大小（bytes） | SHA-256 |
| --- | ---: | --- |
| kit-docx-2images.docx | 43,630 | D0C9CDF88F26114032CC7CC669A4C22576BEDA0894D0B481C495DEACD6EFDE04 |
| kit-pptx-2images.pptx | 36,219 | F3B55B3DB6EAB9F78CA17DEF076744E32BC7D2B7E19523C7796B53863E492CB9 |
| kit-xlsx-2images.xlsx | 12,551 | 8E3F269B35E0AE5B889E93FBC8614AB43D7248B88BDCC003B0F75125DE6AE262 |
| kit-text-vector-chart.pdf | 1,590 | D83980E67CBB1F5C42A1A8983B901AE7882710A5DA6B7CAF8D4A0E7A6B892560 |
| kit-chemistry-labels.pdf | 1,751 | 5F5076BED1DBD9B6ABFC566AC804E46DFDFA3A1C0FA6CA1F4641C96E0FDF7E5B |
| kit-image-only.pdf | 12,131 | 996DF2A6AD6F34B715ADD36967AB314BF7DDA2B998DB13CBB2EFB799F39FBDF9 |
| kit-text-plus-image.pdf | 7,096 | B5961BB8A4C970DE7CCD6BA5DD86AF96FBF2D1F44DED3F594FE94746B6212F1E |

這份測試包的說明與預期結果在 [README.md](development-records/runs/f8-clean-machine-kit-2026-12-24/README.md)（只在 repo 內，可以在 GitHub 網頁上開啟）。

這個 Setup 不應出現黑色 cmd 視窗；若出現，記為不通過。因為程式現在是視窗模式，錯誤只會用對話框顯示，**不會**在 PowerShell 印出文字。

---

## 1. 確認這台電腦夠乾淨

目的：確認結果不是被你裝過的開發工具影響。在**這台電腦**的 PowerShell（一般權限就好）整段貼上：

```powershell
Write-Output "=== A. 開發工具（找不到就是沒有；路徑含 WindowsApps 代表只是 Microsoft Store 捷徑，也算沒有）==="
foreach ($c in 'python','py','git','iscc','wsl') {
  $cmd = Get-Command $c -ErrorAction SilentlyContinue
  if ($cmd) { "{0}: 找到 -> {1}" -f $c, $cmd.Source } else { "{0}: 找不到" -f $c }
}
foreach ($c in 'python','py','git') {
  $cmd = Get-Command $c -ErrorAction SilentlyContinue
  if ($cmd -and $cmd.Source -notmatch 'WindowsApps') { "{0} 版本: {1}" -f $c, ((& $cmd.Source --version) 2>&1 | Out-String).Trim() }
}
"Inno Setup 預設路徑存在: " + (Test-Path 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe')
"WSL 狀態:"
wsl --status 2>&1

Write-Output "`n=== B. 已安裝的相關軟體 ==="
Get-ItemProperty HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*,HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\* -ErrorAction SilentlyContinue |
  Where-Object { $_.DisplayName -match 'Visual C\+\+|Python|Git|Inno|Visual Studio|Build Tools|MarkItDown' } |
  Select-Object DisplayName, DisplayVersion | Sort-Object DisplayName | Format-Table -AutoSize

Write-Output "`n=== C. 機器條件 ==="
$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
"Windows: {0}，版本 {1}，組建 {2}" -f $os.Caption, $os.Version, $os.BuildNumber
"CPU: " + ((Get-CimInstance Win32_Processor | Select-Object -First 1).Name)
"RAM (GB): " + [math]::Round($cs.TotalPhysicalMemory/1GB,1)
"廠牌／型號（VM 通常顯示 Virtual／VMware／Microsoft Corporation）: {0} / {1}" -f $cs.Manufacturer, $cs.Model
"顯示卡:"
Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion | Format-Table -AutoSize

Write-Output "`n=== D. 防毒軟體 ==="
$av = Get-CimInstance -Namespace root\SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction SilentlyContinue
if ($av) { $av | Select-Object displayName | Format-Table -AutoSize } else { "查不到防毒產品" }
try { Get-MpComputerStatus | Select-Object AMServiceEnabled, RealTimeProtectionEnabled, AntivirusEnabled | Format-List } catch { "無法讀取 Defender 狀態" }

Write-Output "`n=== E. 目前帳戶類型 ==="
"帳戶屬於系統管理員群組: " + [bool](whoami /groups | Select-String 'S-1-5-32-544')
"本視窗是否以系統管理員身分執行: " + ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
"本機帳戶清單:"
Get-LocalUser | Select-Object Name, Enabled | Format-Table -AutoSize
```

觀察點與判定：

- `python`（只有 Store 捷徑也算沒有）、`py`、`git`、`iscc`、WSL 都應該沒有。有的話，**先記錄**，再決定要不要換機器或換帳戶；不要為了測試去解除安裝。
- 「Visual C++」有沒有裝：兩種都有價值，請記錄。沒裝最好（能驗證 Setup 自帶執行階段），有裝則證據要註明「無法驗證不靠系統 VC++」。
- 記錄 Windows 組建號（要 10.0.18362 以上，否則 Setup 會拒絕安裝；預覽組建也要註明）、RAM、顯示卡（有 NVIDIA 也記一下，這輪不測 GPU）。RAM 很大（例如 64 GB）時，4.8 的「RAM 不足逾時」幾乎無法重現。
- 防毒軟體：記錄是 Windows Defender 還是第三方；第三方防毒可能攔截未簽章的 Setup，被攔要記錄攔截訊息，不要關防毒。
- **帳戶類型**：用**標準使用者**安裝。若 E 區顯示目前帳戶屬於管理員群組，請新增標準帳戶：設定 → 帳戶 → 其他使用者 → 新增帳戶，選「我沒有這位人員的登入資訊」→「新增沒有 Microsoft 帳戶的使用者」，取名（例如 `cleantest`）並設密碼，不要改成管理員。登出後用新帳戶登入，後面全部在新帳戶做。**不要**使用名稱含 Sandbox 的帳戶。
- **用一般權限開 PowerShell**：開始功能表搜尋 PowerShell 直接按 Enter，不要右鍵「以系統管理員身分執行」。用下面兩條確認：第一條要 `False`，第二條要沒有輸出或只有含 `Group used for deny only` 的一行。

```powershell
([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
whoami /groups | Select-String 'S-1-5-32-544'
```

---

## 2. 安裝（標準帳戶）

1. 切到標準帳戶，把 Setup 放到該帳戶桌面的 `setup` 資料夾（或其他自己的資料夾）。測試包也放到標準帳戶的桌面 `kit` 資料夾。**標準帳戶通常讀不到別的使用者資料夾**，請先把檔案複製到標準帳戶自己的資料夾再核對。
2. 核對雜湊（Setup 與測試包都要做）：

```powershell
$setup = "$env:USERPROFILE\Desktop\setup\MarkItDownBase-Setup-1.0.0-windows-x64.exe"
Get-ChildItem "$env:USERPROFILE\Desktop\setup" | Select-Object Name, Length
Test-Path $setup
Get-FileHash $setup -Algorithm SHA256
(Get-Item $setup).Length
Get-ChildItem "$env:USERPROFILE\Desktop\kit" | Get-FileHash -Algorithm SHA256 | Format-Table Hash, Path -AutoSize
```

   上面 `kit` 那一行會連 `manifest.json` 一起列出。`manifest.json` 不是測試檔，它本身沒有要比對的數字，核對時忽略它那一行即可。
   上面假設你把檔案放在標準帳戶桌面的 `setup` 與 `kit` 資料夾；放別處就改路徑。Setup 的 SHA-256 必須與你建置時記下的一致，測試包的 SHA-256 必須與第 0 節表格一致。**任一不同就停止，不要安裝或測試。**
3. 雙擊執行，用預設路徑。

觀察點：

- 有沒有 SmartScreen 警告（日常機沒出現）。出現「未知的發行者」是預期，可以選「其他資訊 → 仍要執行」，記錄即可。
- 有沒有要求管理員密碼（**不應該有**；有的話記為不通過）。
- 安裝畫面是英文（正常）；安裝用時；是否成功結束。
- 安裝到 `%LOCALAPPDATA%\Programs\MarkItDownBase`，開始功能表有 `MarkItDown Base`。安裝完先**不要開程式**（新版與舊 Preview 都一樣），用下面兩條確認後直接進第 3 節：

```powershell
Test-Path "$env:LOCALAPPDATA\Programs\MarkItDownBase\MarkItDownBase.exe"
Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs" -Recurse -Filter "*MarkItDown*" | Select-Object FullName
```

### 2.1 舊 Preview 確認（只在這台電腦曾裝過舊 Preview 時做；不開程式）

這台電腦若**從來沒裝過**舊 Preview（`MarkItDownBasePreview`），請勾選「不適用」。

1. 只確認兩者的程式檔都在（用指令，**不要開任何一版**）：

```powershell
Test-Path "$env:LOCALAPPDATA\Programs\MarkItDownBasePreview\MarkItDownBase.exe"
Test-Path "$env:LOCALAPPDATA\Programs\MarkItDownBase\MarkItDownBase.exe"
```

   兩行都應該是 `True`。
2. 在「設定 → 應用程式」中，應該能看到 `MarkItDown Base` 與舊 Preview（名稱含 `MarkItDown Base Preview`）兩個項目。只看清單，不要解除安裝。
3. 並存的實際測試（開啟兩版、解除安裝舊 Preview）放在第 6.1 節，那是在第一次啟動與斷網之後做。

---

## 3. 斷網，然後自我檢查

**先斷網再做自我檢查**：自我檢查本身就會啟動這個程式，等於第一次啟動。拔網路線、關 Wi-Fi，並確認瀏覽器打不開任何網頁。**建議在斷網前先把這份手冊的網頁開好（或印出來），斷網後就不用再連線**。從這裡到第 4 節結束都保持斷網。

```powershell
$exe = "$env:LOCALAPPDATA\Programs\MarkItDownBase\MarkItDownBase.exe"
$report = "$env:USERPROFILE\Desktop\base-selftest-clean-01.json"
$sw = [Diagnostics.Stopwatch]::StartNew()
$p = Start-Process -FilePath $exe -ArgumentList '--self-test','--report',"`"$report`"" -Wait -PassThru
$sw.Stop()
"結束碼: " + $p.ExitCode
"用時(秒): " + [math]::Round($sw.Elapsed.TotalSeconds)
Test-Path $report
Get-Content $report -Encoding UTF8
```

**為什麼不用 `& exe` 加 `$LASTEXITCODE`**：程式是視窗模式（`console=False`），PowerShell 直接執行時不會等它結束，`$LASTEXITCODE` 不可靠（可能是舊值或空白）。`Start-Process -Wait -PassThru` 才會等到結束並取得 `.ExitCode`。自我檢查可能要跑一陣子（四語 OCR），過程不會出現視窗是正常的，請耐心等 PowerShell 回到提示字元。若跳出對話框，把文字原樣記下。

- 報告檔名必須是**新的**，檔案已存在會被拒絕。
- 結束碼 `0` 正常，`1` 有檢查失敗，`3` 安裝未完成。結束碼以 `$p.ExitCode` 為準。
- 確認報告的 `complete` 是 `true`、`native_ocr_verified` 是 `true`。把整份 JSON 貼回來。
- 記錄自我檢查期間有沒有 cmd 視窗閃過。

---

## 4. 離線轉換（斷網後做）

已在第 3 節斷網，這一節保持斷網。測試檔請先複製到你自己的資料夾（例如 `Desktop\測試\`），**不要直接在測試包資料夾裡轉換**，輸出會混在一起。

| # | 項目 | 做法 | 觀察點 |
| --- | --- | --- | --- |
| 4.1 | 離線啟動 | 開始功能表開 `MarkItDown Base` | 能開、介面是繁體中文；**不應出現黑色 cmd 視窗**（工作列也不應多出主控台圖示）；開啟用時；關閉視窗後程式確實結束（工作管理員無殘留 `MarkItDownBase.exe`） |
| 4.2 | 原生 PDF | 加入原生 PDF，輸出到新資料夾，轉換 | 完成；輸出的 .md 內容與原文一致；**輸出檔名去掉原副檔名**（`01_native.pdf` → `01_native.md`） |
| 4.3 | 繁中＋英文 OCR | 用預設語言轉繁中、英文掃描檔 | 完成；輸出開頭有 `source-ocr-languages`；繁中有少數字誤認屬已知（例如「臺」可能被認錯） |
| 4.4 | 日文 | 語言選「日文」再轉日文檔 | 日文內容應大致正確（日常機：選日文後只有標點與空白差異）；**用預設語言轉日文會是亂碼，這是已知，不是失敗** |
| 4.5 | 韓文 | 語言選「韓文」再轉韓文檔 | 日常機有少數字誤認（아홉→아롭），記錄你看到的 |
| 4.6 | 中文路徑 | 把檔案放在含中文與空格的資料夾，檔名也含中文，輸出到另一個中文資料夾 | 轉換成功、輸出檔在預期位置 |
| 4.7 | 重複輸出 | 同一個檔案、同一個輸出資料夾再轉一次，再轉第三次 | 狀態是**完成**，輸出 `名稱(1).md`、`名稱(2).md`，原檔不被覆寫，**沒有 `FileExistsError`**。另外同資料夾放 `a.pdf` 與 `a.docx` 各轉一次，應得 `a.md` 與 `a(1).md`。若看到失敗或 `FileExistsError`，記為不通過 |
| 4.8 | RAM 設定 | 在設定中改 RAM 規劃並轉一份檔 | 設定能改、轉換仍能完成。若看到「等待逾時」，記錄當時可用 RAM（工作管理員） |
| 4.9 | Office 圖片另存（F3） | 把測試包的 **`kit-docx-2images.docx`、`kit-pptx-2images.pptx`、`kit-xlsx-2images.xlsx`** 各轉一次。先**不勾**「另存圖片」轉一次，再勾選轉一次（輸出到新資料夾） | 見下方 4.9 的預期（表格）。另外你自己的 Word、PowerPoint、Excel 含圖檔也可以各轉一次作為補充，只回報數量與異常，不要貼內容 |
| 4.10 | 版面裁切（精準）（F5a） | 用測試包的 **`kit-text-vector-chart.pdf`**，「精準」模式。勾選「另存圖片」與「同時裁切 PDF 版面圖表」轉一次（輸出到新資料夾）。另外用你自己一份有表格外框、有框文字方塊的原生 PDF 當誤判對照 | 見下方 4.10 的預期。這份測試檔的圖是**向量圖**（不是圖片檔），正面案例就是它。**誤判**（表格外框、框文字方塊被當成圖）請逐一寫下，屬已知風險，不算失敗 |
| 4.11 | 快速模式與純影像 PDF（F8a） | 用測試包的 **`kit-image-only.pdf`** 與 **`kit-text-plus-image.pdf`**，「快速」模式，先**不勾**「另存圖片」，再勾選轉一次。 | 見下方 4.11 的預期（表格）。**最重要的一條：快速模式不應該出現「完成」而輸出是空的 .md。** 精準模式的 OCR 結果屬於 OCR 品質，不在本項判定 |
| 4.12 | 裁切完整度（F8b） | (a) 用測試包的 **`kit-chemistry-labels.pdf`**，精準與快速各轉一次（勾選另存與裁切）。(b) **918761.pdf（你的公開論文）第 2 頁**，用**快速**模式重跑（勾選另存與裁切），在 `_images` 資料夾中找出註記為第 2 頁的裁切圖 | 見下方 4.12 的預期。918761 第 2 頁的 OH 與右側結構是否完整入鏡，請如實記錄。**仍截斷就記為已知限制，不算不通過**（不阻擋 Z） |
| 4.13 | F8c 介面小項 | 見下方 4.13 的步驟與預期 | 見下方 4.13 |

### 4.9 Office 圖片另存的預期

| 檔案 | 不勾「另存圖片」 | 勾「另存圖片」 |
| --- | --- | --- |
| `kit-docx-2images.docx` | 完成；沒有 `_images` 資料夾。`.md` 內會看到 2 個 `![](data:image/png;base64...)` 字樣，**這不是檔案，不算另存**（既有行為） | 完成；`名稱_images` 內 **2 張圖**（img-0001.png、img-0002.png）；`.md` 內 **2 個連結**，格式 `![img-0001](<名稱_images/img-0001.png>)` |
| `kit-pptx-2images.pptx` | 完成；沒有 `_images`。`.md` 內會看到 2 個 `![image.png](Picture2.jpg)`，指向不存在的檔案，**不是另存的連結**（既有行為） | 完成；`名稱_images` 內 **2 張圖**；`.md` 內 **2 個連結**（alt 為 `image.png`） |
| `kit-xlsx-2images.xlsx` | 完成；沒有 `_images`，`.md` 內沒有圖片連結（既有行為：Excel 不在 .md 中標示圖片位置） | 完成；`名稱_images` 內 **2 張圖**；`.md` 內 **2 個連結** |

勾選後的圖片內容：圖 A 是紅藍格狀底加黃色圓盤；圖 B 是綠底加橘色斜條與白色三角形。圖要能用一般的圖片檢視程式打開，`.md` 與 `名稱_images` 要放在同一處，連結才會有效。

其餘要做的：
- **同一檔再轉**：得到 `名稱(1).md` 與 `名稱(1)_images`，連結指向 `(1)_images`。
- **關閉程式重開，勾選狀態仍在**（"另存圖片"與"裁切"的勾選）。這一點日常機沒有明確驗過，這次請特別記錄。
- 你自己的 Word、PowerPoint、Excel 含圖檔（可選）：記錄每種格式的圖片數量是否合理、有無漏圖或重複圖。

### 4.10 版面裁切（精準）的預期

| 情形 | 預期 |
| --- | --- |
| 「另存圖片」**沒勾**時 | 「同時裁切 PDF 版面圖表」是灰的，不能勾 |
| `kit-text-vector-chart.pdf`，勾選兩者 | 完成；`.md` 內有一行註記「第 1 頁：已裁切 1 個向量圖表區域（含其中文字），正文仍保留原文字，請對照原頁。」；`名稱_images` 內 **1 張圖**，內容是完整的四組長條（Q1～Q4，其中紅色長條也在圖內） |
| 正文 | 正文文字仍完整保留（"Body paragraph above the vector chart…" 與 "Closing body paragraph…" 都在）；圖內的字（Q1～Q4）也會在正文中出現，這是預期的 |
| 誤判（你自己的 PDF） | 表格外框、框文字方塊、標題底色被當成圖片的情形與數量，逐一寫下 |

轉換中兩個勾選應被鎖定（不能改）。

### 4.11 快速模式與純影像 PDF（F8a）的預期

| 檔案 | 選項 | 預期 |
| --- | --- | --- |
| `kit-image-only.pdf`（整頁一張圖，沒有文字） | 快速，**不勾**另存 | **失敗**，錯誤訊息是：「快速模式沒有取得任何文字（這份 PDF 可能是掃描檔或純影像），因此未產生輸出。若為掃描檔，請改用精準模式（OCR）處理。」**輸出資料夾不應出現 .md（不論大小）與 `_images`。** 若狀態是「完成」而 .md 是 0 位元組，記為不通過（就是 F8a 要修的缺陷） |
| `kit-image-only.pdf` | 快速，**勾選**另存 | **完成，但帶警告**：「快速模式沒有取得任何文字，只另存了 1 張圖片；若為掃描檔請改用精準模式。」`名稱_images` 內 1 張圖；`.md` 內有一個圖片連結。**警告文字要在介面上看得到**（狀態列或預覽區）；只有寫進 .md 而介面沒有顯示，請記錄 |
| `kit-text-plus-image.pdf`（有文字層加一張圖） | 快速，**不勾**另存 | 完成，**沒有警告**（這份有文字，不屬於空輸出）；`.md` 有正文，沒有圖片連結 |
| `kit-text-plus-image.pdf` | 快速，**勾選**另存 | 完成，**沒有警告**；`名稱_images` 內 1 張圖 |

注意：計畫（f8-plan）只要求「純影像加另存」才警告；`kit-text-plus-image.pdf` 是對照用，因為有文字層，所以**不警告**，這是正確的。請照實記錄你看到的結果。

### 4.12 裁切完整度與化學式頁（F8b）的預期

| 檔案 | 選項 | 預期 |
| --- | --- | --- |
| `kit-chemistry-labels.pdf` | 精準，勾選另存與裁切 | 完成；`.md` 內註記「第 1 頁：已裁切 **2 個**向量圖表區域」；`名稱_images` 內 2 張圖 |
| 同上 | 快速，勾選另存與裁切 | 同上：2 個區域、2 張圖 |
| 同上，`img-0001.png` | — | 左邊的六角環與**紫色 OH 完整**，沒有被切半 |
| 同上，`img-0002.png` | — | 中間的**箭頭**、右邊的六角環與**紫色 COOH 完整**。圖的**上緣可見同列正文的字形**（約一整行 "Reaction scheme text…" 文字，部分被切），這是已知觀察，請記錄，**不以此判不通過**。另外，兩個環的中央各有一小段短線，是合成檔的雙鍵繪圖殘留，不是化學結構，不影響判定 |
| 918761.pdf 第 2 頁，快速，勾選另存與裁切 | — | 註記為「第 2 頁」的裁切圖中，**OH 與右側結構是否完整入鏡**（前一輪的截斷是 OH 被切半、右側結構沒有入鏡）。仍截斷就記為**已知限制**，不阻擋 Z；請寫下截斷的是哪一部分 |

### 4.13 F8c 介面小項

請先把 `kit-docx-2images.docx`、`kit-pptx-2images.pptx`、`kit-xlsx-2images.xlsx` 複製一份到你自己的資料夾 `Desktop\測試\來源A`，再複製另一份到 `Desktop\測試\來源B`，共 6 個檔案，用來做下面的操作。

| 項目 | 步驟 | 預期 |
| --- | --- | --- |
| (a) Delete 鍵移除 | 把 3 個檔加入清單，點選其中一列（整列會變色），按 `Delete` | 該列從清單移除，其他列不動。清單沒有焦點時按 `Delete` 不應有任何反應 |
| (b) 多選移除 | 按住 `Ctrl` 點選兩列（或拖曳選取多列），在選取的列上按右鍵，選「移除所選」 | 選取的多列一起移除，清單保留其他列 |
| (c) 右鍵清空 | 右鍵清單的空白處或任一列，選「清空清單」 | 清單全部清空 |
| (d) 清除預覽 | 轉換一次後，按「清除預覽」 | 預覽區清空；已輸出的 .md 與圖片資料夾**不受影響** |
| (e) 轉換中鎖定 | 開始轉換後（轉換中），嘗試按 `Delete`、右鍵「移除所選」、「清空清單」、按「清除預覽」。**若轉換太快、來不及操作**，可改用較大的檔或同時加入多個 OCR 檔以拉長轉換時間；仍做不出來就記「無法重現」，不要為此改檔案或設定 | 清單的移除與清空都**不應生效**；「清除預覽」只清空預覽，不影響進行中的工作 |
| (f) 另存與 OCR 提示 | 勾選「另存圖片」 | 介面出現說明「輸出會多一個 <檔名>_images 資料夾；裁切可能誤判圖片；掃描（OCR）頁不存整頁圖片。」 |
| (g) 輸出資料夾留空 | 輸出資料夾**留空**（不選），把 `來源A` 與 `來源B` 的檔案都加入清單，開始轉換 | 每個 .md 存回**它自己的來源資料夾**：`來源A` 的 .md 在 `來源A`，`來源B` 的 .md 在 `來源B`。同名既有檔案**不覆寫**，會自動加上 `(1)`、`(2)` |
| (h) 留空但沒有文件 | 清單全部清空後按開始 | 不開始，並顯示「請加入文件；輸出資料夾留空時，結果存回各檔案的來源資料夾。」 |
| (i) 無寫入權限的資料夾 | 用標準帳戶，把一份檔放在標準帳戶**沒有寫入權限**的資料夾（例如另一使用者的資料夾，**不要**去改權限），輸出留空後轉換 | 該檔顯示失敗，說明為「輸出資料夾不可寫入」，**不應產生部分輸出**。其他檔的處理情形請照實記錄。不要為了測試去改系統或別人的資料夾權限 |

各項若與預期不同，照實記錄，不要自行修改檔案或設定後重測。

---

## 5. 修復與移除

1. **修復**：重新執行**同一個**Setup，一路預設。觀察：能完成、設定與資料保留（設定值還在、輸出檔還在；包含「另存圖片」與「裁切」的勾選狀態）。
2. **解除安裝**：設定 → 應用程式 → `MarkItDown Base` → 解除安裝。觀察：
   - 安裝目錄內的程式檔移除。
   - 開始功能表項目消失。
   - 你的設定與輸出檔保留。
   - 日常機會留下一個**空的** `MarkItDownBase` 資料夾，這是已知小問題（低優先），記錄是否相同。
   - 若這台有舊 Preview，它不會因此被移除（見 6.1）。
3. 若要再做重開機項目，請先重新安裝一次（見第 6 節）。

---

## 6. 離線的後續項目（仍保持斷網）

### 6.1 舊 Preview 並存測試（只在這台電腦曾裝過舊 Preview 時做）

前提：仍保持斷網；新版已安裝（若第 5 節已解除安裝新版，先依第 2 節重新安裝）；第 3 節的自我檢查已完成，程式已有第一次啟動。

1. **兩版都在**（已在第 2.1 節確認）。開新版，改一個設定（例如輸出資料夾或另存圖片的勾選），關閉新版。
2. 開舊 Preview，看剛才那個設定是否也變了，然後關閉舊 Preview。記錄是否相同。**設定共用是程式設計，不是失敗**，請如實記錄你看到的結果。
3. 在「設定 → 應用程式」解除安裝**舊 Preview**（只解除安裝舊版）。
4. 確認新版的程式檔與開始功能表項目仍在（用第 2 節的 `Test-Path` 與開始功能表指令，只檢查新版那一行）。
5. 開新版，完成一次轉換（原生 PDF 即可）。觀察：能正常開啟、轉換成功。

### 6.2 重開機後轉換（日常機沒測，這次一定要做）

1. 確認 Setup 已安裝（若第 5 節或第 6.1 節的步驟後新版已被解除安裝，就重新安裝，見第 2 節）。
2. **重新開機**。
3. 斷網下開啟程式，完成一次轉換（原生 PDF 即可）。
4. 觀察：能正常開啟、轉換成功、沒有跳出缺少元件的訊息。

---

## 7. 結果記錄表（填完貼回來）

每一項寫「通過／未通過」加一行備註。**不要附真實文件內容或含私人資訊的截圖**。

```
機器：Windows 版本與組建號＿＿＿ CPU＿＿＿ RAM＿＿＿ 實機／VM＿＿＿ 顯示卡＿＿＿
帳戶類型：標準／管理員＿＿＿ 防毒：＿＿＿ 是否有 Python／Git／Visual C++＿＿＿
Setup（Z 自建）：檔名＿＿＿ 大小＿＿＿ SHA-256＿＿＿（與建置時記下的相同：是／否）
build-only-summary.json 的 commit 是 adee77e6…：是／否
測試包（kit）：manifest 的 7 個檔案 SHA-256 與第 0 節相同：是／否

第 1 節 機器夠乾淨：＿＿＿（有哪些開發工具）
第 2 節 安裝：SmartScreen＿＿＿ 管理員提示＿＿＿ 用時＿＿＿ 安裝路徑與開始功能表＿＿＿
  2.1 舊 Preview 確認（只看檔案與設定清單，未開程式）：不適用／並存＿＿＿
第 3 節 斷網時間點（第一次啟動前已斷網：是／否）＿＿＿ 自我檢查：`$p.ExitCode`＿＿＿ 用時＿＿＿ complete＿＿＿ native_ocr_verified＿＿＿ （貼 JSON）
第 4.1 離線啟動＿＿＿（有無 cmd 視窗：＿＿＿ 關閉後有無殘留程序：＿＿＿） 4.2 原生 PDF＿＿＿（檔名是否去副檔名：＿＿＿） 4.3 繁中英文 OCR＿＿＿ 4.4 日文＿＿＿ 4.5 韓文＿＿＿
第 4.6 中文路徑＿＿＿ 4.7 重複輸出＿＿＿（有無自動編號、有無 FileExistsError：＿＿＿） 4.8 RAM 設定＿＿＿ 各 OCR 用時＿＿＿
第 4.9 Office 圖片另存：docx（不勾：＿＿＿ 勾：＿＿＿ 圖數＿＿＿ 連結數＿＿＿）pptx（＿＿＿）xlsx（＿＿＿） 同檔再轉自動編號＿＿＿ 關閉重開後勾選仍在＿＿＿
第 4.10 版面裁切（精準）：灰掉規則＿＿＿ 向量圖 kit 的裁切區域數＿＿＿ 圖內容是否完整＿＿＿ 正文保留＿＿＿ 誤判情形（數量與類型）＿＿＿
第 4.11 快速模式（F8a）：kit-image-only 不勾＿＿＿（有無空的 .md：＿＿＿） 勾選＿＿＿（警告是否在介面顯示：＿＿＿） kit-text-plus-image 不勾／勾選＿＿＿
第 4.12 裁切完整度（F8b）：化學式頁精準＿＿＿ 快速＿＿＿（OH、COOH、箭頭是否完整：＿＿＿；上緣同列正文字形：＿＿＿） 918761 第 2 頁快速＿＿＿（OH 與右側結構：＿＿＿）
第 4.13 F8c：(a)＿＿＿ (b)＿＿＿ (c)＿＿＿ (d)＿＿＿ (e)＿＿＿ (f)＿＿＿ (g)＿＿＿ (h)＿＿＿ (i)＿＿＿
第 5 節 修復＿＿＿ 解除安裝＿＿＿（殘留資料夾？）
第 6.1 舊 Preview 並存：不適用／兩版設定是否互相影響＿＿＿ 解除安裝舊 Preview 後新版正常（開啟、轉換）＿＿＿
第 6.2 重開機後轉換＿＿＿
其他觀察（異常訊息或對話框、卡頓）：＿＿＿
```

另外請回覆你對下列限制的確認（日常機測試時你已確認過，乾淨機要再確認一次）：ONNX v4 繁中未達標、RAM 為軟性預算、GPU 未驗、簡中僅以公開範例驗證。

---

## 8. 注意事項

- 不要為了通過而安裝 Python、Visual C++ 或關閉防毒；遇到問題就停下，記下原本的狀態。
- 失敗時保留原始畫面文字或錯誤訊息，比截圖整個桌面好。
- 收到結果後，協調者會只在 repo 存小型證據目錄（README、manifest、報告 JSON），新目錄名稱為 `stage-c-base-clean-machine-z-<日期>/`，**不覆蓋**既有的 `stage-c-base-clean-machine-2026-12-22/`（Y 的紀錄）。
- **`base-clean-machine-manual` 的狀態不由這份手冊或這次測試改變。** 這次結果是 Z 的補充證據；是否要追加確認，由協調者另行決定並請你確認。
- 這份測試的 Setup 是 Z 自建的內容；Y 的舊結果只當對照，不能拿來核對 Z。
- 若建置後發現 `main` 又有新的、改到隨包輸入的提交（Z 之後換成新候選），這份結果要重測，請先問協調者。
- Windows 視窗模式下，程式崩潰或啟動失敗只會跳對話框，請把對話框文字原樣記下。
