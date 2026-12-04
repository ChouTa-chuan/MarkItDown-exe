# B3-7b2 CPU 測試通道：簽署腳本、範本與建置紀錄

日期：2026-12-03 規劃，2026-12-04（台北）實作與回歸。依 [B3-7 設計](../b3-7-cpu-channel-design-2026-11-24/README.md) 的「目錄、簽章與 ZIP」與「CI 建置與簽署隔離」兩節。前一階段讀取端見 [B3-7b1 證據](../b3-7b1-test-channel-2026-12-03/README.md)。數字（測試數、結果）見同目錄的 [manifest.json](manifest.json) 與 `docs/progress.json`，本文不重抄。

## 做了什麼

| 檔案 | 內容 |
| --- | --- |
| `scripts/sign_cpu_test_catalog.py` | 簽署腳本。只用標準函式庫與固定版本的 `cryptography`，以 `python -I` 執行，不 import 工作樹中的任何模組。讀兩份建置紀錄與範本，輸出 `cpu-test-catalog.json`。 |
| `packaging/cpu-test-channel/component-template.json` | 已審閱的 ComponentSpec 範本。固定欄位與 `contracts.py` 的 22 個欄位一一對應；可變欄位保留佔位值。 |
| `packaging/cpu-test-channel/published-revisions.json` | 已發布的最高版次，`markitdown-cpu-test` 為 0。 |
| `packaging/cpu-test-channel/signing-requirements.txt` | 簽署 job 的無 secret 前置安裝鎖檔（cryptography 50.0.2、cffi 2.1.1、pycparser 3.12），含 hash。 |
| `tests/test_sign_cpu_test_catalog.py` | 驗收測試，涵蓋金鑰、版次、範本、紀錄綁定、洩漏與隔離規則。 |

本階段**不含 workflow**（那是 B3-7b2 的 b2-2）。沒有建置、沒有簽署真實目錄、沒有使用任何真實私鑰或 secret。

## 簽署腳本的契約

輸入（命令列，全部必填）：

- `--template`：範本，必須與腳本內固定的已審閱 SHA-256 完全相同。
- `--build-record`、`--verify-record`：兩份建置紀錄（下節）。
- `--published-revisions`：已發布版次紀錄。
- `--output`：新輸出檔。已存在即拒絕覆寫。

環境變數（GitHub Actions 提供，或 workflow 注入）：

- `CPU_TEST_ED25519_PRIVATE_KEY_B64`：Environment `cpu-test-signing` 的 secret。整份 OpenSSH 私鑰檔的原始 bytes 經標準 Base64 編碼的一行。
- `GITHUB_RUN_ID`：版次候選值。
- `GITHUB_RUN_ATTEMPT`：必須存在且等於 `1`。
- `GITHUB_SHA`：本次提交，必須與紀錄的 `commit` 相同。
- `GITHUB_REF`：必須是 `refs/heads/main`。
- `GITHUB_EVENT_NAME`：必須是 `workflow_dispatch`。
- `GITHUB_RUN_NUMBER`：**不讀取**。workflow 重建使它從 1 重新計數時，版次不受影響。

流程（任何一步失敗即拒絕，不留下輸出檔）：

