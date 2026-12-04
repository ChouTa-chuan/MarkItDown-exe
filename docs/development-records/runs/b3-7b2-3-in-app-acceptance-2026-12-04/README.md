# B3-7b2-3 CPU 測試通道：應用程式內驗收（服務層）

日期：2026-12-04（台北）。接續 [B3-7b2-2 workflow 證據](../b3-7b2-workflow-2026-12-04/README.md)，該證據列為「未做」的應用程式內驗收在本階段補上。基底 `origin/main` b4a6cf3，分支 `claude/b3-7b2-3-impl`。實作提交 `7708b1e`；reviewer 查驗後的修正提交 `2eb7131`（manifest 的 `tested_source`，以下數字皆為 `2eb7131` 實跑）。本證據提交只記錄結果。

**hosted Windows 未執行。** 本階段在雲端 Linux 完成，沒有觸發任何 workflow，沒有推送、沒有開 PR，沒有碰私鑰或 secret，沒有建立 Release 或 tag。

## reviewer 查驗發現與修正（提交 `2eb7131`）

**發現：凍結端檢查空轉。** 原凍結端輸入是 `worker-health.png`。受管 CPU OCR 只走「`.pdf` 且 `precise`」路徑（`conversion.py`），PNG 在 planning 階段就被 `UnsupportedFormat` 拒絕，返回碼 1 且無輸出檔。這剛好滿足原判定「返回碼非零且無輸出檔」，因此不論目錄、金鑰、元件是否正確都會通過；`--frozen-expect converted` 則永遠不可能成功。實測確認 PNG 輸出為 `failed: UnsupportedFormat: 尚未整合 .png 格式。`。

**修正內容：**

1. **凍結端輸入改為 PDF，並指定 `--quality precise`。** 固定樣本由 `make_sample_pdf` 以 Pillow 包成單頁影像 PDF（無文字層，必須 OCR）。實測此 PDF 進入受管 OCR（`第 1/1 頁：OCR` 後回報 `ManagedOCRUnavailable`），不再是 UnsupportedFormat。
   - **偏離 reviewer 建議：不用 reportlab。** 查 `packaging/profiles/base-windows-build.txt`，`out/base-venv` 只有 pillow、pypdfium2、pdfminer 等，沒有 reportlab。reviewer 寫的「base-venv 已有 reportlab」與實際不符。Pillow 已是 base 建置依賴，因此改用它。
2. **拒絕判定比對實際訊息。** `rejected` 必須同時滿足：返回碼非零、無輸出檔、輸出含信任拒絕訊息，且不含無關失敗。
   - 實測：凍結替身以內建測試政策讀取錯鑰的臨時目錄，輸出為 `failed: CatalogError: 已保存的測試目錄損毀，…`（`management._saved_status` 對非效期類的 CatalogError 一律歸為 `corrupt`）。**偏離 reviewer 預期：** 實際訊息是 `CORRUPT_MESSAGE`，不是「目錄簽章金鑰未受信任」。此句同時涵蓋其他驗證失敗，無法區分錯鑰與竄改；錯鑰的特定性由控制端 `builtin_policy_refuses_one_time_catalog` 步驟保證。
   - 無關失敗清單（實測訊息）：`UnsupportedFormat`、`ModuleNotFoundError`／`ImportError`／`FileNotFoundError`／`Traceback`、`尚無受信任選配來源`（沒有來源）、`請先匯入受信任簽章目錄，或明確更新目錄。`（沒有任何受管目錄）。
   - 自我對照：沒有目錄時的 refusal marker 為 `None`，錯鑰時為 `CORRUPT_MESSAGE`，兩者不同（真實子程序測試鎖定）。
3. **不配對 ZIP 的允許類別。** `record_failure` 只接受 CatalogError 家族與 `IntegrityError`（實測不配對 ZIP 與健康失敗的類別都是 `IntegrityError`）。其他類別（例如 `FileNotFoundError`）不算。`record_refusal` 失敗時也記下類別名稱。
4. **測試（`tests/test_cpu_test_channel_acceptance.py`，47 項，原 29 項）。** 新增兩類真實執行的測試，不依賴假執行器：
   - **純 CLI 子程序**：以 `python -m desktop_app.cli <PDF> out.md --quality precise --ocr-backend managed_cpu --reserve-mib 0` 執行，斷言不含 `UnsupportedFormat`，並回報實測的 `ManagedOCRUnavailable: 尚無受信任選配來源`（缺受管元件、沒有來源的情況）。PNG 作為對照組仍是 `UnsupportedFormat`。
   - **凍結端替身**（`frozen-stub`：shell 包裝加 Python，來源換成內建測試政策，等同 cpu-test 凍結建置的來源選擇）：沒有目錄時不算拒絕；錯鑰時得到 `CORRUPT_MESSAGE` 並使整條 `run_acceptance` 通過。CI 的 frozen exe 是 cpu-test 建置（workflow 設 `MARKITDOWN_BASE_CHANNEL=cpu-test`），因此替身的來源選擇與 CI 相同。
   - **真實的另一種錯誤**（不 patch `error_class`）：目錄已匯入後 ZIP 缺失得到 `FileNotFoundError`，不算不配對；目錄檔不存在得到 `FileNotFoundError`，不算信任拒絕；空目錄得到 `CatalogError`，仍算拒絕（對照）。
   - 健康失敗類別鎖定為 `IntegrityError`（記入報告）。
   - 注意：沒有目錄時的 `CatalogError: 請先匯入…` 不在 `record_failure` 的反例中單獨測試，因為控制端在不配對步驟前已用前置步驟保證目錄已匯入。
