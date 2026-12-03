# B3-2c 原文補件：OpenCV 靜態編入的 Intel ITT（ittnotify 3.25.4）BSD-3-Clause 原文

2026-12-03（台北）。從 `origin/claude/b3-2c-itt-notice`（main `033c5b7` 加 STATUS D 節提交 `7254f8f`）開新分支 `claude/b3-2c-itt-notice-impl`，未提交、未推送。程式版本 0.19.1、架構 0.4 不變。**不重新固定候選**：`source_commit` 仍是 A13b 的 `b17d51b`，`packaging/redistribution/obligations.json` 只改嵌入檔雜湊，`status`、`requires_user_decision`、`decision_source`、`accepted_gaps`、`required_evidence` 都沒有改。

**狀態：ITT 的 BSD-3-Clause 原文已補（依使用者 2026-12-03 決定）。ITT 版本 3.25.4 仍只是建置宣告與二進位字串，未經 Windows 執行期觀測。**

## 做了什麼

1. **確認版本**：OpenCV 5.0.0.93 的 cv2.pyd 內含 `ITT-API-Version 3.25.4 (20250113)`、`Trace: YES (with Intel ITT(3.25.4))`（build 宣告）、`ittnotify` 2 次、`__itt_` 178 次。上游依據：opencv-python 標籤 `93` 的 opencv 子模組 `40738fb1`，其 `3rdparty/ittnotify/src/ittnotify/ittnotify_config.h` 的 `API_VERSION_NUM 3.25.4`，與 intel/ittapi 標籤 `v3.25.4` 的 `src/ittnotify/ittnotify_config.h` 相同。
2. **取得上游原文**：intel/ittapi 標籤 `v3.25.4`（輕量標籤，commit `854e7c6c95efa4d9a06f5ce88a202561f1bf68e8`）的 `LICENSES/BSD-3-Clause.txt`，1485 bytes，逐位元組存為 `supplemental/opencv-ittapi-bsd3.txt`。
3. **交叉核對**：opencv 固定 commit `40738fb1` 的 `3rdparty/ittnotify/src/ittnotify/BSD-3-Clause.txt` 與上游 `LICENSES/BSD-3-Clause.txt` 位元組相同（sha256 `cf48cdd9…`）；opencv 的 `GPL-2.0-only.txt` 與上游 `LICENSES/GPL-2.0-only.txt` 也相同（sha256 `cbe0f950…`，只核對、未補）。
4. **綁定擁有者**：`scripts/license_inventory.py` 的 `SUPPLEMENT_OWNERS` 新增 `opencv-ittapi-bsd3 → opencv-python`；`scripts/prepare_worker_assets.py` 的 `WORKER_NOTICE_PINS` 新增一筆（owner `opencv-python`、版本 `5.0.0.93`、METADATA 雜湊與 B3-2b 相同 `20749df4…`）。
5. **來源紀錄**：`supplemental/sources.json` 新增 `opencv-ittapi-bsd3`（url 指向 intel/ittapi 固定 commit 的 LICENSES 路徑）。
6. **重新生成清單**：以 `packaging/requirements-windows.txt` 鎖定的 58 個 wheel（與 B3-2b 相同快取，sha256 逐一符合鎖定檔）重跑 `scripts/license_inventory.py`，輸出到新目錄。結果 `Verified 58 locked packages and 226 notice/metadata files`（B3-2b 為 225）。與 repo 比對：除 `inventory.json` 外，其餘 225 個檔位元組相同；`inventory.json` 只多一筆 `supplemental/opencv-ittapi-bsd3.txt` 雜湊、opencv-python 多一筆 `supplemental_sources`，套件數與其他套件不變。產物的 `inventory.json` 原樣複製回 repo。
7. **雜湊同步**：見下節。`cpu_worker_profiles.py --generate` 重生 `cpu-windows-closure.json`（只多一列）；`license_inventory.py --verify --render` 重新渲染 `licenses/index.html`（`third-party.md` 未變）。

## 依據分級

