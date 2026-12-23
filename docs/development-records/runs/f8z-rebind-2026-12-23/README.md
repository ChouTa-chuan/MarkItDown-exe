# F8 bc-3／bc-4：把證據、登記表、目錄、常數、workflow 與測試重綁到固定候選 Z（adee77e，2026-12-23）

## 做了什麼

以 F7c（[f7c-rebind-2026-12-22](../f7c-rebind-2026-12-22/README.md)，候選 Y＝`f411afa`）為範本，把綁定改指固定候選 Z（`adee77e6ddb569de5444ba299319e82885da7652`，PR 164「升 1.0.0、去 Preview、換 AppId、CPU 元件 1.0.2」的合併提交）。

- 來源審閱：[f8z-review-2026-12-23](../f8z-review-2026-12-23/README.md)（base `cb93807e…8290`、cpu `d92c75da…9ca3`）。
- hosted 觀測與保存 provenance：[f8z-observations-2026-12-23](../f8z-observations-2026-12-23/README.md)（保存 run `51272198709`，artifact `retained-candidate-provenance` 到期 2027-03-23T07:04:55Z；建置工具稽核 run `51272680715`）。
- 本目錄的 9 個 JSON 以 f7c 的同名檔為底逐項改寫，`repo-notice-sources.json` 由 `scripts/cpu_build_tools_audit.py --repo-copies` 重新產生；`candidate-binding-manifest.json` 由 c-close 的 728 列逐列重生。
- 登記表（`packaging/redistribution/obligations.json`）與五個目錄檔、qt 目錄的 `source_commit` 與證據路徑、雜湊改指 Z；義務的 `status`、`gates`、`accepted_gaps`、`requires_user_decision`、`decision_source`、`native_files`、`review_reasons` 逐條未改（以 Z 版本逐條比對，30 條目零差異）。
- 腳本常數（`base_content_equivalence.py`、`base_test_build.py`、`cpu_fixed_candidate_report.py`、`known_gaps.py`、`cpu_native_observation.py`）、12f 工作流（`windows-base-validation.yml`、`windows-cpu-test-catalog.yml`、`microsoft-runtime-evidence.yml` 的註解）與相關測試的字面值（路徑、SHA、run 編號、到期時間）改指 Z。斷言強度未改；唯一的斷言集合變動是 a13c 的變動清單多一條（見下）。

## 驗收結果（2026-12-23，工作樹實跑）

1. 來源 gates：
   - base（`f8z-review…/base-source-review.json`）：rc 0，`runtime_sbom_complete` F、`runtime_sbom_disclosed` T、`redistribution_approved` T、`release_ready` T，`blocked_by_gate.release_ready` 為 `[]`。
   - cpu（`cpu-source-review.json`）：rc 0，(F,T,T,F)，`release_ready` 只被 `cpu-clean-machine-manual` 擋住。
2. `scripts/known_gaps.py --check` 與 `--profile cpu --check`：皆輸出「known-gaps 與目錄推導一致」。
3. 綁定稽核（本清單，728 列）：
   - 不加 `--git`：通過 101、失敗 2、未執行 630（與預期相同）。失敗只有 `base-qt /evidence/0` 與 Qt 目錄 `/@catalog`（K2 已知缺口，未放寬）。
   - 加 `--git`：通過 730、失敗 2、未執行 1。未執行 1 列為 cpu-clean-machine-manual 尚無證據。通過數 730 而非先前推算的 731：總列數為 733，Y 時的 725 通過加上 stage-c 5 列（Z 的樹已含這些提交）即 730。
   - 629 列 x-tree-blob 的 `git_blob` 不改，`--git` 下全部通過（與 Z 樹相同）。
4. K1（`git diff --name-only adee77e -- <禁改路徑>`）為空；K1′（`git diff --name-only adee77e -- packaging`）只有 6 檔：`obligations.json`、`embedded/{base,cpu}-windows.json`、`microsoft/{base,cpu}-windows.json`、`qt/6.12.0/thirdparty/catalog.json`；K2：qt 目錄 `git diff -U0` 恰一行 `-`、一行 `+`（`source_commit`）。
5. 反向檢查：登記表 30 條目逐條比對 Z 版本的上述 8 個欄位，零差異；頂層除 `source_commit` 外相同。`git diff adee77e -- scripts` 中 `EXPECTED_FLAGS`、`PUBLIC_UPLOAD_ENABLED` 只出現在未改動的上下文行（字面 False 維持）。
6. 測試：相關模組 14 個檔，失敗僅餘兩筆環境差異（與 Z 原始碼無關，見下）。全套（排除 `test_base_native_cpu_test_combo.py`、`test_test_channel_isolation.py`）與 adee77e 乾淨 clone 比較，失敗集合沒有新增；唯一的新增失敗是 `test_history_index` 的索引過期，已重跑 `build_history_index.py` 修正。未新增或移除測試，`EXPECTED_TESTS` 不變。

## 與預期不同之處