5. **計數。** `EXPECTED_TESTS` 1352 → 1370（實跑）。新增 18 項 = 本模組 29 → 47。

## 做了什麼

| 檔案 | 內容 |
| --- | --- |
| `scripts/cpu_test_channel_acceptance.py`（新） | 非凍結控制端的應用程式內驗收。以一次性金鑰簽出目錄（重用 `cpu_test_channel_rehearsal` 的簽署與臨時政策），用臨時政策經 `ComponentManagement.run` 依序做 `catalog_file`、`offline`、`health`；之後做反例與凍結端檢查，最後 `remove`。報告只含公開資料。 |
| `.github/workflows/windows-cpu-test-catalog.yml` | `build_and_verify` 新增步驟 `In-app acceptance with a one-time key (no secret)`，PR 與 `workflow_dispatch` 都執行，不引用 secret 與 environment。報告 `cpu-test-acceptance-report.json` 加入 build 與 sign 的 `--allow` 白名單與上傳路徑。工作目錄 `out/cpu-test-acceptance` 不上傳。 |
| `scripts/make_cpu_test_build_records.py` | `BUILD_ARTIFACT_FILES` 加入 `cpu-test-acceptance-report.json`（單一常數，測試核對 workflow 與常數一致）。 |
| `tests/test_cpu_test_channel_acceptance.py`（新，47 項） | 驗收腳本的 Linux 單元測試（含真實子程序），見下節。 |
| `tests/test_windows_cpu_test_catalog_workflow.py` | 新增 `InAppAcceptanceStepTest` 6 項：無條件執行、不引用 secret、凍結端參數與工作目錄、位於演練之後與 artifact 檢查之前、報告白名單化且唯一新增上傳、工作目錄與凍結執行檔不上傳。 |
| `.github/workflows/linux-regression.yml` | `EXPECTED_TESTS` 1317 → 1352（實作）→ 1370（修正，實跑）。 |

### 服務序列（Linux 單元測試與 hosted 步驟共用同一段程式）

1. 內建公鑰指紋與原始碼常數一致（`builtin_fingerprint_matches_source`）。
2. 一次性金鑰簽署（`sign_with_one_time_key`）；簽署後私鑰檔立即刪除。
3. 臨時政策：`catalog_file_import`、`offline_zip_install`、`health_after_install`。
4. 反例（在同一驗收中執行）：
   - 改一個位元組：`health_fails_after_one_byte_change`（必須 failed），還原後 `health_after_restore`（必須 completed）。
   - 他鑰目錄以內建測試政策匯入：`builtin_policy_refuses_one_time_catalog`（必須 failed，且錯誤類別屬於 CatalogError 家族）。
   - 不配對 ZIP：成員與內容相同、只改封存註解，因此位元組與雜湊不同；`unpaired_zip_bytes_differ_from_catalog` 以資料層確認不配對，`unpaired_zip_refused` 離線匯入必須 failed。反例只在目錄匯入成功後才計入。
