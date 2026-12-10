# B3-9b2b-3：cpu 內嵌觀測、建置工具稽核與 cpu-archives 結案（2026-12-10）

## 做了什麼

以固定候選 X（`4807d0c8eb8e2b0fe65698f8d5489b12dafbda38`）為基準，把 hosted 結果入庫並結案 cpu-archives：

- `cpu-embedded-runtime-decoded.json`（schema 2，basis X 的 cpu 審閱）：cpu 內嵌觀測 5 筆（PIL raqm、fribidi、libaom 3.14.1、dav1d 1.5.3、numpy LAPACK 3.12.0），不含 lxml。取代 B3-9g4 的 `embedded-runtime-decoded.json` 作為 cpu-wheels 的內嵌觀測（base 仍用 B3-9g4 原檔）。
- `cpu-build-tools-audit.json`（schema 2，basis X）：cpu 建置工具稽核。`pyz_sources` 與 `base_library_members` 皆為空；application 模組 13 個；`physical_files` 70 個。
- `repo-notice-sources.json`：`cpu_build_tools_audit.py --repo-copies` 產生，授權目錄 44 個複本逐檔對回 wheel 清冊與實體 bytes。
- `evidence-assessment.json`：cpu-archives 的 archives 段落（base_library、pure modules、13 個應用程式模組對 X 樹的雜湊、build_only 結果、證據邊界）。
- `candidate-binding-manifest.json`：以 `candidate_binding_audit.py` 的枚舉重生，694 列（9b2b 為 692 列；移除 b3d 三個舊檔的 3 列，新增本目錄 5 列）。
- 登記表（`packaging/redistribution/obligations.json`）：cpu-archives 改為 `evidence_complete`（`requires_user_decision` false）；cpu-wheels 的 g4 decoded 改指本目錄的新檔；cpu-wheels、cpu-geos 的 `packaging/embedded/cpu-windows.json` sha 同步為 `eea2fc5a…`。b3d 三個舊檔不再被 cpu-archives 引用，檔案原地保留。
- `packaging/embedded/cpu-windows.json`：numpy-lapack、libaom、dav1d 的 `version_source` 改指本目錄的新檔（版本值不變）。
- `scripts/cpu_build_tools_audit.py`：`--repo-copies` 輸出新增 `source_commit` 與 `source_review`（由 `--basis` 驗證原始稽核的 source_review 相符，不符即拒絕）。這是本階段唯一的程式改動，原因見下節。

## 來源與還原

| 項目 | 來源 | 還原方式 | sha256 |
| --- | --- | --- | --- |
| 原始註解 `ann-149307273319.json` | run 48590085160，job 149307273319「CPU build tools audit from retained X provenance」的 Checks 註解（3 則） | 原始檔不入庫，只保存其雜湊 | `56ec387d4c0968873238b7ef97fdbcb72604dac1097616a59199423ec46b6886` |
| 原始註解 `audit-ann.txt` | 同上 job 的稽核分片註解（2 片，`::notice title=CPU build tools audit::`） | 同上 | `1498e7f7a5851f74ec79ee84a4560c579f1a7e31c0fb60455d6ad51e7590ad20` |
| `cpu-build-tools-audit.json` | 同上 | `python scripts/cpu_build_tools_audit.py --restore-parts audit-ann.txt --output <新檔>`（缺片、重片或整體雜湊不符即拒絕；還原的 `source_review` 與 X 的 cpu 審閱相符） | `e42ce33ba434fd6bfc6df982188703022bae0de5c54b3ce39e50edb707433fe1` |
| 原始註解 `ann-149307274158.json` | run 48590085160，job 149307274158「cpu embedded runtime observation」等（4 則） | 原始檔不入庫 | `febb249aace02d2f85ae0b2be1b1c68ec2c53b09cdbd5f28d9a7dae22874144c` |
| 內嵌觀測 receipt `cpu-embedded.msg` | 同上 job 的 `embedded-runtime-receipt` 註解內容（已去掉註解前綴） | 原始檔不入庫 | `87a79ae7be5fb872be4c38ade94ace9765ae43484e55c02d097b5a732c9d078c` |
| `cpu-embedded-runtime-decoded.json` | 同上 | `embedded_runtime.decode`（檢核 receipt 的 sha256，JSON 內容還原後以 `indent=2` 輸出）。與 scratchpad 保存的還原檔內容相等，僅縮排格式不同 | `2728df78163042dc99d5e8f0d9c6bff0471572e36ac186b4689eb120eb8a5b57` |

同一 run 的基本包 job 註解（`ann-149307274013.json`）未用於本次還原，未入庫。

hosted artifact `retained-candidate-provenance`（run 48575942719）保存完整 `bundle-provenance.json`，其 sha256 為 `91dffab136daef2d53efa55cfcceba5f8b67264156cf22a045189aaa82841a50`（與 X 的 cpu 審閱 `provenance_report_sha256` 相符）。本環境未取得原檔，完整 740 檔 inventory 仍只在該 artifact。

## 結果

