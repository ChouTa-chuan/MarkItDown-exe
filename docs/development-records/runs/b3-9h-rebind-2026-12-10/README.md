# B3-9h：登記表、目錄與綁定重綁到候選 X（2026-12-10）

## 做了什麼

把基本包與 CPU 包的再散布登記表（`packaging/redistribution/obligations.json`）、來源目錄（`packaging/embedded`、`packaging/microsoft`、`packaging/qt/6.12.0/thirdparty/catalog.json`）、腳本基準常數，以及來源審閱的證據，從舊的 A13b 候選 `b17d51bc` 改指候選 X（`4807d0c8eb8e2b0fe65698f8d5489b12dafbda38`）。X 的審閱見 [b3-9-x-review-2026-12-10](../b3-9-x-review-2026-12-10/README.md)；微軟與 CPU 原生觀測見 [b3-9g4-runtime-evidence-2026-12-10](../b3-9g4-runtime-evidence-2026-12-10/README.md)。

本目錄新增的檔案：

| 檔案 | 內容 |
| --- | --- |
| `origin-known-review.json` | 基本包 origin-known 列（30 列，綁定 X）。26 列沿用 A13c 的內容；4 列因 X 與 A13b 的內容不同而重寫理由（`base_library.zip`、`installed/manifest.json`、`native/manifest.json`、`native/python-modules.json`）。`reviewed_at_commit` 為 `37187e2`（作業基準，工作樹另有未提交變更） |
| `evidence-assessment.json` | 基本包目前證據的評估（X 基本包、`base_library` 的 sha `84ba…`、pure modules、MIT notice） |
| `current-models.json` | CPU 模型清單（`fixed_candidate` 為 X），由 B3-9 的 `current-models.json` 複製並改綁 X |
| `cpu-origin-known-table.json` | CPU origin-known 表（28 列，4 個雜湊因 X 而變，不含理由） |
| `candidate-binding-manifest.json` | 綁定清單（688 列，全部能解析；兩個審閱都指向 X 的 base、cpu 審閱） |

## 結果

- `redistribution_gates.py`：基本包通過、退出碼 0，旗標為 `runtime_sbom_complete=False`、`runtime_sbom_disclosed=True`、`redistribution_approved=True`、`release_ready=False`（只被 `base-clean-machine-manual` 擋住）。CPU 包通過、退出碼 0，四個旗標皆為 `False`。
- `known_gaps.py --check`：與目錄推導一致，退出碼 0；`known-gaps.json` 位元組不變（sha `db18f348…`）。
- `candidate_binding_audit.py` 對 `candidate-binding-manifest.json`（候選 X）：一般模式 通過 77、失敗 5、未執行 614，不接受；`--git` 模式 通過 687、失敗 5、未執行 4，不接受。

## 已知缺口（不接受，待規劃者或使用者決定）

以下五列失敗是綁定的設計缺口，不是可以放寬稽核的理由，測試 `test_x_manifest_known_blockers_are_explicit` 逐列明列：

1. `base-wheels-cryptography`：`a9b-openssl` 的 Windows 觀測鍵是 `_rust.pyd`，候選鍵是 `cryptography/hazmat/bindings/_rust.pyd`。
2. `packaging/qt/6.12.0/thirdparty/catalog.json`（`base-qt` 與 `/@catalog` 兩列）：目錄沒有來源審閱鍵，稽核要求有；K2 禁止新增欄位。
3. `cpu-wheels`：b3-9g4 的 `embedded-runtime-decoded.json` 含 `lxml/etree.cp312-win_amd64.pyd`，候選 cpu 沒有這個檔（與 a12d 相同的既有問題）。
4. `packaging/microsoft/cpu-windows.json` 的 `redist_probe`：PySide／shiboken DLL 不在 cpu 候選（既有綁定，官方參考用途）。

其他限制：

- `embedded-runtime-decoded.json` 的基準審閱仍是 A13b；程式不要求它與目錄的 `source_review` 相等，但這代表它的基準與目錄不同。
- `obligations.json` 的 `cpu-wheels` 保留 `notice-audit.json` 與 `libyaml-gap.json`（B3-9c3），它們內部仍綁 b17d51／A13b；門檻沒有要求替換，只記為風險。
- 基本包 A13b 與 X 的內容不同（約 379 個檔案，來自 main 層級的變更），origin-known 的 4 列理由已誠實重寫，但改動原因沒有逐位元組驗證。
- `docs/history-index.md` 需由協調者重新產生（`scripts/build_history_index.py`）。

## 限制與不做的事

- 不是發布；沒有建置或上傳 Setup、worker、模型。
- 沒有修改 `src/`、`vendor/`、`packaging/ocr-models|licenses|cpython|native`、已生成的 known-gaps 檔、review 檔，也沒有改 `progress.json`、STATUS.md、CHANGELOG.md。
- 本次工作樹尚未提交，所以 `reviewed_at_commit` 指向作業基準；提交後以協調者的提交為準。
