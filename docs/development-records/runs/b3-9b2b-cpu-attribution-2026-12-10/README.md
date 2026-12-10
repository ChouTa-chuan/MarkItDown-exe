# B3-9b2b：cpu 來源對照與舊證據重綁到候選 X（2026-12-10）

## 做了什麼

以固定候選 X（`4807d0c8eb8e2b0fe65698f8d5489b12dafbda38`）為基準，完成 cpu 包的來源對照（`cpu-source-attribution`）：

- `origin-known-review.json`（schema 2）：cpu 審閱中 `origin-known` 的 28 列逐列給出理由與證據。依據來自 X 的 cpu 來源審閱（`docs/development-records/runs/b3-9-x-review-2026-12-10/cpu-source-review.json`）的 `native_files`、`packages[].notices`、`cpython_components` 與 `classification`，以及 `packaging/microsoft/cpu-windows.json` 與 b3-9g4 的 cpu 原生觀測。實際分組與規格一致：cpython-runtime 17、microsoft-vc-redist 2、cpython-component-evidence 2、base_library.zip 1、LICENSE.txt 1、project-generated 5。
- `legacy-evidence-rebind.json`：舊證據的候選 (path, sha256) 對逐一對回 X cpu 審閱的 `packages[].notices` 或 `native_files`，共 71 對（候選檔 36、原生檔 35）：b3c notice-audit 67 對、b3c libyaml-gap 2 對、b3a worker-originals 2 對。全部相符，未相符 0 對。另列出被取代的舊審閱與觀測引用。舊檔原地保留。
- `candidate-binding-manifest.json`：用 B3-9h 清單當範本、以稽核器枚舉的證據集合重生，共 692 列（9h 為 688 列，新增 4 列：cpu-source-attribution 2、cpu-wheels 1、cpu-flatbuffers 1）。`docs/development-records/runs/b3-9h-rebind-2026-12-10/` 保持不變，當歷史。
- `packaging/redistribution/obligations.json`：`cpu-source-attribution` 改為 `evidence_complete`，證據為 X cpu 審閱與 `origin-known-review.json`；`cpu-wheels`、`cpu-flatbuffers` 各追加 `legacy-evidence-rebind.json` 的引用，既有舊引用保留；`cpu-archives` 未動。

## 28 列的來源對照摘要

| 類別 | 列數 | 依據 | 相對 A13b |
| --- | --- | --- | --- |
| cpython-runtime | 17 | X 審閱 native_files：PSF 簽章（15 列）；`vcruntime140.dll`、`vcruntime140_1.dll` 為 Microsoft 簽章、origin=python-runtime，列在此類，理由中已寫明，只陳述來源 | 全部雜湊相同 |
| microsoft-vc-redist | 2 | `packaging/microsoft/cpu-windows.json` 的 matches_official=true，b3-9g4 觀測同 sha；只陳述來源，cpu-microsoft 仍為 open | 相同 |
| cpython-component-evidence | 2 | `_ctypes.pyd`、`libffi-8.dll`：CPython 建置宣告（libffi 3.4.4，無獨立 runtime 版本認證）；cpu-cpython 已是 user_approved，只引用 | 相同 |
| base_library.zip | 1 | 與 A13b cpu 的 155 個成員名稱、大小、CRC32 逐一相同；整檔 sha 變更，成因未查證 | 整檔 sha 變更 |
| LICENSE.txt | 1 | 與 base 隨包 PSF 授權原文、A13b base 與 A13b cpu 同檔 sha 相同 | 相同 |
| project-generated | 5 | 產生腳本已寫明。`installed-manifest.json`、`native/manifest.json`、`native/python-modules.json` 雜湊變動，未逐位元重建，不推定成因；`bootloader/manifest.json`、`native/cpython-components.json` 相同 | 3 列變動 |

`base_library.zip` 與 `installed-manifest.json` 等變動列也是 B3-9h 基本包 origin-known 的同類變動（A13b 到 X）。本輪只處理 cpu。

## 結果

