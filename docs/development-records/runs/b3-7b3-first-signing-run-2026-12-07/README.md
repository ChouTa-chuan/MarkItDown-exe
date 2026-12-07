# B3-7b3 第一次真實簽署實跑（2026-12-07）

## 做了什麼
從 `main`（提交 `7b7fb28df31ded23045e7bc5eccc590b5bf54be8`）手動啟動 `windows-cpu-test-catalog.yml`（workflow_dispatch，attempt 1）。使用者在 Environment `cpu-test-signing` 按「Approve and deploy」核准一次。

- 執行：[run 47731559639](https://github.com/ChouTa-chuan/MarkItDown-exe/actions/runs/47731559639)
- 時間：2026-12-07 01:50:01Z 開始，01:55:54Z 結束。
- 版次：依設計為 `GITHUB_RUN_ID`＝47731559639。本次不是公開發布，`packaging/cpu-test-channel/published-revisions.json` 的 `highest_published_revision` 維持 0，不寫回。

## 結果
- `build_and_verify`（hosted Windows，無 secret）：成功。
- `sign_catalog`（ubuntu-24.04，Environment `cpu-test-signing`）：成功。簽署 job 取回建置紀錄時，artifact SHA-256 與預期相符（`cb02427b…d047`），紀錄比對模式 `compare` 通過，共 741 個檔案，ZIP SHA-256 `782c1146…51ed`；簽署後以白名單檢查只含 `cpu-test-catalog.json` 與 `sign-summary.json`。
- 上傳的 artifact（保留 7 天，到期 2026-12-14T01:55:49Z 前後）：
  - `cpu-test-build-records`：ID 16022111439，73,483 位元組，digest `sha256:cb02427b29f39d92a92d9bba38109f277f58f4a8a457f46e900b10e3ad4ed047`，到期 2026-12-14T01:55:32Z。
  - `cpu-test-catalog`：ID 16021823258，38,584 位元組，digest `sha256:408d955460b3f447e65d23571197b4745a2a0eaffa4ba2c930129478d6ecc727`，到期 2026-12-14T01:55:49Z。
- 沒有 ZIP、Setup、worker 或模型被上傳。

## 限制
- 這次只驗證「建置紀錄 → 簽署 → 目錄 artifact」鏈路與 Environment 核准。**尚未驗證**：取回真實簽章目錄後在同一個建置 job 內做完整 App 內正向驗收、凍結包 `--frozen-expect converted` 正向檢查（B3-12c2 實作）。
- 雲端無法下載 artifact（代理回 403），所以沒有逐字檢視目錄內容與 `sign-summary.json`；結論來自作業紀錄。
- 測試目錄的簽署金鑰為 `cpu-test-2026-01`；沒有公開上傳，沒有 Release 或 tag。
