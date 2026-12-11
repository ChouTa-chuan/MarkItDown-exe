# B3-12f2：以固定候選 X 重建 base 並對照保存的 provenance（只報告）

日期：2026-12-11。來源提交（控制端）：`02c1b1f`；固定候選 X：`4807d0c8eb8e2b0fe65698f8d5489b12dafbda38`。

## 做了什麼

在 main 以 `workflow_dispatch` 執行 `windows-base-validation.yml`，`prepare_test_build=true`、`publish_test_build=false`、`saved_baseline_run` 留空：

- 先跑一次一般驗證（run 48706573827）取得 `windows-ocr-ci-inputs`（保存 1 天）。
- 再跑 B1b 固定候選測試版建置（run 48708646825，job 149726117276）：checkout X 為應用程式來源、控制腳本取自 main，下載保存的 `retained-candidate-provenance`（run 48575942719）作基準，於 hosted Windows runner 實際建出 Setup 並驗證。

## 結果

- 全部步驟成功；`CONTENT-EQUIVALENCE.json`：`accepted: true`、`mode: full-inventory`、1774 個檔案、`full_path_set_verified: true`、`pure_modules_sha256` 相同（`5b6f2e66…`）、`base_library_member_changes: []`；原始 provenance 雜湊 `fd63b5c5…` 與 X 審閱記錄一致。
- 生成檔差異只有 19 條確切路徑（`MarkItDownBase.exe`、`base_library.zip`、各 dist-info RECORD、`build-profile.json`、`native/manifest.json`、`native/source.json`、`base-install-catalog.json` 等），皆在白名單內，非生成檔逐檔位元組相同。
- 重建的 Setup 與原始不是位元組相同（`byte_identical_installer_to_original: false`；建置不可重現，預期如此）；Setup 雜湊 `ad2bfc01…` 僅記在報告中。
- 公開開關維持關閉：`public_upload_enabled: false`、`publish_allowed: false`；**Setup 沒有上傳**（`installer_present: false`），只上傳文字報告 artifact `base-test-build-reports`（34,394 bytes，30 天）。

## 限制

- 本結果代表 X 的 base 在 hosted runner 上可由固定來源重建且內容對得上保存的 provenance；不代表乾淨機驗收、也不代表允許上傳（B3-13 另議）。
- 原始報告分頁只能經 Checks 註解取回；此處保留四個小型結果檔，完整報告留在 CI 執行紀錄。
- 保存的 provenance artifact 到期日 2027-03-10。

檔案雜湊見 `manifest.json`。
