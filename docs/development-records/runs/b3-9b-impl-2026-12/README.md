# B3-9b CPU 候選的 v6 模型與字表來源分類

2026-12-07（台北）。本輪實作 CPU 候選的模型來源核對。受測程式提交為 `4349d32ce2c8680c45edac2aa3a8997cbd92d501`，由 `7b7fb28df31ded23045e7bc5eccc590b5bf54be8` 開始。[先前勘查](../b3-9b-survey-2026-12/README.md) · [證據 manifest](manifest.json)

## 分類與核對範圍

| 資料 | 核對方式與結果 |
| --- | --- |
| 官方 v6 small ONNX | 候選審閱先驗完整 inventory 與 ZIP 內容，再依受審候選提交內的 pin 核對路徑、位元組數與 SHA-256。pin 本身也須比對已審閱的 SHA-256。符合時分類為 `pinned-model / confirmed`。 |
| 外部字表 | 精確核對 CPU 路徑與固定的衍生字表指紋，分類為 `pinned-model-derived-keys / confirmed`。證據同時引用上游 YML 指紋與兩份隨附文件。 |
| `inference.yml` | 在審閱報告中列出 pin 宣告的建置輸入網址、大小與 SHA-256。候選 inventory 若含這個 ZIP 成員即拒絕。候選審閱未重新下載 YML 或重做字表派生。 |
| `MODEL-NOTICE.md` 與 `PaddleOCR-LICENSE.txt` | 候選提交中的原文與 ZIP 內的附件，分別按 pin 核對大小與 SHA-256。兩份文件皆連回模型與字表的來源證據。 |
| v4 識別模型 | 依 B3b 固定證據核對 RapidOCR 1.4.4 wheel 內的獨立路徑與指紋。即使已有 wheel 擁有者，仍保留於 v4 並存期間的核對資料。與偵測、方向分類各自對照。分類版本 2 要求保留 v4，待 B3-6d 確認排除後再更新新候選的規則。 |
| 其他 ONNX | 未知路徑上的 ONNX 維持 `unknown / gap`。已知模型或字表的指紋若出現在錯誤路徑，即拒絕審閱。 |

新 CPU 報告以分類版本 2 保存模型與附件核對資料，外層 schema 與既有待審計數沿用原口徑。候選審閱、報告壓縮分片還原後重放與直接讀取來源報告的分類入口共用核對規則。歷史報告依原分類重放。來源分類的 `confirmed` 指檔案身分已核對，模型卡與逐檔授權的已知限制仍依原揭露。 [候選審閱](../../../../scripts/candidate_review.py) · [分類器](../../../../scripts/classify_unresolved_sources.py) · [v6 pin](../../../../packaging/ocr-models/ppocrv6-small-rec.json) · [v4 證據](../b3b-ppocr-model-review-2026-11-20/current-models.json)

## 驗證

- 先加入測試再執行原程式，同一測試模組內新增的十個案例全數未通過（8 個 assertion failure、2 個 error）。例如原審閱在 ZIP 與 inventory 一致時接受了錯誤 ONNX，沒有拒絕缺少字表的候選，也沒有輸出新版分類欄位。實作後，候選審閱、inventory、模型取得、資產準備、分類器舊介面、歷史索引與 gates 的重點測試合計 156 項全通過。缺件、等長改檔、錯路徑、pin 或分類資料竄改與未知 ONNX 都有案例。[反例與回放測試](../../../../tests/test_candidate_review.py)
- 用實際 PR #75 的 CI run `47284402755`、job `144877495295` 的 30 個既有報告分片重建精簡審閱報告，SHA-256 為 `d941e4fd31e847dd3ae428ddcc0bacb51a728fc9a5ce2ab6b9a92826b0b13157`。使用本輪程式執行 `candidate_review.py --replay` 成功。歷史報告來源為臨時合併提交 `9578ec8ca0d73f493bd93dc111b8064facc431b1`，行為與原分類一致，舊證據未改寫。[CI run](https://github.com/ChouTa-chuan/MarkItDown-exe/actions/runs/47284402755) · [CI 來源沿革](../b3-9b-survey-2026-12/README.md)
- 完整混合及逐模組回歸使用 `PYTHONPATH=src:tests`。執行、通過、跳過及退出結果見 [progress.json](../../../progress.json) 的 `full_regression`。首輪查出舊讀取介面與索引筆數問題，修正後兩套回歸僅跳過本機沒有 v6 模型檔的辨識案例。兩套均依要求以非零碼退出。原始摘要指紋見 [manifest](manifest.json)。
- 既有固定候選的 base 與 cpu gates 都 exit 0。base 的 `runtime_sbom_disclosed`、`redistribution_approved` 為 true，`runtime_sbom_complete`、`release_ready` 為 false。cpu 四個旗標皆為 false。[固定候選基準](../a13b-fixed-review-2026-11-18/README.md)

## 尚待驗證

本機未用新程式建置 Windows 候選或打開真實 CPU ZIP。正式來源 X 仍待 B3-9 固定，X 的 CPU 逐列來源對照、`cpu-archives` 義務及實物授權仍待查驗。這次只檢查準備證據及分類，沒有變更授權或公開狀態。[B3-9 稽核準備](../b3-9-audit-prep-2026-12/README.md)
