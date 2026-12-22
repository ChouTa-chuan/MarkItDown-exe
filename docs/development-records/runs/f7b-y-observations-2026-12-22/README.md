# F7b 固定候選 Y 的 hosted 觀測（f7b-y）

## 做了什麼
在候選 Y（f411afaa50c3d5358b28c6ff6e5017cbd524e118）對應的 hosted 流程上執行執行期、原生與建置工具稽核觀測，並從 GitHub Checks 註解還原為本目錄的 JSON。觀測 workflow 由 S1 提交 e039ce9 改指 Y 的審閱基準，所以輸出的 `observed_source` 寫的是 e039ce9，而不是 Y；Y 是綁定的候選來源，e039ce9 是觀測當時的 workflow 提交。
- S1：run 50987319350（提交 e039ce9，workflow `microsoft-runtime-evidence`），
  - job 157409334808「evidence」：base 微軟探測與 base 內嵌執行期（註解 `microsoft-runtime-part`、`embedded-runtime-receipt`）。
  - job 157409333969「CPU locked wheel observation」：cpu 專用微軟探測、cpu 內嵌執行期與 cpu 原生觀測。
  - job 157409334527「Retain fixed candidate provenance subsets」：保存 provenance（見下方 artifact 資訊），沒有可還原的註解內容。
- S2：run 50987751570（提交 8d72df9）、job 157410711018「CPU build tools audit from retained Y provenance」，cpu 建置工具稽核（`scripts/cpu_build_tools_audit.py --restore-parts` 還原）。

還原方式：
- `microsoft-probe.json`、`cpu-microsoft-probe.json`：`microsoft_runtime.decode_parts`，canonical JSON 加結尾換行。
- `embedded-runtime-decoded.json`、`cpu-embedded-runtime-decoded.json`：`embedded_runtime.decode`，canonical，無結尾換行。
- `cpu-native-observation.json`：分片 base64 gzip 解碼後 sha256 與宣告相同，且內容為 canonical，無結尾換行。
- `cpu-build-tools-audit.json`：`--restore-parts` 讀取含註解的文字檔（兩片），以 `--output` 寫入新檔，未覆寫任何既有檔案。

## 檔案與結果
- `microsoft-probe.json`（base）：14 檔，與 A6 比對 14 項全部符合，與官方比對 3 項；`redistribution_approved`、`release_ready`、`runtime_sbom_complete` 皆為 False；觀測範圍為「已安裝來源重建」。檔案清單與 X′ 的 `microsoft-probe.json` 完全相同（`files` 陣列逐項相等）。
- `cpu-microsoft-probe.json`（cpu，本次新增）：6 檔，與 A6 比對 6 項全部符合，與官方比對 2 項；旗標同上皆為 False。X′ 沒有 cpu 專用探測（見 X′ README 的限制），因此這份沒有可直接比對的 X′ 對應檔；其中 `msvcp140.dll` 的紀錄與 base 探測相同，其餘為打包進 cpu 的副本，路徑與雜湊不同。
- `embedded-runtime-decoded.json`（base）：accepted，7 筆，`observed_source` 為 e039ce9，`basis_source` 為 X′ 的 69d3a7c4；7 筆紀錄與 X′ 完全相同。`basis_review` 為 b3-6d3-xp-review-2026-12-12（沿用 X′ 的審閱，與 Y 尚未綁定；F7c 重綁時處理）。
- `cpu-embedded-runtime-decoded.json`（cpu，schema 2）：accepted，5 筆，`basis_review` 同為 b3-6d3-xp-review-2026-12-12。與 X′ 相比只有 `numpy/numpy-lapack` 一筆不同：`raw_value.openblas_configuration` 的核心從 X′ 的 `SkylakeX` 變為 `Haswell`，版本值 [3, 12, 0] 相同。這是 DYNAMIC_ARCH 依託管 runner 的 CPU 選擇核心，屬於執行環境差異，不是檔案變動。
- `cpu-native-observation.json`：records（opencv-python/opencv、pyyaml/libyaml、shapely/geos）、`microsoft`、`delayed_windows` 三段與 X′ 完全相同；`basis` 為 Y 的 `f7a-y-review-2026-12-21/cpu-source-review.json`。
- `cpu-build-tools-audit.json`：schema 2，`source_commit` 與 `candidate_source` 皆為 Y，`candidate_run` 50716603500（Y 的 cpu 建置 run）。檔案 740、library 成員 155、純 Python 模組 564（X′ 為 563）、實體檔 70、pyz 來源 0、base library 成員 0。

## 與 X′ 觀測的差異（以實際比對為準）
- 未知元件：無新增的未知元件；內嵌執行期與原生觀測的元件集合與 X′ 相同。
- 原生檔：原生觀測段（records、microsoft、delayed_windows）與 X′ 相同；cpu 內嵌執行期只有上述 OpenBLAS 核心字串不同。
- 應用程式模組：Y 的稽核比 X′ 多一個模組 `desktop_app.process_flags`（14 比 13），`desktop_app.devices` 與 `desktop_app.core` 的來源雜湊與大小改變，對應 X′ 之後的程式變更；`pure_modules` 由 563 增為 564。
- 實體檔：`markitdown-desktop` 的可執行檔大小由 5597765 變為 5599243 位元組（對應應用程式原始碼變動）；其餘 69 個實體檔與 X′ 相同。
- 這些差異都是實際比對出來的數字，本 README 不判斷其是否可接受；是否需要改狀態，由規劃者與使用者決定。

## 限制（不是通過，也不是發布）
- 這是 CI 觀測的還原，不是發布；未建立 Release、tag，未上傳 Setup、worker 或模型，也不代表已在本機 Windows 實機驗收。
- 本目錄沒有 cryptography 的執行期觀測，與 X′ 相同。
- 保留 artifact `retained-candidate-provenance`（id 17516657525，digest sha256:8bc58856776e4937ace5c0f6c2282fd55be395da8aff8c70f7a90cc78ff80210，到期 2027-03-22T06:08:14Z，來源 run 50987319350）未下載，其內容不在 repo 內。
- 同一 run 50987319350 的其他 artifact：`microsoft-runtime-evidence-reports`（id 17517496241，到期 2026-12-29T06:10:19Z）、`cpu-native-observation-reports`（id 17516607767，到期 2026-12-29T06:09:44Z）。未下載，不在 repo 內。
- S2 run 50987751570 的 artifact：`microsoft-runtime-evidence-reports`（id 17517336826，到期 2026-12-29T06:12:49Z）、`cpu-native-observation-reports`（id 17516757827，到期 2026-12-29T06:12:38Z）。未下載，不在 repo 內。
- 還原的 JSON 是註解的解碼結果：微軟、內嵌與原生檔都已與註解宣告的 sha256 比對一致；`cpu-build-tools-audit.json` 則是 `--restore-parts` 驗證過兩片的單片與整體雜湊後寫出。這些只證明還原內容與 CI 註解一致，不代表稽核已被接受或已簽署。
- 本目錄只新增檔案；不改 b3-6d* 與 b3-9* 與 f7a-* 目錄，不改 packaging/、src/、vendor/、scripts/、.github/、tests/ 與登記表。
