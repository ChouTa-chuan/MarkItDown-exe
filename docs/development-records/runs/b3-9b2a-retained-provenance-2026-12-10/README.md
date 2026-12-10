# B3-9b2a 保存候選 X 的 provenance（2026-12-10）

## 做了什麼
候選 X（`4807d0c8eb8e2b0fe65698f8d5489b12dafbda38`）的 hosted 驗證 artifact（base run 48528880299、cpu run 48528884732）於 2026-12-17T11:04Z 到期。B3-9b2a（PR 104、PR 105）新增手動 job `retain-candidate-provenance`，在 main 手動 dispatch 後把兩份 `bundle-provenance.json` 原檔與 `candidate_inventory`、`python_archives.pure_modules` 子集重新上傳。

## 結果
- 成功的 dispatch：run 48575942719（main `d32b452bb0d775d5c6abd812ce623c091a2c21ae`），job 149256350698 成功。第一次 dispatch（run 48570153052）因子集上限 8 MiB 小於 cpu 實際子集而在離線還原失敗，PR 105 修正；失敗的原始紀錄保留於 CI。
- artifact `retained-candidate-provenance`：id 16419199061、1,648,382 位元組、digest `sha256:a735617f841d96e91c890fbab27326367c899bf91119259a3801c76e1cdfde26`、到期 2027-03-10T15:05:55Z（90 天）。內容：`raw/{base,cpu}-bundle-provenance.json`、`subsets/retained-{base,cpu}-subsets.json`。
- job 內已依庫內審閱核對：provenance 檔案雜湊等於審閱的 `provenance_report_sha256`（base `fd63b5c5…`、cpu `91dffab1…`），並核對 `inventory_sha256`、`pure_modules_sha256`，再離線 `--restore` 驗證；任一不符 job 即失敗。

## 限制
- 此工作階段無法下載 artifact（網路政策擋 blob.core.windows.net），所以沒有在本機重驗位元組；驗證依據是 job 內的雜湊核對。後續 B3-9b2b 與 12f 須在 hosted job 以 run 48575942719 下載使用。
- artifact 為報告類資料，不含 Setup、ZIP 或模型；依 AGENTS.md「有時效例外保存」只保存在 CI，未入庫。
- 保存的是 X 的資料，不代表產品核准，三個核准旗標仍為 False。
