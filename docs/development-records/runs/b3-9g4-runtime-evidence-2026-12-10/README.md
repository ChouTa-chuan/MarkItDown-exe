# B3-9g4：S1 上的微軟探測、內嵌執行期與 CPU 原生觀測（2026-12-10）

## 做了什麼

在 B3-9 PR 分支 `claude/b3-9-rebind` 的 S1（`0eda06b80e7eb42891c1462a3936775a1d5a871e`）上以 `workflow_dispatch` 跑 `microsoft-runtime-evidence.yml`（run 48533228114，attempt 1，成功）。S1 把探測與觀測的基準改指 [候選 X 的審閱](../b3-9-x-review-2026-12-10/README.md)。三份輸出從 job 的 Checks 註解還原，雜湊與註解宣告相同：

| 檔案 | job | 內容 |
| --- | --- | --- |
| `microsoft-probe.json` | 149105767374（evidence） | 微軟 runtime 來源探測，canonical JSON 加換行；基準為 X 的 base 審閱 |
| `embedded-runtime-decoded.json` | 同上 | 內嵌執行期觀測；canonical JSON；**基準審閱仍是 A13b**，因為它依 `packaging/embedded` 目錄的 `source_review`，目錄尚未重綁（9h 處理後須判斷是否重跑） |
| `cpu-native-observation.json` | 149105767745（CPU locked wheel observation） | CPU 鎖定 wheel 的建置宣告與載入模組觀測；canonical JSON；基準為 X 的 cpu 審閱 |

artifact：`microsoft-runtime-evidence-reports`（id 16400221622，4,098 bytes，digest `sha256:af5f885b…c19d`，2026-12-17 到期）、`cpu-native-observation-reports`（id 16399499152，2,459 bytes，digest `sha256:706e2fb7…316f`，2026-12-17 到期）。

## 限制

- 觀測提交（`selection.source_commit`）是 S1，不是 X；S1 對 X 只多證據與基準常數，K1 會證明隨包位元組相同。
- 內嵌執行期觀測的基準尚未指向 X；見上表。
- 不是發布；沒有建置或上傳 Setup、worker、模型。
