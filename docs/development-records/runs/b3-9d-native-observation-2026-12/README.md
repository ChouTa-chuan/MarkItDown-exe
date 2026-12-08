# B3-9d：鎖定 CPU wheel 的 Windows 延後觀測

2026-12-08（台北）。在 GitHub-hosted Windows 2022、CPython 3.12.10 以 `--require-hashes` 安裝 [CPU build 鎖檔](../../../../packaging/profiles/cpu-windows-build.txt)，不建置 Setup、worker 或 ZIP，不上傳產品、模型，不讀使用者文件。選用 [A13b CPU 來源審閱](../a13b-fixed-review-2026-11-18/cpu-source-review.json)（`b17d51bc99f8402f16b99f98bbe3b3370530bc6c`）作為 bytes 基準；程式透過 `--basis` 可另指定後續 X 的庫內審閱。此次沒有固定 X，也沒有開啟任何候選 ZIP 或驗證實機。

## 結果

| 項目 | 分類 | 觀測結果 |
| --- | --- | --- |
| OpenCV Orbbec | 建置宣告 | `Orbbec: YES`；完整行保存在 JSON。 |
| Orbbec 獨立模組 | 未觀測到 | 匯入並讀 API 時，Windows 程序模組清單沒有檔名含 Orbbec 的獨立模組；未接上硬體，也不能排除靜態或其他時間的載入。 |
| OpenCV ITT／IPP | 建置宣告 | `Trace: YES (with Intel ITT(3.25.4))`、`Intel IPP: 2026.0.0 [2026.0.0]`、`Intel IPP IW: sources (2026.0.0)`。不能以這些行推定隨包原文的版本、範圍或其他原生元件版本。 |
| ONNX Runtime | 建置宣告 | `get_version_string()` 為 `1.31.1`；`get_build_info()` 為 HEAD、`6af1a93`、`fp8-kv-cache=1`、Release，僅指 ORT 本身。 |
| ONNX Runtime | 實際載入 | `onnxruntime_pybind11_state.pyd` 與 `onnxruntime_providers_shared.dll`，完整 wheel 相對路徑及 SHA-256 見 JSON。未為測試匯入任何 ONNX 模型。 |
| NumPy BLAS | 建置宣告 | `show_config(mode='dicts')` 回報 scipy-openblas `0.3.34.106.0`、`USE64BITINT`、`DYNAMIC_ARCH`；不把該值當作各原生函式庫的執行期版本。 |
| NumPy OpenBLAS | 實際載入 | 矩陣乘法及 API 觀測時，程序模組清單含 OpenBLAS DLL；SHA-256 為 `ed4f167a5330424524f45258e7ca2c8d7f03c0cba1f30ee4985553ac1f88ecf8`。 |
| OpenCV `cv2.pyd` | 實際載入 | `cv2/cv2.pyd` SHA-256 為 `f1e76ab01cf4d33af780adf8ada1a26c5eaeecc55d2cbe8a5e288195e8f9b0dd`，與 [B3c 舊觀測](../b3c-cpu-native-review-2026-11-20/cpu-native-observation.json) 和 A13b 來源／bundle 指紋相同。 |

原生檔 SHA-256 取自實際載入路徑，並與固定基準的來源／bundle 指紋及 wheel 版本交叉比對；這不等同於已查證新的凍結候選。此觀測不足以改動 `packaging/embedded/cpu-windows.json` 的版本分級、`known_gaps.py` 或任何隨包原文；均未更改。

## 原始證據與界線

- [Microsoft runtime evidence run 48038734557，第 1 次](https://github.com/ChouTa-chuan/MarkItDown-exe/actions/runs/48038734557) 的 [CPU locked wheel observation job 147382147051](https://github.com/ChouTa-chuan/MarkItDown-exe/actions/runs/48038734557/job/147382147051) 成功。GitHub PR 暫合併提交 `94042632b1d78facfe3369dfb9e6ee0c6c8a358a`，父提交為 main `d22bf75bd820cdae714e6d29b3578aa339c570f2` 與觀測實作 `9c92c5e33d4bbfa9feef6b5570a3c6670a438fa0`；選取事件為 `pull_request`，不是候選 `workflow_dispatch`。
- 報告 artifact：`cpu-native-observation-reports`，ID `16157456772`；GitHub API digest `sha256:a2616e48995e48f72eb7fdb6d87f0952741d48d36757822dff8f5f8caa8e3698`，到期 `2026-12-15T10:21:26Z`（台北 18:21:26）。不依賴短效 artifact：從該 job 的 **Checks notice** 取兩個分片，驗證編號、總片數、gzip+Base64 及公告 SHA-256 後保存 [原始 canonical JSON](cpu-native-observation.json)（`37c6f7248276900fedf045be5dc00f5a4a7c0c345e327ea2badb89f0379602f0`）。這是 JSON 的摘要，與 artifact archive digest 不同。
- 宿主報告不是使用者實機驗收、不是法律批准，也不證明未見模組不存在。後續 B3-9h 用選定 X 的審閱對照所有相關原生檔與 hash，若 bytes 不同須重跑觀測。
