# F8 Z-a 固定候選 Z 的來源審閱（2026-12-23）

## 做了什麼

Z ＝ `adee77e6ddb569de5444ba299319e82885da7652`（main，PR 164「升 1.0.0、去 Preview、換 AppId、CPU 元件 1.0.2」合併提交）。另推固定分支 `claude/f8z-adee77e`，之後不再推進。

在該固定分支以 `workflow_dispatch` 各跑一次 base 與 cpu 的 hosted 驗證，從 job 的 Checks 註解「Candidate review metadata」分片還原兩份來源審閱（`scripts/candidate_review.py` 的 `decode_parts`，雜湊與身分檢查通過）。

## 結果

| 項目 | base | cpu |
| --- | --- | --- |
| run | 51266570926 | 51266574645 |
| 結論 | success | success |
| 審閱 | `base-source-review.json`（351,846 bytes，sha256 `cb93807e…8290`） | `cpu-source-review.json`（384,812 bytes，sha256 `d92c75da…9ca3`） |
| 待審未對照（unresolved） | 264（與 Y 相同） | 272（與 Y 相同） |

與 Y 的審閱相比：狀態與類別統計相同，沒有新增未知元件。base 有一列因版本改名而換路徑（`markitdown_desktop-0.19.1.dist-info/RECORD` → `-1.0.0`），其餘 base 21 列、cpu 7 列只有雜湊或大小改變（base_library.zip、各 dist-info RECORD、build-profile、manifest 等，為版本、AppId 與重新打包的直接結果）。三個核准旗標均為 False。

## 預檢

在暫存副本（`git archive` 解出 Z，五個目錄檔與登記表的 `source_commit` 改為 Z、證據雜湊重算；略過觀測基準、CPU 觀測來源與 CPU 模型證據來源三處來源比對）以這兩份審閱執行 `scripts/known_gaps.py --check`，輸出「known-gaps 與目錄推導一致」；推導結果與 Y 已提交的 `known-gaps.json`（sha256 `db18f348…b144`）與 `known-gaps.md`（`f3fa88d4…4343`）逐位元組相同。沒有新增未知元件，義務狀態沒有變動。這只證明推導一致，不是定點驗證（Z-b／Z-c 才做）。

## 限制

- 審閱由 Checks 註解還原；原始 artifact 7 天後到期，本目錄是長期副本。
- 這不是發布；沒有上傳 Setup、worker 或模型，沒有建立 Release 或 tag，沒有簽署。
- 登記表與目錄的 `source_commit` 仍為 Y，重綁在 Z-c；在那之前跑 12f 只會重現 Y，不要這樣做。
- 預檢略過的第三處（CPU 模型證據來源）是預檢者的歸類，Z-c 以真實綁定處理。
