# 乾淨 Windows 機器驗收步驟清單（base 與 cpu）

2026-12-14 整理。目的：關閉登記表 `base-clean-machine-manual` 與 `cpu-clean-machine-manual`，那是 `release_ready` 目前唯一剩下的阻擋。這份清單只整理步驟，不代表已經執行，也不授權上傳（B3-13 仍先不上傳）。

登記表要求的證據（兩個 profile 相同）：

1. 乾淨 Windows 安裝與離線操作、四語／中文路徑／修復移除、人工操作的驗收紀錄。
2. ONNX 繁中、RAM 軟性預算、GPU 未驗等限制，由使用者確認。hosted CI 不能代替乾淨機與人工驗收。

## 0. 先決問題：安裝包怎麼到你的機器上

目前沒有可下載的 Setup。CI 依規則只保留文字報告，不上傳 Setup、worker 或模型（含 CI artifact）。要做乾淨機驗收，要先選一種取得方式，這個選擇需要你決定：

| 方式 | 做法 | 代價與風險 |
| --- | --- | --- |
| A. 在你的 Windows 機器上自行建置 | 依 `docs/windows-acceptance.md` 在有 Python 3.12 x64 與 Inno Setup 6.3+ 的建置機建置，再把 Setup 搬到另一台乾淨機 | 不涉及上傳，但建置機與驗收機要分開，建置步驟較多；本專案鎖定的 base／cpu 建置流程要再整理成操作表 |
| B. 一次性私有測試產物 | 在 CI 產出短期保留、只有你能下載的測試 Setup 與 cpu ZIP | **等於上傳 CI artifact，違反目前「先不上傳」與 AGENTS.md 界線，需要你明確核准**；核准時要同時定保留天數與刪除時間 |
| C. 先不做乾淨機驗收 | 維持現狀 | `release_ready` 維持 F，B4 與大階段 C 無法交付 |

建議：若你有可用的 Windows 機器，選 A；要快速做，才考慮 B，並由你明確核准。

### 0.1 選 A 的實際情況（2026-12-14 使用者選 A 後查證）

使用者 2026-12-14 選 A（自己建置，仍不上傳）。對照 `.github/workflows/windows-base-validation.yml` 與 `scripts/run_windows_base_ci.py` 後，發現 A 沒有現成的單一指令：

- 候選版（2026-12-24 起為 Z `adee77e6ddb569de5444ba299319e82885da7652`，固定分支 `claude/f8z-adee77e`；2026-12-21 至 12-23 為 Y `f411afaa…`；下方歷史查證針對 X′ `69d3a7c4655ebf5bcea5aa8023ff6e4e118023d8`）的基本包不是用 `packaging/build-windows.ps1` 建的。那支腳本建的是舊的 Desktop 開發預覽（`desktop.spec`、`windows-installer.iss`），不是 base 候選。
- base 候選走 `scripts/run_windows_base_ci.py --inputs <輸入> --output <輸出> --installer`。`--inputs` 是原生 OCR 候選與模型，目前由 CI 的 Linux 工作（ubuntu-24.04，`scripts/fetch_windows_ci_inputs.py` 加 `scripts/build_minimal_native.py`，需 cmake、ninja）產生，再以隔日到期的 CI artifact 傳給 Windows 工作。在你的機器上要自行重現這一段，需要 Linux 或 WSL 環境，並能連到固定的官方來源。
- `run_windows_base_ci.py --installer` 是為可拋棄的 CI 機設計，會真的安裝、修復、移除，並拒絕已有安裝或捷徑的機器。要在你的機器上用，要放在可拋棄的建置機，不能放在日常機器。
- cpu 另走 `windows-cpu-validation.yml` 的 `scripts/run_windows_cpu_ci.py`，同樣是 CI 導向。

結論：A 可行，但需要先把「在使用者自己的 Windows 加 WSL 上建出 base Setup 與 cpu ZIP」整理成一份可操作的建置手冊並實測。這是下一個小工作；在它完成前，這份清單的第 2、3 節沒有可用的安裝包。

另一個取捨：若你覺得整理建置手冊成本太高，可改選 B（私有短期測試產物），但那需要你另行明確核准。

## 1. 機器條件

- x64 Windows 10（版本 1903 以上，base 安裝程式門檻 10.0.18362）或 Windows 11；全新或還原到乾淨快照的實機或 VM。
- 標準使用者帳戶（不要用系統管理員安裝）。
- **沒有** Python、Visual Studio、Inno Setup 或任何開發工具；`python`、`py` 命令不存在，也沒有 Microsoft Store 的 Python 別名。
- 驗收離線項目時中斷網路；首次啟動前先中斷。
- 記錄：Windows 版本與組建號、CPU、RAM 大小、是否 VM、帳戶類型、是否有 NVIDIA 顯卡（GPU 本輪不驗）。

## 2. base 驗收步驟

2026-12-15 對照 `packaging/base-installer.iss` 與 `src/desktop_app/diagnostics.py` 更正：base 的名稱、路徑與自我檢查指令和舊的 Desktop 預覽不同，**不要用 `packaging\verify-windows-install.ps1`**（它啟動的是舊的 `MarkItDownDesktop.exe`，路徑也是舊的）。

