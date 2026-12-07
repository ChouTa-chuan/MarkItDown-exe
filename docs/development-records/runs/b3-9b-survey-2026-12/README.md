# B3-9b 候選檔分類器支援 PP-OCRv6 勘查

2026-12-07（台北）。程式查對基準為 `main` `7be7996222ff2bf25caef2b1579b90064adc0f05`。B3-9 的候選 X 尚未固定。這份紀錄只調查來源分類與驗收方式，未更改義務、基準、程式或測試。[B3-6a 模型固定](../b3-6a-v6-pin-2026-12-04/README.md) · [B3-9 稽核表](../b3-9-audit-prep-2026-12/README.md) · [證據 manifest](manifest.json)

本報告引用 CI run `47284402755`（PR #75）。該次臨時合併提交 `9578ec8` 的第一個 parent 是已合併 PR #74 的基底 `d1378b3`，第二個 parent 是 PR #75 的 head `d24869a`。本報告核對的 v6 內容來自 PR #74 合併後的基底。[CI run](https://github.com/ChouTa-chuan/MarkItDown-exe/actions/runs/47284402755) · [臨時合併提交](https://github.com/ChouTa-chuan/MarkItDown-exe/commit/9578ec8ca0d73f493bd93dc111b8064facc431b1) · [PR #74](https://github.com/ChouTa-chuan/MarkItDown-exe/pull/74) · [PR #75](https://github.com/ChouTa-chuan/MarkItDown-exe/pull/75)

## 1. 從既有 CI 查實際分類

採用 PR #75 的 **Windows CPU component validation** 成功 run `47284402755`、job `144877495295`。來源是 PR 臨時合併提交 `9578ec8ca0d73f493bd93dc111b8064facc431b1`，attempt 1，報告標為未指定固定候選。完整報告 artifact 的下載在本環境被拒（Forbidden）。改從 GitHub Checks 既有的 **Candidate review metadata** 訊息讀取 30 片純文字，使用現有 `candidate_review.decode_parts()` 驗分片順序、完整性、解壓上限、摘要與來源，再讀 `classification.files` 和待審的 inventory 列。還原報告 SHA-256 為 `d941e4fd31e847dd3ae428ddcc0bacb51a728fc9a5ce2ab6b9a92826b0b13157`。這是 CI 實際分類的縮減報告，沒有完整 inventory。**真實 ZIP 未實測**，未下載或拆解 ZIP、模型或 worker。[CI job](https://github.com/ChouTa-chuan/MarkItDown-exe/actions/runs/47284402755/job/144877495295) · [分片輸出與還原器](../../../../scripts/candidate_review.py)

| 檔案 | CI 實際結果／現有缺口 | 建議分類及驗證 |
| --- | --- | --- |
| 上游 `inference.onnx` → ZIP 的 `_internal/worker-assets/models/ppocrv6-small-rec.onnx` | 實際列為 `data-or-generated`、`source-owner-unresolved`，分類 `unknown / gap`，沒有 evidence。21,159,378 bytes 與 SHA-256 `5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634` 皆與 pin 相符。 | `pinned-model / confirmed`。精確比對 CPU 路徑、實際大小與 SHA-256、X 的 pin revision 和下載欄位。confirmed 限定為檔案來源已核對。 |
| 上游 `inference.yml` | 發布的精簡清單未見此列。依資產準備程式，YML 在建置時用來核對、重新產生字表，未列入複製到 ZIP 的四個檔案。完整 ZIP 的缺席未獨立驗證。 | 留在報告的「建置輸入」，不新增 ZIP 分類列。比對 pin 的 YML 大小及 SHA-256 `ab078671bb49f06228eadccd34f1bb501e157f7a047095ffb943ba81512c77d1`。若完整 inventory 出現意外的 YML，先拒絕接受新清單並查明。 |
| ZIP 的 `_internal/worker-assets/models/ppocrv6-small-rec-keys.txt` | 實際列為 `data-or-generated`、`source-owner-unresolved`，分類 `unknown / gap`，沒有 evidence。74,947 bytes 與 SHA-256 `b5f2bfe2bdd9448429e3e82b51c789775d9b42f2403d082b00662eb77e401c5d` 皆與 pin 相符。 | `pinned-model-derived-keys / confirmed`（建議新分類，僅確認來源）。核對確切目的路徑、大小、摘要及 YML 指紋。重建時依 `PostProcess.character_dict` 原順序輸出 UTF-8／LF，重驗 18,708 個字項及 18,710 個 CTC 類別。 |

目前 `make_review()` 與 `replay()` 都只從 Tesseract 的 `src/desktop_app/data/ocr-four-languages.json` 建立模型雜湊索引，artifact 直接分類入口 `classify_unresolved_sources.load()` 也一樣。`classify()` 只處理具有 `source-owner-unresolved` 的列。v6 在 wheel 的 `RECORD` 之外，以穩定路徑複製到 worker 資產。它的兩個資料檔沒有進現有模型索引，所以落到 `unknown`。`replay()` 能重跑曾保存的分類，但只靠待審列不足以證明某檔一定存在或不存在。B3-9b 缺件檢查應先使用 `make_review()` 已驗的**完整 inventory** 與 ZIP 身分，再輸出受限的模型核對收據讓 replay 重驗。不得從縮減列自行補寫未知檔。[候選審閱入口](../../../../scripts/candidate_review.py) · [分類器](../../../../scripts/classify_unresolved_sources.py) · [inventory](../../../../scripts/candidate_inventory.py) · [資產複製規則](../../../../scripts/prepare_worker_assets.py) · [CPU ZIP 打包器](../../../../scripts/package_cpu_worker.py)

