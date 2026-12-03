# B3-7 CPU 測試通道設計

2026-11-24 初稿，2026-12-03 修訂（台北）。設計依 2026-11-21 的 B3-D2，本次核對 `main` `033c5b7`。供 Claude reviewer 查驗及 Claude 撰寫逐步教學。實作的前提是設計查驗完成，以及使用者回報已建立金鑰及 Actions secret。[B3-D2 固定紀錄](../../../history/status/2026-11-21-b3-decisions.md)

**B3-7b 只交付 hosted Windows 驗收。** CPU ZIP、Setup 與模型只留在建置 runner 的工作區。簽署目錄 JSON 只有描述、雜湊與簽章，可以作為 CI artifact 保存。使用者要等 B3-12／13 完成，且另行決定是否放寬 AGENTS.md 的上傳限制並通過既有再散布與公開門檻後，才有成對檔案可在自己的電腦上實機測試。[AGENTS.md](../../../../AGENTS.md)

## 信任根與金鑰

| 項目 | 設計 |
| --- | --- |
| 通道 | 介面名稱「CPU 元件測試通道」。`catalog_id = markitdown-cpu-test`、`policy_version = 1`、`minimum_revision = 1`。初始 `key_id = cpu-test-2026-01`。版本下限由基本包提供。 |
| 演算法 | Ed25519，沿用目前的 Python `cryptography`。驗證端將 OpenSSH 公鑰解碼為 32 bytes，簽章為 64 bytes，再以帶補位的標準 Base64 寫入封套。 |
| 公鑰 | 後續實作放在 `src/desktop_app/components/test_channel.py`，保存 `ssh-ed25519 <Base64 公鑰>` 兩段文字，省略註解。以 `load_ssh_public_key` 讀取，確認型別後將原始 32 bytes 交給 `TrustPolicy.keys`。公鑰及指紋可公開，由 repo 的程式審閱固定到基本包。 |
| 私鑰 | 一次性產生的 OpenSSH Ed25519 私鑰，檔案以 `-----BEGIN OPENSSH PRIVATE KEY-----` 開頭。CI 嚴格解碼 Base64 後，先將私鑰文字的 CRLF 正規化為 LF，再用 `load_ssh_private_key(..., password=None)` 載入。由私鑰導出的公鑰須符合已審閱的 repo 公鑰及 key ID。 |
| Actions secret | GitHub Environment `cpu-test-signing` 的 **`CPU_TEST_ED25519_PRIVATE_KEY_B64`**。值是整份 OpenSSH **私鑰檔的原始 bytes** 經標準 Base64 編碼後的一行，保留末端補位，不加引號、不附換行。Base64 本身沒有加密。使用者自行設定這個 secret，設計與驗收不假定它已存在。 |

### Windows 一次性操作草案

**給教學者的前言**：這一輪只準備 B3-7b 在 hosted Windows 的簽署驗收。設定 secret 後仍須等 B3-12／13 獲准分發對應的基本包與 CPU ZIP，才可在自己的 Windows 電腦離線安裝。

Windows 10／11 提供 Windows PowerShell、`Set-Clipboard` 與 OpenSSH Client 選用功能。先開啟「開始」搜尋 **Windows PowerShell**，貼上 `Get-Command ssh-keygen.exe` 再按 Enter。若找不到，從 Windows「設定 → 選用功能 → 檢視功能／新增功能」安裝 **OpenSSH Client（OpenSSH 用戶端）**，重新開啟 PowerShell 再查一次。若沒有安裝權限，請 IT 在這台電腦安裝，或者在組織核准且已裝 OpenSSH Client 的 Windows 電腦自行完成整段操作。金鑰操作可用一般帳號執行，所需工具只有 PowerShell 和 OpenSSH Client。

1. 將下列整段貼到 PowerShell。它會在目前使用者的本機資料夾建立測試通道金鑰，既有金鑰不會被覆寫。`ssh-keygen` 詢問 passphrase 及確認時，各按一次 Enter，讓 Actions 能以這一個 secret 非互動簽署。私鑰留在受保護的本機使用者目錄。請避開共用、雲端同步或會自動備份到外部的資料夾。

   ```powershell
   $folder = Join-Path $env:LOCALAPPDATA 'MarkItDown-KeySetup'
   $key = Join-Path $folder 'cpu-test-ed25519'
   if ((Test-Path -LiteralPath $key) -or (Test-Path -LiteralPath "$key.pub")) {
       throw '已存在金鑰，請沿用既有檔案。'
   }
   New-Item -ItemType Directory -Path $folder -Force | Out-Null
   ssh-keygen.exe -t ed25519 -f "$key" -C "MarkItDown CPU test channel"
   if ($LASTEXITCODE -ne 0) { throw '金鑰建立失敗。' }
   Get-Content -LiteralPath "$key.pub"
   ssh-keygen.exe -E sha256 -lf "$key.pub"
   ```

