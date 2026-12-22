# 乾淨機測試手冊（base，另一台電腦）

2026-12-16 整理，2026-12-21 改為候選 Y（與 F7e 實機冒煙合併）。對象：使用者另一台「娛樂用電腦」，當作 base 的乾淨機測試。這份手冊可單獨拿去用，不必再讀 repo。上位文件是 [clean-machine-acceptance.md](clean-machine-acceptance.md)（說明為什麼要做、要收回什麼）。

**範圍**：只測 base（基本包）。cpu 選配元件目前沒有簽署的目錄，無法測，這次不做。
**重要**：日常機的冒煙測試**不算**乾淨機驗收（那台有 Python、Git、VS Build Tools、WSL）。這次測的結果，才能拿去申請關閉 `base-clean-machine-manual`。
**版本**：**去 Preview 後以新名稱與新 AppId 自建的 `MarkItDownBase-Setup-0.19.1-windows-x64.exe` 為準**（升版 1.0.0 前仍是 0.19.1 檔名）（見下方附註）。下方 2026-12-22 的數字是候選 Y（main `f411afaa50c3d5358b28c6ff6e5017cbd524e118`，版號 0.19.1，Preview 時代檔名）的已完成紀錄，只作對照、不能用來核對新版。Y 是自建的 Setup，不是先前的 X′。Y 含 F1～F6：啟動不彈 cmd 視窗、重複轉換自動編號、輸出檔名去掉原副檔名、新增「另存圖片」與「版面裁切」兩個預設關閉的開關。這份測試同時當作 F7e 的實機冒煙。用 X′ 測出來的結果關不掉 Y 的條目。

---

## 0. 要先準備的東西