## 2. 來源證據、隨附原文與 v4 邊界

- **pin** 固定官方 Hugging Face 倉庫與 revision `b8f84f0b80c529de40b4fbb3544b84fa7233a513`。實際 ONNX 和衍生字表列能驗大小與摘要。YML 的取得與字表派生應由建置收據佐證，只憑 ZIP 內字表的指紋無法重驗其上游派生步驟。[模型 pin](../../../../packaging/ocr-models/ppocrv6-small-rec.json) · [既有官方原件查證](../b3b5-official-onnx-rerun-2026-11-20/official-onnx-check.json)
- **`MODEL-NOTICE.md`** 與 **`PaddleOCR-LICENSE.txt`** 在實際 CI 都是 `repo-blob / confirmed`，其摘要也分別符合 pin 的 `note`、`license` 欄位。可保留既有分類，再把兩份文件精確連到新模型 evidence。前者記模型卡 Apache-2.0 宣告、來源和待確認事項，後者是 PaddleOCR 專案原文。模型倉庫 LICENSE 連結曾回 404，現況、逐檔授權、ONNX 轉檔與字表適用範圍仍待確認。使用者接受的是受管 ZIP 的**揭露依據**，不等於已逐檔查證或可對外上傳。不得把 v6 授權套到尚在包內的 v4、偵測或方向分類模型。[模型揭露](../../../../packaging/ocr-models/MODEL-NOTICE.md) · [授權原文](../../../../packaging/ocr-models/PaddleOCR-LICENSE.txt) · [使用者決定](../../../../STATUS.md#d-新增規則與決定)
- **v4 仍並存時**，包內的 `_internal/rapidocr_onnxruntime/models/ch_PP-OCRv4_rec_infer.onnx` 維持 RapidOCR wheel／`RECORD` 的精確路徑與摘要規則。上述 CI 精簡分類沒有它的待審列，不能以此證明完整 ZIP 不含它。現有打包器要求 v4 rec 仍存在且雜湊合乎舊 pin，證據應從完整清單確認。受管 CPU 正常選 v6，非受管開發後端仍用 v4。**B3-6d 獲確認並實際移除後**，以該新候選的版本規則確認 ZIP 裡不再有 v4 rec，偵測及方向分類仍依各自既有政策核對。歷史並存候選的 replay 必須保持原有結果。[v6 使用路徑](../b3-6b-v6-recognition-2026-12-04/README.md) · [v4 模型來源](../b3b-ppocr-model-review-2026-11-20/current-models.json) · [版本核對](../../../../src/desktop_app/onnx_ocr.py)

## 3. 後續實作與驗收

| 預計改動 | 驗收 |
| --- | --- |
| `scripts/candidate_review.py` | 從**候選提交**讀 v6 pin。在 CPU 的完整 inventory 由路徑、大小、摘要與角色核對兩個 v6 檔和授權附件。把精簡證據綁到 X 的 pin、原 provenance 與建置輸入收據。舊報告保留舊 replay 行為。 |
| `scripts/classify_unresolved_sources.py` | 新增兩個受限的 v6 來源對照，供直接分類、候選審閱和新報告 replay 共用。在完整 CPU 清單用已核定的路徑及雜湊集合區分 v6 與 RapidOCR 偵測、方向分類及允許的 v4。拒絕未知 ONNX、同摘要放錯路徑、冒用 base 或報告指到不同 X 的資料。維持歷史 Tesseract 索引、確認層級與既有計數口徑。若新報告要增加欄位，先覆蓋讀取舊 schema 的相容性。 |
| `tests/test_candidate_review.py` | 預估新增 **9 個測試方法**。正向核對 v6 模型與字表、授權摘要及 replay。YML 僅為建置輸入。等長更改 ONNX。缺字表。字表等長改檔或派生收據不符。未知 ONNX 或正確 hash 放錯路徑。缺少或替換任一授權附件。錯誤 profile／pin 或 replay 改寫。v4 並存與移除模式各自拒絕錯誤內容。可用子案例覆蓋同一類，既有舊報告重放與完整清單反例照舊。 |
| 條件式延伸至 `scripts/run_windows_cpu_ci.py` | 若現有報告不足以綁 YML 到 X，在取檔及準備階段加純文字收據，列 pin revision、下載大小和摘要、字表派生結果、候選 X 與實物綁定。維持報告白名單，禁止帶模型或 ZIP。Linux 用小型合成資料測拒絕案例，Windows 只在後續獲准的驗收採真實物。 |

不得重寫 A6／A12／A13b 舊審閱、`tests/test_candidate_review.py` 的舊回放基準、正式模型 pin／固定雜湊、`known-gaps.json`、`obligations.json`、`component-template.json` 或 vendor。完整測試總數待實作實跑後同步 `EXPECTED_TESTS` 與 `docs/progress.json`，本輪不改數字。本輪未執行回歸、真實建置、候選 X 驗證、B3-9b 的授權門檻或發布。

實作前仍需使用者在 B3-6d 前確認真實簡中掃描的評估安排，以及 B3-9 是否等待掃描。若未通過「逐頁與合計字元錯誤均不增加」，v4 rec 維持並存。ZIP 內容與版次若要改動，由後續相依階段確認。B3-10／11 的授權條目與 B3-13 的公開範圍照各自待決狀態處理。[B3-9 稽核順序](../b3-9-audit-prep-2026-12/README.md) · [STATUS 的實機與授權決定](../../../../STATUS.md)
