# B3-6 前置調查｜PP-OCRv6 small ONNX

2026-12-04（台北）。使用者已選定 CPU 選配元件採用官方 PP-OCRv6 small 識別模型。本報告整理開工前的三項決定。調查沿用既有辨識結果。來源提交、網址擷取時間與 SHA-256 見 [manifest.json](manifest.json)。[B3 決定存檔](../../../history/status/2026-11-21-b3-decisions.md) · [STATUS](../../../../STATUS.md)

## 1. 模型卡授權

| 對象 | 確認到的宣告與出處 | 尚未確認 |
| --- | --- | --- |
| 官方 PP-OCRv6 small ONNX 識別模型 | B3b4 保存了 `PaddlePaddle` 官方模型卡原文，固定版檔頭寫明 `license: apache-2.0`，內文的 Apache 2.0 徽章連到 `./LICENSE`。B3b5 於 2026-11-20 查到 `resolve/main/LICENSE` 回傳 404。 | 2026-12-04 存取模型卡、固定版 LICENSE 與現行 LICENSE 時，雲端代理回傳 CONNECT 403，無法判斷連結今天是否仍失效。未取得官方 ONNX 模型倉庫的獨立授權原文，也未找到另列的 NOTICE 或逐檔授權資料。[官方模型卡](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx) · [LICENSE 連結](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/resolve/main/LICENSE) · [B3b4 原文摘錄](../b3b4-v6-official-provenance-2026-11-20/license-excerpts.md) · [B3b5 查證](../b3b5-official-onnx-rerun-2026-11-20/README.md) |
| PaddlePaddle 官方 Paddle 權重 | B3b4 記錄固定版 `bd619643…` 的原生 Paddle 模型卡也寫明 `license: apache-2.0`。 | 本輪同樣遇到代理 CONNECT 403；原生權重及官方 ONNX 分開發布，這張卡不能補足 ONNX 或字表的逐檔授權範圍。[官方原生模型卡](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec) · [B3b4 來源紀錄](../b3b4-v6-official-provenance-2026-11-20/sources.json) |
| PaddleOCR 官方原始碼與技術資料 | 固定提交的專案 README 宣告 Apache 2.0，根目錄 LICENSE 是 Apache License Version 2.0 原文，本輪 HTTP 200，雜湊與既有存檔相同。官方技術頁與模組頁列出 v6 small 識別模型。 | 根目錄 LICENSE 的文字與技術頁均未逐檔說明此 ONNX 及字表的適用範圍。官方 README 引用的 PaddleOCR 3.0 論文是技術背景，未用它推定 v6 權重或字表的授權。[專案 LICENSE](https://raw.githubusercontent.com/PaddlePaddle/PaddleOCR/b03f46425e8ff4442b268ce449e3eef758146cd4/LICENSE) · [既有授權全文](../b3b-ppocr-model-review-2026-11-20/PaddleOCR-v3.7.0-LICENSE.txt) · [官方 v6 技術頁](https://raw.githubusercontent.com/PaddlePaddle/PaddleOCR/b03f46425e8ff4442b268ce449e3eef758146cd4/docs/version3.x/algorithm/PP-OCRv6/PP-OCRv6.en.md) · [PaddleOCR 3.0 論文](https://arxiv.org/abs/2507.05595) |
| 偵測與方向分類 | 既有 v6 評估保留 wheel 內的 v4 det 與 mobile v2.0 cls。本輪也建議維持，沿用既有模型授權揭露。官方模組頁另列 `PP-OCRv6_small_det` 與 `PP-LCNet_x0_25_textline_ori` 等候選。 | 這些替換候選的 ONNX 來源、雜湊和個別授權未查證。若範圍擴大，需查各別模型卡及隨附原文。[現有模型證據](../b3b-ppocr-model-review-2026-11-20/current-models.json) · [官方偵測頁](https://raw.githubusercontent.com/PaddlePaddle/PaddleOCR/b03f46425e8ff4442b268ce449e3eef758146cd4/docs/version3.x/module_usage/text_detection.en.md) · [官方方向分類頁](https://raw.githubusercontent.com/PaddlePaddle/PaddleOCR/b03f46425e8ff4442b268ce449e3eef758146cd4/docs/version3.x/module_usage/textline_orientation_classification.en.md) |

將來如要重新核對，需開放 `huggingface.co`，用途是讀取固定版與現行模型卡、LICENSE、檔案清單及 `inference.yml`。本輪依使用者指示以既有證據完成報告。現有原文可用來準備授權附件，另應保留模型卡宣告、來源及範圍揭露，並在實作時核對上游是否另提供 NOTICE。

## 2. 外部字表如何隨附

官方 ONNX 的固定版本為 `b8f84f0b80c529de40b4fbb3544b84fa7233a513`，21,159,378 bytes，沒有內嵌字表。B3b5 已驗證同一版本的 `inference.yml` 中 `PostProcess.character_dict` 有 18,708 個項目。依原順序輸出 UTF-8，每項一行、LF 結尾，得到 74,947 bytes（73.2 KiB）。RapidOCR 1.4.4 會自行加上 CTC blank 與空格，對應模型的 18,710 個輸出類別。模型卡宣告 Apache-2.0，原始 YAML 與擷取出的字表沒有個別授權聲明可供核對。[官方固定版 inference.yml](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/raw/b8f84f0b80c529de40b4fbb3544b84fa7233a513/inference.yml) · [字表與 ONNX 雜湊](../b3b5-official-onnx-rerun-2026-11-20/official-onnx-check.json) · [既有字表授權查證](../b3b4-v6-official-provenance-2026-11-20/README.md)

| 附檔選項 | 授權、驗證、離線操作與容量 |
| --- | --- |
| **A．CPU ZIP 內，同放在受管的 `_internal/worker-assets/models/`（建議）** | ONNX 和字表相鄰，明列為 PaddlePaddle 來源，授權原文與來源說明同包。兩檔列入 worker 資產清單及元件逐檔雜湊。離線安裝一次，裝妥後自然位於受管目錄。字表增加 74,947 bytes 解包容量。 |
| **B．CPU ZIP 內，與 wheel 資產同放在 `_internal/rapidocr_onnxruntime/models/`** | 同樣一次離線安裝，容量及逐檔驗證與 A 相同。授權清單必須區分官方 v6 與 wheel 原有內容，打包時另需防止 PyInstaller 模型收集路徑混用或覆蓋。 |
| **C．獨立的受管模型資料夾，由第二個簽署元件安裝** | worker ZIP 較小，但使用者仍須下載同樣的模型與字表。第二份元件須有獨立授權、ZIP 與逐檔雜湊、相容版次，以及安裝順序與租用時的依賴檢查。離線須取得兩份相配的 ZIP 與簽章目錄。 |

預計由 `prepare_worker_assets.py` 驗證固定模型、YAML、衍生字表及原文，再將資產交給 `ocr-worker.spec`。CPU worker 入口解析同一份受管資產下的完整路徑，傳入 RapidOCR 1.4.4 的 `rec_model_path`、`rec_keys_path`。兩檔的雜湊或字表行數不符就拒絕啟動。現有 `package_cpu_worker.py` 已對 bundle 內逐檔記錄路徑、大小和 SHA-256，再計算 ZIP 雜湊。建議加上模型、字表、授權檔以及預期 v4 有無的明確檢查。受管 `verify_tree()` 本來就會拒絕手動加入的未登記檔案，安裝及租用的完整性規則可沿用。[資產打包](../../../../scripts/prepare_worker_assets.py) · [ZIP 打包](../../../../scripts/package_cpu_worker.py) · [worker 資產驗證](../../../../src/desktop_app/component_workers/server.py) · [受管檔案檢查](../../../../src/desktop_app/components/archives.py)

## 3. 是否排除 v4 識別模型

固定 CPU 候選的 `_internal/rapidocr_onnxruntime/models/ch_PP-OCRv4_rec_infer.onnx` 為 **10,857,958 bytes（10.35 MiB）**。排除比並存少這些解包 bytes。同時加入 v6 ONNX 與字表時，並存比現況增加 **21,234,325 bytes（20.25 MiB）**，替換比現況淨增 **10,376,367 bytes（9.90 MiB）**。以上只計模型與字表，ZIP 採 DEFLATE，壓縮後差額需在 Windows 建置後量測。[v4 檔案來源與雜湊](../b3b-ppocr-model-review-2026-11-20/current-models.json)

搜尋現行程式後找到三個依賴。RapidOCR 1.4.4 wheel 裡的 `rapidocr_onnxruntime/config.yaml` 將 `Rec.model_path` 設為 `models/ch_PP-OCRv4_rec_infer.onnx`。CPU worker 與非受管 ONNX 路徑都呼叫 `OnnxOCR`，其中 `verify_models()` 會驗證 v4 det、v4 rec 和 mobile cls，建構 RapidOCR 時目前也沿用預設模型。必須先讓受管 CPU 路徑驗證並明確選用 v6，才能從 `ocr-worker.spec` 的 `collect_all()` 及最終 `analysis.datas` 排除那一份 v4 rec，並核對 ZIP 清單。其他仍使用 RapidOCR 預設模型的路徑及測試要繼續走 v4；`test_traditional_chinese_quality_known_gap` 和隔離測試的預期失敗需在區分兩條路徑後處理。並存會保留舊模型的授權揭露負擔，也讓預設值意外選回 v4 成為可能，故應明確顯示並驗證實際引擎用的模型。[固定上游 config.yaml](https://github.com/RapidAI/RapidOCR/blob/86ae3f5079df3422c1829cd84baf19bc8a7a9453/python/rapidocr_onnxruntime/config.yaml#L51-L58) · [wheel 與候選檔的 SHA-256 紀錄](../b3b-ppocr-model-review-2026-11-20/current-models.json) · [ONNX 轉接](../../../../src/desktop_app/onnx_ocr.py) · [PDF 路由](../../../../src/desktop_app/pdf_pipeline.py) · [worker spec](../../../../packaging/ocr-worker.spec) · [ONNX 測試](../../../../tests/test_onnx_ocr.py) · [隔離測試檢查](../../../../scripts/check_isolated_tests.py)

已有的模擬整頁掃描中，v6 對 v4 的字元正確率為整體 **91.8% 對 88.8%**、繁中 **92.6% 對 80.1%**，簡中 **91.9% 持平**。使用者初測的真實繁中掃描以 LCS 召回計，v6 **58.5%** 對 v4 **51.3%**，答案檔不完整，僅供參考。真實簡中掃描仍未驗證，因此「簡中不可退步」尚無充分證據。建議用 B3b6 公開合成測試包的簡中三頁實際列印再掃描，以相同掃描影像、det／cls 和評分規則比較兩模型，記錄逐頁及合計字元錯誤數，另列標點差異。可先由使用者確認「逐頁和合計錯誤數都不增加」作為移除門檻。[模擬掃描數據](../b3b6-real-scan-kit-2026-11-21/dry-run-summary.json) · [可列印測試包與評分說明](../b3b6-real-scan-kit-2026-11-21/README.md) · [真實繁中初測紀錄](../../../../STATUS.md)

## 4. 三題選項與使用者決定

2026-12-04 使用者改選第 1 題 B，第 2、3 題採 A。實作採官方模型卡宣告作為受管 CPU ZIP 的授權揭露依據，並保留逐檔授權的待確認狀態。v4 rec 在真實簡中掃描驗證 v6 未退步前與 v6 並存。[STATUS D 節](../../../../STATUS.md)

| 問題 | 選項與影響 |
| --- | --- |
| **1．現有授權證據是否足以準備隨附？** | **A（使用者未採用）** 先請 PaddlePaddle 確認固定版官方 ONNX 與由 `inference.yml` 擷取的字表是否同受 Apache-2.0 涵蓋，再依其回覆附上原文及適用 NOTICE。**B（使用者採用，2026-12-04）** 接受官方模型卡的 Apache-2.0 宣告作為受管 CPU ZIP 內的揭露依據，附官方專案 Apache-2.0 原文，並將模型倉庫 LICENSE 連結現況、字表及轉檔授權範圍維持「待確認」。此決定只處理受管 ZIP 內的授權揭露。`PUBLIC_UPLOAD_ENABLED` 維持 `False`，CPU 元件上傳仍須 B3-12／13 另行授權。 |
| **2．字表要怎麼隨附？** | **A（建議）** 模型和字表放 CPU ZIP 的 `worker-assets/models/`，一次離線安裝且來源清楚。**B** 隨 wheel 模型目錄一併安裝，需額外區分來源。**C** 另發獨立受管模型元件，方便獨立換版，但要處理第二份安裝檔與相容版本。 |
| **3．CPU ZIP 要排除 v4 rec 嗎？** | **A（建議）** 先完成真實簡中複驗並確認門檻，通過後只從受管 CPU ZIP 移除 v4 rec，v4 可留在既有驗證環境作比較。**B** CPU ZIP 暫時並存，明確固定預設 v6，若要讓使用者選回 v4，須另外設計選項和紀錄；解包相對 A 多 10.35 MiB，繼續維護兩份識別模型的授權。**C** 若真掃未過或證據不足，暫緩 CPU 換版，保留 v4 直到補足複驗。 |

## 5. 後續實作預估

建議將 B3-6 拆成兩個有先後的 PR，按交棒流程命名為 B3-6a／B3-6b。最終內容以三項決定為準。

| PR | 建議範圍與檔案 |
| --- | --- |
| **B3-6a：固定資產、受管路徑與辨識驗證** | `scripts/prepare_worker_assets.py`、`packaging/ocr-worker.spec`、`scripts/package_cpu_worker.py` 負責配對固定來源、雜湊和授權。`src/desktop_app/component_workers/server.py`、`src/desktop_app/onnx_ocr.py` 明確傳遞受管路徑；如元件升版，同步 `src/desktop_app/component_workers/protocol.py` 的支援版本。`tests/test_onnx_ocr.py`、`tests/test_managed_conversion.py` 和 `scripts/check_cpu_worker_acceptance.py` 驗證缺檔、錯誤字表或錯雜湊會被拒絕，搭配既有簡中掃描測試包。 |
| **B3-6b：依決定排除或保留 v4、驗收最終 ZIP** | 調整 `packaging/ocr-worker.spec` 的最終收集政策與 `scripts/package_cpu_worker.py` 的組包檢查。`scripts/run_windows_cpu_ci.py`、`.github/workflows/windows-cpu-validation.yml` 做 hosted Windows 離線安裝、健康、繁簡英辨識、移除與檔案差額驗收。同步 `src/desktop_app/data/licenses/windows/sources.json`、`inventory.json` 與 `known-gaps.md` 中受影響的模型授權與品質揭露，來源與預設值可在診斷核對。若調整預期失敗或測試數，同步 `scripts/check_isolated_tests.py`、`.github/workflows/linux-regression.yml` 與 `docs/progress.json`。 |

候選的完整 SHA-256 與揭露重新固定歸 B3-9，授權決定沿用既有登記流程。本次新證據只有報告與 manifest。
