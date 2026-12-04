# B3-7b2-3 CPU 測試通道：應用程式內驗收（服務層）

日期：2026-12-04（台北）。接續 [B3-7b2-2 workflow 證據](../b3-7b2-workflow-2026-12-04/README.md)，該證據列為「未做」的應用程式內驗收在本階段補上。基底 `origin/main` b4a6cf3，分支 `claude/b3-7b2-3-impl`，實作提交 `7708b1e`（manifest 的 `tested_source`）。本證據提交只記錄結果，不改被測程式與測試。

**hosted Windows 未執行。** 本階段在雲端 Linux 完成，沒有觸發任何 workflow，沒有推送、沒有開 PR，沒有碰私鑰或 secret，沒有建立 Release 或 tag。

## 做了什麼

| 檔案 | 內容 |
| --- | --- |
| `scripts/cpu_test_channel_acceptance.py`（新） | 非凍結控制端的應用程式內驗收。以一次性金鑰簽出目錄（重用 `cpu_test_channel_rehearsal` 的簽署與臨時政策），用臨時政策經 `ComponentManagement.run` 依序做 `catalog_file`、`offline`、`health`；之後做反例與凍結端檢查，最後 `remove`。報告只含公開資料。 |
| `.github/workflows/windows-cpu-test-catalog.yml` | `build_and_verify` 新增步驟 `In-app acceptance with a one-time key (no secret)`，PR 與 `workflow_dispatch` 都執行，不引用 secret 與 environment。報告 `cpu-test-acceptance-report.json` 加入 build 與 sign 的 `--allow` 白名單與上傳路徑。工作目錄 `out/cpu-test-acceptance` 不上傳。 |
| `scripts/make_cpu_test_build_records.py` | `BUILD_ARTIFACT_FILES` 加入 `cpu-test-acceptance-report.json`（單一常數，測試核對 workflow 與常數一致）。 |
| `tests/test_cpu_test_channel_acceptance.py`（新，29 項） | 驗收腳本的 Linux 單元測試，見下節。 |
| `tests/test_windows_cpu_test_catalog_workflow.py` | 新增 `InAppAcceptanceStepTest` 6 項：無條件執行、不引用 secret、凍結端參數與工作目錄、位於演練之後與 artifact 檢查之前、報告白名單化且唯一新增上傳、工作目錄與凍結執行檔不上傳。 |
| `.github/workflows/linux-regression.yml` | `EXPECTED_TESTS` 1317 → 1352（實跑）。 |

### 服務序列（Linux 單元測試與 hosted 步驟共用同一段程式）

1. 內建公鑰指紋與原始碼常數一致（`builtin_fingerprint_matches_source`）。
2. 一次性金鑰簽署（`sign_with_one_time_key`）；簽署後私鑰檔立即刪除。
3. 臨時政策：`catalog_file_import`、`offline_zip_install`、`health_after_install`。
4. 反例（在同一驗收中執行）：
   - 改一個位元組：`health_fails_after_one_byte_change`（必須 failed），還原後 `health_after_restore`（必須 completed）。
   - 他鑰目錄以內建測試政策匯入：`builtin_policy_refuses_one_time_catalog`（必須 failed，且錯誤類別屬於 CatalogError 家族）。
   - 不配對 ZIP：成員與內容相同、只改封存註解，因此位元組與雜湊不同；`unpaired_zip_bytes_differ_from_catalog` 以資料層確認不配對，`unpaired_zip_refused` 離線匯入必須 failed。反例只在目錄匯入成功後才計入。
5. 凍結端（只在 Windows，需 `--frozen-exe`）：`frozen_cli_rejected`。寫入 `settings.json`（`managed_cpu`、`ocr.onnx.cpu` 偏好指向 `onnx-cpu-ocr` 1.0.1），以凍結 Core 基本包 `--cli` 轉換固定樣本，受管資料根與控制端相同。判定：返回碼非零且沒有輸出檔。
6. `remove_installed_component`（必須 completed）。

### 與 reviewer 建議的對照

| 建議 | 本階段做法 |
| --- | --- |
| 1 控制端服務序列 | 已做，見上。 |
| 2 反例（他鑰、不配對、改位元組） | 已做，見上。 |
| 3 凍結端正向輸出含固定樣本文字 | **有偏離。** 凍結端的內建政策只接受以 `cpu-test-2026-01` 私鑰簽出的目錄，私鑰只存在於 environment secret。PR 與 build job 都拿不到它，因此凍結端只能證明「拒絕臨時目錄」。正向分支 `--frozen-expect converted` 已實作並以假執行器測試，留給 B3-7b3 使用真實簽章目錄。 |
| 4 凍結包模組與位元組檢查 | 重用既有 `check_test_channel_isolation.py`。它已以源碼常數的各種形式（位元組、Base64、OpenSSH）掃描凍結包的公鑰，未另做重複檢查。`public_fingerprint()` 與 `PUBLIC_KEY_FINGERPRINT` 的一致性在驗收開頭檢查。 |
| 5 接進 build_and_verify、不新增 secret | 已做。PR 與 dispatch 都用臨時金鑰。**偏離：** dispatch 並不會用真實金鑰，因為 build job 沒有 secret，這是設計限制，真實簽章屬 B3-7b3。 |
| 6 等待簽章 60 分鐘 | 未做，依指示留給 B3-7b3。 |
| 7 測試與突變 | 已做，見下。 |
| 8 證據與計數 | 本 README 與 manifest；計數見下。 |

