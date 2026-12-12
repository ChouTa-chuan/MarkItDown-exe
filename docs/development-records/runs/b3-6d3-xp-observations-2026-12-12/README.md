# B3-6d3 X′ 固定候選的 hosted 觀測（b3-6d3-xp）

## 做了什麼
在 X′（69d3a7c4655ebf5bcea5aa8023ff6e4e118023d8）對應的 hosted 流程上執行執行期與原生觀測，並從 GitHub Checks 註解還原為本目錄的 JSON。
- H3：run 49021511671（提交 a4c6361），job 150784017889（base 微軟探測與 base 內嵌執行期）、job 150784017690（cpu 內嵌執行期與 cpu 原生觀測）。
- H4：run 49021737119（提交 d081d53，S2），job 150784737774（cpu 建置工具稽核，經 `scripts/cpu_build_tools_audit.py --restore-parts` 還原）。
- 還原方式：`microsoft_runtime.decode_parts`（canonical JSON 加結尾換行）、`embedded_runtime.decode`（canonical，無結尾換行）、cpu 原生觀測（canonical，無結尾換行）。對 9g4 已提交檔案的還原已驗證位元組一致（微軟探測 sha 相同；內嵌與原生為前綴相同）。

## 檔案與結果
- `microsoft-probe.json`：base 探測，14 檔、與 A6 比對 14 項、與官方比對 3 項，所有旗標為 False，觀測範圍為「已安裝來源重建」。
- `embedded-runtime-decoded.json`：base 內嵌執行期，accepted，observed_source a4c6361，basis_source 為 X（4807d0c8）。其 7 筆原生檔與 X′ 的 native_files 完全相同。
- `cpu-embedded-runtime-decoded.json`：cpu 內嵌執行期（schema 2，5 筆），版本與 B3-9b2b 的 cpu 觀測相同，accepted，basis_source 為 X。
- `cpu-native-observation.json`：cpu 原生觀測。
- `cpu-build-tools-audit.json`：cpu 建置工具稽核，source_commit 為 X′，candidate_run 49018965626；檔案 740、library 成員 155、純 Python 模組 563、應用程式模組 13、實體檔 70、pyz 來源 0、base library 成員 0。

## 限制（未產生或未驗證的部分，不是通過）
- H3 只產生 base 微軟探測，沒有 cpu 專用的六檔探測（`microsoft_runtime.py --profile cpu`）。因此 `packaging/microsoft/cpu-windows.json` 的 redist_probe 綁定的是 base 探測，稽核的 cpu 列維持失敗；本目錄沒有偽造 cpu 探測。
- H3 沒有產生 cryptography 的執行期觀測，a9b 的舊觀測無法重綁，綁定清單中該列維持失敗。
- 內嵌執行期的 basis_review 仍是 X 的審閱（b3-9-x-review-2026-12-10），與本候選 X′ 不同；這是觀測當時的綁定，不改寫。
- 保留 job 150784017834 的 artifact 16636901959（到期 2027-03-12T20:19:24Z，run 49021511671）未下載；本目錄未含其內容。
- 這些是 CI 觀測的還原，不是發布，也不代表已在本機 Windows 實機驗收。
