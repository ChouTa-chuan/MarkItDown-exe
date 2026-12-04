# B3-6b｜受管 CPU 識別改用 PP-OCRv6 small，移除 ONNX 繁中預期失敗

2026-12-04（台北）。依 [B3-6 前置調查](../b3-6-research-2026-12-04/README.md)、[B3-6a](../b3-6a-v6-pin-2026-12-04/README.md) 與 STATUS D 節 2026-12-04 的決定實作第二步。基底為 origin/main `b4a6cf3`，分支 `claude/b3-6b-impl`，只在本機提交；未推送、未開 PR、未建 Release／tag、未觸發 workflow。提交的完整 SHA 見 git log，不寫在本檔內。

## 1. 做了什麼

- **`src/desktop_app/onnx_ocr.py`**：`OnnxOCR(..., recognizer=None|V6Paths)`。
  - `None` 走原本的 PP-OCRv4，供非受管的開發用 `onnx` 後端，行為不變。
  - `V6Paths` 時驗證 det、cls（套件內原檔）與 v6 ONNX、字表，不驗證 v4 rec。
  - v6 雜湊採串流計算，沒有 16 MiB 上限。
  - 建立 RapidOCR 時傳入 `rec_model_path`、`rec_keys_path`，建立後檢查 CTC 輸出類別數等於字表行數加 2（18,710），不符即拒絕。
  - v6 的 notice 改為「受管 CPU OCR（PP-OCRv6 small 識別）結果請核對。」，不寫成準確度保證。
- **`src/desktop_app/component_workers/server.py`**：`ocr_recognizer()` 決定路徑。
  - 凍結時只從 `sys._MEIPASS/worker-assets/models` 取得，忽略 `MARKITDOWN_OCR_V6_DIR`。
  - 非凍結時才接受該環境變數；沒設定就失敗，不退回 v4。
  - 另以 AST 比對 HEAD，除新增的 `ocr_recognizer` 與 `recognizer=` 參數外，程式語意一致。
- **`tests/test_onnx_ocr.py`**：預期失敗裝飾器移除，原測試改名為 `test_traditional_chinese_quality_v6`，圖片與兩個斷言保留。新增簡中與英文的嚴格測試。新增 V6 單元測試（缺檔、大小、雜湊、類別數、路徑傳遞、v4 路徑不變、v6 不驗 v4 rec）。
- **`tests/test_ocr_v6_worker.py`**（新檔）：凍結忽略環境變數、非凍結未指定目錄即失敗、CI 缺模型即失敗而非跳過。
- **固定樣本**：`tests/fixtures/ocr-simplified-meeting.png`、`ocr-english-document.png` 自 b3b 證據複製，sha 記於同名 `.json`。
- **回歸驗收**：`check_isolated_tests.py`、`run_mixed_regression.py`、`tests/test_regression_driver.py` 的預期失敗改為必須是空清單；`KNOWN_EXPECTED_FAILURE` 常數移除。
- **`.github/workflows/linux-regression.yml`**：新增「Fetch pinned PP-OCRv6 small models」步驟，用 `scripts/fetch_ppocrv6_models.py` 取到 `$RUNNER_TEMP/ocr-models` 並設定 `MARKITDOWN_OCR_V6_DIR`。`EXPECTED_TESTS` 1317 → 1344。
- **`scripts/check_cpu_worker_acceptance.py`**：在真正 frozen worker 上辨識三張固定圖（繁、簡、英），斷言目標文字；已安裝的 v6 字表與 ONNX 各改一個 byte，辨識必須失敗，還原後必須成功。報告新增 `fixed_samples`、`tamper_checks`、`fixed_samples_passed`，`traditional_chinese_quality_passed` 仍為 False。檢查數 Windows 由 11 增為 13，其他 10 → 12。
- **`scripts/run_windows_cpu_ci.py`**：凍結驗收檢查數門檻 11 → 13。升級（8 項）與復原（6 項）門檻未改。
- **`docs/progress.json`**：`tests_run` 1344、`tests_passed` 1341、`tests_skipped` 3、`tests_expected_failures` 0；`full_regression_accepted` 改為 false（本機有 3 項未驗證跳過）。`qt_lifecycle.known_expected_failure` 改為註記移除版本，歷史數字保留。已執行 `build_progress.py`。

未改：`protocol.py`（含 runtime 欄位與 COMPONENT_VERSION）、`ocr-worker.spec`、`component-template.json`、`known-gaps.json`、obligations、固定候選、非受管 onnx 後端的 UI 標籤與文字、`PUBLIC_UPLOAD_ENABLED`（維持 False）。STATUS.md 未改。

