# B3-13 公開測試包決策題

2026-12-06（台北），查對 `main` `866636c1890e9e64f47b74dbb9133a58432caf50`。以下是選項與建議，待使用者填答。**現階段建議維持不上傳。** 完成 X 的兩份候選審閱與逐檔對照、B3-10／11 授權及再散布門檻、B3-12 查驗後，再以同一份證據確認是否公開。GitHub Actions 的 Environment 核准只允許指定 run 簽署，公開上傳需要獨立同意。[STATUS](../../../../STATUS.md) · [專案上傳界線](../../../../AGENTS.md) · [證據摘要](manifest.json)

設計依 PR #71 已合併的修訂 `1aba24acd109a1900feb4140dc5e103976423ef7`，合併提交 `bd66acddc7e5a996c4022200207ef5415edc20fa`。原稿的「發佈意圖保留 PR」要在 runner 等待時再開 PR 並合併。現行設計的簡化做法是事前開啟 PR、一次核准、事後結案。兩者都還沒有在 B3-13 跑過。[現行 B3-12 設計](../b3-12-design-2026-12-04/README.md#4-最高版次與單次公開)

## 七題選擇

| 題目 | A | B | C |
| --- | --- | --- | --- |
| **1．這次要開放哪些檔案下載？** | 維持限制。只有 CI 報告，風險最低。使用者暫時拿不到 Setup 或 CPU ZIP。 | 門檻通過後，一次只交付新 base。先做基本包實機驗收。使用者從 GitHub 取得 Setup，CPU 實機仍得等。 | 門檻通過後，一次交付指定 base 與其 CPU ZIP／目錄。可一起測試，需明確批准對象、通路、時限與檔案範圍。下載者取得的是可轉存的檔案。 |
| **2．能用 A13 的舊同意嗎？** | 把 A13-6 的限制清單當草稿，按 X 的實測修訂。請使用者確認新限制和新的一次公開同意，須多一次審閱。 | 明確確認 A13-6 適用的文字沿用到 X，只重取 A13-7 的公開同意。文書較少，但要逐項確認舊說明是否仍適用。 | 暫不確認 A13-6／A13-7。可先查驗證據與草稿，使用者暫無新測試包可下載。 |
| **3．要下載哪一種基本包？** | **四語 Tesseract＋`cpu-test`**。保留繁中、英文、日文、韓文的內建離線 OCR，也能配 CPU。包較大，要補該 profile 的基準。 | **Core＋`cpu-test`**。容量較小，接近現有 hosted 測試通道。使用者沒有隨包 Tesseract，CPU 未裝或到期時須另確認替代路徑。 | **兩種都交付**。可按需求挑選。須驗兩種包的 profile、授權與安裝路徑，下載時要辨識兩份 Setup。 |
| **4．基本包和 CPU 包要一起交付嗎？** | 同一次交付，單一 artifact 內分 `base/` 和 `cpu/`。使用者一次拿齊，較不易拿錯，但任一候選不過就全套等待。 | 同一次 run 驗收出兩個明確配對的產品目錄，分開下載。可只取所需檔案，但須處理少一邊、交叉配對或到期差異。 | 先只交付已批准的 base，CPU 另等授權與新一輪成套驗收。先做部分實機測試，使用者可能要再下載符合測試通道的新 base。 |
| **5．公開一次之後，怎麼寫回版次？** | **現行簡化方案**。專用 PR 開啟窗口，使用者只核准一次 main 手動觸發。結案 PR 寫回版次、關開關和保存收據。runner 不等人工合併，需落實唯一 run 與 API 對帳。 | **原稿的額外保留 PR**。runner 等受保護 main 把授權鎖定到該 run，再公開。綁定紀錄更明確，但增加人工、CI 和逾時風險。使用者須等額外 PR 合併。 | 先做報告式演練，再從 A／B 選。降低首次發布出錯風險，實機下載延後。 |
| **6．輪替後，舊目錄要不要繼續用？** | 例行換鑰時短期並存。已下載的舊目錄在原效期、信任及版次限制內可配原 ZIP；新目錄需相容基本包。遇疑似外洩則立即走撤銷。 | 每次換鑰一律讓舊目錄在新基本包失效。管理較直觀，但使用者要更新基本包並重取成對目錄及 ZIP。離線舊版需人工升級。 | 暫不建立例行並存流程，維持目前單鑰。使用者照現有期限測試。遇疑似外洩仍須立即停用與撤銷。 |
| **7．下載連結要留幾天？** | **7 天**。減少測試版本可下載時間，使用者需在一週內取齊。 | **14 天**。留兩週準備驗收，仍可能需要再次取得測試包。 | **30 天**。接近舊 B1b 下載窗口，過時檔案也會留得較久。目錄從簽發起最多 30 天，可能比下載先到期。 |

## 建議與選後接線