2. 只提供畫面上 `ssh-ed25519` 開頭的**公開金鑰**與下一行的 `SHA256:` 指紋給實作者，供審查寫入 repo。需要重新顯示時，開啟新的 PowerShell，直接貼上整段。

   ```powershell
   $publicKey = Join-Path $env:LOCALAPPDATA 'MarkItDown-KeySetup\cpu-test-ed25519.pub'
   Get-Content -LiteralPath $publicKey -ErrorAction Stop
   ssh-keygen.exe -E sha256 -lf $publicKey
   ```

3. 在 repo 的 **Settings → Environments** 建立 `cpu-test-signing`，將可使用的 deployment branch 限為 **`main`**。2026-12-03 GitHub API 確認此 repo 是公開的個人專案。依 GitHub 現行方案說明，公開 repo 可使用 **Required reviewers**，無需知道帳號的付款方案。單人維護時，把自己的 GitHub 帳號加為 Required reviewer，**確認沒有勾選 Prevent self-review**，才能覆核自己啟動的 run。覆核時核對工作流程與提交。如果遷到私人 repo，先重查新方案是否提供此功能。這次只讀查詢時，尚未看到 `cpu-test-signing` 環境。
4. 到 Windows **設定 → 系統 → 剪貼簿**，關閉「剪貼簿歷程記錄」與「跨裝置同步」。在 GitHub 的 **Environment secrets → Add secret** 輸入 `CPU_TEST_ED25519_PRIVATE_KEY_B64`。貼上下段後，到 GitHub 的 **Value** 欄按 Ctrl+V 並儲存。

   ```powershell
   $key = Join-Path $env:LOCALAPPDATA 'MarkItDown-KeySetup\cpu-test-ed25519'
   Set-Clipboard -Value ([Convert]::ToBase64String([IO.File]::ReadAllBytes($key)))
   ```

5. 確認 GitHub 的 Environment secrets 清單已顯示該名稱。在 Windows **設定 → 系統 → 剪貼簿 → 清除剪貼簿資料 → 清除**，再用 **Win+V** 按「全部清除」（如果開啟歷程而且該按鈕可用）。若曾將敏感項目釘選，先取消釘選再清除。用新文字覆寫只會換掉當前剪貼簿內容，Win+V 的歷程項目可能仍在。接著把下段貼到 PowerShell，刪除無副檔名的本機私鑰，保留 `.pub`。輪替時先歸檔舊 `.pub` 或使用新檔名，再產生新金鑰並更新基本包。

   ```powershell
   $key = Join-Path $env:LOCALAPPDATA 'MarkItDown-KeySetup\cpu-test-ed25519'
   Remove-Item -LiteralPath $key -ErrorAction Stop
   ```

6. 回報「secret 已設定」及第 2 步的公開資料即可。失敗時回報發生在哪一步與錯誤畫面，先遮住 secret 的 Value 欄與任何可能的私密字串。私鑰、Base64 與剪貼簿內容不得貼到對話、Issue、PR、repo 或 CI 記錄。