- `python scripts/candidate_binding_audit.py candidate-binding-manifest.json --git`：通過 694、失敗 4、未執行 3，不接受（退出碼 1）。
  - 失敗的 4 列（與規格一致，逐列記於 `tests/test_candidate_binding_audit.py::test_x_manifest_known_blockers_are_explicit`）：
    1. base-wheels-cryptography：觀測檔的原生鍵是 `_rust.pyd`，候選鍵是 `cryptography/hazmat/bindings/_rust.pyd`。
    2. base-qt（`packaging/qt/6.12.0/thirdparty/catalog.json`）。
    3. `packaging/qt/6.12.0/thirdparty/catalog.json` 的 `/@catalog` 列（同上缺口）。
    4. `packaging/microsoft/cpu-windows.json` 的 redist_probe：PySide／shiboken DLL 不在 cpu 候選。
  - 未執行 3 列為開放且無證據的條目（base-clean-machine-manual、cpu-redistribution-decision、cpu-clean-machine-manual），不要求綁定。
  - 不加 `--git` 時：通過 86、失敗 4、未執行 611。
- `redistribution_gates.py --source-review <X cpu 審閱>`：退出碼 0。cpu 四旗標皆 false。`runtime_sbom_disclosed` 阻擋清單為 cpu-geos、cpu-microsoft、cpu-rapidocr-models（cpu-archives 已移出）；`redistribution_approved` 阻擋清單為 cpu-microsoft、cpu-geos、cpu-rapidocr-models、cpu-redistribution-decision；`release_ready` 阻擋清單為 cpu-clean-machine-manual。
- `redistribution_gates.py --source-review <X base 審閱>`：退出碼 0，旗標 (runtime_sbom_complete, runtime_sbom_disclosed, redistribution_approved, release_ready) = (false, true, true, false)，不變。
- `known_gaps.py --profile cpu --check`、`--profile base --check`：皆退出碼 0，與目錄推導一致；`src/desktop_app/data/licenses/known-gaps.json` sha256 維持 `db18f348…`。
- 隨包位元組：`git diff origin/main -- src vendor packaging/profiles packaging/ocr-models packaging/licenses packaging/cpython packaging/native packaging/qt packaging/microsoft pyproject.toml` 為空。
- 測試：見下方「驗證」。

## 證據邊界（不得寫成全量驗證）

- CArchive 外層只在 A13b 的 Windows 重建中驗證過。X 之後 worker 腳本有變動（約 680 行），本次未重跑 Windows 重建。
- `review-derived` 規則只驗證內嵌於 X cpu 審閱的 277 檔子集（candidate inventory 277，完整 inventory 740）。完整 740 檔僅在 hosted artifact。
- 13 個應用程式模組的 `source_sha256` 已對 X 樹 `git show` 逐一重算，13 個全部相符；稽核器本身不做這項比對。
- base_library 的 155 個成員與 A13b 逐一相同（成員清單的 canonical sha256 `7fe9ba7a…`），但 `_internal/base_library.zip` 整檔 sha256 不同（X `6001361b…`、A13b `f6810583…`，位元組數同為 1333717）。成因未查證。
- pure modules：X 為 563（應用程式 13），A13b 為 562（應用程式 12）。A13b 審閱只存計數，無法逐列確認差異來源，未推定。
- PYZ 內部位元組未反編譯，不宣稱重新建置一致。
- `evidence-assessment.json` 的 `gate_flags_modified` 為 false；本階段未改任何 gate 旗標。

## 限制與未決事項

- **未綁定 `scripts/cpu_build_tools_audit.py`**：規格列為 cpu-archives 證據，但 X 樹版本（blob `46341d3…`）與目前版本（`44d1526…` 之後再改）不同，`x-tree-blob` 規則無法綁定。加入會使失敗變為 5 列，依規格停下回報，因此未列入登記表。請規劃者決定：接受作為工具（非候選實物）不綁定，或另行處理。
- 還原用的稽核檔由 hosted run 的腳本版本產生（`44d1526…`，PR 107 版），不是 X 樹版本。稽核結果綁定的是 X 的 cpu 審閱，腳本版本本身未綁定 X。
- `repo-notice-sources.json` 的 inventory 為 `src/desktop_app/data/licenses/windows/inventory.json`，sha256 `e9d9ef9d…` 與 X 相同。
- Windows 實機重建未執行（見上）。
- cpu-microsoft、cpu-geos、cpu-rapidocr-models 仍為 open；cpu-cpython、cpu-wheels 的 user_approved 狀態未改。

## 驗證

- `tests/test_candidate_binding_audit.py`、`tests/test_redistribution_gates.py`：全部通過（82 項）。
  - `test_x_manifest_known_blockers_are_explicit` 改指本目錄清單，失敗為 4 列，summary `{passed 86, failed 4, skipped 611}`。
  - `test_base_does_not_require_cpu_obligations_to_close` 的後綴比對由 `/embedded-runtime-decoded.json` 放寬為 `embedded-runtime-decoded.json`，以涵蓋新檔名。
- `tests/test_embedded_runtime.py`、`test_embedded_components.py`、`test_microsoft_runtime.py`、`test_python_archive_inventory.py`、`test_qt_components.py`、`test_cpu_test_build.py`：與上述兩個模組同一次執行共 214 項，第一次執行時 `test_redistribution_gates` 的一項因後綴比對出錯，修正後重跑全部通過。
- 完整回歸（本機，`run_mixed_regression.py --expected-count 1642`）：執行 1642、跳過 9；唯一失敗是 `test_onboarding.test_actual_cpu_bilingual_probe_offline`（本機缺 chi_tra，環境因素，main 上相同）。跳過 9 項為本機缺 v6 模型。歷史索引已重產，`test_history_index` 通過。最終判定以 PR 的 CI 為準。
- 測試總數未增減（未新增或移除測試），`EXPECTED_TESTS` 維持 1642。
