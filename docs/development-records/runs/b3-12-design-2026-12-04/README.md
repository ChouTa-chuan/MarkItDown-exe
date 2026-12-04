# B3-12 測試版產出流程設計

2026-12-04（台北）。查對 `main` 的 `718925c826df58645ab45bba251765560a7f553e`、候選定版、B1b 測試包與 B3-7b 簽署契約。成果是成套驗證及交付方案，供 Claude reviewer 查驗。本文的新增腳本、欄位、門檻常數及排程均為設計。未執行建置、簽署、公開 dispatch 或 hosted Windows 驗收。**任何 Setup、worker、模型或含這些資料的 ZIP 上傳均待使用者另行授權，包含 CI artifact。** [AGENTS.md](../../../../AGENTS.md) · [STATUS.md](../../../../STATUS.md) · [證據 manifest](manifest.json)

2026-12-04 依查驗意見修訂第 4、5 節。另對照當時仍開啟的 b2-2 PR 群組與 GitHub 排隊文件。兩個階段的 workflow 接線及金鑰輪替流程待實作驗證。[b2-2 PR #72](https://github.com/ChouTa-chuan/MarkItDown-exe/pull/72)

## 1. 固定來源與對照基準

現行 A13b／B1b 固定內容提交 `b17d51bc99f8402f16b99f98bbe3b3370530bc6c`。Windows base workflow 將應用程式與控制端分開 checkout。B1b 從原 Windows 候選 run 取回 `bundle-provenance.json`，以 A13b source review 的 `provenance_report_sha256` 核對，再逐檔比對重建內容，最後以安裝生命週期收據綁住本輪 Setup SHA-256。控制端的 `PUBLIC_UPLOAD_ENABLED` 為 `False`。舊的基準 run、期限後的精簡退路與舊分發授權只對應原 B1b。[B1b 流程](../../../base-test-build.md) · [base workflow](../../../../.github/workflows/windows-base-validation.yml) · [基本包驗證腳本](../../../../scripts/base_test_build.py) · [A13b 基本包審閱](../a13b-fixed-review-2026-11-18/base-source-review.json)

| 名稱 | 定義與使用方式 |
| --- | --- |
| **候選提交 X** | STATUS C 節 B3-9 指定內容變更全合併後選定同一個完整 Git SHA，一起重定 base 與 cpu。X 的數值、兩個 Windows run 與報告雜湊目前未定。B3-6 的模型、字表與其何時排除 v4、B3-7 的包內通道政策和授權檔都會影響 X。由 B3-9 記錄並由 reviewer 核對。到 B3-13 由使用者確認公開的範圍確為該候選。 |
| **控制提交 S** | B3-12／13 工作流程從受保護 `main` 啟動時的 `GITHUB_SHA`。S 包含受審閱的流程、簽署程式、版次範本、義務登記與 X 的固定指標。可晚於 X。建置與驗證紀錄的 `commit` 依 b2-1 保持 S，與 GitHub run 對應。B3-12 的比對報告另記 `candidate_source=X`，兩個 checkout 各自驗證。 |
| **base 原始 provenance** | 固定 B3-9 該 profile 的 run ID、artifact ID／名稱、報告相對路徑、原始報告 SHA-256、inventory SHA-256、純 Python 模組雜湊、Windows／架構與建置 profile。**正式包的 `test_channel=none`、測試通道基本包 `test_channel=cpu-test` 是不同位元組。** B3-9 若只取得正式包基準，公開成套前先為同 X 的實際測試包 profile 補完整 provenance 與合法性對照。 |
| **cpu 原始 provenance** | 以同一個 X 的 Windows CPU 候選 run 固定來源審閱、原始 `bundle-provenance.json`、inventory、純模組清單、ZIP 描述和套件指紋。報告原件可在到期前另存已驗雜湊的純文字 JSON。缺任一 profile 的完整、匹配基準，就阻止公開，直到證據重新固定。 |

待確認的是**對外基本包的實際 profile**。B3-7b 使用 Core（不含 Tesseract）的 `cpu-test` 包做 hosted 驗收，B1b 的使用者版本帶四語 Tesseract，且驗成 `test_channel=none`。若 B3-13 要保留四語離線能力，建議選帶 Tesseract 的 `cpu-test` 測試包，B3-9 須固定這個 profile 並核對 C 節的 base 義務覆蓋。若使用者選 Core，需用 Core 的正確 provenance、生命週期與限制說明。若兩者都要交付，需逐 profile 審閱並明列哪一包與 CPU 配對。普通正式包的測試政策隔離驗證照現行規則執行。Core 與整合版在 b2-2／B3-12 的實際可用性均待 hosted Windows 證據確認。[B3-7 設計](../b3-7-cpu-channel-design-2026-11-24/README.md) · [元件管理與通道隔離](../../../component-management.md) · [Windows CPU 候選 workflow](../../../../.github/workflows/windows-cpu-validation.yml) · [候選審閱](../../../../scripts/candidate_review.py)

## 2. 成套資訊、來源與操作

`.github/workflows/windows-cpu-test-catalog.yml` 是 b2-2 指定入口。於本次查對提交尚無該 workflow，已合併 b2-1 提供簽署腳本、範本、版本檔及交接契約。B3-12 建議沿用兩個 job。由 `build_and_verify` 在同一 hosted Windows runner 建立、保管並驗證本輪所有 payload。由 `sign_catalog` 只讀同一 run 的 `build-record.json` 與 `verify-record.json`，比較 ZIP SHA-256、長度及元件清單後，以既有簽署器產生 `cpu-test-catalog.json`。建置 job 取回目錄，再以本地仍留存的 ZIP 串流重算 SHA-256／長度，跑真實安裝與 OCR。兩 job 無 secret 的建置、簽署步驟注入 secret、同 run 元資料 digest／來源查驗及等待邊界照 b2-2 契約。B3-7b 資料交換／簽章 artifact 維持 7 天。B3-12 分支 dispatch 只留報告，流程不索取真實 secret。現行 B1b 用 `windows-ocr-ci-inputs` 傳模型。B3-12 須讓所需 OCR 輸入從固定上游於同一建置 runner 準備與驗證，禁止搬用該模型 artifact 作跨 job 的接線。整合版的同 runner 輸入與 Tesseract 來源等價尚未驗證。[B3-7b2-1 交接](../b3-7b2-signing-2026-12-03/README.md) · [簽署器](../../../../scripts/sign_cpu_test_catalog.py) · [固定輸入腳本](../../../../scripts/fetch_windows_ci_inputs.py)

公開產品建議由原 Windows runner 在授權後一次提交一份不可覆寫的 GitHub Actions artifact，內分 `base/` 與 `cpu/` 產品目錄。兩邊可各自辨識，但交付、對照與最終查驗以同一套為單位，避免只拿到其中一半。標準格式採以下設計。

| 檔案 | 產生者與內容 |
| --- | --- |
| **base Setup 與附件** | `build_and_verify` 以 X 建測試通道基本包，沿用 `run_windows_base_ci.py` 的安裝生命週期與 B1b 的附件格式。包含 Setup、`BUILD-INFO.json`、中文 README、原文索引與揭露、`CONTENT-EQUIVALENCE.json`、`SHA256SUMS.txt`。記下 Setup 的實際 SHA-256，並區分固定候選與本輪重建外殼。 |
| **CPU ZIP** | 同一個 `build_and_verify` 以 `package_cpu_worker.py` 產生 ZIP，內有受管 worker、模型、字表與適用原文。大小與 SHA-256 由獨立驗證重新計算，逐檔清單與簽章描述一致。組裝後不再重壓 ZIP。 |
| **`cpu-test-catalog.json`** | `sign_catalog` 以 `sign_cpu_test_catalog.py` 依固定 `ComponentSpec` 簽署，包含目錄 ID、政策版本、`key_id`、版次、UTC 簽發與到期、元件 ID／版本、Windows x64、應用程式／worker protocol 範圍、ZIP SHA-256／長度與逐檔指紋。建置 job 驗簽後放回同批產品目錄。目錄只配本輪 ZIP，即使 X 與套件版本相同，也不能拿去配另一次重建的 ZIP。 |
| **CPU `BUILD-INFO.json`** | 提議由 Windows job 的成套組裝腳本產生。含 schema、repository、run ID／attempt、X、S、base 版本／profile／Setup SHA-256、元件版本／架構／協定、ZIP 與簽章 JSON 名稱／大小／SHA-256、政策版本／`key_id`／公鑰指紋／版次／UTC 到期、兩份 X provenance 與當次逐檔比對／驗收收據 SHA-256。記錄這是測試版與實際驗收範圍。base 的 BUILD-INFO 記錄同一 run、目錄版次與 CPU ZIP SHA-256。檔案不用彼此的 BUILD-INFO 雜湊交叉引用。 |
| **CPU `SHA256SUMS.txt`** | 成套組裝腳本按實際檔名排序，對 ZIP、目錄、BUILD-INFO、README 及隨附揭露逐檔計算 SHA-256。摘要檔本身不列入自己的摘要。報告如保存副本，明列這份清單的目標是產品目錄而非報告目錄。 |
| **CPU 中文 `README.md` 與揭露** | 成套組裝腳本從已審閱模板填入明確的 Setup 名稱、SHA-256 核對方式、通道 ID、目錄版次及期限。使用者登入 GitHub 取得完整一套後，可先離線，再裝基本包 →「選配元件管理」→確認「CPU 元件測試通道」→「匯入簽章目錄」選 JSON →「匯入包檔並安裝」選 ZIP → 等待健康檢查，再使用受管 CPU OCR。寫出移除方式、到期後轉用內建／原有後端的限制、未簽章 Setup／SmartScreen、RAM 軟性預算、實機與 GPU 範圍、ONNX 品質與已知缺口，並指向隨包原文及 Issues。中文描述以 X 的實測成果為準。 |

部署驗證須核對基本包實際內建的通道 ID、政策版本、公鑰指紋與最低版次，並核對應用程式版本與元件的 app／protocol 範圍。v6 及字表的 Apache-2.0 只按模型卡宣告列為揭露依據。LICENSE 曾回 404，連結現況、缺少逐檔 LICENSE 與轉檔授權範圍仍列「待確認」。使用者 2026-12-04 的選擇沒有改變上傳限制。若實際移除 v4，先要求既定的真實簡中無退步證據。[B3-6 授權與字表](../b3-6-research-2026-12-04/README.md) · [元件管理](../../../component-management.md) · [既有中文下載說明](../../../base-test-build-download.md) · [CPU 組包器](../../../../scripts/package_cpu_worker.py)

## 3. 公開開關與逐項門檻

建議新增的 `scripts/cpu_test_build.py` 負責 CPU 成套 plan、組裝、最終授權與報告，將 `CPU_PUBLIC_UPLOAD_ENABLED = False` 放在受版控的模組常數中。現有 `scripts/base_test_build.py` 的 `PUBLIC_UPLOAD_ENABLED` 只管舊 B1b，B3 成套流程期間維持 `False`，避免為 X 開啟權限時連帶開放舊候選。B3 成套 uploader 同時要求 CPU 開關為 `True`、B3-D6 明確批准 X 的 base 與 CPU、有效的本次核准紀錄，以及兩個 profile 的檢查。若使用者只批准重發 base，另審範圍及路徑，CPU 開關維持關閉。分支、環境變數、dispatch 輸入及 Environment 核准都不能改寫常數。使用者另行授權後，僅從受審閱且通過 CI 的專用 PR 合併到 main 時打開 B3 開關。該次開啟提交只供使用者核准的一次手動執行。發佈後以單一 PR 更新最高版次、存收據並將 CPU 開關關回。B3-12 先做報告及拒絕路徑。真正接上 uploader 須等 B3-13 獲得另行授權。[既有 B1b 開關及上傳前核對](../../../../scripts/base_test_build.py)

| 順序 | 檢查與責任 | 失敗處理 |
| --- | --- | --- |
| 1 | 提議的 B3-12 plan 檢查 workflow 為受保護 `refs/heads/main` 的手動 dispatch、run attempt 為 1、成套發佈意向、CPU 開關為 True、舊 B1b 開關為 False、授權紀錄、預期的 X／S、固定 artifact 來源。YAML 的 uploader 步驟也需核對 ref、意向及授權輸出。分支 dispatch 的正常模式只產報告，沒有可公開的 staging 目錄。需要 Windows 測驗的暫存 payload 只留當下 runner，用臨時金鑰驗證的 fixture 與發布流程分離。 | 非 main 或重跑要求公開即退出非零。未批准、缺少輸入或使用已消費授權均停止。錯誤只留明確允許的報告。 |
| 2 | 控制端以 `redistribution_gates.py` 分別評估 X 的 base、cpu 來源審閱及 S 的登記表。比對完整四旗標、布林型別、profile、來源與已審閱政策 SHA-256。先確認 `accepted`，再比四旗標。未知項目和接受的缺口另對 `known_gaps.py --profile cpu --check`，與實際 X 隨包揭露的 SHA-256 核對。 | 來源、義務或任一旗標不合，標示 profile 及未閉條目並終止公開。報告可保存拒絕原因，門檻本身不改。 |
| 3 | 兩個候選先以 `check_bundle_provenance.py`／`candidate_review.py` 驗明來源。基本包沿用 `base_content_equivalence.py` 的 full-inventory 方法。CPU 擴充同一比對原則，校驗完整路徑集合、檔案大小和 SHA-256，並對重建 ZIP 獨立解包驗證。兩者驗純 Python 模組雜湊，所有非決定性差異只能是經審查的確切路徑與證明方法，包含封存成員比對。模型、字表、原文、揭露、原生檔與公鑰須按已固定證據核對。分別保存 `CONTENT-EQUIVALENCE.json`。 | 找不到完整原件、雜湊不符、路徑新增／少檔、未知變動或舊 B1b 精簡證據均不公開。遇到新生成差異先審查證據。 |
| 4 | `run_windows_base_ci.py` 與 Windows CPU 驗收使用同一 Windows job 的實物。比對 Setup SHA-256 等於 lifecycle 收據，CPU ZIP 與目錄等於 frozen app 離線匯入、安裝、OCR、移除所用檔。以 `check_test_channel_isolation.py` 驗證凍結包，並用 b2-2 的記錄重驗簽章、ZIP 逐檔與相容性。 | 任一未驗、失敗、逾時、目錄快到期或實物換檔，即不產出可公開 staging。 |
| 5 | 上傳前由組裝腳本的獨立授權步驟重算最終成套檔案 SHA-256／大小、拒絕多檔與連結、重驗兩個 gates 和有效核准，核對最新受保護 main 的開啟提交、版次與本次核准的 run。只留受審閱白名單路徑。上傳後以 GitHub API 核對單一成套 artifact 的 run、ID、digest、大小、到期與產品內容。 | 授權步驟非零，uploader 跳過。上傳回報不明時查同一 run 的 API 與實際成員，禁止自動重試或另建一包。依第 4 節復原。 |

四旗標的向量一律依 `runtime_sbom_complete`、`runtime_sbom_disclosed`、`redistribution_approved`、`release_ready` 排列。已保存的舊候選 base 為 `(false, true, true, false)`，cpu 為 `(false, false, false, false)`。**X 的實際結果未驗證。** 建議測試版門檻以 B3-9／10／11 證據釘住兩個 profile 的預期向量。依目前待確認缺口，預期需 repo 審閱後明列是否兩者皆為 `(false, true, true, false)`。其中已揭露與允許再散布必須為 true，`release_ready` 保持 false（大階段 C 未完成）。`runtime_sbom_complete` 以實際嚴格評估值與經查驗的預期完全一致，不能改義務來配合發佈。CPU 或 base 任一仍有待關閉義務就停止。[B3-5 gates 證據](../b3-5-cpu-known-gaps-2026-12-03/README.md) · [再散布 gates](../../../../scripts/redistribution_gates.py) · [B1b 逐檔對照](../../../../scripts/base_content_equivalence.py)

## 4. 最高版次與單次公開

`packaging/cpu-test-channel/published-revisions.json` 維持現行 schema，按 `catalog_id` 記 `highest_published_revision`。簽署版次等於首次執行的數字型 `GITHUB_RUN_ID`。簽署前與上傳前都讀取受保護 `main`，要求 **版次大於等於基本包內建下限，並嚴格大於最新已發布版次**。僅簽署、報告式試跑及 metadata artifact 均不計入已發布版次。[版次檔](../../../../packaging/cpu-test-channel/published-revisions.json) · [簽署版次檢查](../../../../scripts/sign_cpu_test_catalog.py)

1. **事前開啟 PR**。在 B3-13 獲使用者另行授權後，維護者以專用 PR 固定 X、成套發佈範圍與預期的最高版次，並打開 `CPU_PUBLIC_UPLOAD_ENABLED`。合併提交 S 就是這次開啟窗口的基準。窗口內只安排一次 main 的公開 `workflow_dispatch`。使用者核對 X、S、run ID 與 attempt 1 後，只核准該 run 的 `cpu-test-signing` Environment。維護者不在窗口內另跑同一 workflow 的報告 dispatch，也不重跑既有 run。
2. **執行時即時重驗**。簽署與最後上傳前驗證 S 仍是 live main 的開啟提交、開關為 True、版次前值正確，且本次是該開啟提交對應 workflow 在 main 上唯一已安排的手動 run。用 GitHub Actions API 查對指定 workflow、分支、事件與 head SHA，核對 run ID、attempt、其他觸發以及同批產品 artifact。無法查全、發現第二個手動 run、已有產品或 main 已前進時，停止公開並對帳。Environment 核准紀錄用來查證使用者核准了哪個 run。runner 維持唯讀，過程不需要開 PR 或等待 PR 合併。
3. **事後結案 PR**。公開成功後，維護者用 **一個 PR** 將 `highest_published_revision` 提高至已公開的 run ID、將 CPU 開關關回 `False`，並保存收據。收據記 X、S、run ID／attempt、目錄版次、artifact ID／digest／大小／到期、Setup 與 ZIP 雜湊及 API 核對結果。結案 PR 合併前重新核對目前 main 的前值、版次及 API 收據，拒絕過時、倒退或不同收據的寫入。舊 B1b 開關仍為 `False`。
4. **失敗或取消**。同一開啟窗口仍視為已用，禁止再次觸發、重跑或開新窗口。先查 GitHub API 與當次產物對帳。確認未曾公開時，結案 PR 保存失敗收據、關閉開關，最高版次照舊。確認已可下載時，即使事後下架也寫回該版次。結果不明時先關回開關並保留未決紀錄，後續只補對帳。重新發佈須待結案後另獲授權。

**GitHub 群組與排隊。** 預設 `queue: single` 的 concurrency group 同時最多一個 running 和一個 pending。新的排隊 run 會取消並取代原本的 pending。設 `cancel-in-progress: false` 只保護目前的 running，不保留第二個 pending，也不保證依按下 dispatch 的順序執行。此設計沿用預設單一待跑，不啟用 `queue: max`。任一重複觸發先取消未核准的 run，並按前述流程確認本輪有無對外產物。群組提供執行互斥。專用 PR、單次 Environment 核准和 API 對帳共同限制一次公開。[GitHub concurrency 說明](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)

| 流程 | 群組命名與行為 |
| --- | --- |
| **B3-7b2-2 驗收／報告** | PR #72 目前使用 `windows-cpu-test-catalog-${{ github.ref }}`。建議接線時改名為 `markitdown-cpu-test-catalog-ci-${{ github.ref }}`，保留按 ref 隔離，且僅 PR 跑舊版時可被取消。 |
| **B3-13 公開** | 所有可公開 CPU 的流程入口使用同一個固定的 `markitdown-cpu-test-publication` 群組與 `cancel-in-progress: false`。若同一 workflow 同時提供報告及公開模式，依模式選用上述群組。在 uploader 與腳本仍獨立檢查 main、開啟提交及該次授權。 |

目前只查閱 GitHub 文件和 PR #72。群組接線、API 觀測的完整性、重複觸發拒絕及未完成結案的復原仍未驗證。實作先用合成 metadata 模擬競爭、舊 run、main 前進、取消與已公開未寫回，再用 hosted Windows 報告測驗。[b2-2 工作流程](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/42e24730d52e43b56c5df4bc881a8e54b2037d3b/.github/workflows/windows-cpu-test-catalog.yml) · [B3-7 設計的版次邊界](../b3-7-cpu-channel-design-2026-11-24/README.md)

## 5. 金鑰維運、期限與待使用者決定

`cpu-test-signing` Environment 只限 `main`。核准者在 GitHub Actions 核對 workflow、S、X、run 與本輪意向後才解除簽署等待。沿用同名 `CPU_TEST_ED25519_PRIVATE_KEY_B64` secret、Ed25519、hash-locked 的無 secret 準備步驟及 `python -I`，只在簽署步驟注入 secret。輪替先生成新金鑰與獨立 `key_id`，讓受審閱 PR 同步更新簽署常數、基本包驗證公鑰／指紋、範本 pin（若範本有改）、隔離掃描、README 與使用者教學。由使用者安排核准與切換窗口。包內公鑰或版次門檻變更須重新核對候選 provenance 與成套驗收。既有簽署腳本的單一 key pin 與多公鑰過渡的整合尚未驗證。[金鑰教學與限制](../b3-7-cpu-channel-design-2026-11-24/README.md) · [測試政策](../../../../src/desktop_app/components/test_channel.py)

舊金鑰簽發目錄的處理依輪替原因決定。

| 情境 | 已簽目錄與既有安裝 |
| --- | --- |
| **例行輪替** | 先提供同一 `catalog_id`、同一 `trust_policy_version` 且同時信任新舊公鑰的測試基本包，再切換 Environment secret 與簽署 key_id。舊目錄在原 UTC 到期前仍可配原 ZIP 使用，前提是舊 key 還受信任、版次達內建下限且未低於本機已見版次。匯入更高版次後，舊目錄即使未到期也會被拒絕。過渡期覆蓋最後一份舊目錄的效期，屆期後在後續基本包移除舊信任。只信任舊 key 的基本包須升級才能匯入新 key 目錄。 |
| **疑似外洩或提前撤銷** | 暫停簽署及公開，由使用者輪替 secret。新基本包應撤銷舊 `key_id`（`revoked_keys`）並固定適用的版次下限。更新後立即拒絕舊 key 目錄，即使尚在效期內。已下載或已安裝的離線舊基本包無法自動收到撤銷，須通知使用者停用舊套件並換用新基本包、目錄及同批 ZIP。舊元件只依既有介面查看授權或安全移除。 |
| **所選政策變更** | 驗證器要求 `trust_policy_version` 完全相符。若為縮短過渡或安全事件提高政策版次，舊目錄在新基本包無法使用，即使保留舊公鑰。用臨時金鑰驗證例行過渡與提前撤銷，並把使用者需更換哪些檔案寫入中文 README。 |

[目錄驗證器的到期、撤銷與版次檢查](../../../../src/desktop_app/components/catalog.py)

測試目錄效期最長 30 天，自簽發 UTC 起算。到期即不能再用來匯入安裝、修復或開始新 CPU OCR 租約，已安裝資料仍可查閱授權或安全移除。中文 README 需列出目錄到期及 artifact 下載到期的兩個時間，以先到者為操作上限。下載期限可參考 B1b 的 30 天，但產品正確 retention 要待使用者授權。需續測時重新取得本輪成套授權，以新的 main dispatch 和更高版次產出經驗收的有效目錄與匹配 ZIP。時鐘、手改 JSON 或重新使用同版不能延長信任。[元件到期行為](../../../component-management.md) · [簽署有效期](../../../../scripts/sign_cpu_test_catalog.py)

| 順序 | 角色 | 決定或工作 |
| --- | --- | --- |
| 1 | **實作任務** | 合併 B3-6 與 b2-2 等內容變更，完成 B3-9 base／cpu 固定和 B3-9b 對照。提出 X、實際基本包 profile、生成檔例外、兩份 gates 與授權缺口，供使用者核對。 |
| 2 | **使用者決定** | B3-10 逐項確認 CPU 義務與缺口，B3-D6 決定是否要重發 base、採用哪個測試包 profile、是否與 CPU 一起公開，以及 A13 既有決定（特別是 A13-6 測試限制與 A13-7 公開同意）是否適用到 X。舊同意只涵蓋原 B1 產出。 |
| 3 | **實作任務** | B3-11 把已確認的決定接進登記。B3-12 用固定測試資料驗證組裝、對照、版次拒絕與報告，並提出成套交付、單次核准與結案對帳的驗證結果。 |
| 4 | **使用者決定** | B3-13 前另行決定是否放寬上傳限制，明列批准的 payload、受眾／通路、有效期間、一次性範圍及是否接受單一成套 artifact。若只批准內部驗收或維持限制，實機交付待定。若要調整受保護的維運方式，也在此核准。 |
| 5 | **實作任務及使用者核准** | 已授權後維護者開 PR 打開本次 CPU 成套開關，再從 main 手動跑一次。**核准 Environment** 由使用者在該 run 做，與上傳同意分開。維護者完成 API 對帳，並用一個 PR 寫回版次、關閉開關與保存收據。使用者拿到同套後才做實機 CPU 驗收。 |

## 6. 實作拆分與驗收順序

| 小階段 | 目標與交付 | 驗收與主要風險 |
| --- | --- | --- |
| **B3-12a：固定雙基準與成套 plan** | 定義 X、S、兩份 provenance 收據、profile／公鑰指紋、base 與 cpu 四旗標精確比對，以及報告模式。沿用現有 source review 與 B1b 完整清單對照。b2-2 合併前可做純驗證 fixture，實際固定待 B3-6、B3-9、B3-9b。 | Linux 測錯 X、錯 profile、缺原件、SHA 不符、少檔、額外檔案、舊精簡退路與旗標型別反例。hosted Windows 驗基準建置確有 `cpu-test` 並檢查 I/O 路徑。風險是測試通道包與正式包混用、原始 artifact 到期。 |
| **B3-12b：同 runner 組裝與驗收** | 在 b2-2 的 metadata 雙 job 契約上實作 Windows 本機組裝。串同批 Setup、ZIP、目錄、BUILD-INFO、SHA256SUMS、中文 README 及各自證據。分支與 PR 只報告，主分支真實簽署驗收依 B3-7b3 安排。 | Linux 用 fixture 測 ZIP／目錄／Setup 換檔、元件版本及 key 不匹配、超出 allowlist。hosted Windows 檢查壓縮輸入、凍結通道、真實離線安裝與 OCR、移除、檔案摘要，再查 API 確認只有允許的報告／JSON。整合版四語輸入同 runner 與 OCR 能力需實測。 |
| **B3-12c：版次協調與拒絕上傳** | B3-11 之後以已審閱 X 驗證兩個開關的隔離、群組、單次核准與對帳，產出報告式演練。真實 payload uploader 待 B3-13 授權後接線。 | Linux 模擬並行、倒退、過期、錯 ref、重跑、佐證不全、已發布未寫回與取消。hosted Windows 用報告確認已拒公開、暫存檔只留原 runner。同組重複觸發的測試須報告第二個 run 如何被攔下。 |
| **B3-13：已授權的單次發布** | 基準、義務、hosted 驗收與 B3-12 查驗通過後，由使用者決定 B3-D6、A13 沿用及上傳範圍。授權生效後執行一次 main dispatch，對帳並用 PR 寫回版次、關閉開關。 | 查受保護 main、同套 artifact digest 與有效期。實機依大階段 C 的驗收表進行。取消、只上報告或資格不符均不當作公開完成。 |

建議合併順序為 **B3-7b2-2（接線）與 B3-6（實際模型內容） → B3-9／B3-9b（同 X 基準） → B3-10／B3-11（義務決定與接線） → B3-12 實際接線及 hosted 報告驗收 → B3-13（取得另行授權後）**。簽署與離線驗收證據依賴 B3-7b3。前置 fixture 與本設計可先查驗。B3-9 後任何改變 payload 或授權樹的調整需重新確認 X 與完整對照。現有固定候選、發佈常數與上傳規則未變更。[STATUS 與原定里程碑](../../../../STATUS.md)