1. 讀取 secret，缺少或為空即拒絕。以嚴格 Base64 解碼（拒絕換行、空白與非 ASCII），把成對的 CRLF 正規化為 LF，剩下的單獨 CR 視為損毀。以 `load_ssh_private_key(..., password=None)` 載入，必須是 Ed25519，導出的公鑰必須等於已審閱的公鑰字串（含 key_id `cpu-test-2026-01`）。
2. 範本固定欄位檢查：整份範本的 SHA-256 必須等於腳本內的已審閱值，鍵集合必須與 ComponentSpec 欄位一致，可變欄位必須是佔位值。範本只讀一次，雜湊與解析用同一份位元組。
3. 讀兩份紀錄（各不超過 1 MiB，拒絕重複鍵、NaN 與 Infinity）。各自檢查結構、路徑安全、檔案排序與唯一性、NOTICE.txt 存在且非空。
4. 兩份紀錄的綁定欄位必須逐字相同：`run_id`、`run_attempt`、`commit`、`template_sha256`、`component_id`、`version`、`platform`、`architecture`、`package`（SHA-256 與長度）、`files`（逐檔路徑、大小、SHA-256）。紀錄的 `template_sha256` 必須與步驟 2 的範本雜湊相同，識別欄位必須與範本及本通道允許的值相符。
5. GitHub 元資料檢查（在步驟 4 之後執行）：`GITHUB_REF` 為 `refs/heads/main`、`GITHUB_EVENT_NAME` 為 `workflow_dispatch`、`GITHUB_RUN_ATTEMPT == "1"`；紀錄的 `run_id` 必須等於 `GITHUB_RUN_ID`、`run_attempt` 為 `"1"`、`commit` 必須等於 `GITHUB_SHA`。
6. 讀已發布版次。來源缺失或沒有本通道的紀錄即拒絕。
7. 版次 = `int(GITHUB_RUN_ID)`。必須是不含前導零的正整數、不小於內建的最低版次、且嚴格大於已發布的最高版次。
8. 從範本產生 ComponentSpec：只替換 `package_sha256`、`download_bytes`、`files`，並由檔案推算 `unpacked_bytes`（總和必須不超過範本宣告的 `disk_mib`）。
9. `issued_at` 為 CI 時鐘（UTC、去除小數秒）；`expires_at` 為 `issued_at` 加 30 天。
10. 簽署 `canonical_json(payload)` 的 UTF-8 bytes（鍵排序、無空白、`ensure_ascii=False`，與 `catalog.canonical_json` 逐 byte 相同）。輸出封套只含 `payload` 與 `signature`（`algorithm=ed25519`、`key_id`、Base64 簽章值）。

錯誤訊息只有固定的中文字串，不含私鑰、Base64 或紀錄內容。例外鏈以 `from None` 切斷，未預期的例外只印類別名稱。退出碼：0 成功、1 被拒絕、2 未預期錯誤。

## 建置紀錄格式

兩份檔案使用同一格式，只有 `record` 與 `producer` 不同。檔名固定為 `build-record.json` 與 `verify-record.json`。

```json
{
  "schema_version": 1,
  "record": "build",
  "producer": "build_and_verify",
  "run_id": "<GITHUB_RUN_ID 字串>",
  "run_attempt": "1",
  "commit": "<40 位小寫十六進位>",
  "template_sha256": "<component-template.json 的 SHA-256>",
  "component_id": "onnx-cpu-ocr",
  "version": "1.0.1",
  "platform": "windows",
  "architecture": "x86_64",
  "package": {
    "file_name": "onnx-cpu-ocr-development.zip",
    "sha256": "<整個 ZIP 的 SHA-256>",
    "bytes": 123456
  },
  "files": [
    {"path": "NOTICE.txt", "size": 100, "sha256": "<64 位小寫十六進位>"}
  ]
}
```

規則：

- `files` 依 `path` 字典序排列，不重複（含大小寫摺疊），最多 4096 項。
- `path` 是 ZIP 內的相對路徑，使用 `/`，不得含 `\`、`:`、開頭 `/`、`.`、`..`、結尾 `.` 或空白、Windows 保留名稱與控制字元。
- 必須包含 `NOTICE.txt` 且大小大於 0。
- `verify-record.json` 的 `producer` 為獨立驗證步驟（重新開 ZIP 讀取成員、重算雜湊）。它的 `package` 與 `files` 必須與建置紀錄逐字相同。

建置端的責任（屬 b2-2，本階段不實作產生程式）：把 `packager` 的描述與獨立驗證的結果逐項比對後，才寫出兩份紀錄。ZIP、Setup、worker 與模型不跨 job 傳遞，只傳這兩份 JSON。

## 範本固定欄位

範本中的固定欄位包括：`schema_version`、`component_id`（`onnx-cpu-ocr`）、`version`（`1.0.1`，與 `protocol.COMPONENT_VERSION` 相同）、`kind`（`engine`）、`display_name`、`source_url`（`https://example.invalid/markitdown-development/onnx-cpu-ocr-development.zip`）、`license_id`、`license_path`（`NOTICE.txt`）、`capabilities`、`platforms`（`windows`）、`architectures`（`x86_64`）、`app_versions`、`worker_protocols`、`dependencies`、`resources`（`ram_mib`、`vram_mib`、`disk_mib`）、`health_check`、`required`、`signature`（null）。

