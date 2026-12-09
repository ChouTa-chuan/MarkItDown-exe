# B3-9d：鎖定 CPU wheel 的 Windows 延後觀測

2026-12-09（台北）。在 GitHub-hosted Windows 2022、CPython 3.12.10 以 `--require-hashes` 安裝 [CPU build 鎖檔](../../../../packaging/profiles/cpu-windows-build.txt)，不建置 Setup、worker 或 ZIP，不上傳產品、模型，不讀使用者文件。選用 [A13b CPU 來源審閱](../a13b-fixed-review-2026-11-18/cpu-source-review.json)（`b17d51bc99f8402f16b99f98bbe3b3370530bc6c`）作為 bytes 基準；程式透過 `--basis` 可另指定後續 X 的庫內審閱。此次沒有固定 X，也沒有開啟任何候選 ZIP 或驗證實機。

## 結果

| 項目 | 分類 | 觀測結果 |
| --- | --- | --- |
| OpenCV Orbbec | 建置宣告 | `Orbbec: YES`；完整行保存在 JSON。 |
| Orbbec 獨立模組 | 未觀測到 | 匯入並讀 API 時，`site_packages_loaded_modules` 的完整清單與套件目錄外的 Orbbec 比對皆未見檔名含 Orbbec 的獨立模組。未接硬體，仍無法排除靜態併入或其他時間載入。 |
| OpenCV ITT／IPP | 建置宣告 | `Trace: YES (with Intel ITT(3.25.4))`、`Intel IPP: 2026.0.0 [2026.0.0]`、`Intel IPP IW: sources (2026.0.0)`。不能以這些行推定隨包原文的版本、範圍或其他原生元件版本。 |
| ONNX Runtime | 建置宣告 | `get_version_string()` 為 `1.31.1`；`get_build_info()` 為 HEAD、`6af1a93`、`fp8-kv-cache=1`、Release，僅指 ORT 本身。 |
| ONNX Runtime | 實際載入 | `onnxruntime_pybind11_state.pyd` 與 `onnxruntime_providers_shared.dll`，完整 wheel 相對路徑及 SHA-256 見 JSON。未為測試匯入任何 ONNX 模型。 |
| NumPy BLAS | 建置宣告 | `show_config(mode='dicts')` 回報 scipy-openblas `0.3.34.106.0`、`USE64BITINT`、`DYNAMIC_ARCH`；不把該值當作各原生函式庫的執行期版本。 |
| NumPy OpenBLAS | 實際載入 | 矩陣乘法及 API 觀測時，程序模組清單含 OpenBLAS DLL；SHA-256 為 `ed4f167a5330424524f45258e7ca2c8d7f03c0cba1f30ee4985553ac1f88ecf8`。 |
| OpenCV `cv2.pyd` | 實際載入 | `cv2/cv2.pyd` SHA-256 為 `f1e76ab01cf4d33af780adf8ada1a26c5eaeecc55d2cbe8a5e288195e8f9b0dd`，與 [B3c 舊觀測](../b3c-cpu-native-review-2026-11-20/cpu-native-observation.json) 和 A13b 來源／bundle 指紋相同。 |

完整的 `site_packages_loaded_modules` 有 14 列，只保留套件目錄相對路徑與 SHA-256。套件目錄外只保留命中 Orbbec 的檔名及摘要。原有 `loaded_modules` 的 7 列繼續與固定 A13b 來源／bundle 指紋及 wheel 版本交叉比對。完整清單中的其餘列是實際載入觀測。此次觀測已同步至隨包 [known-gaps.md](../../../../src/desktop_app/data/licenses/known-gaps.md)，新指紋記在 manifest，B3-9f 重產時再更新。

## 原始證據與界線

- [Microsoft runtime evidence run 48204958624，第 1 次](https://github.com/ChouTa-chuan/MarkItDown-exe/actions/runs/48204958624) 的 [CPU locked wheel observation job 147966409088](https://github.com/ChouTa-chuan/MarkItDown-exe/actions/runs/48204958624/job/147966409088) 成功。事件為 `pull_request`，實際觀測提交為 PR 暫合併提交 `66453e693037d7e86ad125323a32ef029ec17f58`，run API 的分支 head 為 `fc99a3c892142113c35a00643c8538bf610f4e63`。
- 報告 artifact 為 `cpu-native-observation-reports`，ID `16237539628`，大小 2,453 bytes，GitHub API digest 為 `sha256:cb56db6a515e3ed49cd6eaaf7d1939784b33dc6c824da6dd7a091eb787ab360b`，到期 `2026-12-16T01:27:50Z`（台北 09:27:50）。已從該 job 的 **Checks notice** 取兩個分片，核對編號、總片數、gzip＋Base64 和公告 SHA-256 後保存 [原始 canonical JSON](cpu-native-observation.json)。報告摘要為 `48441b74a8d4417f545c050a7eb236a48819cf2adc16a69a1b6ba192b1b9b161`。
- [前次觀測 run 48038734557](https://github.com/ChouTa-chuan/MarkItDown-exe/actions/runs/48038734557) 的報告 SHA-256 為 `37c6f7248276900fedf045be5dc00f5a4a7c0c345e327ea2badb89f0379602f0`。詳細結論以本次完整清單為準。
- 本次為 hosted 觀測。B3-9h 須用選定 X 的審閱對照相關原生檔與摘要。若 bytes 不同須重跑觀測。