| 項目 | base 的實際值 |
| --- | --- |
| Setup 檔名 | `MarkItDownBase-Setup-1.0.0-windows-x64.exe`（Preview 時代為 0.19.1 檔名） |
| 安裝位置（預設，每使用者） | `%LOCALAPPDATA%\Programs\MarkItDownBase`（舊 Preview 為 `MarkItDownBasePreview`，與新版並存，需另行解除安裝） |
| 主程式 | `MarkItDownBase.exe` |
| 開始功能表 | `MarkItDown Base` |
| 最低 Windows | 10.0.18362（Windows 10 1903）；先前寫的 1809 是舊 Desktop 預覽的門檻 |
| 解除安裝程式 | 安裝目錄內的 `unins000.exe`，或「設定 → 應用程式」 |
| 安裝介面語言 | 英文（程式介面為繁體中文） |

1. 核對 Setup 的 SHA-256 與建置者提供的一致（記錄檔名、大小、雜湊）。
2. 以標準帳戶執行 Setup，用預設路徑，不要求系統管理員。記錄安裝是否成功與用時。
3. 內建自我檢查，輸出到**新**檔案（檔案已存在會被拒絕）。在 PowerShell：

```powershell
$exe = "$env:LOCALAPPDATA\Programs\MarkItDownBase\MarkItDownBase.exe"
$report = "$env:USERPROFILE\Desktop\base-selftest-01.json"
$p = Start-Process -FilePath $exe -ArgumentList '--self-test','--report',"`"$report`"" -Wait -PassThru
$p.ExitCode
```

   Y 起（Z 亦同）程式為視窗模式（`console=False`），PowerShell 直接執行不會等它結束，`$LASTEXITCODE` 不可靠，所以改用 `Start-Process -Wait -PassThru` 讀 `.ExitCode`。

   `0` 表示四語健康與內含掃描 PDF 檢查通過，`1` 表示有檢查失敗，`3` 表示安裝未完成、需重跑 Setup。報告裡的 `complete` 要是 `true`。
4. **離線首次啟動**：斷網後從開始功能表開 `MarkItDown Base`，確認能開啟、介面為繁體中文。
5. 離線轉換（每項記錄通過與否、結果是否合理）：
   - 原生 PDF。
   - 掃描 PDF 或圖片的 OCR：繁中、英文、日文、韓文各一份（用你自己的測試檔，內容不要放進 repo）。
   - 路徑和檔名含中文的輸入與輸出。
   - Y 起新增（F1～F6）：不應出現 cmd 視窗；重複轉換自動編號（`名稱(1).md`）；輸出檔名去原副檔名；圖片另存與 PDF 版面裁切（預設關）。Z 另增 F8a～F8c（快速模式空輸出偵測、裁切框完整度、檔案清單與介面小項）。細節見 [clean-machine-test-manual.md](clean-machine-test-manual.md) 4.1、4.7、4.9～4.13。
6. RAM 設定：確認可調整並生效（RAM 為軟性預算，不是硬上限）。
7. **修復**：重新執行同版 Setup，確認修復成功、設定與資料保留。
8. **移除**：解除安裝，確認安裝目錄受管檔案移除、開始功能表消失、使用者設定與輸出保留。
9. 重開機後再啟動一次並完成一次轉換。

注意：此 Setup 是自行建置的，**未簽章**，Windows SmartScreen 可能顯示「未知的發行者」警告，這是預期現象，請記錄但不要當成失敗；不要為了通過警告而關閉系統防護。

## 3. cpu 驗收步驟（選配 CPU OCR）

前提：base 已安裝並通過。

1. 取得 cpu ZIP（取得方式同第 0 節）並核對 SHA-256。
2. 依 `docs/windows-cpu-recovery.md` 與 `docs/windows-cpu-ci.md` 的步驟，用桌面程式的選配元件管理離線匯入 cpu ZIP。**測試通道的目錄與簽署是暫時用途**，若無已簽署的目錄，這一步要先確認取得方式；目前 12c2 簽署依你的決定沒有執行，要驗 cpu 就需另行核准簽署。
3. 啟用 CPU OCR 後端，確認介面顯示限制說明：「簡中僅以公開範例驗證，不等於您自己的簡中文件」。
4. 離線轉換：繁中、簡中、英文各一份掃描檔，記錄結果與是否合理（簡中在這裡是第一次用你自己的檔案驗，結果對你判斷 v4 去留有用）。
5. 移除選配元件，確認使用者資料保留。

## 4. 要收回的結果（交給協調者）

每一項只要「通過／未通過」加一行備註，不要附真實文件內容或截圖裡的私人資訊：

- 機器條件（第 1 節）。
- 兩份驗收報告 JSON（`verify-windows-install`、`--self-test`），可直接貼文字。
- 第 2、3 節每一步的結果。
- 你對下列限制的確認（登記表要求使用者確認）：ONNX 繁中品質未達標、RAM 為軟性預算、GPU 未驗、簡中僅以公開範例驗證、第一次使用者自己的簡中結果。

收到結果後，協調者會依 AGENTS.md 的證據規則，只在 repo 存小型證據目錄（README、manifest、報告 JSON），再請你決定是否關閉 `base-clean-machine-manual` 與 `cpu-clean-machine-manual`。**證據只有你確認後才能關閉登記表**；關閉也不等於允許上傳，上傳另由 B3-13 決定。

## 5. 還沒有的東西

- 乾淨機的操作表已改為對照候選 Z（版號 1.0.0），尚未在 Windows 逐字驗證；`docs/windows-acceptance.md` 內的部分檔名與版號仍是舊的（例如 0.1.0）。
- 取得 Setup 的方式（第 0 節）尚未決定。
- cpu 驗收需要的簽署目錄尚未產生。