固定欄位的檢查方式是整份範本的 SHA-256 比對。任何位元組改變都會被拒絕，包括改一個固定欄位、增減欄位與改佔位值。改範本必須同時更新腳本內的 `REVIEWED_TEMPLATE_SHA256` 並重新審閱，測試會核對它與檔案一致。建置紀錄也綁定 `template_sha256`，與範本不符時第二道檢查同樣會拒絕。

## 與 b2-2 的接口

給 workflow 的內容（b2-2 實作，本階段只定義）：

1. **簽署 job**：`runs-on` 建議 `ubuntu-24.04`，與鎖檔的 Linux x86_64 glibc wheel 相符。
   - 步驟 A（無 secret）：建立 venv，執行 `python -m pip install --require-hashes --only-binary=:all: -r packaging/cpu-test-channel/signing-requirements.txt`。
   - 步驟 B（只有這一步注入 secret）：以 venv 的 Python 執行 `python -I scripts/sign_cpu_test_catalog.py --template packaging/cpu-test-channel/component-template.json --build-record <下載的 build-record.json> --verify-record <下載的 verify-record.json> --published-revisions packaging/cpu-test-channel/published-revisions.json --output <新目錄>/cpu-test-catalog.json`。
   - `python -I` 會忽略 `PYTHONPATH`，必須使用步驟 A 建立的 venv。
2. **Environment**：`cpu-test-signing`，secret `CPU_TEST_ED25519_PRIVATE_KEY_B64`。只注入步驟 B。
3. **輸入**：兩份建置紀錄來自同一 run 的不可覆寫 artifact；範本與已發布版次檔取自同一提交（protected `main`）。
4. **輸出**：`cpu-test-catalog.json` 與腳本 stdout 的一行摘要（JSON，不含金鑰）。摘要可保存為 artifact。
5. **失敗處理**：退出碼非 0 即停止驗收；失敗後開新 run，`GITHUB_RUN_ATTEMPT` 不為 1 會被拒絕。
6. **建置紀錄產生程式（b2-2）**：需在總解包量超過範本 `disk_mib`（2048 MiB）時提早失敗，避免到簽署步驟才被拒絕。簽署腳本的 `build_component` 仍會做同樣檢查，這是第二道防線。

## 鎖檔雜湊來源

`signing-requirements.txt` 的版本與雜湊取自 `packaging/requirements-linux.txt`（py3.12、x86_64 glibc）。另以 PyPI 官方 JSON API（`https://pypi.org/pypi/<套件>/<版本>/json`，2026-12-04T01:16Z 擷取）核對每個 wheel 的檔名與 SHA-256。

- cryptography 50.0.2：列出 cp311-abi3 與 cp39-abi3 的 manylinux2014／manylinux_2_28／manylinux_2_34 x86_64 wheel，共 6 個。
- cffi 2.1.1：cp312 manylinux2014 x86_64 wheel，1 個。
- pycparser 3.12：py3-none-any wheel，1 個。

另在本機以 `pip download --require-hashes --only-binary=:all: --no-deps` 實測，三個套件都由鎖檔解析並通過雜湊檢查（本機為 Ubuntu 24.04、glibc 2.39、x86_64、Python 3.12）。實測選到的 cryptography wheel 是 cp311-abi3 manylinux_2_34，在列出的 6 個之內。

## 限制與未驗證項目

- 沒有 workflow，沒有 hosted Windows 驗證，沒有真實 ZIP 的端到端建置。本階段的測試以測試內產生的紀錄與臨時金鑰代替。
- 沒有使用真實私鑰，也沒有觸碰 secret。PR 驗收只用測試內產生的 Ed25519 金鑰；成功簽署的測試會把已審閱公鑰替換成臨時公鑰，他鑰簽出的目錄會被內建政策拒絕。
- 簽署 job 的「只取得同 run 的元資料」、artifact digest 核對、`actions: read` 限時等候等流程屬 b2-2，不在本腳本內。
- `disk_mib` 固定為 2048 MiB，與 `scripts/package_cpu_worker.py` 依實際大小計算的值不同。若實際解壓總量超過此值，簽署會被拒絕；調整需重新審閱範本。
- 建置紀錄的產生程式未在本階段實作，由 b2-2 依本文件定義。
- 未驗證：Windows 上的 `python -I` 行為與 `cryptography` 的 Windows wheel；PyInstaller 凍結包內不包含本腳本（本腳本只在簽署 job 執行）。
