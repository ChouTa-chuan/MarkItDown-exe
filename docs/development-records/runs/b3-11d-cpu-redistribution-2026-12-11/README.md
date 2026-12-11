# B3-11d：cpu-redistribution-decision 轉為 user_approved（2026-12-11）

## 做了什麼

以固定候選 X（`4807d0c8eb8e2b0fe65698f8d5489b12dafbda38`）為基準，依使用者 2026-12-11 U2 決定（CPU 再散布門檻視為已達成），把 cpu 的 `cpu-redistribution-decision` 由 `open` 轉為 `user_approved`：

- `packaging/redistribution/obligations.json`（只動這一個條目）：
  - `status` 改為 `user_approved`，`requires_user_decision` 保持 `true`，`accepted_gaps` 保持 `[]`，`gates` 仍只有 `redistribution_approved`。
  - `decision_source` 指向固定存檔 `docs/history/status/2026-12-11-u2-decisions.md`（sha256 `e408cff9fe3c983d622119eec5d809e5086f163701629d44f4358f83b0e5ab57`），quote 為該存檔 D 節 U2 那一整列，逐字取自存檔。
  - `evidence` 為 B3-11 為 cpu-microsoft、cpu-geos、cpu-rapidocr-models 新增的 12 項證據（同路徑、同摘要）：b3-4 cpu-microsoft basis、CPython PC 授權、b3-4b vcruntime 紀錄、a12b community-source、GEOS LGPL 通知、b3-3 frozen-worker 與紀錄、PP-OCRv6 pin、MODEL-NOTICE、PaddleOCR 授權、known-gaps.md、b3b5 official ONNX 檢查。
  - 未納入 `packaging/microsoft/cpu-windows.json` 與 `packaging/embedded/cpu-windows.json`：兩者是目錄來源，會與 cpu-microsoft、cpu-wheels 的目錄引用重複，納入會使目錄引用檢查失敗。
- `candidate-binding-manifest.json`：依稽核器的 `enumerate_evidence` 枚舉重生，722 列（B3-11 為 709 列，新增 13 列：12 列證據、1 列決定出處 `decision-archive`）。新列的規則與額外欄位沿用 B3-11 清單中同一 (profile, path) 的既有規則，既有列逐字不變。B3-11 清單原地保留。
- 測試：
  - `tests/test_redistribution_gates.py`：cpu 旗標改為 (F,T,T,F)，`redistribution_approved` 阻擋清單為空；逐字 quote 測試加入 cpu-redistribution-decision；新增一項測試鎖定 U2 條目的狀態、決定出處與 quote 結尾。
  - `tests/test_embedded_components.py`：原本「cpu 旗標皆 false」的斷言改為 B3-11d 後的真實狀態。
  - `tests/test_candidate_binding_audit.py`：改指本目錄清單，非 git 模式的計數改為 98／4／626。
  - `tests/test_cpu_test_build.py`：合成的「目前 cpu 向量」改為 (F,T,T,F)，observe 報告 eligible，publish_allowed 仍恆為 False；另保留 B3-11 前的 (F,T,F,F) 向量作為不符時不放行的反例。
- `docs/history-index.md`：重跑 `scripts/build_history_index.py`（見下方「限制」）。

## 結果

- `scripts/redistribution_gates.py --source-review docs/development-records/runs/b3-9-x-review-2026-12-10/cpu-source-review.json`：退出碼 0。cpu 旗標 `(runtime_sbom_complete F, runtime_sbom_disclosed T, redistribution_approved T, release_ready F)`，即 `(F,T,T,F)`，與 `scripts/cpu_test_build.py` 的 `EXPECTED_FLAGS` 吻合。
  - `redistribution_approved` 阻擋為空。
  - `runtime_sbom_complete` 阻擋為 `cpu-cpython`、`cpu-wheels`。
  - `release_ready` 阻擋為 `cpu-clean-machine-manual`。
  - `runtime_sbom_disclosed` 阻擋為空。
- base 旗標不變：`(F,T,T,F)`，阻擋清單與 B3-11 相同。
- 候選綁定稽核：
  - `--git`：通過 722、失敗 4、未執行 2，不接受（前版 709／4／3）。
  - 失敗的 4 列與前版相同：base-wheels-cryptography 的 windows-observation、base-qt 與其 `/@catalog`、cpu microsoft 的 `/redist_probe`。
  - 未執行的 2 列為開放條目 base-clean-machine-manual、cpu-clean-machine-manual。cpu-redistribution-decision 不再是開放條目，所以少掉一列未執行。
  - 不加 `--git`：通過 98、失敗 4、未執行 626（前版 93／4／619）。
- 已知揭露檔未變：`known-gaps.json` sha256 `db18f348af78cb4fabe22148abd97e0cd9deb3d040c99aaaeb1978bf26bcb144`，`known-gaps.md` sha256 `545e764d8ec73e5344b7d802c2fe8fe44da01697a967bfcd13f2dc1f7c15ae74`，與 B3-11 相同。`src/`、`vendor/`、`packaging/embedded`、`packaging/qt` 無變更。
- `PUBLIC_UPLOAD_ENABLED`、`CPU_PUBLIC_UPLOAD_ENABLED` 未變更，仍為關閉。

## 限制

- 再散布門檻關閉不代表允許上傳。上傳授權屬 B3-13，另行詢問使用者。
- `runtime_sbom_complete` 仍擋 cpu-cpython、cpu-wheels；`release_ready` 仍擋 cpu-clean-machine-manual。本次不宣稱完整 SBOM 或 release 已達成。
- 決定出處只驗證格式、位置與逐字一致，不證明該列確實出自使用者，來源仍須人工查驗。
- 候選綁定稽核的 `x-tree-blob` 列需要本機 X 的 Git 物件才能通過；Linux CI 的測試呼叫不啟用 `--git`，這些列在 CI 為未執行。
- `scripts/cpu_test_build.py` 的 `EXPECTED_FLAGS` 未改（本來就吻合）。本次未以真實資料執行 `cpu_test_build` 的 observe 或建置流程，相關測試為合成資料。
- 歷史索引：`docs/history-index.md` 在 15c99c4（U2 存檔）時未重生，測試 `test_repository_index_is_current` 失敗；本次依 AGENTS.md 以腳本重生。索引是機器產生的，未手動編輯。

## 來源

- 使用者決定：`docs/history/status/2026-12-11-u2-decisions.md` D 節（sha256 `e408cff9fe3c983d622119eec5d809e5086f163701629d44f4358f83b0e5ab57`）。
- B3-11 範本：`docs/development-records/runs/b3-11-cpu-approvals-2026-12-10/README.md`，及提交 `da569e8` 的 obligations.json 差異。
- 候選審閱：`docs/development-records/runs/b3-9-x-review-2026-12-10/`（base 與 cpu 兩份，未改動）。