> **去 Preview 後的命名與並存（2026-12-22）**：程式名稱去掉 Preview，安裝位置、開始功能表與安裝程式身分都換新，與舊 Preview 測試版（`MarkItDownBasePreview`／`MarkItDown Base Preview`，舊安裝程式身分）**並存、互不升級**。舊 Preview 版不會被新版取代，需自行到「設定 → 應用程式」解除安裝。設定與元件資料位置不變（`%LOCALAPPDATA%\MarkItDownDesktop\MarkItDownDesktop\`），不含 Preview，兩版共用同一份設定與元件資料。文中提到的 `MarkItDownBasePreview`、`MarkItDown Base Preview` 與 0.19.1 檔名，是 Preview 時代的路徑與檔名，只用於對照舊紀錄。


| 項目 | 說明 |
| --- | --- |
| Setup 檔 | 你用 0.19.1 自建的 `MarkItDownBase-Setup-0.19.1-windows-x64.exe`（升版後另記大小與雜湊）；下方「本次自建值」是 Y 的 0.19.1 檔，只作紀錄。Y 的檔名為 `MarkItDownBase-Setup-0.19.1-windows-x64.exe`（建置步驟見 [build-manual-clean-machine.md](build-manual-clean-machine.md)，輸出在 `<output>\setup\`）。**2026-12-22 本次自建值**：大小 **102,542,240 bytes**，SHA-256 **`38ED9E091BB08FE95C3B26714FD5C9A9B8CEE4132135990546330C4872FED87D`**。它和 CI 的雜湊不同是預期的；若之後重新建置，雜湊會不同，要改記新值。**若雜湊是 `545A82E1…2338`，那是舊的 X′，不可使用** |
| 建置摘要 | 同時保留 `<output>\reports\build-only-summary.json`；其中的 commit 必須是 `f411afaa50c3d5358b28c6ff6e5017cbd524e118`。不含真實文件，可貼回 |
| 搬運方式 | 建議用隨身碟。若用雲端，只放你自己的私人空間、不要開公開連結、測完刪除。這個 Setup 沒有簽章，也還沒有完成再散布的審查，**不要分享給別人** |
| 測試檔 | 日常機的「PDF測試樣本」資料夾（原生 PDF、繁中、英文、日文、韓文各一份）。用同一批檔案，才能和日常機的結果對照。**不要把你的真實文件放進 repo 或貼給我** |
| 這份手冊 | 印出來或開在另一個視窗，邊測邊填第 7 節的記錄表 |

這個 Setup 是 Y 的內容，**不應**出現黑色 cmd 視窗；若出現，記為不通過。因為程式現在是視窗模式，錯誤只會用對話框顯示，**不會**在 PowerShell 印出文字。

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
  Where-Object { $_.DisplayName -match 'Visual C\+\+|Python|Git|Inno|Visual Studio|Build Tools' } |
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

1. 切到標準帳戶，把 Setup 放到該帳戶桌面的 `setup` 資料夾（或其他自己的資料夾）。
2. 核對雜湊：

```powershell
$setup = "$env:USERPROFILE\Desktop\setup\MarkItDownBase-Setup-0.19.1-windows-x64.exe"
Get-ChildItem "$env:USERPROFILE\Desktop\setup" | Select-Object Name, Length
Test-Path $setup
Get-FileHash $setup -Algorithm SHA256
(Get-Item $setup).Length
```

   上面假設你把 Setup 放在標準帳戶桌面的 `setup` 資料夾；放別處就改 `$setup`。**標準帳戶通常讀不到別的使用者資料夾**，請先把檔案複製到標準帳戶自己的資料夾再核對。

   **必須**與第 0 節完全相同，不同就停止，不要安裝。
3. 雙擊執行，用預設路徑。

觀察點：

- 有沒有 SmartScreen 警告（日常機沒出現）。出現「未知的發行者」是預期，可以選「其他資訊 → 仍要執行」，記錄即可。
- 有沒有要求管理員密碼（**不應該有**；有的話記為不通過）。
- 安裝畫面是英文（正常）；安裝用時；是否成功結束。
- 安裝到 `%LOCALAPPDATA%\Programs\MarkItDownBase`，開始功能表有 `MarkItDown Base`。（若日常機裝過舊 Preview，它會留在 `MarkItDownBasePreview`，兩者並存屬預期。）安裝完先**不要開程式**，用下面兩條確認後直接進第 3 節：

```powershell
Test-Path "$env:LOCALAPPDATA\Programs\MarkItDownBase\MarkItDownBase.exe"
Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs" -Recurse -Filter "*MarkItDown*" | Select-Object FullName
```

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

**為什麼不用 `& exe` 加 `$LASTEXITCODE`**：Y 改成視窗模式（`console=False`）後，PowerShell 直接執行視窗程式時不會等它結束，`$LASTEXITCODE` 不可靠（可能是舊值或空白）。`Start-Process -Wait -PassThru` 才會等到結束並取得 `.ExitCode`。自我檢查可能要跑一陣子（四語 OCR），過程不會出現視窗是正常的，請耐心等 PowerShell 回到提示字元。若跳出對話框，把文字原樣記下。

- 報告檔名必須是**新的**，檔案已存在會被拒絕。
- 結束碼 `0` 正常，`1` 有檢查失敗，`3` 安裝未完成。結束碼以 `$p.ExitCode` 為準。
- 確認報告的 `complete` 是 `true`、`native_ocr_verified` 是 `true`。把整份 JSON 貼回來。
- 記錄自我檢查期間有沒有 cmd 視窗閃過。

---

## 4. 離線轉換（斷網後做）

已在第 3 節斷網，這一節保持斷網。

| # | 項目 | 做法 | 觀察點 |
| --- | --- | --- | --- |
| 4.1 | 離線啟動 | 開始功能表開 `MarkItDown Base` | 能開、介面是繁體中文；**不應出現黑色 cmd 視窗**（工作列也不應多出主控台圖示）；開啟用時；關閉視窗後程式確實結束（工作管理員無殘留 `MarkItDownBase.exe`） |
| 4.2 | 原生 PDF | 加入原生 PDF，輸出到新資料夾，轉換 | 完成；輸出的 .md 內容與原文一致；**輸出檔名去掉原副檔名**（`01_native.pdf` → `01_native.md`，X′ 是 `01_native.pdf.md`） |
| 4.3 | 繁中＋英文 OCR | 用預設語言轉繁中、英文掃描檔 | 完成；輸出開頭有 `source-ocr-languages`；繁中有少數字誤認屬已知（例如「臺」可能被認錯） |
| 4.4 | 日文 | 語言選「日文」再轉日文檔 | 日文內容應大致正確（日常機：選日文後只有標點與空白差異）；**用預設語言轉日文會是亂碼，這是已知，不是失敗** |
| 4.5 | 韓文 | 語言選「韓文」再轉韓文檔 | 日常機有少數字誤認（아홉→아롭），記錄你看到的 |
| 4.6 | 中文路徑 | 把檔案放在含中文與空格的資料夾，檔名也含中文，輸出到另一個中文資料夾 | 轉換成功、輸出檔在預期位置 |
| 4.7 | 重複輸出 | 同一個檔案、同一個輸出資料夾再轉一次，再轉第三次 | Y 的行為：狀態是**完成**，輸出 `名稱(1).md`、`名稱(2).md`，原檔不被覆寫，**不再出現 `FileExistsError`**。另外同資料夾放 `a.pdf` 與 `a.docx` 各轉一次，應得 `a.md` 與 `a(1).md`。（X′ 舊行為是「失敗」加 `FileExistsError`，這次若看到，記為不通過。） |
| 4.8 | RAM 設定 | 在設定中改 RAM 規劃並轉一份檔 | 設定能改、轉換仍能完成。若看到「等待逾時」，記錄當時可用 RAM（工作管理員） |
| 4.9 | 圖片另存 | 先準備三份**你自己的、含圖片的小檔**：Word（貼一張圖）、PowerPoint 或 Excel（含圖）、原生 PDF（內含一張圖，最好一張是 JPEG 照片）。先**不勾**選項轉一次，再勾「另存圖片到獨立資料夾」轉一次（輸出到新資料夾） | 不勾：輸出只有 `名稱.md`，**沒有** `_images` 資料夾。勾選：輸出多一個 `名稱_images` 資料夾，內含 `img-0001.png`（或 `.jpg`）等，.md 內有 `![img-0001](<名稱_images/img-0001.png>)` 這類相對連結。用文字編輯器或 Markdown 閱讀器開 .md，圖片要能顯示（.md 與資料夾放同一處）。同一檔再轉：得到 `名稱(1).md` 與 `名稱(1)_images`，連結指向 `(1)_images`。關閉程式重開，勾選狀態仍在。掃描（OCR）頁不應另存整頁圖片。記錄：每種格式的圖片數量是否合理、有無漏圖或重複圖 |
| 4.10 | 版面裁切 | 先**取消**「另存圖片」，確認「同時裁切 PDF 版面圖表」是灰的；再勾另存、勾裁切。用一份**含線條圖或長條圖等向量圖表**的原生 PDF 轉換（另用一份有表格外框、有框文字方塊的 PDF 當誤判對照） | 另存關閉時裁切不可勾。開啟後，圖表頁文字後多一行「已裁切 N 個向量圖表區域」，`_images` 內有對應 PNG；**正文文字仍完整保留**（圖表內的字也還在正文）。請如實記錄**誤判**：表格外框、有框文字方塊、標題底色被當成圖片的情形與數量。誤判屬已知風險（只用合成圖與公開樣本調校），不算失敗，但請逐一寫下。轉換中兩個勾選應被鎖定 |

**4.9、4.10 注意**：測試檔用你自己的、內容無私人資訊的小檔，不要貼內容回來，只回報數量與有無異常。Y 的圖片功能沒有任何 Windows 或真實文件實測紀錄，這是第一次。

**記錄時間**：每個 OCR 檔轉換用了多久（約略即可）。這台電腦的 RAM 大小不同，結果對 RAM 預算的判斷有幫助。

**比對品質**：日常機的結果（字元錯誤率）是 繁中 10.0%（混合解碼 6.8%）、英文 0%、日文（選日文）約 0%、韓文（選韓文）約 11.5%。你不必算數字，只要寫「相同／更好／更差」與哪一頁哪一行有差異。

---

## 5. 修復與移除

1. **修復**：重新執行**同一個**Setup，一路預設。觀察：能完成、設定與資料保留（設定值還在、輸出檔還在；包含「另存圖片」勾選狀態）。
2. **解除安裝**：設定 → 應用程式 → `MarkItDown Base` → 解除安裝。觀察：
   - 安裝目錄內的程式檔移除。
   - 開始功能表項目消失。
   - 你的設定與輸出檔保留。
   - 日常機會留下一個**空的** `MarkItDownBase` 資料夾，這是已知小問題（低優先），記錄是否相同（Preview 版的同類問題見 [user-feedback](user-feedback-b3-win-smoke-2026-12-15.md)）。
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
Setup（Y 自建）：檔名＿＿＿ 大小＿＿＿ SHA-256＿＿＿（建置機與乾淨機相同：是／否）
build-only-summary.json 的 commit 是 f411afaa…：是／否

第 1 節 機器夠乾淨：＿＿＿（有哪些開發工具）
第 2 節 安裝：SmartScreen＿＿＿ 管理員提示＿＿＿ 用時＿＿＿ 安裝路徑與開始功能表＿＿＿
第 3 節 斷網時間點（第一次啟動前已斷網：是／否）＿＿＿ 自我檢查：`$p.ExitCode`＿＿＿ 用時＿＿＿ complete＿＿＿ native_ocr_verified＿＿＿ （貼 JSON）
第 4.1 離線啟動＿＿＿（有無 cmd 視窗：＿＿＿ 關閉後有無殘留程序：＿＿＿） 4.2 原生 PDF＿＿＿（檔名是否去副檔名：＿＿＿） 4.3 繁中英文 OCR＿＿＿ 4.4 日文＿＿＿ 4.5 韓文＿＿＿
第 4.6 中文路徑＿＿＿ 4.7 重複輸出＿＿＿（有無自動編號、有無 FileExistsError：＿＿＿） 4.8 RAM 設定＿＿＿ 各 OCR 用時＿＿＿
第 4.9 圖片另存：Word＿＿＿ PPT／Excel＿＿＿ PDF＿＿＿ （不勾無資料夾：＿＿＿ 連結可顯示：＿＿＿ 自動編號資料夾：＿＿＿ 重開後勾選仍在：＿＿＿）
第 4.10 版面裁切：灰掉規則＿＿＿ 裁切區域數＿＿＿ 正文保留＿＿＿ 誤判情形（數量與類型）＿＿＿
第 5 節 修復＿＿＿ 解除安裝＿＿＿（殘留資料夾？）
第 6 節 重開機後轉換＿＿＿
其他觀察（異常訊息或對話框、卡頓）：＿＿＿
```

另外請回覆你對下列限制的確認（日常機測試時你已確認過，乾淨機要再確認一次）：ONNX v4 繁中未達標、RAM 為軟性預算、GPU 未驗、簡中僅以公開範例驗證。

---

## 8. 注意事項

- 不要為了通過而安裝 Python、Visual C++ 或關閉防毒；遇到問題就停下，記下原本的狀態。
- 失敗時保留原始畫面文字或錯誤訊息，比截圖整個桌面好。
- 收到結果後，協調者會只在 repo 存小型證據目錄（README、manifest、報告 JSON），再請你決定是否關閉 `base-clean-machine-manual`。**這次結果不會自動關閉任何驗收項目。**
- 這份測試的 Setup 是 Y 自建的內容，結果可綁定 Y；X′ 的舊結果（日常機冒煙）只當對照，不能拿來關閉 Y 的條目。
- 若建置後發現 main 又有新的、改到隨包輸入的提交（Y 之後換成新候選），這份結果要重測，請先問協調者。
- Windows 視窗模式下，程式崩潰或啟動失敗只會跳對話框，請把對話框文字原樣記下。