## 驗證結果

| 項目 | 結果 |
| --- | --- |
| 驗收單元測試 `tests.test_cpu_test_channel_acceptance` | 29 項，全部通過。服務序列以真實簽章、真實 ZIP 與真實 `ComponentManagement` 執行；只有健康探針（`fake_health`）是注入的替身。 |
| workflow 靜態測試 `tests.test_windows_cpu_test_catalog_workflow` | 36 項（原 30 + 本階段新增的 `InAppAcceptanceStepTest` 6 項），全部通過。 |
| 相關模組合計 | `tests.test_windows_cpu_test_catalog_workflow`（36）、`test_make_cpu_test_build_records`（42）、`test_cpu_test_channel_rehearsal`（13）、`test_cpu_test_channel_acceptance`（29）共 120 項通過。 |
| 混合完整回歸 `python scripts/run_mixed_regression.py --expected-count 1352` | run 1352、passed 1351、failures 0、errors 0、skipped 0、expected failures 1，`accepted: true`。 |
| 逐模組隔離回歸 `python scripts/check_isolated_tests.py --expected-count 1352` | 75 個模組、run 1352、passed 1351、expected failures 1，所有子程序退出碼為 0，`accepted: true`。 |
| 環境 | 本機 Python 3.12（scratchpad venv），`QT_QPA_PLATFORM=offscreen`，`PYTHONPATH=src:tests`。本機沒有 `ssh-keygen`（見限制）。 |

### 突變測試（每次只改一處，跑相關測試，還原後核對 SHA-256）

| 突變 | 結果 |
| --- | --- |
| M1 拿掉「內建政策拒絕他鑰目錄」的步驟 | 測試失敗（3 項：兩個 refusal 測試、完整序列測試）。 |
| M2 拿掉「不配對 ZIP 拒絕」的步驟 | 測試失敗（2 項）。 |
| M3 把私鑰 secret 引進 build job 的驗收步驟 | 測試失敗（3 項：兩個 secret 檢查與驗收步驟的 secret 檢查）。 |
| M4 改一個位元組後的健康失敗檢查永遠記為通過 | 測試失敗（1 項：`test_harness_fails_when_a_tampered_file_still_passes_health`）。第一版突變的測試沒抓到，已新增上述測試並重跑通過。 |
| M5 拒絕判定不再檢查錯誤類別 | 測試失敗（1 項）。 |

五項突變都已還原，原檔 SHA-256 與突變前一致。

## 未執行與未驗證（hosted 或實機才能證明）

- **hosted Windows 上的 `In-app acceptance` 步驟**：未執行。
- **真實 CPU worker 的健康檢查**：Linux 測試以 `fake_health` 替身注入，真正的 `CPUWorkerBinding.health` 只能在 Windows 跑。
- **凍結端拒絕臨時目錄**：未執行。返回碼與無輸出檔的判定已在假執行器上測過，凍結程式真正拒絕的原因（錯誤訊息）未逐字判斷，報告只記錄返回碼與是否有輸出。
- **`ssh-keygen` 在 windows-2022 的可用性**：本機沒有 `ssh-keygen`，單元測試改用 cryptography 產生同格式的 OpenSSH PEM 金鑰（注入 `key_generator`）。正式路徑仍呼叫 `ssh-keygen`，這條路徑未在本機執行。
- **Qt 對話框**：只驗服務層，GUI 呼叫路徑未驗。
- **真實簽章目錄被接受**：本階段不會發生（PR 與 build job 無私鑰）；留給 B3-7b3 從 main 實跑。
- **workflow 語法**：只做 YAML 解析與靜態規則，`actionlint` 未執行。
- **GitHub 行為**：`environment` 審核、artifact 上傳與下載，本階段都未觸發。

## 限制與邊界

- 驗收只能證明「控制端的服務序列與反例」與「凍結端拒絕臨時目錄」。它不證明真實簽章目錄被接受、真實 worker 在 Windows 通過（待 CI），也不證明 Qt 介面。
- 工作目錄 `out/cpu-test-acceptance` 位於 `out/` 之下，但不在上傳白名單內；臨時私鑰在簽署後立即刪除。
- `--frozen-expect converted` 的分支沒有真實輸入可以跑，只有假執行器測試。B3-7b3 使用前需要重新檢視。
- 報告的 `not_covered` 清單列出上述邊界，B3-7b3 應以它為起點。
