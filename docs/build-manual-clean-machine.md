# 自行建置 base Setup 與 cpu ZIP（供乾淨機驗收）

2026-12-14 整理，依使用者選擇「A. 自己建置，仍不上傳」。這份手冊**只依現有腳本與 workflow 整理，沒有在 Windows 實測過**；每一步標明來源，實際跑的時候遇到與手冊不符的地方請回報，不要硬改腳本。搭配 [clean-machine-acceptance.md](clean-machine-acceptance.md) 使用。

## 先決限制

- 建置結果是 X′（`69d3a7c4655ebf5bcea5aa8023ff6e4e118023d8`）的**重新建置**。專案不承諾安裝包逐位元可重現，你建出的 Setup 雜湊不會等於 CI 的雜湊。驗收結論只代表「你這次建出的、記下雜湊的那一份」。
- 建置與驗收分開：**建置機**（要裝 Python、WSL、Inno Setup，且會被自動測試真的安裝／移除一次）與**乾淨機**（只拿到 Setup，不裝任何開發工具）是兩台。
- 不上傳：Setup、ZIP、模型都只留在你自己的機器。不要放進 repo、不要當 CI artifact、不要貼到公開位置。
- 取得來源：`git clone` 後 `git checkout 69d3a7c4655ebf5bcea5aa8023ff6e4e118023d8`，核對 `git rev-parse HEAD` 是這 40 碼。

## 建置機需求

- x64 Windows 10／11，可拋棄或專用（`--installer` 會真的安裝與移除，且遇到已有註冊或捷徑就拒絕）。
- Python **3.12 x64**（控制端只接受 CPython 3.12）。
- Inno Setup 6.3+，預設路徑 `C:\Program Files (x86)\Inno Setup 6\ISCC.exe`。
- WSL2 的 Ubuntu 24.04（建 Windows 原生 OCR 輸入用，見步驟 1）。
- 可連到固定的官方來源（腳本逐一核對雜湊，來源不符就失敗）。
- 磁碟與時間：PyInstaller 與驗證約需數 GB；CI 的逾時為 30 分鐘，你的機器可能更久。

## 步驟 1：在 WSL 建原生 OCR 輸入（來源：windows-base-validation.yml 的 native-inputs 工作）

在 WSL 內、同一個 checkout（X′）的根目錄：

```bash
mkdir -p out/ci-logs
python3.12 -m venv .venv-ci
.venv-ci/bin/python -m pip install --require-hashes -r packaging/profiles/base-linux-build.txt
.venv-ci/bin/python -m pip install --no-deps --no-build-isolation ./vendor/markitdown .
python3.12 -m venv .venv-native-tools
.venv-native-tools/bin/python -m pip install --require-hashes -r packaging/native/ci-tools-linux.txt
.venv-ci/bin/python scripts/fetch_windows_ci_inputs.py --output out/native-inputs
.venv-ci/bin/python scripts/build_minimal_native.py --inputs out/native-inputs --work out/native-build --cmake "$PWD/.venv-native-tools/bin/cmake" --ninja "$PWD/.venv-native-tools/bin/ninja" --jobs 2 --report out/build-evidence.json
mkdir -p out/transfer
cp -R out/native-build/candidate out/transfer/candidate
cp -R out/native-inputs/models out/transfer/models
cp out/build-evidence.json out/transfer/build-evidence.json
```

`out/transfer` 就是下一步的 `--inputs`。把它複製到 Windows 的建置路徑（例如 `C:\build\inputs`）。注意：如果 checkout 放在 `\\wsl$` 網路路徑，Windows 端不要直接在那裡建置，請在 Windows 本機磁碟另做一份 X′ checkout。

需要 Python 3.12：Ubuntu 24.04 預設是 3.12。WSL 需安裝 `python3.12-venv` 與基本編譯工具；缺什麼套件以腳本錯誤為準，回報給我。

## 步驟 2：在 Windows 建 base 並產生 Setup（來源：run_windows_base_ci.py 與 check_windows_base_installer.py）

在可拋棄建置機的 PowerShell，X′ 根目錄、系統 `python` 為 3.12：

```powershell
$env:PYTHONUTF8 = '1'
python scripts/candidate_review.py --check-source --expected-source 69d3a7c4655ebf5bcea5aa8023ff6e4e118023d8
python scripts/run_windows_base_ci.py --inputs C:\build\inputs --output C:\build\out-base --installer
```

- `--output` 目錄必須不存在。
- 這條會：建 venv、鎖雜湊安裝依賴、PyInstaller 建 `dist\MarkItDownBase`、跑原生驗收、Qt 替換驗收，然後用 Inno 編譯 Setup 並在**這台機器**真的安裝、修復、移除。
- 不加 `--previous-source` 與 `--recovery`，那兩項需要固定的舊版 checkout，與乾淨機驗收無關。
- Setup 檔名格式 `MarkItDownBase-Setup-<版本>-windows-x64.exe`，編譯輸出在 `C:\build\out-base\installer-work\setup\`。**這個檔案在驗收結束後是否仍保留，我沒有確認過**；如果找不到，請回報，我會再查是否需要另外的只編譯步驟。
- 結束後看 `C:\build\out-base\reports` 的 `installer\installer-lifecycle.json` 與整體摘要；任何一步失敗就不要拿去驗收，並把日誌回報給我。
- 記下 Setup 的 SHA-256：`Get-FileHash <Setup> -Algorithm SHA256`。

## 步驟 3：cpu ZIP

- cpu 是選配元件。現有流程（`scripts/run_windows_cpu_ci.py`、`windows-cpu-validation.yml`）建出 worker 並用**臨時測試簽章**在 CI 內離線匯入驗證；它不產生可給你乾淨機用的、已簽署的目錄。
- 乾淨機要匯入 cpu，base 要用測試通道建置（環境變數 `MARKITDOWN_BASE_CHANNEL=cpu-test`，收錄測試政策與公鑰），而且 cpu 目錄要由對應金鑰簽署。你已決定先不簽署（12c2），所以**這一段目前沒有可行路徑**。
- 因此建議順序：先完成 base 驗收（步驟 2 加 acceptance 清單第 2 節），cpu 驗收在你另行核准簽署後再做；屆時再補 cpu 的建置與簽署手冊。

## 步驟 4：搬到乾淨機

用 USB 或內網分享複製 Setup（必要時一併複製 `SHA256` 值）。乾淨機只做 [clean-machine-acceptance.md](clean-machine-acceptance.md) 第 1、2 節。

## 已知未確認事項

1. 本手冊未在 Windows 實測。WSL 與 Windows 兩段的路徑轉換、`python` 指令名稱、權限提示都可能需要調整。
2. Setup 在驗收完成後是否保留（步驟 2）。
3. 建置機若已有 Python 3.13 等多版本，需確保 `python` 是 3.12。
4. 這份手冊沒有改任何腳本或隨包檔，也沒有觸發任何 workflow。
