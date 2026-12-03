# B3-7b1-1 CPU 測試通道信任政策與驗證器

2026-12-03（台北）。依 [B3-7 設計](../b3-7-cpu-channel-design-2026-11-24/README.md)，從 `main` `b3c3c04` 開分支 `claude/b3-7b1-impl`。**未提交、未推送、未建 Release 或 tag、未觸發任何 workflow。** 本階段只做 b1-1；b1-2（接線到管理、下載與網路入口）與 b1-3（桌面、CLI、診斷）另行交辦。

## 做了什麼

- **新增 `src/desktop_app/components/test_channel.py`**：固定測試通道的 OpenSSH 公鑰（經 `load_ssh_public_key` 讀入、確認為 Ed25519、導出 32 bytes）、可公開顯示的 OpenSSH 指紋函式、`catalog_id`、`key_id`、版次下限 1、效期上限 30 天、允許來源 `https://example.invalid`、`offline_only`。模組只含公開資料。
- **`TrustPolicy` 新增 `max_validity_seconds`（預設 `None`）與 `offline_only`（預設 `False`）**：預設值維持舊行為；`__reduce__` 同步帶上兩欄位；新欄位會被驗證型別。
- **`CatalogVerifier`**：
  - `load` 新增效期上限檢查（`expires_at − issued_at` 超過上限即拒絕），保留 5 分鐘時鐘誤差與到期即拒絕。
  - 新增 `observe_saved`：與 `load` 使用同一個 `_verify` 流程（簽章、金鑰與撤銷、政策版本、schema、內容、效期上限），唯一差別是允許已過期目錄。成功時只更新已見最高版次與 canonical payload 的 SHA-256，回傳 `None`。
- **測試 `tests/test_component_test_channel.py`**：22 個測試方法，金鑰皆於測試內隨機產生，不寫入 repo。涵蓋設計要求的全部反例（見下節）。
- **`.github/workflows/linux-regression.yml`**：`EXPECTED_TESTS` 由 `1001` 改為 `1023`。

## 結果

| 項目 | 結果 |
| --- | --- |
| 基線 mixed（clean `b3c3c04`，獨立 clone） | run 1001、passed 1000、預期失敗 1、accepted |
| 基線 isolated（62 模組） | run 1001、passed 1000、預期失敗 1、全部退出碼 0、accepted |
| 最終 mixed（本次提交前工作樹） | run 1023、passed 1022、預期失敗 1、failures 0、errors 0、skipped 0、accepted |
| 最終 isolated（63 模組，新增 1 個） | run 1023、passed 1022、預期失敗 1、全部退出碼 0、accepted |
| 相關模組直接執行 | `test_component_test_channel`、`test_components`、`test_component_downloads`、`test_component_management`、`test_component_lifecycle`、`test_managed_conversion`、`test_component_migration`、`test_component_workers`、`test_cpython_components`、`test_embedded_components` 共 304 項全部通過 |

預期失敗為既有的 `test_onnx_ocr.OnnxIntegrationTests.test_traditional_chinese_quality_known_gap`（ONNX 繁中已知缺口），不是品質通過。

## 突變驗證

每次只改一處，跑 `test_component_test_channel`、`test_component_downloads`、`test_components`，結束後還原並核對位元組相同。

| 突變 | 結果 |
| --- | --- |
| M1 拿掉效期上限檢查 | 失敗 2 項（30 天邊界、過長效期的已保存目錄） |
| M2 `__reduce__` 不帶新欄位 | 失敗 1 項（pickle 往返） |
| M3 拿掉同版次不同內容的檢查 | 失敗 3 項（含既有的 `test_same_signed_revision_cannot_change_contents`） |

## 限制與未做的事

- `offline_only` 只是政策欄位，目前沒有任何網路或下載路徑讀取它；拒絕行為屬 b1-2。
- `observe_saved` 只在記憶體中更新高水位；跨重啟的本機保存目錄屬 B3-7 設計的後續階段。
- 本階段沒有 Windows 實機或 hosted Windows 驗證，也沒有簽署 workflow；私鑰與 CI secret 未涉及。
- 測試數變動：新增 22 項測試，EXPECTED_TESTS 1001→1023。本證據目錄只記錄摘要，原始日誌留在 scratchpad，不入 repo。
- 最終回歸在提交前的工作樹上執行；提交後 `source_commit` 由協調者依實際提交更新。第一次最終回歸因腳本誤用期望數 1001 而作廢，已重跑，作廢結果不列入上表。
