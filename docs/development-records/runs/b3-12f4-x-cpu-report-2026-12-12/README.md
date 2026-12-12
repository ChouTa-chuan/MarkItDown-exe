# B3-12f4／12c2：以固定候選 X 重建 cpu 與測試通道 base（只報告）並簽署

日期：2026-12-12。控制端：main `1ed6c7b`；固定候選 X：`4807d0c8eb8e2b0fe65698f8d5489b12dafbda38`。

## 做了什麼

在 main 以 `workflow_dispatch` 執行 `windows-cpu-test-catalog.yml`，`fixed_candidate_report=true`：根目錄 checkout X、main 放 `control/`，在 hosted runner 重建 cpu ZIP 與測試通道 base（`MARKITDOWN_BASE_CHANNEL=cpu-test`），對照 X 保存的 provenance（run 48575942719），只輸出文字報告；使用者於 2026-12-12 在 GitHub 核准 Environment `cpu-test-signing` 的簽署執行（12c2，依 2026-12-11 的批准），簽署 job 以測試通道金鑰簽出目錄。

## 結果

- 第一次實跑（run 48713328775，main `9613eac`）有 4 項對照未通過（cpu 入口 exe 不在白名單、ZIP 描述檔被誤拒、測試通道結構對照過嚴、observe 拒絕審閱目錄的 README／manifest），簽署因 build 失敗未執行；原始失敗保留於此說明，修正見 PR 117（B3-12f4b）。
- 第二次實跑（run 48960562452）：13 項檢查全部通過（見 `x-cpu-report.txt`）。cpu bundle 740 個檔案中 734 個與 X 逐檔相同、6 個為白名單內生成檔；ZIP 741 個成員（比 inventory 多 NOTICE.txt）內部一致；測試通道 base 只多 1 個 test_channel 模組、變更檔 22 個（皆在允許範圍），公鑰核對通過；觀測旗標 base、cpu 皆 (F,T,T,F)，eligible=True，`publish_allowed` 為 False。
- 簽署 job 成功，產出 `cpu-test-catalog`（`cpu-test-catalog.json` 與 `sign-summary.json`，38,575 bytes）；簽署紀錄的 `--commit` 是 main 的提交，X 另列於報告。簽署 JSON 僅為報告。

## 限制

- 未上傳 Setup、ZIP 或模型；artifact 只有文字報告與簽署 JSON（7 天，2026-12-19 到期）。
- ZIP 與 X 的 ZIP 描述檔未逐位元組比對（X 的描述檔未保存）；測試通道 PYZ bytecode 未解析，公鑰靠 source_sha256 間接證明。
- `MarkItDownOCRWorker.exe` 的生成檔例外為推論（PyInstaller 入口），無大小門檻；`qt-thirdparty/catalog.json` 未列入 base 生成檔例外（偏嚴格，本次未觸發）。
- 不代表乾淨機驗收、不代表允許上傳（B3-13 另議）；保存 provenance 到期日 2027-03-10。