| 題號 | 建議與理由 | 涉及檔案或流程 | 使用者須親自做的事 |
| --- | --- | --- | --- |
| **1** | **先 A**。X 核對、授權及再散布門檻完成後，有成套實機需求才考慮 C。現行 `scripts/base_test_build.py` 的 `PUBLIC_UPLOAD_ENABLED=False`。在生效的程式、設定和 workflow **未找到** `CPU_PUBLIC_UPLOAD_ENABLED`，設計提議在未來的 `scripts/cpu_test_build.py` 預設 False。 | [B1b 開關](../../../../scripts/base_test_build.py) · [B3-12 開關設計](../b3-12-design-2026-12-04/README.md#3-公開開關與逐項門檻) · [義務登記](../../../../packaging/redistribution/obligations.json)。舊 B1b 開關維持關閉。B3 開關若批准，由受審閱 PR 接線指定 X 的通路。 | 明確留存批准檔案、受眾、通路與截止時間。需放寬專案上傳限制時另行同意。只有批准簽署後，才在 GitHub Actions 核准指定 run。 |
| **2** | **A**。A13-6 是當時的測試版限制草稿，A13-7 的公開同意指舊 B1。新的 X、受管 v6 與簽署通道需要明確範圍。12 月 4 日模型卡決定只用於受管 ZIP 揭露。 | [STATUS D 節](../../../../STATUS.md#d-新增規則與決定) · [舊測試版流程](../../../base-test-build.md) · [新模型文字](../../../../packaging/ocr-models/MODEL-NOTICE.md)。維護者留存決定、對應 source review 與產品 README。 | 在對話或 GitHub PR 明確確認 X 的限制文字與新公開意向。此題不需另外改 GitHub 設定。 |
| **3** | **A**，前提是 X 有該 profile 的完整 provenance、安裝與離線 OCR 驗收。現行 CPU 測試 workflow 建的是 Core＋`cpu-test`，舊 B1b 是四語但無測試公鑰。 | [測試通道 workflow](../../../../.github/workflows/windows-cpu-test-catalog.yml) · [base spec](../../../../packaging/base.spec) · [凍結包通道隔離](../../../../scripts/check_test_channel_isolation.py)。B3-9／12 依選擇固定相符 profile。 | 確認是否需要原有四語內建 OCR。取得授權的測試檔後，登入 GitHub 下載對應 Setup。 |
| **4** | **A**。簽章目錄綁住同一次 ZIP 的 SHA-256 與長度。拆開可行性尚待驗證，兩個 ZIP 同版本也可能不同內容。 | [CPU 打包器](../../../../scripts/package_cpu_worker.py) · [簽署器](../../../../scripts/sign_cpu_test_catalog.py) · [成套產物設計](../b3-12-design-2026-12-04/README.md#2-成套資訊來源與操作)。使用同一 run 的 BUILD-INFO、SHA256SUMS 及下載說明。 | 登入 GitHub 下載同批檔案，離線安裝 base，在「選配元件管理」先匯入目錄，再匯入 ZIP。 |
| **5** | **A**。現行設計已移除 runner 等待人工 PR 的步驟。GitHub 預設同組一個執行中、一個待跑，後到者可取代待跑。concurrency 不能代替唯一 run 檢查、使用者核准及結案。驗收與公開分組仍屬設計。 | [現行序列化設計](../b3-12-design-2026-12-04/README.md#4-最高版次與單次公開) · [最高版次檔](../../../../packaging/cpu-test-channel/published-revisions.json) · [現行 workflow](../../../../.github/workflows/windows-cpu-test-catalog.yml)。簽署版次用 `GITHUB_RUN_ID`。成功或結果不明先對帳，禁自動重跑。 | 在 GitHub Actions 核對 X、開啟提交、run ID 和 attempt 1，只核准指定的 `cpu-test-signing`。若重複或失敗，先讓維護者結案，不核准第二項。 |
| **6** | **A** 用於例行輪替。舊目錄僅在原到期時間、同政策、版次下限與本機已見版次允許時有效。外洩或提前撤銷應停簽、移除或撤銷舊 key，通知離線使用者升級。離線舊基本包無法收到即時撤銷。 | [TrustPolicy 驗證器](../../../../src/desktop_app/components/catalog.py) · [測試通道公鑰](../../../../src/desktop_app/components/test_channel.py) · [簽署腳本](../../../../scripts/sign_cpu_test_catalog.py) · [金鑰教學](../b3-7-cpu-channel-design-2026-11-24/README.md)。維護者更新公開 key_id／指紋、測試與配對包。 | 有輪替時依教學產新金鑰，到 GitHub **Settings → Environments → cpu-test-signing** 更新 secret。只提供公開資訊與指紋，私鑰不放對話、PR 或產物。 |
| **7** | **B** 供一般測試，需較久可選 C。現行 B3-7b 交換／簽章 artifact 為 7 天，B1b 產品是 30 天。兩者都不能用來推定 B3-13 的產品保存期。 | [現行 7 天流程](../../../../.github/workflows/windows-cpu-test-catalog.yml) · [B1b 30 天紀錄](../../../base-test-build.md) · [B3-12 期限設計](../b3-12-design-2026-12-04/README.md#5-金鑰維運期限與待使用者決定)。產品 uploader、README、API 收據分別記下載及簽章 UTC 到期。取兩者較早時間安排測試。 | 選擇保存天數並在期限前登入 GitHub 下載。通常無須修改 GitHub 設定。若 repo 的 retention 上限不足，改短或由 repo 管理者另決定設定。 |

### 回覆欄

| 1 上傳範圍 | 2 A13 沿用 | 3 基本包 | 4 交付方式 | 5 版次寫回 | 6 輪替 | 7 保留天數 |
| --- | --- | --- | --- | --- | --- | --- |
| ____ | ____ | ____ | ____ | ____ | ____ | ____ |

若選擇開放下載，請另填 **候選 X、受眾、通路、有效期間**。此題單未執行公開 dispatch，也未修改開關、上傳規則或簽署設定。
