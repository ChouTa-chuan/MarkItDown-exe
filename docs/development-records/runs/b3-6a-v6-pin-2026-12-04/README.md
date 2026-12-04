# B3-6a｜固定官方 PP-OCRv6 small 模型、字表與打包接線

2026-12-04（台北）。依 [B3-6 前置調查](../b3-6-research-2026-12-04/README.md) 與使用者決定實作第一步：固定官方模型與字表、建立取得／離線核對／打包接線。**本階段不切換識別行為**，v4 rec 與 v6 並存，預設辨識仍是 v4。來源基底 `718925c`（origin/main），本階段提交只在本機，未推送、未開 PR。提交的完整 SHA 見 git log，不寫在本檔內。

## 1. 做了什麼

- **固定值**：[packaging/ocr-models/ppocrv6-small-rec.json](../../../../../packaging/ocr-models/ppocrv6-small-rec.json) 是唯一來源，記錄 repo、revision `b8f84f0b…`、`inference.onnx`（21,159,378 bytes）、`inference.yml`（150,579 bytes）、由 yml 推導的字表（74,947 bytes、18,708 行）與 CTC 輸出類別 18,710。數字取自 [b3b5 official-onnx-check.json](../b3b5-official-onnx-rerun-2026-11-20/official-onnx-check.json)，`tests/test_ocr_model_fetch.py` 的一致性測試會比對該證據與 b3b4 的 LFS 紀錄。
- **取得腳本** `scripts/fetch_ppocrv6_models.py`：只接受 https（重新導向後的最終網址也須為 https）、串流計算大小與 SHA-256、上限 32 MiB、寫入暫存檔後才以 `os.replace` 放到新目錄、字表由 `yaml.safe_load` 讀 `PostProcess.character_dict` 推導（每項一行、UTF-8、LF）。任何不符都明確失敗。opener 可注入供測試。
- **離線核對與複製** `scripts/prepare_worker_assets.py --models DIR`（必填）：核對 ONNX、yml 與字表的大小與雜湊、字表行數，並由 yml 重推字表比對；目錄內多出或缺少檔案即拒絕。通過後複製到 `worker-assets/models/`：ONNX、字表、模型說明、授權原文，並登記在 `installed-manifest.json` 的 `files`。拒絕時在建立輸出目錄之前失敗。
- **打包前後核對** `scripts/package_cpu_worker.py`：打包前核對 worker 資產中的 v6 ONNX、字表、說明與授權，以及 repo 內的說明與授權來源；另確認 v4 rec（`_internal/rapidocr_onnxruntime/models/ch_PP-OCRv4_rec_infer.onnx`）仍存在且雜湊符合 `onnx_ocr.MODEL_HASHES`。
- **建置接線** `scripts/run_windows_cpu_ci.py`：在 `worker-assets` 前加入 `fetch-ocr-models` 步驟，模型目錄放在 `output/ocr-models`，不上傳、不用 actions/cache。
- **授權附件** `packaging/ocr-models/`：`PaddleOCR-LICENSE.txt`（PaddleOCR 專案 LICENSE 副本，SHA-256 `3840c5c0…`，與 b3b 既有證據同一份）與 `MODEL-NOTICE.md`（來源、固定值、「模型卡宣告 Apache-2.0」作為使用者決定的揭露依據，並明列待確認事項）。未放進 `src/desktop_app/data/licenses/`。

## 2. 結果

| 項目 | 結果 |
| --- | --- |
| 混合回歸（`run_mixed_regression.py --expected-count 1232`） | 1232 執行，0 failure、0 error、0 skip，1 個預期失敗（既知 ONNX 繁中缺口），accepted。摘要見 [mixed-result.json](mixed-result.json)。 |
| 逐模組隔離（`check_isolated_tests.py --expected-count 1232`） | 71 模組，1232 執行，1231 通過，1 預期失敗，所有子程序 exit 0，accepted。 |
| 測試數變化 | 1189 → 1232（新增 43：fetch／pin／一致性 30，prepare／打包 13）。`EXPECTED_TESTS` 與 `docs/progress.json` 同步為 1232。 |
| 突變測試（每次只改一處，跑 `test_ocr_model_fetch` 與 `test_ocr_model_prepare`） | `drop-hash-compare`、`drop-size-cap`、`drop-https-check` 三項都讓測試失敗（失敗數 2、1、2+1 error）。每項結束後還原，雜湊與原檔相同。 |
| 既有測試調整 | `test_bundle_provenance` 的 prepare 呼叫改為注入假模型與假固定值，並驗證四個新登記檔。`test_candidate_inventory` 的合成 fixture 不含官方模型，其 `package()` helper 暫時替換 OCR 打包檢查（OCR 檢查由新測試覆蓋）。 |

## 3. 未驗證（不得視為通過）

- **真實檔案取得**：雲端代理對 huggingface.co 回 CONNECT 403，未取得真實 ONNX 與 yml，未驗證 revision 的實際下載與 LFS 重導向。待 hosted Windows。
- **真實 v6 模型的載入與辨識**：未在任何環境以真檔執行。RapidOCR 的 `rec_keys_path` 接線（B3-6b 之前不切換）未實測。
- **Windows 建置**：PyInstaller 收集 `worker-assets/models`、CPU ZIP 容量差額（ZIP 為 DEFLATE，需 Windows 建置量測）、candidate review 對新登記檔的審查結果，均未驗證。
- **簡中實機掃描**：v6 未退步的證據仍不足（見 B3-6 前置調查第 3 節），是 B3-6b 排除 v4 的前提，本階段未處理。
- **授權**：模型倉庫 LICENSE 連結現況、逐檔授權、字表與轉檔授權範圍皆仍為「待確認」（見 MODEL-NOTICE.md）。本階段依使用者決定採模型卡宣告作為受管 ZIP 內的揭露依據，不代表逐檔授權已核對。

## 4. 範圍與界線

- 識別行為不變：`src/desktop_app/onnx_ocr.py`、`component_workers/server.py` 未改，`MODEL_HASHES` 仍只驗證 v4。
- 未改：`protocol.py`（含 runtime 欄位與 COMPONENT_VERSION）、`packaging/ocr-worker.spec`、`src/desktop_app/data/licenses/known-gaps.json`（位元組不變）、`packaging/cpu-test-channel/`、obligations、固定候選、`vendor/`、既有證據目錄。
- `PUBLIC_UPLOAD_ENABLED` 維持 `False`，未上傳任何 Setup、worker 或模型，未建立 Release、tag，未觸發 workflow。
- `.github/workflows/windows-cpu-validation.yml` 未改：fetch 步驟在 `run_windows_cpu_ci.py` 內，workflow 本身已有 `scripts/**`、`packaging/**` 的觸發路徑，且只上傳 `reports/`，不會上傳模型或資產。需要連線 huggingface.co 的需求由 runner 滿足。
- **命名衝突**：repo 原有 `scripts/fetch_ocr_models.py`（雙語 Tesseract 模型的開發者入口，PROJECT_HANDOFF.md 有引用），本階段保持原樣不改；新取得腳本命名為 `scripts/fetch_ppocrv6_models.py`。規格原寫為 `fetch_ocr_models.py`，此處改名。
- 「用分號擠在同一行」的敘述：修改到的 `run_windows_cpu_ci.py` 與 `package_cpu_worker.py` 已拆開，並以 AST 比對確認除新增內容外語意未變。

## 5. 檔案

- [manifest.json](manifest.json)：日期、基底提交、結果與檔案雜湊。
- [mixed-result.json](mixed-result.json)：混合回歸摘要。
