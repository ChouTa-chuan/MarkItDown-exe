# F7a 固定候選 Y 的來源審閱（2026-12-21）

## 做了什麼

Y ＝ `f411afaa50c3d5358b28c6ff6e5017cbd524e118`（main，F1～F6 全部合併後的提交，PR 145 合併提交）。Y 另推固定分支 `claude/f7a-y-f411afa`，之後不再推進。

在該固定分支以 `workflow_dispatch` 各跑一次 base 與 cpu 的 hosted 驗證，從 job 的 Checks 註解「Candidate review metadata」分片還原兩份來源審閱；以 `scripts/candidate_review.py` 的 `decode_parts` 解碼，分片數 base 32、cpu 31（皆完整、無重複），解碼後位元組雜湊與分片宣告相同，原樣存入本目錄。

Y 相對 X′ 的內容改動是 F1～F6（不彈 cmd 視窗、輸出命名與交易、圖片另存與裁切、設定 schema 8）。版號維持 0.19.1，cpu `COMPONENT_VERSION` 維持 1.0.1（使用者 2026-12-21 決定）。

## 結果

| 項目 | base | cpu |
| --- | --- | --- |
| run（attempt 1） | 50716601512 | 50716603500 |
| 結論 | success | success |
| 審閱 | `base-source-review.json`（351,858 bytes，sha256 `28629a5d…a2128`） | `cpu-source-review.json`（384,818 bytes，sha256 `6b62eeda…9dfd`） |
| 清單檔數／展開位元組 | 1,774／263,482,139 | 740／241,201,667 |
| 待審未對照（unresolved） | 264（與 X′ 相同） | 272（與 X′ 相同） |
| 候選檔 | `MarkItDownBase-Setup-0.19.1-windows-x64.exe`，102,545,348 bytes，sha256 `3d6782d3…08edb4` | `onnx-cpu-ocr-development.zip`（component 1.0.1），110,983,992 bytes，sha256 `22758b1b…a7d1d` |
| artifact | `windows-base-validation-reports`（id 17403441707，digest `sha256:a075cde9…ab14f`，2026-12-28 到期） | `windows-cpu-validation-reports`（id 17403412497，digest `sha256:b579e283…a38b5`，2026-12-28 到期） |

與 X′ 的審閱相比：兩份清單的路徑集合相同，沒有新增或消失的列；清單列（`classification.files`）base 有 20 列、cpu 有 6 列的雜湊或大小改變（base 的 `report_inputs` 另有 70 列雜湊改變，多為隨重新建置而變的報告檔；cpu 為 6 列）（base_library.zip、各 dist-info RECORD、native 與 install catalog 的 manifest、build-profile.json 等，皆為 F1～F6 內容改動或重新打包的直接結果）。未知元件集合不變（cpu-cpython libffi 1 項、cpu-wheels 14 項），也沒有新增未知元件或需要改變義務狀態的條目。

## 預檢

在暫存副本（`git archive` 解出 Y，登記表與相關 `source_commit` 改為 Y、證據雜湊重算、略過觀測基準與 CPU 觀測來源檢查）以這兩份審閱執行 `scripts/known_gaps.py --check`，輸出「known-gaps 與目錄推導一致」：推導結果與 Y 已提交的 `known-gaps.json`（sha256 `db18f348…b144`）與 `known-gaps.md`（`f3fa88d4…4343`）逐位元組相同，Y 不需換成 Y″。這兩個檔案與 X′ 的雜湊也相同。這只證明推導一致，不是真正的定點驗證（F7c／F7d 才做）。

## 限制

- 審閱是從 Checks 註解還原；原始 artifact 7 天後到期，本目錄是這兩份審閱的長期副本。
- 這不是發布；沒有上傳 Setup、worker 或模型，沒有建立 Release 或 tag，沒有簽署。
- 登記表與目錄的 `source_commit` 仍為 X′，重綁在 F7c；在那之前跑 12f 只會重現 X′ 並看似成功，不要這樣做。
