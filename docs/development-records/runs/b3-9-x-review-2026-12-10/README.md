# B3-9 固定候選 X 的來源審閱（2026-12-10）

## 做了什麼

在固定分支 `claude/b3-9-x-4807d0c`（候選 X ＝ `4807d0c8eb8e2b0fe65698f8d5489b12dafbda38`）上，以 `workflow_dispatch` 且 `candidate_source=X` 各跑一次 base 與 cpu 的 hosted 驗證，從 job 的 Checks 註解「Candidate review metadata」分片還原兩份來源審閱，雜湊與分片宣告相同後存入本目錄。審閱是 B3-9 重新綁定（9h）的基準。

X 的內容改動只有三個檔案：`packaging/redistribution/obligations.json`（cpu-cpython、cpu-wheels 接線，B3-11a）、`src/desktop_app/data/licenses/known-gaps.json`、`known-gaps.md`（重產）。使用者 2026-12-09 決定接受並隨包揭露 libffi 與 14 項未知元件，**不代表允許上傳**；公開開關仍關閉。

## 結果

| 項目 | base | cpu |
| --- | --- | --- |
| run（attempt 1） | 48528880299 | 48528884732 |
| 結論 | success | success |
| 審閱 | `base-source-review.json` | `cpu-source-review.json` |
| 候選檔 | `MarkItDownBase-Setup-0.19.1-windows-x64.exe`，102,480,287 bytes，sha256 `baa69887…34b8` | `onnx-cpu-ocr-development.zip`，110,983,450 bytes，sha256 `c9bb1ad8…2b67` |
| 清單檔數／展開位元組 | 1,774／263,417,800 | 740／241,199,792 |
| 待審未對照（unresolved） | 264 | 272 |
| artifact | `windows-base-validation-reports`（id 16399107046，digest `sha256:6dfa61b7…5baa`，2026-12-17 到期） | `windows-cpu-validation-reports`（id 16397659852，digest `sha256:de90fae7…e970`，2026-12-17 到期） |

與 B3-9e 乾跑（X0）相比，未知元件集合不變：cpu-cpython（libffi）1 項、cpu-wheels 14 項。

## 預檢（9g-3）

用這兩份審閱在暫存工作樹重產 known-gaps，與 X 已提交的 `known-gaps.json`、`known-gaps.md` 逐位元組相同，不需要重新固定 X。預檢為此略過了尚待 9g-4／9h 重綁的項目：登記表與目錄的 `source_commit`（暫存副本改為 X 並重算證據雜湊）、兩個過期選擇器、微軟探測與 cpu 原生觀測基準、模型證據的候選綁定。這些都不是 known-gaps 推導的輸入。

## 限制

- 審閱檔是從 Checks 註解還原，原始 artifact 到 2026-12-17 到期；本目錄是這兩份審閱的長期副本。
- 這不是發布；沒有上傳 Setup、worker 或模型，沒有建立 Release 或 tag。
- 本機預檢用的是暫存副本，不是證據；真正的定點驗證（K3）在 9h-V。
