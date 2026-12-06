# B3-9 候選 X 證據綁定稽核準備

2026-12-06（台北）。唯讀盤點來源為 `866636c1890e9e64f47b74dbb9133a58432caf50`。**X 尚未選定，本輪未執行候選重建、Windows 觀測、gates 或簽署。** `b17d51bc99f8402f16b99f98bbe3b3370530bc6c`（以下簡稱 `b17d51b`）是舊 A13b 候選。B3-12 設計採已合併的修訂 `1aba24acd109a1900feb4140dc5e103976423ef7`（PR #71，合併提交 `bd66acddc7e5a996c4022200207ef5415edc20fa`）。原稿要 runner 等人工保留 PR，現行設計改為事前開啟 PR、一次手動核准及事後結案。這是 B3-13 的設計，B3-9 僅固定可供後續對照的證據。[STATUS C／D 節](../../../../STATUS.md) · [B3-12 設計](../b3-12-design-2026-12-04/README.md) · [檔案指紋](manifest.json)

## 填表方式

| 欄位 | B3-9 填寫內容 |
| --- | --- |
| 項目 | base／cpu、義務 ID、證據對象與必要的依賴階段。 |
| 來源提交 | 寫完整 X。若收據來自較新的控制端 S，另記 S、run ID／attempt 和 workflow，並指出收據中哪個欄位綁定 X。 |
| 檔案與 SHA-256 | 寫相對路徑、實物 SHA-256、報告 SHA-256 及其來自 X 的查證。複合證據分列。 |
| 驗證方式 | 記錄 runner、命令或比對欄位，區分靜態字串、建置宣告與實際載入。 |
| 結果 | 只用「通過／失敗／未執行」。通過必須有本列指定的證據。找到歷史結果可附註，但 X 仍為未執行。 |
| 證據連結 | 連到原始紀錄、報告相對路徑及 run／artifact ID。記錄 artifact digest 和個別檔案 SHA-256。 |
| 效期或到期日 | Git 固定證據以提交為準。短期 artifact 記 API 的 UTC `expires_at`，目錄另記簽章的 UTC 到期。先標「待填」。到期前保存必要的純文字證據。 |

## 候選、模型、揭露與簽署

