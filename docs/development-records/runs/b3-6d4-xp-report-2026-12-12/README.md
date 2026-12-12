# B3-6d-4：以固定候選 X′ 重跑 12f 報告（2026-12-12，只報告）

日期：2026-12-12。控制端提交：main `fcd3b467f540e3be9e3717278017697c648ddf27`（PR 124 合併後）；固定候選 X′：`69d3a7c4655ebf5bcea5aa8023ff6e4e118023d8`。腳本與報告文字中的「候選 X」即此處的 X′（報告文字沿用舊稱，未改腳本）。

## 做了什麼

比照 12f2／12f4，在 main 以 `workflow_dispatch` 重跑，不簽署、不上傳：

- **base**（12f2 型）：先跑一般驗證（run 49026707128）取得 OCR 輸入，再以 `prepare_test_build=true`、`ocr_inputs_run=49026707128`、不發布（run 49028474104，job 150806559329）重建 X′ 的 base 並對照保存的 provenance（run 49021511671）。
- **cpu**（12f4 型）：`windows-cpu-test-catalog.yml` 以 `fixed_candidate_report=true`（run 49026709696）重建 cpu 並比對。簽署 job（Environment `cpu-test-signing`）依使用者 2026-12-12 決定「先不簽署」，在等待核准時由協調者取消 run；建置與報告 job 已完成且成功。

## 結果

- **base**：`CONTENT-EQUIVALENCE` accepted、mode `full-inventory`、`full_path_set_verified: true`、`pure_modules_sha256` `94f9a152…`（與 6d-3e 重綁的 X′ 指紋相同）、`base_library_member_changes: 0`、`changed_generated_files: 19`；原始 provenance 雜湊 `f2a49ba9…`，來源 run 49021511671。重建的 Setup 與原始不是位元組相同（`byte_identical_installer_to_original: false`，建置不可重現，預期如此）；Setup 沒有上傳，只上傳文字報告 `base-test-build-reports`（34,438 bytes，30 天，到期 2027-01-11）。完整報告由 Checks 註解（`B1b report metadata`，sha256 `ce9c002a…`）還原。
- **cpu**：13 項檢查全部通過（見 `x-cpu-report.txt`）：review-base／review-cpu、保存的 base／cpu provenance 與審閱綁定及子集還原、cpu bundle 與 X′ 完整 inventory 逐項對照（740 檔：734 相同、6 生成檔差異、archive members 155）、cpu ZIP 內部一致（741 成員）、測試通道基本包結構對照（新增純模組 1、變更檔 22）、旗標觀測 base (F,T,T,F)、cpu (F,T,T,F)，兩者 eligible；`publish_allowed: False`。
- 產出 artifact（小型）：`x-cpu-report`（2,004 bytes，sha256 `628c2990…`）、`cpu-test-build-records`（76,109 bytes，sha256 `999a2175…`），皆 2026-12-19 到期。未產生簽署目錄。

## 限制

- 只代表 X′ 的 base 與 cpu 可由固定來源在 hosted runner 重建並對得上保存的 provenance；不代表乾淨機驗收，也不代表允許上傳（B3-13 暫不上傳）。
- cpu run 因取消而整體狀態為 cancelled；成功與否以建置與報告 job（150801630648）的結論為準。
- 重建的 Setup 與 ZIP 沒有保存或上傳。