- `--git` 通過數為 730，不是計畫中推算的 731（見上）。
- legacy 71 對以 Z cpu 審閱重算，unmatched 為 0，但摘要與 Y 相同，沒有任何一對的雜湊改變。
- 基本包 pure modules：Z 為 1565（application 58），Y 為 1564（application 57）；指紋 `381949d5…a5e1` 與計畫一致。cpu 為 564／14，指紋 `a4f1a453…a981` 一致。
- a13c 變動清單新增 `_internal/desktop_app/data/third-party.md`（Z 的真實變更：基本包乾淨機敘述改寫，見 `git diff f411afa adee77e -- src/desktop_app/data/third-party.md`）。該列理由仍成立（描述產生流程，未引用被改寫的句子），沿用理由、只更新雜湊與註記。
- 環境差異（baseline 與工作樹都失敗，與本次改動無關）：`test_qt_components::test_qlibraryinfo_observation_keeps_build_and_platform_distinct`（環境 Qt 為 6.12.1，測試期待 6.12.0）、`test_redistribution_gates::test_a12b_origin_known_assessment_covers_the_preserved_rows`（a12b 列的 `scripts/prepare_base_assets.py` 引用雜湊與 pin 提交不符）。另有 `test_candidate_review::test_preserved_a6_and_a12_reviews_still_replay` 的子測試只在乾淨 clone 的基線失敗、工作樹不失敗，原因未查證，方向為較少失敗。

## 沿用未重算的欄位

- 來源列理由文字與 supporting evidence（如 `scripts/python_archive_inventory.py` @ `4807d0c8`、`packaging/base.spec` @ `4807d0c8`）沿用原歷史 pin，不改寫。
- origin-known 基本包 30 列中 25 列、cpu 28 列中 24 列雜湊未變，理由與證據沿用。
- base_library 成員數 155、成員名稱／大小／CRC 與 A13b 相同的結論沿用 A13b 比對；整檔 sha 不同的成因仍未查證（Z 審閱中 base 與 cpu 的成員清單與 Y 相同）。
- `own_mit_binding` 的授權檔 `LICENSE`（`93953f88…`）沿用；`metadata_sha256` 已依 Z 審閱改為 `7a7467ee…c5a6`。
- `current-models.json` 只改 `fixed_candidate`；鎖定的 wheel、來源與授權原文欄位沿用。
- 綁定清單中 stage-c 5 列與 decision-archive 1 列沿用 Y 的實機證據（`stage-c-base-clean-machine-2026-12-22`、`docs/history/status/2026-12-22-base-clean-machine-closed.md`），未改。
- `cpu-origin-known-table.json` 的 `a13b_sha256` 欄位沿用 A13b 值。
- 已改寫的 `legacy-evidence-rebind.json`、`cpu-archives-evidence-assessment.json` 的 `evidence_boundary` 只陳述 Z 的範圍，不宣稱 CArchive 外層或 PYZ 位元組已重建驗證。

## 限制與未完成

- base 的 `release_ready` 為 T，依據是 Y（`f411afa`）的 stage-c 實機證據（`base-clean-machine-manual` 已由使用者關閉）。Z 本身尚未在使用者乾淨機上驗收，這是 Z-e 的工作；在 Z-e 完成前，不得以「已關閉」對外宣稱 Z 可交付。
- cpu 的 `cpu-clean-machine-manual` 仍為開放條目；cpu `release_ready` 為 F。
- 本目錄不是發布：未上傳 Setup、worker 或模型，未簽署，未建立 Release、預發布或 tag，`PUBLIC_UPLOAD_ENABLED`、`CPU_PUBLIC_UPLOAD_ENABLED` 維持字面 False。
- 文件 `docs/base-test-build.md`、`docs/redistribution-gates.md` 仍寫 Y 的敘述與 run 編號，不在本階段範圍內，未改；由後續文件更新處理。
- 舊證據目錄（f7a、f7b、f7c、c-close 與更早的目錄）原地保留，未刪除、未改內容。

## 檔案

- `origin-known-review.json`：基本包來源對照，30 列。5 列雜湊依 Z 審閱更新：`_internal/base_library.zip`、`_internal/desktop_app/data/licenses/installed/manifest.json`、`…/licenses/native/manifest.json`、`…/licenses/native/python-modules.json`、`_internal/desktop_app/data/third-party.md`。
- `evidence-assessment.json`：基本包證據評估。`base_library_sha256` `78ef2cb6…`、pure modules `381949d5…`（1565，application 58）、`own_mit_binding` 版本 1.0.0。
- `current-models.json`：固定候選改為 Z，cpu 驗證 run `51266574645`。
- `cpu-origin-known-table.json`、`cpu-origin-known-review.json`：cpu 對照，28 列；4 列雜湊依 Z cpu 審閱更新。
- `cpu-archives-evidence-assessment.json`：cpu 歸檔證據。pure modules 564（application 14，`desktop_app.component_workers.protocol` 的 1.0.2 已反映），14 個應用程式模組對 Z 樹以 `git show` 重算全部相符。
- `legacy-evidence-rebind.json`：舊證據 71 對，逐一對回 Z cpu 審閱，unmatched 0。
- `repo-notice-sources.json`：cpu 隨包 notice 來源 44 檔，由 `cpu_build_tools_audit.py --repo-copies` 產生；與 Y 的 44 列逐列相同。
- `candidate-binding-manifest.json`：綁定清單，728 列，`source_commit` 為 Z，reviews 指向 Z 審閱。
- `manifest.json`：本目錄的檔案雜湊與來源。
