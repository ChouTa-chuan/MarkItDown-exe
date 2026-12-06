# B3-12 測試包產出實作前勘查

2026-12-07（台北）。查對 `main` `7be7996222ff2bf25caef2b1579b90064adc0f05`，引用同一版本已合併的 B3-12 設計及 B3-13 七題。現行設計採事前開啟 PR、核准一次 `main` 的執行、事後用一個 PR 結案。舊稿在建置機等待時另開保留 PR，仍可作替代方案討論。**七題仍待決定。** 本輪只讀檔案與 GitHub 公開狀態，未啟動工作、簽署、建置或發布。[設計（PR #71 的修訂）](../b3-12-design-2026-12-04/README.md) · [七題（PR #79）](../b3-13-decision-pack-2026-12/README.md) · [勘查來源與雜湊](manifest.json)

## 1. 設計與現行落差

下表的程式連結固定在本次調查提交。狀態針對 B3-12 所需能力。舊 B1b 的基本包發布只供比較，不能沿用它的同意、候選或開關來發新 CPU 套件。

| 項目 | 狀態 | 已經有的部分、還缺什麼 |
| --- | --- | --- |
| **同輪 CPU ZIP、簽章目錄、測試通道基本包** | **部分** | Windows job 已在同一個 runner 建 **Core＋`cpu-test`** 凍結基本包及 CPU ZIP。建置與獨立讀 ZIP 的兩份紀錄各綁 run／attempt、提交、範本摘要、ZIP 與成員指紋。PR 的臨時金鑰演練和應用程式反例已接線。真正目錄在另外的 Linux job 簽出，現行 Windows job 沒有等簽章、取回後比對同一 ZIP、用內建正式測試公鑰完整正向驗收或把它與 Setup 組成本批產品。Q3 如採四語整合，還缺同 runner 的 OCR 輸入、對應基準與安裝生命週期。[Windows 建置 L40–118](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/.github/workflows/windows-cpu-test-catalog.yml#L40-L118) · [建置紀錄 L198–298](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/scripts/make_cpu_test_build_records.py#L198-L298) · [一次性金鑰演練 L116–161](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/scripts/cpu_test_channel_rehearsal.py#L116-L161) · [凍結 CLI 驗收 L190–219](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/scripts/cpu_test_channel_acceptance.py#L190-L219) |
| **`CPU_PUBLIC_UPLOAD_ENABLED` 與開啟窗口** | **沒有** | 基準中無 CPU 開關、公開輸入或 CPU 產品 uploader。現有 `PUBLIC_UPLOAD_ENABLED=False` 只控制固定 `b17d51b` 的 B1b base。公開前需驗新的受審閱提交 S、實際候選 X、使用者的上傳範圍，以及 live main 仍處於此次核准窗口。不得同時打開舊 B1b 路徑。[CPU 入口 L17–35](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/.github/workflows/windows-cpu-test-catalog.yml#L17-L35) · [舊 base 開關 L27–40](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/scripts/base_test_build.py#L27-L40) · [舊 uploader L404–419](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/.github/workflows/windows-base-validation.yml#L404-L419) |
| **一次手動核准** | **部分** | `sign_catalog` 已限定 main 手動啟動，引用 `cpu-test-signing`。簽署腳本強制 attempt 1、同 run 與提交。這只排除重跑和錯綁，還不會檢查同一開啟提交是否被新建了第二個 run，也沒有針對產品發布的同意或結果對帳。公開前須獨立確認唯一 run、Environment 核准、指定候選與當前主分支狀態。缺資料、重複或結果不明就停止。[現行簽署 job L152–162](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/.github/workflows/windows-cpu-test-catalog.yml#L152-L162) · [腳本條件 L233–271](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/scripts/sign_cpu_test_catalog.py#L233-L271) |
| **結案 PR 寫回版次、關開關、存收據** | **部分** | 已有 `published-revisions.json` 和簽署器的單向檢查。該檔在固定基準最高值仍為 0，即沒有已登記的公開版次。腳本從合併後的工作樹讀它，將 `GITHUB_RUN_ID` 作為版次候選。簽署與建置權限唯讀，workflow 只保存目錄與簽署摘要，未寫回 main。仍需維護者以受保護 PR 一次記錄已核實公開的版次、檔案收據並關回開關。結案前須重驗當前前值，任何競爭、倒退或不明收據都要停止。[版本檔 L1–8](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/packaging/cpu-test-channel/published-revisions.json#L1-L8) · [簽署版次 L245–271](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/scripts/sign_cpu_test_catalog.py#L245-L271) · [明確保留 JSON L219–230](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/.github/workflows/windows-cpu-test-catalog.yml#L219-L230) |
| **concurrency：驗收與公開分流** | **部分** | 現行 `windows-cpu-test-catalog-${{ github.ref }}` 按 ref 分組，只有 PR 事件會設 `cancel-in-progress=true`，因此只在 PR 組取消進行中的同組 run。main 手動執行沒有另一個公開群組，也沒有獨立的公開入口。B3-12 設計建議驗收與公開分組，實際做法見下節。[現行群組 L26–34](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/.github/workflows/windows-cpu-test-catalog.yml#L26-L34) |
| **金鑰輪替、舊目錄** | **部分** | 驗證器容許最多 16 把公鑰及撤銷清單。`test_channel.py` 現在只收一把，撤銷清單為空，簽署器只接受固定的公開金鑰與 key ID。多鑰過渡、換鑰後拒絕或保留舊目錄、凍結包隔離與通知尚未整合驗收。提高政策版本會拒絕所有用舊版規則簽的目錄。撤銷單一 key 則針對該 key，其他規則仍須符合。舊離線基本包必須升級才得知撤銷。[通道 L22–27、L55–66](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/src/desktop_app/components/test_channel.py#L55-L66) · [多鑰 L97–107](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/src/desktop_app/components/catalog.py#L97-L107) · [目錄版本與撤銷 L197–224](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/src/desktop_app/components/catalog.py#L197-L224) · [簽署 pin L27–40、L97–146](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/scripts/sign_cpu_test_catalog.py#L97-L146) |

## 2. GitHub 分流與競爭

本 repo 未設定 `queue`，使用預設行為。每組同時最多 **一個 running、一個 pending**。新排入的工作會取代並取消原本的 pending。`cancel-in-progress: false` 可以保護正在跑的工作，仍會取代 pending。GitHub 文件另提到 `queue: max`，最多保留 100 個等待，且不能與 `cancel-in-progress: true` 併用。**這是文件說明，本次未獨立查證，也未確認是否已正式提供，因此不可作為設計依據。** 這份設計只依預設的一個待跑名額。工作順序不能從按下啟動的先後推定，仍須獨立確認使用者只核准了一輪公開。[GitHub concurrency 文件](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)

| 做法 | 風險與處理 |
| --- | --- |
| **在既有 workflow 依模式分組** | PR／只出報告用 `markitdown-cpu-test-catalog-ci-<ref>`，PR 才可取消正在跑的同組建置。未來公開模式用固定、全 repo 共用的 `markitdown-cpu-test-publication`，不取消正在跑的工作。可重用組包流程。須在入口、簽署及產品 uploader 三處核對事件、main、權限、有效同意、實際組別與開關，避免報告 run 誤走公開。 |
| **獨立公開 workflow，共用已審閱的建置器** | workflow 入口較易分開審閱。所有公開入口仍用同一固定群組。重用腳本以免另一套邏輯漏重驗。建置、真實目錄取回與產品組裝必須留在同一 Windows runner。兩流程不得搬運 Setup、ZIP 或模型。 |
| **單一固定群組統管兩類工作** | 設定少，但驗收的等待 run 可被公開 run 取代，反過來也會發生。關掉取消執行中也不能解決。若日後採較長佇列，反而可能保留過時的開啟提交。維持獨立入口較易審計。 |

公開窗口應禁止同一 S 的額外手動啟動。GitHub API 查 workflow、事件、分支、S、run ID、attempt、同批下載與是否已公開。即使簽署已獲核准，遇重複或無法確認也只能留報告，由維護者完成對帳。公開後若還沒寫回，必須先查是否已有人可下載，才可結案或另請授權。`GITHUB_RUN_ID` 與最高版次的數字比較不能取代這段檢查。[B3-12 單次公開設計](../b3-12-design-2026-12-04/README.md#4-最高版次與單次公開)

## 3. 實作可分開查驗的順序

| 小階段 | 可先做／依賴 | 會改的檔案、驗收與使用者要做的事 |
| --- | --- | --- |
| **B3-12a：固定來源與雙門檻讀取** | 可先做合成資料驗證。以實際候選接線待 B3-9／9b 的 X、B3-10／11 的授權與登記，以及 Q2、Q3。 | 建議新增 `scripts/cpu_test_build.py` 的報告模式，沿用 `base_content_equivalence.py` 與 `redistribution_gates.py` 的契約，另設 CPU 完整清單驗證及對應測試。Linux 用 fixture 驗錯 X／S、錯 profile、舊 B1b 基準、漏檔、錯摘要、任一四旗標不符，皆無法到公開路徑。使用者確認新限制與授權、選基本包組合。此階段無須在 GitHub 核准簽署。 |
| **B3-12b：同原機組裝、簽章與驗收收據** | 可先驗組裝 schema、摘要、容量上限與報告白名單。真實配對等 B3-7b3、X，以及 Q3、Q4、Q7 的範圍。 | 接線 `.github/workflows/windows-cpu-test-catalog.yml` 或獨立公開入口的共用腳本、`make_cpu_test_build_records.py`、`cpu_test_channel_acceptance.py`。Windows job 保留 Setup／ZIP，僅交換白名單 JSON。取回真實目錄後用本機 ZIP 驗簽、摘要、長度和成員，再做安裝、辨識、改檔拒絕與移除。Linux 先驗缺件、互換不同 run 的 ZIP／目錄、錯 Setup 指紋。未獲公開同意前只產報告。真實簽署驗收如需 Environment，由使用者核准點名的 main 驗收 run，範圍限驗收。 |
| **B3-12c：開啟與結案的空跑驗證** | 可先做 API stub、拒絕流程與預設關閉常數。Q1、Q5 決定日後開啟與回寫方式。 | 評估上述群組分流，增加收據驗證及版次更新的測試/維運說明。測第二 run、舊 S、重跑、API 缺資料、最高版次倒退、已公開未寫回及取消復原。演練維持關閉，只有報告。使用者可先審核結案樣板。 |
| **輪替驗證** | 可先以臨時鑰匙測多鑰、撤銷與政策錯配。部署／換鑰取決 Q6。 | 視選擇接線 `test_channel.py`、`sign_cpu_test_catalog.py`、隔離檢查與測試。Windows 驗更新前後的凍結基本包，舊鑰、新鑰及撤銷反例要分開。使用者若選換鑰，從 **Settings → Environments → cpu-test-signing → Environment secrets** 替換私鑰。在 GitHub 之外只提供公鑰資訊。 |
| **B3-13：經授權的單次公開** | 必須先有 X 的證據與兩 profile 的核准判定，並確認七題涉及公開範圍的答案。 | 維護者辦開啟 PR。使用者在 **Actions → 維護者指定的 run → Review deployments → cpu-test-signing → Approve and deploy** 只核准那一輪簽署。此公開入口目前尚未接線。維護者查收據及摘要後，在一個結案 PR 寫版次、關開關並記錄檔案。到期、取消、只出報告都不得記成公開成功。 |

## 4. 七題對各階段的影響

選項依 [已合併的七題原文](../b3-13-decision-pack-2026-12/README.md)，僅說明後續接線，不替使用者選答。

| B3-13 問題 | A | B | C |
| --- | --- | --- | --- |
| **1 上傳範圍** | 12a／b／c 只做報告與拒絕驗收，無實際公開。 | 只在 X 的 base 路線另審一次性交付。CPU 開關關閉。 | 12b 組裝 base＋CPU，12c 驗單次分流與對帳。仍須另行授權後才可公開。 |
| **2 A13 是否沿用** | 12a 按 X 重新綁限制文字及公開核准。 | 12a 保留明確適用的 A13-6 文字，補 X 的差異，新公開同意另取。 | 12a 保留草稿及證據，不進 B3-13。 |
| **3 基本包組合** | 12a／b 為四語 Tesseract＋測試通道固定新基準及同 runner OCR／Setup 驗收。 | 12a／b 固定 Core＋測試通道，驗 Core 的 Setup 並寫無 Tesseract 限制。 | 兩種各有完整基準、驗收與摘要。增加 12a／b 的 profile 矩陣，README 說明配對。 |
| **4 同發方式** | 12b 做同一不可覆寫的產品下載，分 `base/` 與 `cpu/`。 | 12b 做同 run 的兩個下載，12c 多驗缺半套、配對和到期差。 | 先走 base 核准路線，CPU 等新的成套核准及驗收。 |
| **5 版次寫回** | 12c 實作開啟 PR、唯一 run 核對與結案 PR。 | 12c 加執行中的保留 PR、等待、過時與失敗處理，先驗時間是否足夠。 | **無 C 答案。** 報告式演練是時程，A 或 B 皆能先做。 |
| **6 舊目錄與輪替** | 先發經驗收、同政策版本且信任雙鑰的基本包，再換簽署 key。原效期與已見版次仍約束舊目錄。 | 驗提高政策版本或撤銷指定 key 兩種做法。更新基本包才可讓離線端套用新規則。 | 先維持單一 key，保存緊急撤銷通知與更新方式。 |
| **7 保留天數** | 12b／c 的產品收據和說明按 7 天驗，B4 要在期限內完成。 | 下載保留 14 天，若驗收排不下須重新確認。 | 同步查 30 天與 repo 實際上限。簽章目錄由簽發起最多 30 天，兩個期限分列。 |

## 5. 固定保護與未查證

- **簽署範本**　基準 `component-template.json` 的實際 SHA-256 為 `b13f3b71e345a70afa239429af7b27a8b36b261f462280dbc4ce54106a2bbfe6`，與簽署腳本 pin 相符。兩份建置紀錄也帶範本摘要，簽署器先核對相容。元件版本、欄位或範本若日後改動，須以獨立審閱一起更新 pin、兩部驗證、測試與 X 的來源。不可為了通過而取消比對。[範本](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/packaging/cpu-test-channel/component-template.json#L1-L22) · [範本及報告比對 L130–146、L217–230](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/scripts/sign_cpu_test_catalog.py#L217-L230)
- **版次檔**　`published-revisions.json` 由受保護 main 的結案 PR 寫入，簽署器只讀。用「上一個已驗證前值＋本次 GitHub 下載收據」核對。已簽但未公開不更新，曾公開即使下架也不倒退。
- **Environment**　本輪 GitHub API 唯讀確認 `cpu-test-signing` 有一名必要審查者，未開啟防自審，部署分支規則只列 `main`。未查 secret 的值、存在性或實際有效性，也未查 token、repo 保留上限、管理員略過權限或實際同步時序。查詢該 workflow 的 main 手動執行清單時無可見結果，不能據此聲稱已完成 B3-7b3。[STATUS 的初始設定紀錄](../../../../STATUS.md#d-新增規則與決定) · [簽署 Environment 與注入位置 L152–218](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/.github/workflows/windows-cpu-test-catalog.yml#L152-L218)
- **授權與再散布**　兩 profile 的 X、source review、實物指紋與義務證據需完全對得上，分別確認四個旗標（完整、已揭露、可再散布、正式發布就緒）符合 B3-12 固定預期。這份勘查未評估 X 的旗標。使用者接受模型卡宣告只供揭露，不能代替再散布與公開同意。兩道門檻未關閉時 Setup、worker、模型、含這些的 ZIP 都只留原機。不把舊 B1b 放寬同意、簽署環境的核准或旗標一致當作新公開授權。[門檻計算 L319–371](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/scripts/redistribution_gates.py#L319-L371) · [舊基準驗證 L76–86](https://github.com/ChouTa-chuan/MarkItDown-exe/blob/7be7996/scripts/base_test_build.py#L76-L86) · [上傳界線](../../../../AGENTS.md)

未執行真實簽署、同輪目錄取回、結案演練、雙 profile 新基準、Windows 產出或上傳。現有報告與腳本可作後續測驗基礎。使用者下一步只需決定七題相應的選項，待候選與授權可查驗後再核准實際工作。
