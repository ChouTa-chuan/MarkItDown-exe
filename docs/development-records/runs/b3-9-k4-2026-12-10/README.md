# B3-9 K4：PR CI 重建與候選 X 審閱的逐列比對（2026-12-10）

## 做了什麼

PR 103 在 head `4fccc2a4` 的 CI（pull_request，暫合併提交 `9519b4ec34c580ae02882ae62345738d7e2b00ae`）建出 base 與 cpu 候選，從 job 的 Checks 註解「Candidate review metadata」還原兩份審閱（base job 149130254619／run 48539820251、cpu job 149128775606／run 48539820145，分片雜湊核對通過），與 [X 的審閱](../b3-9-x-review-2026-12-10/README.md) 比對。

## 結果

| 項目 | base | cpu |
| --- | --- | --- |
| 候選檔路徑集合 | 264 列分類檔案相同 | 272 列相同 |
| 每列的狀態、類別、待審理由 | 完全相同 | 完全相同 |
| 套件、清單摘要（檔數、未解決數）、旗標、封存摘要 | 相同（未解決 264） | 相同（未解決 272） |
| 雜湊不同的檔案 | 19 個 | 5 個 |

雜湊不同的檔案都是建置產生物：`base_library.zip`、各 `*.dist-info/RECORD`、worker 與 desktop 的 `manifest.json`／`source.json`／`build-profile.json`、`base-install-catalog.json`。base 另有預期中的 `qt-thirdparty/catalog.json`（唯一對應 repo 檔的差異，只差 `source_commit` 一行，見 K2）。

## 對計畫 K4 的修正

計畫寫「cpu 完全相同」。實際上同一內容的三次建置（X0、X、PR CI）之間，`base_library.zip`、`RECORD`、`manifest.json` 的雜湊本來就各不相同（建置不具位元組可重現性），可重現的檔（`known-gaps.json`、`known-gaps.md`、X 之後的 `installed-manifest.json`）在 X 與 PR 一致。因此 K4 以「路徑集合、每列分類與待審理由、旗標逐列相同，雜湊差異只限建置產生物與 Qt 目錄檔」為判準。候選位元組數 base 差 1000、cpu 差 201，屬同一原因。

## 限制

- 審閱原檔留在 CI（artifact 7 天），本目錄只存摘要 `k4-summary.json`。
- 不是發布；沒有上傳任何產品。