5. 凍結端（只在 Windows，需 `--frozen-exe`）：`frozen_cli_rejected`。寫入 `settings.json`（`managed_cpu`、`ocr.onnx.cpu` 偏好指向 `onnx-cpu-ocr` 1.0.1），以凍結 Core 基本包 `--cli` 轉換固定樣本 PDF（`--quality precise`），受管資料根與控制端相同。判定：返回碼非零、無輸出檔，且輸出含 `CORRUPT_MESSAGE`、不含無關失敗（見上節）。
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
| 驗收單元測試 `tests.test_cpu_test_channel_acceptance` | 47 項，全部通過。服務序列以真實簽章、真實 ZIP 與真實 `ComponentManagement` 執行；只有健康探針（`fake_health`）是注入的替身。凍結端另以真實子程序的替身測試。 |
| workflow 靜態測試 `tests.test_windows_cpu_test_catalog_workflow` | 36 項（原 30 + 本階段新增的 `InAppAcceptanceStepTest` 6 項），全部通過。 |
| 相關模組合計 | `tests.test_windows_cpu_test_catalog_workflow`（36）、`test_make_cpu_test_build_records`（42）、`test_cpu_test_channel_rehearsal`（13）、`test_cpu_test_channel_acceptance`（47）共 138 項通過。 |
| 混合完整回歸 `python scripts/run_mixed_regression.py --expected-count 1370` | run 1370、passed 1369、failures 0、errors 0、skipped 0、expected failures 1，`accepted: true`。 |
| 逐模組隔離回歸 `python scripts/check_isolated_tests.py --expected-count 1370` | 75 個模組、run 1370、passed 1369、expected failures 1，所有子程序退出碼為 0，`accepted: true`。 |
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

### 修正版突變（提交 `2eb7131`，每次只改一處，跑 `tests.test_cpu_test_channel_acceptance`，還原後與備份逐位元組比對）

| 突變 | 結果 |
| --- | --- |
| N1 `frozen_check` 改回 PNG 輸入 | 失敗 3 項（PDF 參數測試、converted 命令測試、真實錯鑰子程序測試）。 |
| N2 `rejected` 不查拒絕訊息 | 失敗 7 項。 |
| N3 `record_failure` 放寬為任何失敗 | 失敗 2 項（允許類別測試、真實 ZIP 缺失測試）。 |
| N4 拿掉 `--quality precise` | 錯誤 2 項（PDF 參數測試、converted 命令測試）。 |
| N5 `refusal_marker` 不排除無關失敗 | 失敗 2 項。 |
| N6 信任標記加入「請先匯入受信任簽章目錄」 | **第一輪未被抓到**：該訊息同時在無關清單中，行為等價（看似突變、實為等價突變）。已新增 `test_trust_markers_hold_only_the_verification_failure_message` 鎖定標記內容，重跑後失敗 1 項。 |

六項突變都已還原。

## 未執行與未驗證（hosted 或實機才能證明）

- **hosted Windows 上的 `In-app acceptance` 步驟**：未執行。
- **真實 CPU worker 的健康檢查**：Linux 測試以 `fake_health` 替身注入，真正的 `CPUWorkerBinding.health` 只能在 Windows 跑。
- **凍結端（真正的 exe）**：未執行。Linux 只以 `frozen-stub` 替身驗證 CLI 的真實輸出與判定邏輯，不等同於 `MarkItDownBaseCore.exe`。PDF 在 Windows 上由 Pillow 產生、以及 hosted 的 PyInstaller 凍結包的輸出，都還要在 CI 確認。
- **`CORRUPT_MESSAGE` 的使用範圍**：它是驗證失敗的統一訊息，凍結端無法單獨證明「錯鑰」而非「竄改」，只能證明「驗證被拒」。錯鑰的特定性由控制端 `builtin_policy_refuses_one_time_catalog` 保證。
- **`ssh-keygen` 在 windows-2022 的可用性**：本機沒有 `ssh-keygen`，單元測試改用 cryptography 產生同格式的 OpenSSH PEM 金鑰（注入 `key_generator`）。正式路徑仍呼叫 `ssh-keygen`，這條路徑未在本機執行。
- **Qt 對話框**：只驗服務層，GUI 呼叫路徑未驗。
- **真實簽章目錄被接受**：本階段不會發生（PR 與 build job 無私鑰）；留給 B3-7b3 從 main 實跑。
- **workflow 語法**：只做 YAML 解析與靜態規則，`actionlint` 未執行。
- **GitHub 行為**：`environment` 審核、artifact 上傳與下載，本階段都未觸發。

## 限制與邊界

- 驗收只能證明「控制端的服務序列與反例」與「凍結端拒絕臨時目錄」。它不證明真實簽章目錄被接受、真實 worker 在 Windows 通過（待 CI），也不證明 Qt 介面。
- 工作目錄 `out/cpu-test-acceptance` 位於 `out/` 之下，但不在上傳白名單內；臨時私鑰在簽署後立即刪除。
- `--frozen-expect converted` 的分支沒有真實簽章目錄可以跑，只有假執行器與 PDF 命令的測試。B3-7b3 使用前需要重新檢視；其 `expected_text` 來自 PNG 樣本的事實檔，對 PDF OCR 的輸出是否一致也需在 B3-7b3 驗證。
- 報告的 `not_covered` 清單列出上述邊界，B3-7b3 應以它為起點。