| 項目 | 來源提交 | 檔案與 SHA-256 | 驗證方式與依賴 | 結果 | 證據連結 | 效期或到期日 |
| --- | --- | --- | --- | --- | --- | --- |
| **base 重定 X** | 舊 `b17d51b`，X 待定 | `bundle-provenance.json`、source review、完整 inventory、純 Python 模組、披露檔及 Setup 生命週期收據，SHA-256 待填 | Windows 固定 checkout X，核對 source review 的原始 provenance SHA-256、profile、包內檔案與經驗收的 Setup bytes。普通 base 和內建測試公鑰的 `cpu-test` 產物需各用匹配 profile 的基準。若後續選擇整合四語 Tesseract 的 `cpu-test`，須補該組合的基準。 | 未執行 | [A13b base 舊審閱](../a13b-fixed-review-2026-11-18/base-source-review.json) · [B1b 對照](../../../base-test-build.md) | X 的 run、artifact 到期待填 |
| **cpu 重定同一 X** | 舊 `b17d51b`，X 待定 | `bundle-provenance.json`、source review、`component.json`、ZIP、逐檔 inventory 與純模組 SHA-256 待填 | 在同 X 的 Windows CPU run 核對 ZIP 大小、摘要與成員指紋，登記 profile。依賴 B3-6c 固定揭露。若 B3-6d 尚未完成，依既有決定先向使用者確認 B3-9 是否等待掃描。若在移除 v4 之前固定，必須記載 v4 仍在，後續移除會改變候選 bytes，須重定證據。B3-9b 再逐列重做 `origin-known`／封存來源。 | 未執行 | [A13b CPU 舊審閱](../a13b-fixed-review-2026-11-18/cpu-source-review.json) · [候選審閱器](../../../../scripts/candidate_review.py) | X 的 run、artifact 到期待填 |
| **v6 model pin 與實物** | pin 引入 `ba54df1dfa565288682a84e4ce02234173e8fa5b`，X 待定 | 官方 revision 與三份檔案 SHA-256 見下方。X 的 pin 檔本身及各實物 SHA-256 待核 | B3-9 以 X 的 pin 比對下載的 ONNX、YML 與衍生字表。依 YML 的 `PostProcess.character_dict` 重建字表，核對編碼、換行、順序及 CTC 類別。重新開 ZIP，驗受管 `worker-assets/models/` 內的 ONNX 與字表及兩份授權附件。YML 是重現用輸入，B3-6a 的隨包檔案清單未要求包含 YML。B3-6b 已切受管 v6，非受管開發後端仍以 v4。固定樣本與真實簡中分開。 | pin 查對通過。X 實物未執行 | [正式 pin](../../../../packaging/ocr-models/ppocrv6-small-rec.json) · [B3-6a](../b3-6a-v6-pin-2026-12-04/README.md) · [B3-6b](../b3-6b-v6-recognition-2026-12-04/README.md) · [PR 74 Windows CI](https://github.com/ChouTa-chuan/MarkItDown-exe/actions/runs/47280563297) | pin 隨 Git，X 的 run 到期待填 |
| **授權揭露與 evidence 逐條綁定** | 歷史 `b17d51b`、B3-5／B3-6，X 待定 | `known-gaps.json`、`known-gaps.md`、`MODEL-NOTICE.md`、`PaddleOCR-LICENSE.txt`、base／cpu 嵌入目錄及 obligations 所引每項 SHA-256 待填 | B3-6c 完成文字後，用 X 的 source review 重驗 `known_gaps.py --check`，比對凍結包內檔案。每個非 open 條目、每一目錄引用分列，驗檔案摘要與 X 的實物來源。只換登記表的 SHA 或 gates exit 0 無法證明歷史證據屬於 X。B3-9b 補 CPU 逐列來源。另保存兩 profile 四旗標與 blocked 清單。 | 決定與歷史證據查對通過。X 重驗未執行 | [B3-5 原始紀錄](../b3-5-cpu-known-gaps-2026-12-03/README.md) · [B3-6 調查](../b3-6-research-2026-12-04/README.md) · [模型揭露](../../../../packaging/ocr-models/MODEL-NOTICE.md) · [義務登記](../../../../packaging/redistribution/obligations.json) | Git 固定。X 證據 artifact 到期待填 |
| **測試通道與真實簽章** | 簽署器 PR 69、雙 job PR 72、應用驗收 PR 75；X 與 S 待定 | `build-record.json`、`verify-record.json`、`cpu-test-catalog.json`、實際 ZIP SHA-256／長度及 Setup／Core 指紋待填。另記公鑰指紋、`catalog_id`、`key_id`、版次與內建下限 | B3-7b3 用 main 的首次 run 經 Environment 核准取得真實目錄。以同一 runner 的 ZIP 驗證配對與凍結端正向 OCR。查 run ID 等於簽署版次、attempt 為 1、版次高於已發布最高值，核對同 run 兩份紀錄和簽章。若 7b3 並非 X，只能佐證流程，X 的成套產品仍需依 B3-12 重驗。 | 既有 PR CI 的無 secret 建置通過。B3-7b3 真實簽署與 X 未執行 | [B3-7 設計](../b3-7-cpu-channel-design-2026-11-24/README.md) · [簽署腳本證據](../b3-7b2-signing-2026-12-03/README.md) · [雙 job 紀錄](../b3-7b2-workflow-2026-12-04/README.md) · [應用層驗收](../b3-7b2-3-in-app-acceptance-2026-12-04/README.md) · [PR 75 簽署 job 跳過](https://github.com/ChouTa-chuan/MarkItDown-exe/actions/runs/47284402772/job/144877497205) | 交換 artifact 現行 7 天，簽章目錄最長 30 天。各 UTC 到期待填 |

正式 pin 的 revision 為 `b8f84f0b80c529de40b4fbb3544b84fa7233a513`。下列為查對到的靜態指紋，可直接作 B3-9 實物的預期值。[B3-6a 固定值與方法](../b3-6a-v6-pin-2026-12-04/README.md) · [既有官方原檔測試](../b3b5-official-onnx-rerun-2026-11-20/official-onnx-check.json)

| 檔案 | SHA-256 |
| --- | --- |
| `inference.onnx` | `5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634` |
| `inference.yml` | `ab078671bb49f06228eadccd34f1bb501e157f7a047095ffb943ba81512c77d1` |
| `ppocrv6-small-rec-keys.txt` | `b5f2bfe2bdd9448429e3e82b51c789775d9b42f2403d082b00662eb77e401c5d` |

2026-12-04 使用者接受模型卡 Apache-2.0 宣告作為**受管 CPU ZIP 的揭露依據**。LICENSE 連結曾回 404，現況仍待確認。專案的 Apache-2.0 原文可作隨附資料，逐檔 LICENSE、ONNX 轉檔及字表的個別授權範圍仍待確認。沿用 B3-5 對前一候選模型所做的揭露時，須分清哪些權重實際仍在 X。接受揭露依據未帶來 CPU 公開上傳授權。[STATUS D 節](../../../../STATUS.md#d-新增規則與決定) · [B3-6 調查](../b3-6-research-2026-12-04/README.md)

## 延後的 Windows 觀測

2026-12-03 使用者決定併入 B3-9 的 Windows 定版，當時不另開暫時 job。這樣能讓 API、實際載入模組與 SHA-256 指向同一候選。原歷史紀錄的觀測提交為 `392d094d0de360bcb7d8b79f47a5283b161b6e27`，使用 `b17d51b` 作審閱基準（run 44755140396）。列出的舊 SHA 供交叉對照，X 仍需實測。[使用者延後決定](../../../../STATUS.md#d-新增規則與決定) · [原始 Windows JSON](../b3c-cpu-native-review-2026-11-20/cpu-native-observation.json) · [原始 wheel 盤點與觀測計畫](../b3-2b-opencv-onnxruntime-numpy-notices-2026-11-23/README.md)

| 項目 | 來源提交 | 檔案與 SHA-256 | 驗證方式 | 結果 | 證據連結 | 效期或到期日 |
| --- | --- | --- | --- | --- | --- | --- |
| **Orbbec** | 舊 wheel／Windows 基準如上，X 待定 | `cv2/cv2.pyd` 與已載入模組報告 SHA-256，X 待填 | 舊盤點只有 `Orbbec: YES` 建置宣告，無獨立 Orbbec DLL。從 X 實際匯入 cv2，保存完整宣告、程序模組清單和載入路徑。未看到獨立 DLL 仍不足以確認靜態成員、版本或授權。 | 未執行 | [B3-2b Orbbec 與 Windows 觀測計畫](../b3-2b-opencv-onnxruntime-numpy-notices-2026-11-23/README.md) | Git 舊證據固定，X 到期待填 |
| **onnxruntime 建置** | 舊 wheel／Windows 基準如上，X 待定 | 實際載入的 onnxruntime 原生檔及建置輸出 SHA-256，X 待填 | 保存 X 的 `get_version_string()`、`get_build_info()` 與對應檔案指紋。可說明套件建置身分，逐成員範圍仍需各自證據。歷史 API 輸出未找到來源。 | 未執行 | [B3-2b 建置觀測計畫](../b3-2b-opencv-onnxruntime-numpy-notices-2026-11-23/README.md) · [wheel 證據](../b3-2b-opencv-onnxruntime-numpy-notices-2026-11-23/wheel-observation.json) | Git 舊證據固定，X 到期待填 |
| **ITT／IPP 建置行** | 舊 wheel／Windows 基準如上，X 待定 | X 的 `cv2.pyd` 與擷取報告 SHA-256 待填 | 舊二進位字串為 ITT 3.25.4、IPP 2026.0.0。保存 X 的 `cv2.getBuildInformation()` 中 `Trace:` 與 `Intel IPP:` 原文。舊觀測採過濾清單，未保存這兩行的執行輸出。仍把 IPP 2021 Update 10 原文與建置宣告分開揭露。 | 未執行 | [B3-2b 版本分級](../b3-2b-opencv-onnxruntime-numpy-notices-2026-11-23/README.md) · [B3-2c ITT 原文](../b3-2c-itt-notice-2026-12-03/README.md) | Git 舊證據固定，X 到期待填 |
| **NumPy OpenBLAS** | 舊 wheel／Windows 基準如上，X 待定 | 舊 OpenBLAS DLL SHA-256 `ed4f167a5330424524f45258e7ca2c8d7f03c0cba1f30ee4985553ac1f88ecf8`，X 待填 | 舊 `0.3.34` 來自 DLL 字串。X 用 NumPy `show_config(mode='dicts')` 保存 BLAS 建置資訊、實際載入 DLL SHA-256。有可用版本 API 時另記結果，未知的 libgfortran 版本仍分開。歷史 Windows API 輸出未找到來源。 | 未執行 | [B3-2b wheel 盤點](../b3-2b-opencv-onnxruntime-numpy-notices-2026-11-23/wheel-observation.json) · [B3-2b 觀測計畫](../b3-2b-opencv-onnxruntime-numpy-notices-2026-11-23/README.md) | Git 舊證據固定，X 到期待填 |
| **cv2.pyd 雜湊** | 舊觀測 `392d094…`，X 待定 | 舊 `f1e76ab01cf4d33af780adf8ada1a26c5eaeecc55d2cbe8a5e288195e8f9b0dd`，X 待填 | 讀取實際載入模組路徑，計算已凍結 bundle 和 ZIP 內同一 `cv2.pyd` 的 SHA-256。把此次 Orbbec、ITT、IPP 的觀測都關聯到該檔。 | 舊紀錄交叉比對通過。X 未執行 | [B3c Windows 原報告](../b3c-cpu-native-review-2026-11-20/cpu-native-observation.json) · [B3-2b wheel SHA-256](../b3-2b-opencv-onnxruntime-numpy-notices-2026-11-23/wheel-observation.json) | Git 舊證據固定，X 到期待填 |

## 定版前確認

- `COMPONENT_VERSION`、簽署腳本與範本目前同為 **1.0.1**，測試通道紀錄的最高公開版次為 **0**。v6 ONNX、字表及後續揭露會改變 ZIP 內容。本輪沒有找到 v6 CPU ZIP 的公開收據，程式碼/報告合併不代表產品公開。若開發或驗收環境已安裝舊內容的 1.0.1，新的同版 ZIP 與已登記逐檔摘要可能衝突。先確認是否需升版或只對開發環境做移除再裝，記錄升級與回滾結果。保留現有完整性檢查。[worker 版本](../../../../src/desktop_app/component_workers/protocol.py) · [簽署範本](../../../../packaging/cpu-test-channel/component-template.json) · [最高版次](../../../../packaging/cpu-test-channel/published-revisions.json) · [元件交易](../../../../src/desktop_app/components/lifecycle.py)
- [ ] B3-6c 的授權與品質揭露固定。B3-6d 若要移除 v4，先證明真實簡中逐頁及合計字元錯誤均未增加，標點另列。B3-9 是否等待掃描按現有決定另向使用者確認。避免把真實使用者掃描檔寫入證據目錄。
- [ ] 同一 X 收齊 base／cpu 的完整實物基準及逐條綁定。B3-9b 每列填來源證據與摘要，保留尚待確認的成員。
- [ ] B3-7b3 另存真正簽章和同跑驗收的有限元資料。到期前保存必要文字證據與完整 hash，版次與公開收據等到實際發布才寫回。
