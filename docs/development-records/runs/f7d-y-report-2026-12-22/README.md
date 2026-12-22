# F7d 在 main 重建候選 Y 的 base 與 cpu 報告（2026-12-22，只報告）

控制端提交：main `93023319ffc7bc10ecbab692030c2ea8654fb1a8`（PR 150 合併後）；固定候選 Y：`f411afaa50c3d5358b28c6ff6e5017cbd524e118`。報告文字與腳本中的「候選 X」即此處的 Y（沿用舊稱，未改）。

## 做了什麼

比照 B3-6d-4，在 main 以 `workflow_dispatch` 重跑，不簽署、不上傳：

- **base**：先跑一般驗證（run 51012770148，success）取得 OCR 輸入，再以 `prepare_test_build=true`、`publish_test_build=false`、`ocr_inputs_run=51012770148` 重建 Y 的 base，並對照保存的 provenance（run 50987319350）：run 51015766800，job 157503057594（success）。
- **cpu**：`windows-cpu-test-catalog.yml` 以 `fixed_candidate_report=true`（run 51012774112）重建 cpu 並比對。簽署 job（Environment `cpu-test-signing`）依使用者 2026-12-12 決定「先不簽署」，在等待核准時由協調者取消 run（簽署 job 結論 cancelled，未核准、未產生簽署目錄）；建置與報告 job（157494343400）已 success。

## 結果

- **base**（`base-test-build-report.json`，由 Checks 註解 `B1b report metadata` 16 片還原，sha256 `86408dc4…c3199c` 與分片宣告相同，141,588 bytes）：`CONTENT-EQUIVALENCE` accepted、mode `full-inventory`、`full_path_set_verified: true`、1,774 檔、`pure_modules_sha256` `df7d2048…`（與 F7c 重綁的 Y 指紋相同）、`base_library_member_changes: 0`、`changed_generated_files: 19`（與 X′ 的 19 相同口徑，皆為列有確切路徑與理由的生成檔）；原始 provenance 雜湊 `036c31a5…`，來源 run 50987319350。重建的 Setup 與審閱的 Setup（`3d6782d3…`）不是位元組相同（`byte_identical_installer_to_original: false`，建置不可重現，預期如此）；封包稽核 accepted、授權檔 323、application_checks_passed 10。旗標 (F,T,T,F)，`publish_allowed: False`。隨報告附的 known-gaps.json／md 雜湊為 `db18f348…`／`f3fa88d4…`，與隨包檔相同。Setup 沒有上傳，只上傳文字報告 artifact `base-test-build-reports`（id 17528988780，digest `sha256:1a0fd8ce…cdd5`，34,428 bytes，到期 2027-01-21T08:59:40Z）；該 artifact 所在的下載主機本 session 網路不允許，故改由 Checks 註解還原，未下載 artifact。
- **cpu**（`y-cpu-report.txt`，artifact `x-cpu-report`，id 17527607330，digest `sha256:7d50c2d8…3783`，2,007 bytes，到期 2026-12-29）：13 項檢查全部通過：review-base／review-cpu、保存的 base／cpu provenance 與審閱綁定及子集還原、cpu bundle 與 Y 完整 inventory 逐項對照（740 檔：734 相同、6 生成檔差異、archive members 155）、cpu ZIP 內部一致（741 成員）、測試通道基本包結構對照（新增純模組 1、變更檔 22）、旗標觀測 base (F,T,T,F)、cpu (F,T,T,F)，兩者 eligible；`publish_allowed: False`。另有未上傳的小型 artifact `cpu-test-build-records`（id 17528237493，2026-12-29 到期）。

## 限制

- 只代表 Y 的 base 與 cpu 可由固定來源在 hosted runner 重建並對得上保存的 provenance；不代表乾淨機驗收，也不代表允許上傳（B3-13 暫不上傳）。
- cpu run 因取消而整體狀態為 cancelled；成功與否以建置與報告 job 的結論為準。
- 重建的 Setup 與 ZIP 沒有保存或上傳；cpu 的 Y ZIP 與描述檔沒有可逐位元組比對的前版。
- F7c 的待驗證項目仍開著：`markitdown-desktop` metadata_sha256 沿用 X′ 值（在審閱清單中找不到該 METADATA 路徑，無法由本報告核對）；base_library.zip 成員清單沿用先前比對結果（本次 base 報告 `base_library_member_changes: 0`，是重建與保存 provenance 的比較）。
- 內嵌執行期觀測的 basis 仍指 X′ 審閱，舊審閱目錄不可刪。
