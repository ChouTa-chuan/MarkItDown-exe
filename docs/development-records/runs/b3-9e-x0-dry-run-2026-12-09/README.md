# B3-9e 預備候選 X0 乾跑結果（2026-12-09）

X0 = main `78870be236e16baca0630a9bb83eb5b994a74148`（PR 96 合併後）。乾跑只用來看「固定 X 會改到什麼」，不是固定 X，沒有上傳任何產品。

## 1. 執行

| 項目 | 結果 |
| --- | --- |
| base validation（run 48213716471，workflow_dispatch，candidate_source=X0，attempt 1） | 成功；artifact 保留到 2026-12-16 |
| cpu validation（run 48213719570，同上） | 成功；artifact 保留到 2026-12-16 |
| 審閱還原 | 從 Checks 註解分片還原 base 32 片、cpu 31 片，雜湊核對通過；兩份審閱都是 pinned、workflow_dispatch、source_commit=X0 |

審閱檔存在本環境暫存區（不入庫）。X 正式固定時（9g）會重做並把純文字證據存入 repo。

## 2. 給 U2 用的清單：cpu 的未知元件

X0 推導結果與 A13b 完全一致（鎖檔沒變）：

- **cpu-cpython（1 項）**：`cpython/libffi`
- **cpu-wheels（14 項）**：
  - numpy：`gcc-runtime-libgfortran`、`numpy-bundled-sources`
  - onnxruntime：`onnxruntime-third-party-superset`
  - opencv-python：`ipp-icv`、`libjpeg-turbo`、`libpng`、`libtiff`、`libwebp`、`openjpeg`、`protobuf`、`zlib`
  - pillow：`fribidi`、`libyuv`、`raqm`

其餘 cpu 條目（cpu-microsoft、cpu-geos、cpu-rapidocr-models、cpu-redistribution-decision、cpu-archives、cpu-source-attribution）沒有未知元件，不需要在 X 之前決定。

白話：這 15 項是「套件裡確定帶了這些第三方元件，但我們查不到它的版本或完整原文」。U2 問的是：要不要像基本包那樣，「承認有這些缺口，並寫進隨包的揭露檔」，而不是繼續把它們標成未解決。

## 3. X0 與 A13b 的差異（會影響 X 要做什麼）

| 項目 | base | cpu |
| --- | --- | --- |
| 待審未對照列（unresolved） | 264，與 A13b 相同 | 272（A13b 為 269，+3） |
| origin-known 列 | 30，與 A13b 相同 | 28，與 A13b 相同 |
| 分類列新增／移除 | 無／無 | 新增 5（v6 ONNX、字表、MODEL-NOTICE、PaddleOCR-LICENSE、geos-lgpl-notice）；移除 2（flatbuffers、rapidocr-onnxruntime 的補充原文已不算待審） |
| 內容雜湊變動的列 | 21（多為各套件 RECORD、安裝清單、build-profile 等產生檔） | 12（含 known-gaps.md、test-build-limitations.md、各清單與 RECORD） |

這些列在 9h 都要重新綁定到 X；含 known-gaps.md 的改動，代表 9f 重產揭露檔時它的雜湊會跟著動。

## 4. 乾跑發現的真問題（X 之前必須處理）

1. **gates 與候選審閱不相容（B3-9b 漏洞）**：X0 的 cpu 審閱含 v4 偵測模型等「無待審原因但為已核對模型」的列（B3-9b 讓 `candidate_review.py` 保留這些列），但 `scripts/redistribution_gates.py` 第 339 行只放行隨包揭露檔，直接報「Review row without reason is not a packaged disclosure: …ch_PP-OCRv4_det_infer.onnx」。B3-9b 的測試只重放舊報告，沒抓到。需要一個小修（gates 放行審閱 `cpu_ocr.files` 內的路徑）加真實新格式審閱的反例測試。這是 scripts，不是隨包內容，可在 9f 之前單獨一個 PR。
2. **登記表有過期選擇器（9h 處理）**：`package-original-notice-pending:rapidocr-onnxruntime`（cpu-rapidocr-models）與 `package-original-notice-pending:flatbuffers`（cpu-flatbuffers）在 X0 審閱中已不存在，gates 判為 stale selector，登記表需同步更新。
3. **各項證據仍綁舊候選（預期，9g／9h 處理）**：Microsoft 探測基準（base 報「Probe basis source differs from the catalog source」）、cpu 原生觀測基準（9d 新增參數化，需用 X 重跑）、各目錄與 obligations 的 source_commit 與雜湊（我在暫存副本改了 15 筆引用才讓 gates 走下去）。

乾跑修補後（略過上述綁定、放行 cpu_ocr 列、移除過期選擇器），cpu gates 為 accepted；四旗標仍全為 false（runtime_sbom_disclosed 也為 false，因為仍有 7 個 cpu 條目未關閉）。base gates 卡在 Microsoft 探測基準，需 9g 的 Microsoft 探測重跑才能完整驗。

## 5. 未做

- known-gaps 重產差異（第 c 項）：`known_gaps.py --check` 要求登記表與審閱綁定同一候選，尚未綁定，留到 9f。
- 稽核器（9c）對 X0 的失敗清單：需要 X0 的綁定清單，由 9h 建立，目前沒有。
