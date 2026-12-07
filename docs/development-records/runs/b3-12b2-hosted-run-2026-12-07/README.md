# B3-12b2 hosted 實測紀錄（2026-12-07）

## 做了什麼

PR 89（B3-12b2）的 CI 在 hosted runner 上首次執行改寫後的 `windows-cpu-test-catalog.yml`：Linux job 取得公開上游輸入並跨建置，Windows job 以此建「四語＋測試通道」基本包與 CPU ZIP。本檔記下實測數字，不含任何 artifact 內容。

- 來源提交：`82758628bbf13a1433832a3ff87b08a7c935c11c`（已合併為 main `41bbffda`）
- workflow run：47740715804（PR 觸發，簽署 job 依設計跳過）

## 結果

| 項目 | 實測 |
| --- | --- |
| Linux 跨建置 job | 成功，約 3 分（03:12:05–03:15:04Z） |
| Windows 建置與驗證 job | 成功，約 5.7 分（03:15:06–03:20:47Z） |
| 四語基本包 | Setup 102,478,826 位元組，檔案 1774 個 |
| CPU ZIP（onnx-cpu-ocr 1.0.1） | 741 個檔案，ZIP 110,981,216 位元組，解開 241,198,801 位元組 |
| 建置紀錄檔案集 | base-package-report、build-record、cpu-test-acceptance-report、isolation-report、native-transfer-report、rehearsal-report、verify-record、worker-isolation-report，共八份 JSON，`check-artifact` 通過 |

Artifact API 查詢：本次只有兩個 artifact，沒有 Setup、worker、ZIP 或模型。

| 名稱 | 大小 | 到期 |
| --- | --- | --- |
| `cpu-test-native-inputs`（公開上游 tessdata 與 native candidate，N1 例外） | 8,797,004 位元組 | 2026-12-08（保留 1 天） |
| `cpu-test-build-records` | 76,521 位元組 | 2026-12-14（保留 7 天） |

## 限制

- 本次是 PR 觸發，沒有簽署：真實簽署、等待迴圈與 App 內正向驗收要在 12c2（main 手動觸發，需使用者批准 Environment）才驗。
- 數字取自單次執行，不代表穩定的時間或大小。
- 未下載 artifact 內容（proxy 限制），大小與到期日取自 Actions API。