- `python scripts/candidate_binding_audit.py --git docs/development-records/runs/b3-9b2b-cpu-attribution-2026-12-10/candidate-binding-manifest.json`：通過 691、失敗 5、未執行 3，不接受（退出碼 1）。失敗的 5 列與 9h 相同（逐列明列於 `tests/test_candidate_binding_audit.py` 的 `test_x_manifest_known_blockers_are_explicit`）：base-wheels-cryptography、base-qt 與其目錄自身、cpu-wheels（lxml 內嵌觀測）、cpu-windows.json 的 redist_probe。未執行由 4 降為 3：原本的 `cpu-source-attribution` 開放條目不再是「尚無證據」。
- 不加 `--git` 的一般模式：通過 81、失敗 5、未執行 613。
- `python scripts/redistribution_gates.py --source-review <X cpu 審閱>`：退出碼 0，cpu 四旗標皆 false。`runtime_sbom_disclosed` 的阻擋清單少了 `cpu-source-attribution`，變為 cpu-archives、cpu-geos、cpu-microsoft、cpu-rapidocr-models。`runtime_sbom_complete` 的阻擋清單也少了 `cpu-source-attribution`（登記表的狀態改變所致，規格未禁止），其餘不變。
- base 審閱：退出碼 0，旗標 (runtime_sbom_complete, runtime_sbom_disclosed, redistribution_approved, release_ready) = (false, true, true, false) 不變。
- `python scripts/known_gaps.py --check`：兩個 profile 一致，退出碼 0；`known-gaps.json` 位元組不變（sha256 `db18f348…`）。

## 限制

- 稽核器的 `review-derived` 規則只驗證 X cpu 審閱內嵌的 277 檔子集。`legacy-evidence-rebind.json` 的候選對（例如 numpy、pillow 的 LICENSE）是以 X 審閱的 `packages[].notices` 與 `native_files` 比對，不是以完整 740 檔 inventory 比對。完整 inventory 只在 hosted artifact，本環境無法取得。這不是「已全量驗證」。
- `packaging/microsoft/cpu-windows.json` 等目錄的 redist_probe 與 observation 仍是 B3-9h 的既有綁定；本輪不改。
- `base_library.zip` 的整檔 sha 變更成因未查證；`installed-manifest.json` 等三個產生檔未逐位元重建。
- `cpu-archives` 與 `cpu-microsoft` 仍是 open；本輪只陳述來源，不做使用者決定。
- 候選 X 的審閱是 CI 產生的 hosted 結果，原始 inventory 仍留在 CI 執行紀錄。
- 本地工作樹尚未提交；`origin-known-review.json` 的 `reviewed_at_commit` 指向作業基準 `22c18a0`。
- 測試與回歸結果見下方「驗證」。

## 驗證

- `tests/test_candidate_binding_audit.py`：26 項通過（含新增 2 項：由 X 審閱重算 71 對；竄改摘要、路徑、類別都會被抓到）。
- 完整回歸（本機，`run_mixed_regression.py --expected-count 1624`）：執行 1624、通過 1613、失敗 2、跳過 9。失敗一：`test_onboarding.test_actual_cpu_bilingual_probe_offline`（本機缺 chi_tra，環境因素，main 上也相同）。失敗二：`test_history_index.test_repository_index_is_current`，新增證據目錄後已重新產生 `docs/history-index.md` 解決。跳過 9 項為本機缺 v6 模型。`EXPECTED_TESTS` 由 1622 改為 1624。
- 其餘測試未單獨執行；`docs/history-index.md` 已重產。
- 隨包位元組：`git diff 4807d0c8… -- src vendor packaging/profiles packaging/ocr-models packaging/licenses packaging/cpython packaging/native packaging/qt packaging/microsoft pyproject.toml` 並非空。差異來自已合併的 B3-9h（commit `d64e7fe`）：`packaging/qt/6.12.0/thirdparty/catalog.json`、`packaging/microsoft/cpu-windows.json`、`packaging/microsoft/base-windows.json` 的 source_commit 與審閱指向都由 A13b 改為 X。本輪沒有修改這三個檔案，也沒有修改 src、vendor 或其他隨包輸入。
