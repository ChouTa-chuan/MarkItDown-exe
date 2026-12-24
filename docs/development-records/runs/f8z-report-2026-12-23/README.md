# F8 Z-d 在 main 重建候選 Z 的 base 與 cpu 報告（2026-12-23／24，只報告）

控制端提交：main `3f36fe891b896413dda6849039dca6e32369c39e`（PR 167 合併後）；固定候選 Z：`adee77e6ddb569de5444ba299319e82885da7652`。報告文字與腳本中的「候選 X」即此處的 Z（沿用舊稱，未改）。

## 做了什麼

比照 F7d，在 main 以 `workflow_dispatch` 重跑，不簽署、不上傳：

- **base**：`windows-base-validation.yml`，`prepare_test_build=true`、`publish_test_build=false`，run 51501557577（success），job 159161267672「B1b fixed candidate test build」（success）；OCR 輸入沿用 PR 167 驗證 run 的未到期輸入。以 Z 的 base 重建並對照 Z 保存的 provenance（run 51272198709）。
- **cpu**：`windows-cpu-test-catalog.yml`，`fixed_candidate_report=true`，run 51501560118。簽署 job（Environment `cpu-test-signing`）依使用者 2026-12-12 決定「先不簽署」，在等待核准時由協調者取消 run（簽署 job 結論 cancelled，未核准、未產生簽署目錄）；建置與報告 job 159162365643 已 success。

## 結果

- **base**（`base-test-build-report.json`，由 Checks 註解 `B1b report metadata` 16 片還原，sha256 `a86e946e…e5da` 與分片宣告相同，141,585 bytes，compact JSON）：`CONTENT-EQUIVALENCE` accepted、mode `full-inventory`、`full_path_set_verified: true`、1,774 檔、`pure_modules_sha256` `381949d5…a5e1`（與 Z 審閱及 f8z-rebind 相同）、`base_library_member_changes: 0`、`changed_generated_files: 19`（與 Y 同數；含 `MarkItDownBase.exe`、`base_library.zip`、各 dist-info RECORD、build-profile、native／install catalog 等生成檔，皆有確切路徑）。原始 provenance 來源 run 51272198709。重建的 Setup 與審閱的 Setup 不是位元組相同（`byte_identical_installer_to_original: false`，建置不可重現的既有限制）；`package_upload_allowed` 與 `public_upload_enabled` 皆 false。
- **cpu**（`z-cpu-report.txt`，取自 job 日誌，artifact `x-cpu-report` id 17734102037，到期 2026-12-31）：13 項檢查全部通過：Z 保存的 base／cpu provenance 與審閱綁定及子集還原、cpu bundle 與 Z 完整 inventory 逐項對照（740 檔：734 相同、6 生成檔差異、archive members 155）、cpu ZIP 內部一致（741 成員）、測試通道基本包結構對照、旗標觀測 base (F,T,T,T)、cpu (F,T,T,F)，兩者 eligible；`publish_allowed: False`。另有未上傳的小型 artifact `cpu-test-build-records`（id 17734536890，到期 2026-12-31）。

## 限制

- 只代表 Z 的 base 與 cpu 可由固定來源在 hosted runner 重建並對得上保存的 provenance；**不代表乾淨機驗收，Z 尚未實機驗收（Z-e）**，也不代表允許上傳（B3-13 暫不上傳）。base 的 `release_ready` 為 True 依據仍是 Y 的 stage-c 實機證據。
- cpu run 因取消而整體狀態為 cancelled；成功與否以建置與報告 job 的結論為準。
- 重建的 Setup 與 ZIP 沒有保存或上傳；cpu 的 Z ZIP 沒有可逐位元組比對的前版。
- 沒有簽署、沒有 Release 或 tag。

## 驗收逐項核對（依專案總管 2026-12-24 要求）

- Z-c 已合併：PR 167（main `3f36fe8`），本次重建的控制端提交即為該合併提交。
- base `pure_modules_sha256` ＝ `381949d5…a5e1`，等於 Z-c 的指紋（f8z-rebind／Z 審閱）。
- `CONTENT-EQUIVALENCE` accepted（`full-inventory`，`full_path_set_verified: true`）。
- cpu 13 項檢查全部通過。
- `publish_allowed: False`；`package_upload_allowed`、`public_upload_enabled` 皆 false。
- 未上傳任何 Setup、worker 或模型；未簽署；未建立 Release 或 tag。
- **cpu run 51501560118 取消原因：依使用者 2026-12-12「先不簽署」，簽署 job 在等待 Environment 核准時，協調者取消整個 run（比照 Y 的 F7d 先例）。** 這不是失敗；成功與否以建置與報告 job 159162365643 的結論（success）為準。