來源與按鈕名稱供教學者核對。[Microsoft OpenSSH 安裝說明](https://learn.microsoft.com/windows-server/administration/openssh/openssh_install_firstuse) · [GitHub Environment 設定](https://github.com/github/docs/blob/main/content/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments.md) · [Required reviewers、方案與 self-review](https://github.com/github/docs/blob/main/content/actions/reference/workflows-and-actions/deployments-and-environments.md)

## 目錄、簽章與 ZIP

沿用現有目錄驗證器的 schema 1 封套。**`cpu-test-catalog.json`** 頂層只有 `payload` 和 `signature`，離線匯入只需選一次目錄檔。B3-7b 可保留簽署目錄與驗收報告 artifact。其內容只有描述、指紋及簽章，未包含 worker、Setup 或模型。打包來源 `component.json`、簽署目錄與 ZIP 均不內嵌在基本包。[目錄驗證器](../../../../src/desktop_app/components/catalog.py)

目前的 CPU 重建流程不保證可重現。每次重建的 ZIP 雜湊都應視為不同，**每份目錄只能與同一次建置產生、SHA-256 與長度相符的 ZIP 成對**。即使原始碼提交和元件版本相同，也不能把已保存的目錄 JSON 拿去配下一次建置的 ZIP。B3-12 負責設計成套產出與 release gates，B3-13 在使用者另行批准上傳、且條件全數通過後才分發整對檔案。

| 欄位 | 固定契約 |
| --- | --- |
| `payload.schema_version`、`payload.catalog_id`、`payload.trust_policy_version` | 各為 `1`、`markitdown-cpu-test`、`1`。三者必須符合基本包內的政策。 |
| `payload.revision` | 正整數。實際簽署採 GitHub 的 repo 範圍 `github.run_id` 作候選值，獨立於會在新 workflow 重置的 `github.run_number`。腳本硬性要求 `GITHUB_RUN_ATTEMPT` 等於 `1`，並核對候選值至少等於內建 `minimum_revision`，且嚴格大於受保護 `main` 中已發布的最高版次。失敗後開新 run。 |
| `payload.issued_at`、`payload.expires_at` | UTC `YYYY-MM-DDTHH:MM:SSZ`，由 CI 時鐘產生，測試通道最長有效 30 天。驗證沿用目前 5 分鐘的時鐘誤差容許與到期即拒絕，另限制簽署與驗證兩端的最長有效期。 |
| `payload.components` | 一筆完整的 `ComponentSpec`，限 Windows x64 `onnx-cpu-ocr`。簽章綁定版本、相容範圍、`package_sha256`（整個 CPU ZIP）、`download_bytes`、解壓容量、逐檔大小與雜湊、能力與健康探針等完整資訊。 |
| `signature.algorithm`、`signature.key_id`、`signature.value` | 分別為 `ed25519`、`cpu-test-2026-01` 與 Base64 簽章。使用現有 `canonical_json(payload)` 的 UTF-8 bytes 簽署，鍵排序且無額外空白，不簽任意原始 JSON 排版。 |

`minimum_revision` 在基本包內的 `TrustPolicy`。匯入的目錄只能宣告自己的 `revision`。實作時在受保護的 `main` 留一份按 `catalog_id` 區分的已發布版次紀錄。B3-7b 未分發時最高值為 0。B3-12／13 公開前在序列化的流程重讀這份紀錄、再比一次版次，並將該次公開版次寫入受保護的紀錄。不得使用短效 artifact 或新 workflow 的 `run_number` 當版次記憶。候選低於下限、低於或等於已發布版次、來源紀錄缺失、或 run 為重跑時均拒絕。[GitHub Actions run 欄位](https://github.com/github/docs/blob/main/content/actions/reference/workflows-and-actions/contexts.md)

簽署端從已審閱範本產生 `ComponentSpec`。固定完整 `source_url`（初始沿用 `https://example.invalid/markitdown-development/onnx-cpu-ocr-development.zip`）、Windows x64、元件與協定、授權及資源欄位，並拒絕額外欄位。測試通道只有上述保留網域可作為描述來源，網路入口另受 `offline_only` 拒絕。ZIP 指紋、長度與逐檔清單來自下節核對過的同一次建置紀錄。[元件描述](../../../../src/desktop_app/components/contracts.py) · [現有封裝工具](../../../../scripts/package_cpu_worker.py)

## CI 建置與簽署隔離

真實私鑰的流程限手動從保護分支 `main` 啟動。建置及簽署使用兩個獨立 job，各在自己的 runner 上執行。

| Job | 責任與可交換資料 |
| --- | --- |
| `build_and_verify`（hosted Windows） | 不引用 `cpu-test-signing` 或私鑰。安裝鎖定依賴，建置凍結基本包及 CPU worker、製作 ZIP，全部留在此 runner。先將 packager 的描述與第二個唯讀驗證步驟獨立算出的 ZIP SHA-256、長度及 ZIP 逐檔清單逐項比對。確認路徑集合、檔案大小、摘要與已審閱的成員規則一致。固定輸入的摘要要對鎖定資料，建置生成檔的摘要以獨立解包查驗為依據。只將提交、run ID／attempt、範本版本及這些元資料寫成有大小上限的 JSON artifact。 |
| `sign_catalog`（隔離 runner） | 唯一引用 Environment `cpu-test-signing` 的 job。同時檢查 `github.ref == 'refs/heads/main'`、事件為 `workflow_dispatch`、主提交及 run ID／attempt。只取得同 run 的元資料。對 ZIP 本體只接收 SHA-256 與長度，沒有 ZIP bytes。重新從兩份建置紀錄比對 SHA-256、長度、精確逐檔路徑／大小／雜湊及已審閱的欄位範本。重讀下載 artifact 的外層 digest 與 run 來源。以獨立的 CI 信任邊界核對資料，同時由建置 job 負責對實際 ZIP bytes 重算。任何不符即停。最後只返回 `cpu-test-catalog.json`。 |

兩個 job 同時排程，透過同一 run 的不可覆寫、固定名稱元資料 artifact 交換資料。GitHub Actions 的 artifact 完成上傳後可立即透過 REST API 讀取。簽署 job 在覆核後，以 `actions: read` 限時等候同 run 建置紀錄。核對 artifact ID、摘要、run ID、提交與 attempt，並限制解出來的 JSON 檔名與大小。建置 job 留在原 runner 限時等候簽署 JSON，收到後重新串流核對仍在本機的 ZIP SHA-256 和長度，再用真實凍結基本包匯入目錄與 ZIP 進行驗收。兩端不以 `needs` 等另一個 job 結束。一方逾時或收到不符的資料就停止驗收。簽署端信任受保護提交中的工作流程及建置紀錄。兩份紀錄的比對可查出資料不一致，無法替代對建置環境的信任。交換資料只有 JSON，**CPU ZIP、Setup、worker 和模型不會跨 job 傳遞或上傳**。[Actions artifact 的即時可用性與不可覆寫規則](https://github.com/actions/upload-artifact/blob/v4/README.md)

簽署 job 開始時即使用預先核可、以不可變 digest 固定的 Python 環境，內含現有鎖檔版本的 `cryptography==50.0.2`。此環境由另外的無 secret 流程準備及查驗。簽署 job 全程不安裝依賴、不建置、不執行建置 job 的任何檔案。用 `python -I scripts/sign_cpu_test_catalog.py` 啟動獨立腳本，只匯入標準函式庫及固定版本的 `cryptography`。腳本不 import 工作樹模組，並用測試核對 canonical payload 與應用程式的驗證器一致。私鑰只注入該簽署步驟的環境變數，在記憶體解碼及簽署，缺 secret、格式錯誤或公私鑰不匹配就拒絕。PR 的驗收使用臨時金鑰，正式簽署 job 不接收 PR 或外部任意輸入。

## 離線安裝

以下操作在 B3-7b 只由 hosted Windows CI 執行。實機使用者須等 B3-12／13 獲准交付同批套件。

1. 準備**內建測試通道公鑰的基本包**，以及同一次建置的 **`cpu-test-catalog.json`** 與 **CPU 元件 ZIP**。備妥後可斷網。公告的 SHA-256 可另行對照，程式仍逐一檢查目錄簽章與 ZIP 雜湊。
2. 安裝並開啟基本包。到「選配元件管理」，確認顯示「CPU 元件測試通道」，按「匯入簽章目錄」，選剛取得的 JSON。成功時顯示目錄版次與到期日。
3. 選清單中的 Windows CPU OCR 元件，按「匯入包檔並安裝」，選 ZIP，等待雜湊核對、交易安裝與健康檢查。ZIP 由程式解壓到受管資料夾。本階段停用「更新線上目錄」、「下載並安裝」與現行會走網路的「修復此版本」。
4. 回主畫面，明確選「受管 CPU OCR（選配、繁體品質未達標）」後再轉換。移除時回到「選配元件管理」，選「移除此版本」。元件安裝、停用或到期不改寫既有 OCR 後端設定。舊基本包未內建本通道的公鑰，需換用對應測試基本包。

## 既有程式接線

| 預計改動 | 責任 |
| --- | --- |
| 新的 `src/desktop_app/components/test_channel.py`、`components/catalog.py` | 封裝固定 Windows 測試通道公鑰、ID、版本門檻、最大目錄效期及 `offline_only`。沿用 `TrustPolicy` 的簽章、來源 origin、容量與驗證。若加新欄位，保持現有預設，並讓 pickle／spawn 保留相同政策。 |
| `components/management.py`、`components/network.py`、`components/downloads.py` | `TrustedSource(policy, catalog_url=None)`。在服務層擋掉線上更新及下載路徑（含會走網路的修復），並在發出網路請求的共用入口檢查 `offline_only`，包括測試注入 opener 的分支。離線沿用 `DownloadService.import_offline`、包檔 SHA-256、C06 staging 與健康探針。原樣保留受管檔案完整性、鎖及租約。 |
| `desktop.py`、`component_dialog.py`、`cli.py`、`diagnostics.py` | 在 Windows 的正常應用入口建立同一個固定信任政策，從既有 `ManagedContext` 傳給轉換子程序。保留固定測試 fixture 的注入接口。介面與診斷顯示「測試通道」，診斷只列可公開欄位，例如通道 ID、版次及到期。 |
| `docs/component-management.md`、新增簽署腳本及專用 Actions workflow | 實作後更新「未發布正式目錄」段落與離線操作，沿用現有授權和包檔來源。簽署腳本可預計放 `scripts/sign_cpu_test_catalog.py`，專用 workflow 可預計放 `.github/workflows/windows-cpu-test-catalog.yml`，B3-12 接上同一簽署路徑。 |

測試版基本包只帶公開金鑰與政策程式碼。測試入口的靜態 Python import 供 PyInstaller 收錄。Hosted Windows 以凍結封存清單及安裝後逐檔清單驗證收錄範圍。共用 `ComponentManagement` 保留現有開發 fixture 行為，目錄、環境變數或使用者設定都不能為測試通道新增金鑰或 URL。定版前把基本包的 Python 模組與包內雜湊變化交 B3-9 重新核對。

## 重放、復原與撤銷

- 目前 `CatalogVerifier` 的已見版次在記憶體。設計沿用原子儲存方式，由測試通道專用的本機簽章目錄（例如 `component-catalog-markitdown-cpu-test-v1.json`）提供跨重啟的已見紀錄。在既有管理鎖內核對**已存目錄的簽章、通道、政策版本與內容**，以其版次和 canonical payload SHA 設定拒絕門檻。已存目錄即使過期也只可提供版次紀錄，不能授權安裝或執行。新目錄先完整重驗，再以原子替換一併提交內容和已見版次。跨程序拒絕低版次或同版次不同 signed payload，允許重匯仍有效的同版同內容。
- 本機目錄損毀時，先停用受管 CPU 工作並在「選配元件管理」顯示「重設損毀的測試目錄」。此操作由本機資料的管理者主動選取並確認警告，僅在已存檔驗證確定損毀、同一程序及其他程序均無維護或 worker 租約時，在管理鎖與排他 worker guard 下將壞檔移到本機隔離備份，保留其他資料與已安裝內容。重設會失去該機的已見版次，**防回滾下限降到基本包內建的 `minimum_revision`**。管理者從核准來源取得最新有效目錄、核對公告指紋後重新匯入。一般匯入、過期或健康檢查失敗不會自動重設。
- 乾淨安裝、明確重設或手動回滾本機資料後，沒有已見版次可比較。只要高於或等於內建下限，任何仍有效的既有簽章目錄都可能在最長 30 天內重放。若舊目錄配對的 ZIP 有已知漏洞，離線程式只能透過**換新版基本包並提高內建 `minimum_revision`** 擋掉尚未到期的舊版次。受管資料的本機紀錄也無法防止被刻意刪除、回滾或時鐘被竄改。
- 到期、錯簽、他鑰、政策版本不符、撤銷或版次倒退的目錄無法授予安裝、修復與新的 worker 租約。保留受管版本的授權查看與安全移除，基本包轉換可用。輸入同版內容的判定只比較已簽的 payload，不比較 JSON 空白。
- 目前可用的撤銷機制是金鑰級 `revoked_keys` 與版次下限 `minimum_revision`。若要撤銷單一目錄或單一版次，須換新版基本包，把 `minimum_revision` 提高到該版次之上，較低版次也會一起失效。
- 預防性輪替可讓新版基本包的 `TrustPolicy.keys` 同時固定舊、新兩把公鑰，各用不同的 `key_id`。將 CI 切換為新金鑰簽署（兩把公鑰共存期間仍只簽一個 key ID），讓使用者更新並匯入後，再發新版移除或撤銷舊 key。交接期不放寬版本下限。若已知外洩，直接撤銷舊 key。
- 私鑰外洩可讓持有者替仍信任此金鑰的舊基本包簽偽造目錄，裝上的 worker 以使用者身分執行。先停用簽署 job、刪除舊 secret 並撤下可控的下載入口。再出新版基本包，撤銷舊 key ID，固定新公鑰、提高政策版本，並把內建版次下限定在已知合法簽署的最高版次之上。新版使用對應政策版本的新目錄路徑，排除已撤銷的舊快取。更新後重新匯入新目錄才允許新的工作。刪除 secret 無法遠端更新離線舊安裝，也無法使曾經散布的檔案消失。最長效期只約束一份目錄，持有外洩私鑰的人仍能持續為舊版基本包簽新的目錄。
- 正式通道使用獨立 ID、金鑰、簽署環境及版次紀錄。建置期以明確的測試輸入才編入 `markitdown-cpu-test`。正式及預設公開基本包要從封裝輸入排除測試政策模組及公鑰，不接受執行期切換。release gates 查實際成品的凍結模組、政策 ID 與公鑰指紋，查到測試政策或公鑰即拒絕公開。用誤把測試模組或公鑰放進正式包的反例證明 gates 會失敗。B3-13 若要公開的是**清楚標示的測試版**，由使用者另行核准其測試產物類型和上傳條件。使用者只能匯入簽章目錄及 ZIP。

## 驗收與交付拆分

| 驗收層 | 要求 |
| --- | --- |
| Linux／Qt 單元與整合 | 核對正確簽章、只改 ZIP 一個位元、簽章損毀、signed payload 被改、到期（含剛好到期）、過長有效期、高於及低於內建下限、同版換內容、他鑰冒用 key ID、撤銷 key、雙公鑰共存與通道不符。覆蓋重啟後的倒退、舊目錄過期仍保留版次、損毀時確實阻擋且只能明確重設、重設後仍保留內建下限、取消／失敗保留已存目錄及離線底層無網路。 |
| 簽署與交接反例 | 缺 secret、公私鑰錯配、OpenSSH CRLF 私鑰正規化後正確簽署、錯誤行尾或 Base64 被拒。`github.run_attempt` 不等於 1 或缺值須被簽署腳本拒絕。重建 workflow 使 `run_number` 從 1 重新計數時，也不能以低於下限或低於／等於已發布最高版次簽署。對範本的各固定欄位逐一作反例，包括改動 `source_url`、平台、架構或逐檔雜湊、增刪成員或欄位、改 ZIP 摘要或長度、摘要與獨立建置查核不一致，以及跨 run／跨提交／跨 attempt 取得元資料。 |
| Hosted Windows 2022 | PR 用臨時金鑰。實作合併後在受保護的 `main` 用兩個 job 驗收實際內建公鑰、實際環境簽署與同批凍結包。Windows 確認 GUI 匯入、OCR 固定樣本、移除及基本轉換，再試同提交重建但不配對的 ZIP 被拒。只有目錄、元資料及驗收報告可保存，實體 Windows 依 B3-12／13 的交付及大階段 C 驗收。 |
| 包件及流程 | 核對測試包只含固定公鑰，無目錄、簽章封套、來源 `component.json` 或私鑰。正式包誤含測試政策即在建置期或公開 gates 被拒。CI 及診斷輸出無 secret。完整回歸、測試計數及既有 gates 在實作時驗證。 |

建議 **B3-7 用兩個 PR**，以 B3-7a 設計、B3-7b 實作各一次。設計 PR 只交本說明與交接紀錄。實作 PR 在使用者回報金鑰與 secret 完成後，按提交拆成「讀取端（固定公鑰、政策、介面與診斷）」及「CI 簽署、文件與驗收」，由 Claude reviewer 整體複查。只有實作 PR 的讀取端會改變基本包程式與信任模型。CI 簽署腳本、workflow 和證據留在建置端。B3-9 仍負責重定候選，B3-12／13 各照既定計畫處理產出與公開。

本輪在 Linux 以一次性 OpenSSH fixture 驗證 Base64 傳輸格式、公私鑰一致、Ed25519 簽名與修改 payload 後被拒。修訂時另以臨時 Linux fixture 模擬 OpenSSH CRLF 並在 `cryptography 50.0.2` 驗證正規化後能簽署。臨時檔已刪除。Windows PowerShell、剪貼簿介面與跨 job 往返尚未實測。簽署與應用程式實作、實際 secret 設定及凍結包驗收留待後續。
