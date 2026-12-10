# B3-11：cpu-microsoft、cpu-geos、cpu-rapidocr-models 轉為 user_approved（2026-12-10）

## 做了什麼

以固定候選 X（`4807d0c8eb8e2b0fe65698f8d5489b12dafbda38`）為基準，依使用者 2026-12-10 的三項決定，把 cpu 的三個義務條目轉為 `user_approved`：

- `packaging/redistribution/obligations.json`（只動這三個條目）：
  - `status` 改為 `user_approved`，`requires_user_decision` 保持 `true`，`accepted_gaps` 保持 `[]`。
  - `decision_source` 指向固定存檔 D 節的整列（路徑、存檔 sha256、逐字 quote）。
  - `evidence` 追加必要證據：cpu-microsoft 4 項、cpu-geos 3 項、cpu-rapidocr-models 5 項（共 12 項，路徑與規則見候選綁定清單）。
- `candidate-binding-manifest.json`：依 `candidate_binding_audit.py` 的枚舉重生，709 列（前版 694 列，新增 15 列：3 列 decision-archive、12 列證據）。舊版 `b3-9b2b-cpu-runtime-archives-2026-12-10/candidate-binding-manifest.json` 原地保留。
- 測試：`tests/test_redistribution_gates.py`（cpu 旗標、阻擋清單、決定出處反例）與 `tests/test_candidate_binding_audit.py`（改指本目錄清單與新 summary）。

## 依據的使用者決定

| 條目 | 存檔（sha256） | D 節決定列 |
| --- | --- | --- |
| cpu-microsoft（6 個 CPU Microsoft 執行期檔案） | `docs/history/status/2026-12-10-b3-10b-decisions.md`（`dcd5b4f0303bc2a215d5609a750f40e04afa7ec09dd74358c7c7b9187b501d06`） | 2026-12-10，選『A．全部照現狀接受並揭露（推薦）』，針對 B3-10b |
| cpu-rapidocr-models（RapidOCR 原文與 PP-OCR 模型） | `docs/history/status/2026-12-10-b3-10c-decisions.md`（`825c42ace48eb99dc736a59b52289f66e3e1a7f665f165603a45bd44835a0553`） | 2026-12-10，選『A．接受並隨包揭露（推薦）』，針對 B3-10c：cpu-rapidocr-models |
| cpu-geos（GEOS 3.14.1，LGPL 做法） | 同上 | 2026-12-10，選『A．接受並隨包揭露（推薦）』，針對 B3-10c：cpu-geos |

這三項決定都是「接受並隨包揭露」，不代表允許上傳。

## 結果

- `redistribution_gates.py --source-review docs/development-records/runs/b3-9-x-review-2026-12-10/cpu-source-review.json`：退出碼 0。cpu 旗標為 `(runtime_sbom_complete F, runtime_sbom_disclosed T, redistribution_approved F, release_ready F)`。
  - `runtime_sbom_disclosed` 阻擋為空。
  - `redistribution_approved` 阻擋只剩 `cpu-redistribution-decision`。
  - `release_ready` 阻擋為 `cpu-clean-machine-manual`。
  - `runtime_sbom_complete` 阻擋為 `cpu-cpython`、`cpu-wheels`（accepted_gaps 不變）。
- base 旗標仍為 `(F, T, T, F)`，阻擋清單與前版相同（base 條目未改動）。
- `known_gaps.py --profile base --check` 與 `--profile cpu --check` 皆通過；known-gaps 兩檔 sha256 維持 `db18f348af78cb4fabe22148abd97e0cd9deb3d040c99aaaeb1978bf26bcb144`（json）與 `545e764d8ec73e5344b7d802c2fe8fe44da01697a967bfcd13f2dc1f7c15ae74`（md）。
- 候選綁定稽核（以稽核器函式加 `git=True`，即 `--git`，本機 X 物件可得）：通過 709、失敗 4、未執行 3，不接受（失敗的 4 列與前版相同）。
  - 失敗列：base-wheels-cryptography 的 `windows-observation.json`（原生鍵不符）；base-qt 與其 `/@catalog`（目錄來源審閱鍵）；cpu microsoft `/redist_probe`（PySide／shiboken 不在 cpu 候選）。
  - 未執行 3 列：base-clean-machine-manual、cpu-redistribution-decision、cpu-clean-machine-manual（開放且無證據）。
- 不加 `--git` 時（測試使用的呼叫）：通過 93、失敗 4、未執行 619。x-tree-blob 列在此模式只做工作樹摘要核對，Git 樹核對記為未執行。

## 限制

- 隨包揭露不代表允許上傳。`PUBLIC_UPLOAD_ENABLED` 與 `CPU_PUBLIC_UPLOAD_ENABLED` 維持關閉。
- cpu-geos 的替換路徑（使用者替換 GEOS）驗收未以 X 的凍結 worker 重跑；存檔決定也註明為 hosted Windows 驗收而非實體機。
- Microsoft DLL 的隨包揭露文字延到 B3-6d。本次不改隨包位元組，包內目前只有登記表記錄。
- `--git` 的 x-tree-blob 核對依賴本機有 X 的 Git 物件。Linux CI 的測試呼叫不啟用 `--git`，因此這些列在 CI 為未執行。
- `scripts/cpu_test_build.py` 的 `EXPECTED_FLAGS` 仍為 cpu `(F, T, T, F)`，未放寬。cpu 實際旗標目前不符，cpu 測試包仍會被拒絕（與前版行為相同，只是原因從四旗標皆 false 變為再散布未核准）。
- `cpu-redistribution-decision` 與 `cpu-clean-machine-manual` 仍開放，`redistribution_approved` 與 `release_ready` 維持 false。

## 來源

- 決定出處：上表的存檔 D 節，quote 逐字取自存檔整列；`decision_line_exists` 只驗格式與位置，來源仍須人工查驗。
- 候選綁定清單中 X 的 `cpu-source-review.json` 為 `docs/development-records/runs/b3-9-x-review-2026-12-10/cpu-source-review.json`（未改動）。

## 補充說明
- 決定列中「與 base A13-1 一致」是使用者決定的原文，不能改。字面上有差異：base 換掉了根目錄的 vcruntime，CPU 保留 CPython 14.42 版的檔案；兩者共通的是「不改套件內容、只登記並隨包揭露」。判定以決定列的「不改套件內容」為準。
