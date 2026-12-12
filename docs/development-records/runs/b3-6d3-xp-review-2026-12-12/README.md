# B3-6d-3 固定候選 X′ 的來源審閱（2026-12-12）

## 做了什麼

X′ ＝ `69d3a7c4655ebf5bcea5aa8023ff6e4e118023d8`，是 B3-6d-3a 的內容提交（基底 main `7420ae4`）：只把 `packaging/ocr-models/MODEL-NOTICE.md` 第 47 行的簡中限制句改為「簡中僅以公開範例驗證，不等於您自己的簡中文件」，並連動雜湊綁定（pin 檔 note 欄位、obligations 6 個證據雜湊、known-gaps.md 的 MODEL-NOTICE 一列、`CPU_OCR_PIN_SHA256`）。X′ 另推固定分支 `claude/b3-6d3-x-69d3a7c`，之後不再推進。

在該固定分支以 `workflow_dispatch` 且 `candidate_source=X′` 各跑一次 base 與 cpu 的 hosted 驗證，從 job 的 Checks 註解「Candidate review metadata」分片還原兩份來源審閱；解碼後的位元組雜湊與分片宣告相同，原樣存入本目錄。

## 結果

| 項目 | base | cpu |
| --- | --- | --- |
| run | 49018963787 | 49018965626 |
| 結論 | success | success |
| 審閱 | `base-source-review.json`（351,861 bytes，sha256 `45424dfa…a7ee`） | `cpu-source-review.json`（384,821 bytes，sha256 `7358c96d…0067`） |
| 清單檔數／展開位元組 | 1,774／263,418,054 | 740／241,199,951 |
| 待審未對照（unresolved） | 264（與 X 相同） | 272（與 X 相同） |
| 候選檔 | `MarkItDownBase-Setup-0.19.1-windows-x64.exe`，102,480,252 bytes，sha256 `4c4f033a…ddde` | `onnx-cpu-ocr-development.zip`，110,982,589 bytes，sha256 `f21d47a8…90bc` |

與 X 的審閱相比：兩份清單的路徑集合相同，沒有新增或消失的列；base 約 21 列、cpu 10 列的雜湊或大小改變（列數依本審閱檔逐列比對；b3-6d3e 重綁證據以另一口徑計為 base 23 列，兩者未逐列對齊，未查證）（base_library.zip、dist-info RECORD、manifest／catalog 清單、known-gaps.md、test-build-limitations.md、MODEL-NOTICE.md 等，皆為 X′ 內容改動的直接結果）。cpu 的未知元件集合不變：cpu-cpython（libffi）1 項、cpu-wheels 14 項。

## 預檢

在暫存副本（`git archive` 解出，登記表與相關 source_commit 改為 X′、證據雜湊重算、略過不相關的觀測基準檢查）以這兩份審閱重產 known-gaps：`known-gaps.json`（sha256 `db18f348…b144`）與 `known-gaps.md`（`f3fa88d4…4343`）與 X′ 已提交檔逐位元組相同，X′ 不需換成 X″。這只證明推導一致，不是真正的定點驗證（K3 在 6d-3e）。

## 限制

- 審閱是從 Checks 註解還原；原始 artifact 7 天後到期，本目錄是這兩份審閱的長期副本。
- 這不是發布；沒有上傳 Setup、worker 或模型，沒有建立 Release 或 tag。
- 登記表與目錄的 `source_commit` 仍為 X，重綁在 6d-3e。