## 2. 結果

| 項目 | 結果 |
| --- | --- |
| 混合程序回歸（`run_mixed_regression.py --expected-count 1344`，`TESSDATA_PREFIX` 已設定） | 執行 1344，通過 1341，failure 0，error 0，預期失敗 0，**跳過 3**，`accepted: false`。跳過的三項為 v6 真實辨識測試，本機無模型檔，見 [mixed-result.json](mixed-result.json)。 |
| 逐模組獨立程序（`check_isolated_tests.py --expected-count 1344`） | 75 模組，執行 1344，`accepted: false`。唯一非零退出為 `test_onnx_ocr`（exit 1），原因是同一組三項跳過；其餘模組皆 exit 0。見 [isolated-summary.json](isolated-summary.json)。 |
| 模組級測試 `test_onnx_ocr` | 29 項：26 通過，3 跳過（未驗證）。 |
| 模組級測試 `test_ocr_v6_worker` | 9 項，全數通過。 |
| 模組級測試 `test_regression_driver` | 5 項，全數通過（修正一項期望值：`passed` 由 3 改為 4，因為原本的預期失敗不再被扣減）。 |
| 測試數變化 | 1317 → 1344（+27）：`test_onnx_ocr` 由 12 增為 29（+17），新增 `test_ocr_v6_worker` 9 項，`test_regression_driver` 由 4 增為 5（+1）。`EXPECTED_TESTS` 與 `docs/progress.json` 同步為 1344。 |
| 突變測試（[mutation_check.py](mutation_check.py)，每次只改一處） | 6 處全部被偵測：移除雜湊比對、RapidOCR 未傳字表路徑、停用 CTC 類別數檢查、凍結 worker 接受環境變數、非凍結未指定目錄時靜默退回、v6 仍驗證 v4 rec。每次還原後雜湊與原檔相同；基準（未突變）為 OK，3 項跳過。 |

**跳過不計為通過**：三項 v6 測試在本機標為「未驗證（跳過）」，因此混合與逐模組檢查都不接受。CI 設定 `CI=true` 且 `fetch` 步驟成功時，它們會實際執行；若目錄缺失則失敗。

## 3. 未驗證（本機未執行，不得視為通過）

- **真實 PP-OCRv6 模型取得**：雲端代理對 huggingface.co 回 CONNECT 403，本機沒有 v6 真檔。CI 的 `fetch_ppocrv6_models.py` 步驟未實跑。
- **v6 真實辨識**：`test_traditional_chinese_quality_v6`、`test_simplified_chinese_quality_v6`、`test_english_quality_v6` 三項未執行。RapidOCR 的 `rec_img_shape` 沿用套件預設（3×48×320），與 b3b5 評估使用的設定相同，但未在本機以真檔確認。
- **凍結 worker 驗收**（Windows）：三張固定樣本辨識、v6 改檔拒絕與還原、檢查數 13、PyInstaller 收集 `worker-assets/models`、CPU ZIP 容量差額均未在 Windows 執行。`run_windows_cpu_ci.py` 的升級（8）與復原（6）驗收也未重跑。
- **固定樣本與真實掃描**：固定三圖通過（若 CI 通過）不代表真實掃描品質。簡中真實掃描仍未驗證，v4 rec 因此仍保留（B3-6d 才排除）。
- **授權**：模型倉庫 LICENSE 連結現況、逐檔授權、字表與轉檔授權範圍仍為「待確認」。本階段未改 `known-gaps` 或揭露文字（屬 B3-6c）。

## 4. 需要決定或注意的事

- 本階段**沒有**升版 `COMPONENT_VERSION`，也沒有改 `protocol.py`；依使用者指示延後再議。
- `docs/development-status.md`、`PROJECT_HANDOFF.md` 與 `docs/validation-results.json` 仍提到舊的預期失敗名稱，屬歷史或背景文件，依 AGENTS.md 不更新。
- `mutation_check.py` 內含本機路徑，只作為證據保存，不是可攜工具。

## 5. 檔案

- [manifest.json](manifest.json)：日期、基底提交、結果、未驗證清單與檔案雜湊。
- [mixed-result.json](mixed-result.json)、[isolated-summary.json](isolated-summary.json)：回歸摘要。
- [mutation_check.py](mutation_check.py)：六項突變測試腳本。