| 項目 | 分級 | 依據 |
| --- | --- | --- |
| ITT 編入 Windows cv2.pyd | 建置宣告與二進位字串 | cv2.pyd 字串 `Trace: YES (with Intel ITT(3.25.4))`、`ITT-API-Version 3.25.4 (20250113)`、`ittnotify` 2 次、`__itt_` 178 次（B3-2b 已記錄，本次重新計數確認；cv2.pyd sha256 `f1e76ab0…`） |
| ITT 版本 3.25.4 | 建置宣告與上游原始碼 | opencv 3rdparty 的 `API_VERSION_NUM 3.25.4` 與 intel/ittapi v3.25.4 相同；**未做 Windows 執行期觀測**（`cv2.getBuildInformation()` 的 Trace 行未被 B3c 觀測程式擷取） |
| 授權選擇 BSD-3-Clause | 使用者決定 | STATUS.md D 節 2026-12-03 |
| 原文位元組 | 上游原文 | intel/ittapi `v3.25.4`（commit `854e7c6c…`）的 `LICENSES/BSD-3-Clause.txt`，opencv 副本位元組相同 |
| wheel 內無 ITT 原文 | wheel 內容核對 | `cv2/LICENSE-3RD-PARTY.txt`（與 dist-info 同檔，183226 bytes）以字詞比對 `ITT` 0 次、`ittnotify` 0 次；Intel 段落只有 IPP |

## 上游來源細節

- 標籤：`v3.25.4` 在 `git ls-remote --tags` 只有一列（無 `^{}` 列），為輕量標籤，commit 即 `854e7c6c95efa4d9a06f5ce88a202561f1bf68e8`。
- **路徑差異**：任務說明中的 `LICENSE.BSD` 在 v3.25.4 不存在（raw 取得 404）。實際檔案為 `LICENSES/BSD-3-Clause.txt`（同目錄還有 `LICENSES/GPL-2.0-only.txt`）。`ittnotify_static.c` 檔頭 SPDX 為 `GPL-2.0-only OR BSD-3-Clause`，與使用者決定一致。
- opencv 3rdparty/ittnotify 的 `CMakeLists.txt` 以 `ocv_install_3rdparty_licenses` 安裝 `BSD-3-Clause.txt` 與 `GPL-2.0-only.txt`，與上游一致。

## 雜湊同步

| 檔案 | 舊 sha256 | 新 sha256 |
| --- | --- | --- |
| `src/desktop_app/data/licenses/windows/inventory.json` | `40cfea35…` | `e9d9ef9d…` |
| `src/desktop_app/data/licenses/windows/supplemental/sources.json` | `8ecf9740…` | `c3e396a4…` |
| `packaging/embedded/base-windows.json`（inventory 引用） | `40cfea35…` → `e9d9ef9d…` | 自身 `f8c60552…` → `a24cb8cf…` |
| `packaging/embedded/cpu-windows.json`（inventory 引用） | `40cfea35…` → `e9d9ef9d…` | 自身 `5572b8ad…` → `9a7aa92b…` |
| `packaging/redistribution/obligations.json` | base 引用 10 處 `f8c60552…` → `a24cb8cf…`；cpu 引用 2 處 `5572b8ad…` → `9a7aa92b…` | 只改 sha256 值 |
| `packaging/profiles/cpu-windows-closure.json` | 新增 `supplemental/opencv-ittapi-bsd3.txt` 一列（`cf48cdd9…`） | 由 `cpu_worker_profiles.py --generate` 重生 |
| `src/desktop_app/data/licenses/index.html` | 重新渲染 | 只多一個原文連結 |

`obligations.json` 的 diff 只有上表 12 個 sha256 值，沒有改 `status`、`requires_user_decision`、`decision_source`、`accepted_gaps`、`required_evidence`。

## 突變驗證

每次只改一處守衛，執行 `tests.test_bundle_provenance` 與 `tests.test_license_inventory`，之後以原檔還原並核對 sha256（`scripts/license_inventory.py` `1cdee067…`、`scripts/prepare_worker_assets.py` `e54d28a8…`，還原後 OK）。

| 突變 | 位置 | 結果 |
| --- | --- | --- |
| M1 移除 `opencv-ittapi-bsd3` 的 `SUPPLEMENT_OWNERS` 綁定 | `scripts/license_inventory.py` | 失敗 1 項（`test_supplement_owner_binding_is_checked_when_owner_present`） |
| M2 略過原文 SHA-256 檢查（只比大小） | `scripts/prepare_worker_assets.py` | 失敗 37 項，其中 ITT 原文 3 項（`missing`、`changed`、`same-size`） |

