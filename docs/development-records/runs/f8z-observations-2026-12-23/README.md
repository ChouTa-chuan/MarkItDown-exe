# F8 Z-b 固定候選 Z 的 hosted 觀測（f8z-bc）

## 做了什麼

在候選 Z（`adee77e6ddb569de5444ba299319e82885da7652`）對應的 hosted 流程上執行執行期、原生與建置工具稽核觀測，並從 GitHub Checks 註解還原為本目錄的 JSON。觀測 workflow 由 S1 提交（`8b902113e8cfb0a7e7442a10c33609974ae512fd`，分支 `claude/f8z-bc`）改指 Z 的審閱基準，所以輸出的 `observed_source` 寫的是 S1 提交，不是 Z；Z 是綁定的候選來源。

- S1：run 51272198709（workflow `microsoft-runtime-evidence`），job 158379442575「evidence」（base 微軟探測、base 內嵌執行期）、job 158379442043「CPU locked wheel observation」（cpu 微軟探測、cpu 內嵌執行期、cpu 原生觀測）、job 158379442626「Retain fixed candidate provenance subsets」（保存 provenance）。
- S2：run 51272680715（填入保存 run 51272198709 之後的提交），job 158381013908「CPU build tools audit from retained Z provenance」，以 `scripts/cpu_build_tools_audit.py --restore-parts` 還原。

還原方式與 f7b 相同：微軟探測用 `microsoft_runtime.decode_parts`（canonical 加結尾換行）；內嵌執行期用 `embedded_runtime.decode`（canonical，無結尾換行）；cpu 原生觀測為分片 gzip＋base64，解碼後 sha256 與宣告相同；建置工具稽核以 `--restore-parts` 寫新檔。

## 與 Y（f7b）觀測的差異（逐項比對）

- 微軟探測（base 14 檔、cpu 6 檔）、兩份內嵌執行期紀錄（7 筆、5 筆，含 OpenBLAS 核心字串）、cpu 原生觀測的 records／microsoft／delayed_windows：**與 Y 完全相同**。只有 basis 與 selection／observed_source 的身分欄位不同。
- **Y 遺留項目 (1) 已解決**：內嵌執行期的 `basis_review` 與 `basis_source` 現在是 Z 的審閱（f8z-review 路徑、`adee77e…`），不再指向 X′。做法是 S1 提交把 `packaging/embedded/{base,cpu}-windows.json` 的 `source_review` 改指 Z 審閱。
- **Y 遺留項目 (2) 已解決**：`base_library.zip` 的 155 個成員（名稱、大小、CRC）在 Z 與 Y 的 base、cpu 審閱中逐筆相同（審閱的 `python_archives.base_library.members`）；整個 ZIP 的 sha256 不同（base `78ef2cb6…`、cpu `67bbd482…`，Y 為 `078cd163…`、`95b3a73a…`），整檔雜湊不同的成因未查證。
- 建置工具稽核：檔案 740、庫成員 155、純 Python 模組 564、`pyz_sources` 與 `base_library_members` 皆為空。14 個 application 模組的來源雜湊與大小逐一以 `git show adee77e:<路徑>` 核對相符。與 Y 的差異：`desktop_app.component_workers.protocol`（CPU 元件 1.0.2）的來源雜湊與大小改變、`markitdown-desktop` 實體檔大小與雜湊改變（5599243→5599245）、其餘為版本欄位 0.19.1→1.0.0 與候選身分欄位。
- 未知元件：無新增；三個核准旗標均為 False。

## artifact（均未下載，不在 repo 內）

- `retained-candidate-provenance`（id 17636671820，digest `sha256:86adbc80…8f03`，到期 2027-03-23T07:04:55Z，來源 run 51272198709）。
- `microsoft-runtime-evidence-reports`（id 17637840073，到期 2026-12-30T07:06:49Z）、`cpu-native-observation-reports`（id 17636198916，到期 2026-12-30T07:06:29Z）；S2 run 另有兩份（id 17637196594、17637596667，到期 2026-12-30T07:09Z）。

## 限制

- 不是發布，也不是實機驗收；沒有上傳 Setup、worker 或模型，沒有建立 Release 或 tag，沒有簽署。
- 沒有 cryptography 的執行期觀測，與 Y 相同。
- 還原的 JSON 是註解的解碼結果，只證明與 CI 註解一致，不代表稽核已被接受。
- 本目錄只新增檔案，不改 f7a／f7b／f7c 與舊證據目錄。
