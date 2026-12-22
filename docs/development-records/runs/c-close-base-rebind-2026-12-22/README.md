# C-close：base-clean-machine-manual 依使用者決定關閉，綁定清單重綁（2026-12-22）

## 做了什麼

- 依使用者 2026-12-22「現在就關」的決定（STATUS D 節該列原文，已存固定檔 [2026-12-22-base-clean-machine-closed.md](../../../../history/status/2026-12-22-base-clean-machine-closed.md)），把 `packaging/redistribution/obligations.json` 的 `base-clean-machine-manual` 改為 `user_approved`，證據為 [stage-c-base-clean-machine-2026-12-22](../stage-c-base-clean-machine-2026-12-22/README.md) 的五個檔（README、manifest、兩份自我檢查、建置摘要節錄），並以 `decision_source` 綁定固定存檔與 D 節原文。
- 同步預期旗標：`scripts/base_test_build.py` 與 `scripts/cpu_test_build.py` 的 base 改為 (F,T,T,T)，cpu 維持 (F,T,T,F)；相關測試改為精確等式。
- 綁定清單：以候選 Y（`f411afa`）的 F7c 清單（722 列，`f7c-rebind-2026-12-22`，原檔不動）為底，新增 6 列（見下），寫成本目錄的 `candidate-binding-manifest.json`。`tests/test_candidate_binding_audit.py` 改指本清單。

## 結果

- base 旗標（`scripts/redistribution_gates.py --source-review docs/development-records/runs/f7a-y-review-2026-12-21/base-source-review.json`）：`runtime_sbom_complete` False、`runtime_sbom_disclosed` True、`redistribution_approved` True、`release_ready` True，`blocked_by_gate.release_ready` 為空。
- cpu 旗標（同指令，換 `cpu-source-review.json`）：(F,T,T,F)，`release_ready` 只被 `cpu-clean-machine-manual` 擋住。cpu 未測，該條目仍 open。
- 綁定稽核（`scripts/candidate_binding_audit.py candidate-binding-manifest.json`，不加 `--git`）：通過 101、失敗 2、未執行 630。失敗只剩 F7c 已知的 Qt 目錄 2 列（`base-qt`、`/@catalog`），沒有新增失敗。
- 同一清單加 `--git`（本機 Y 的 Git 樹核對）：通過 725、失敗 7、未執行 1。多出的 5 列失敗為 base-clean-machine-manual 的 stage-c 證據（`candidate 物件不存在或摘要不符`），原因是這些證據提交於 Y 之後，不在 Y 的樹中。這是已知的時間順序缺口，不當作通過，Z-c 重綁後會消失。未執行 1 列為 cpu-clean-machine-manual 尚無證據（開放條目）。
- 綁定清單新增的 6 列：5 個 stage-c 證據檔（`x-tree-blob`，不加 `--git` 時為未執行）與 1 個決定存檔（`decision-archive`，通過）。與 F7c 清單相比（未執行 626），未執行數變為 630：5 個 stage-c 證據列新增未執行，原本 base-clean-machine-manual 的「開放條目尚無證據」未執行列被取代（+5−1）。

## 關閉的範圍與限制（依使用者「有」的確認）

- 證據範圍：單機、單一標準帳戶（TEST）、預覽組建 Windows 11 10.0.26300、機器已有 VC++ 執行階段、Windows Defender 開啟。
- 未測：Word／PowerPoint／Excel 圖片另存；精準模式裁切的正面案例（測試 PDF 的唯一向量圖在 OCR 頁，依設計不裁）；cpu；GPU；Windows 10；第三方防毒。RAM 軟性預算未驗。離線首次啟動只有間接證據。
- 已知缺陷（證據中已記）：快速模式轉掃描檔時輸出 0 位元組空檔卻顯示完成；解除安裝後留下空的根資料夾。
- ONNX v4 繁中未達標、RAM 軟性預算、GPU 未驗、簡中僅以公開範例驗證：使用者回覆「有」，表示已知並接受。

## 不能外推的事（重要）

- **Z 尚未實機**。本次關閉依據的是候選 Y（`f411afa`，版號 0.19.1，仍帶 Preview 標示，見 f8-plan 十二節）的乾淨機證據。升版到 1.0.0、去掉 Preview、換 AppId 的候選 Z 沒有在乾淨機測過。
- Z-e 之後須追加 Z 的 stage-c 證據，並請使用者確認一列新的 D 節決定。在 Z-e 之前，不得以「已關閉」對外宣稱可交付。
- Office 圖片另存與精準裁切成功案例的補測，併入候選 Z 的乾淨機驗收。
- 本次沒有上傳、沒有簽署、沒有建立 Release、預發布或 tag。

## 已知的舊紀錄（未改）

- `f7d-y-report-2026-12-22` 的 hosted 報告與 `stage-c-base-clean-machine-2026-12-22/manifest.json`（`accepted: false`、`awaiting_user_confirmation: true`）是決定前的快照，不修改、不重跑。它們早於本次關閉，數字與狀態以本目錄與 obligations.json 為準。

## 「release_ready 為 True」不會自動觸發什麼

- `.github/workflows` 中沒有任何 workflow 讀取 `release_ready`（`grep -rln release_ready .github/workflows` 為空）。
- 上傳需要 `publish` 輸入，且 `PUBLIC_UPLOAD_ENABLED`（`scripts/base_test_build.py`）與 `CPU_PUBLIC_UPLOAD_ENABLED`（`scripts/cpu_test_build.py`）為字面值 False；兩者都不因旗標改變。
- 簽署需要 main 分支的 workflow_dispatch，並且 job 使用 environment `cpu-test-signing`（`windows-cpu-test-catalog.yml`）。

## 檔案

- `candidate-binding-manifest.json`：綁定清單，728 列（F7c 722 列 ＋ 本次 6 列）。
- `manifest.json`：本目錄的雜湊與摘要。