另外，本次新增的兩個 ITT 錯綁案例（`itt-bsd3-on-pillow`、`itt-bsd3-source-url`）與 pin 測試已在未突變狀態通過。

## 測試

- 新增 `tests/test_bundle_provenance.py::test_b3_2c_pins_match_the_recorded_evidence_manifest`（一個測試函式，子案例不計入 discovery）。`tests/test_license_inventory.py` 新增 ITT 綁定斷言與迴圈項目（既有測試函式的子案例）。
- `.github/workflows/linux-regression.yml` 的 `EXPECTED_TESTS` 由 `1000` 改為 `1001`。
- 兩個模組：53 個測試通過（B3-2b 為 52）。

## 回歸結果

以未提交工作樹（基底 `7254f8f`）執行，`EXPECTED_TESTS` 為 1001：

| 模式 | 指令 | 結果 |
| --- | --- | --- |
| 混合程序（mixed） | `scripts/run_mixed_regression.py --expected-count 1001` | run 1001、passed 1000、failures 0、errors 0、skipped 0、預期失敗 1（ONNX 繁中品質既知缺口）、exit 0，accepted |
| 逐模組（isolated） | `scripts/check_isolated_tests.py --expected-count 1001` | 62 個模組、run 1001、passed 1000、預期失敗 1、所有子程序 exit 0，accepted |

- 補充：`license_inventory.py --verify`、`packaging_profiles.py`、`cpu_worker_profiles.py`、`verify_upstream.py` 皆通過。
- 首次混合執行時沒有 pinned 模型，`chi_tra` 相關測試被跳過，且 `test_actual_cpu_bilingual_probe_offline` 失敗；依 CI 步驟以 `desktop_app.models.install` 取得模型後重跑，結果如上。這不是程式變更造成的，但表示本機與 CI 的模型狀態需一致才能算通過。
- 第一次混合執行另有 `test_repository_index_is_current` 失敗，原因是新增證據目錄後索引過期；已重跑 `scripts/build_history_index.py`，之後通過。
- 本機環境：Python 3.12.3、tesseract 5.3.4（CI 基線 5.5.0）、Qt offscreen。`progress.json` 的 `python`、`tesseract` 欄位照實記錄這些值。

## 限制

- ITT 版本 3.25.4 是建置宣告與字串，**不是執行期觀測**。不宣稱已在 Windows 觀測。B3-9 候選固定後可擴充 hosted Windows 觀測（B3-2b README 的觀測清單已列）。
- 沒有做法律審核；本文件不是最終再散布核准。
- 沒有在本機建置或執行 Windows 元件；cv2.pyd 只做位元組字串計數。
- 未碰 Orbbec、onnxruntime、IPP 版本（另案）。未建立 Release、tag，未觸發 `windows-build.yml`。
- 上游來源以 `git clone --depth 1` 取得（intel/ittapi 與 opencv-python 為唯讀取得，opencv 子模組以 `git fetch --depth 1 <sha>` 取得），未推送任何 repo。
- 本次回歸使用本機 Python 3.12（scratch venv）與 apt 版 tesseract 5.3.4；tessdata 以 `desktop_app.models.install` 取得 pinned 四語模型（與 CI 步驟相同）。Ubuntu 版本與 CI runner 可能不同。

## 需要協調者處理

1. 提交後 `source_commit`（`docs/progress.json` full_regression）與 `manifest.json` 的基底提交需依實際提交更新；目前回歸是在未提交的工作樹上跑的。
2. `docs/progress.json` 的 B3-2 節點與測試數、`docs/progress.html`（執行 `scripts/build_progress.py`）已同步；若 Codex 有開啟中的 PR 也改 `progress.json`，依 CLAUDE.md 等該 PR 合併後補。
3. `docs/history-index.md` 已重新產生（`scripts/build_history_index.py`）。
4. STATUS.md 的 B3-2 進度（ITT 已補原文、B3-9 仍需重新核對）由協調者更新；本分支未改 STATUS.md。
5. 改 CHANGELOG「更新中」已加一行。
