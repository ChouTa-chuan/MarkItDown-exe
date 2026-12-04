# B3-7b2-2 CPU 測試通道：建置紀錄產生、簽署 workflow 與演練

日期：2026-12-04（台北）。接續 [B3-7b2 簽署端證據](../b3-7b2-signing-2026-12-03/README.md) 與 [B3-7 設計](../b3-7-cpu-channel-design-2026-11-24/README.md) 的「CI 建置與簽署隔離」「驗收與交付拆分」兩節。基底提交 `718925c`（origin/main，之後已合併至 5ea5816），分支 `claude/b3-7b2-workflow`。數字見同目錄的 [manifest.json](manifest.json) 與 `docs/progress.json`。

**hosted Windows 未執行。** 本階段在雲端 Linux 開發環境完成，沒有觸發任何 workflow，沒有推送、沒有開 PR，也沒有碰真實私鑰或 secret。workflow 的結構只用 YAML 解析與靜態規則檢查；`actionlint` 在本機不存在，未執行。

## 做了什麼

| 檔案 | 內容 |
| --- | --- |
| `.github/workflows/windows-cpu-test-catalog.yml`（新增） | 兩個 job，**沒有 `needs`**。`build_and_verify`（windows-2022，無 secret）：建 Core 測試版基本包（`MARKITDOWN_BASE_CHANNEL=cpu-test`，`prepare_base_assets.py` 不帶 `--native-assets`，產出 `MarkItDownBaseCore`）與 CPU ZIP，兩者在同一 runner；隔離檢查；寫 build／verify 紀錄並比對；PR 時演練；只上傳白名單 JSON（保留 7 天）。`sign_catalog`（ubuntu-24.04，`environment: cpu-test-signing`，只在 `workflow_dispatch` 且 `refs/heads/main`）：步驟 A 無 secret 安裝 hash 鎖定依賴；等待同一 run 的建置紀錄最多 60 分鐘；下載後再核對；步驟 B 只有這一步注入私鑰 secret，以 `python -I` 呼叫簽署腳本；上傳 `cpu-test-catalog.json` 與摘要（保留 7 天）。兩個 job 皆 `timeout-minutes: 90`。 |
| `scripts/make_cpu_test_build_records.py`（新增） | 只用標準函式庫。`build`：讀 packager 描述（component.json）與 ZIP，核對 SHA-256、長度、逐檔清單、範本識別，寫 build-record.json。`verify`：不讀描述，重新開 ZIP 獨立讀取，寫 verify-record.json。`compare`：綁定欄位逐字相同。`check-artifact`：目錄只含白名單 JSON。`scan-text`：輸出中不得有私鑰標記（只回報檔名）。`worker-scan`：CPU worker 目錄不得含測試政策模組或公鑰形式，重用 `check_test_channel_isolation` 的掃描。解包總量超過範本 `resources.disk_mib`（2048 MiB）即提早失敗（解壓中途就檢查）。紀錄格式與簽署腳本的 `validate_record`／`cross_check` 相容（測試驗證）。 |
| `scripts/cpu_test_channel_rehearsal.py`（新增） | 只在 PR 執行。以 `ssh-keygen` 產生一次性 Ed25519 金鑰（不讀 secret），用同一支簽署腳本簽出目錄（只在本行程的模組物件上把已審閱公鑰換成臨時公鑰），再以臨時政策驗證並核對 ZIP 配對，以內建測試政策確認拒絕他鑰目錄，最後刪除私鑰。報告只含公開資料。 |
| `tests/test_make_cpu_test_build_records.py`（新增，42 項） | 紀錄產生與核對、路徑規則與簽署腳本逐例一致、ZIP 反例（重複、目錄成員、不安全路徑、缺 NOTICE、CRC、成員數、解包上限）、描述與 ZIP 不一致、run 元資料、白名單與私鑰掃描、worker 掃描、端到端：紀錄經簽署腳本簽出，臨時政策接受、內建政策拒絕。 |
| `tests/test_cpu_test_channel_rehearsal.py`（新增，13 項） | 演練完整通過；私鑰不進報告；commit 不符、他鑰、不配對 ZIP 都被偵測；缺 `ssh-keygen` 時明確失敗；假的 `ssh-keygen` 輸出解析；main 刪除私鑰。 |
| `tests/test_windows_cpu_test_catalog_workflow.py`（新增，27 項） | 以 YAML 檢查：job 權限、environment 只在簽署 job、secret 只在簽署步驟的 env、簽署條件含 main 與 workflow_dispatch、PR 觸發的 job 不引用 environment 與 secret、無 `needs`、無寫入權限與發行動作、action 固定主版本、upload 白名單與腳本常數一致、保留 7 天以內、簽署前核對下載的紀錄。 |
| `.github/workflows/linux-regression.yml` | `EXPECTED_TESTS` 1189 → 1271（新增 82 項）。 |
| `docs/component-management.md` | 「目前未發布正式元件目錄」段落改寫：正式包不內建測試通道的公鑰，只有 `cpu-test` 測試版基本包例外，目錄只能由測試簽署流程產生，並指向本證據。 |
| `docs/progress.json`、`docs/progress.html` | 測試數、headline、next、B3-7 說明更新；以 `scripts/build_progress.py` 重建。 |
| `CHANGELOG.md`（更新中） | 一段記錄本階段。 |
| `docs/history-index.md` | 以 `scripts/build_history_index.py` 重建。 |

STATUS.md 未修改（依協調者指示）。

## 合併 main 與 B3-6a 之後的補充（2026-12-04）

- 本分支已合併 `origin/main` 5ea5816（含 PR #71 B3-12 設計與 PR #73 B3-6a）。衝突檔案：`linux-regression.yml`（EXPECTED_TESTS）、`CHANGELOG.md`、`docs/progress.json`；`docs/progress.html` 與 `docs/history-index.md` 不手解，以 `scripts/build_progress.py` 與 `scripts/build_history_index.py` 重建。STATUS.md 無衝突，未手動修改。
- **workflow 新增 v6 模型取得**：`build_and_verify` 在建立 CPU 環境之後、prepare 之前，以 CPU venv 執行 `scripts/fetch_ppocrv6_models.py --output out/ocr-models`；`prepare_worker_assets.py` 改為帶 `--models out/ocr-models`。取得步驟不引用 secret、不用 `actions/cache`，模型與 ZIP 都不上傳 artifact（測試檢查 upload 路徑不含 `ocr-models`、`worker-assets`）。
- **未驗證**：huggingface.co 在本雲端環境回 403，真實檔案的取得與大小、雜湊核對只能由 hosted Windows 證明。本階段只有 fetch 的假 opener 單元測試；workflow 的新步驟沒有實際執行過。
- **測試端的語意衝突**：B3-6a 之後 `package_cpu_worker.package()` 會核對真實 v6 檔。B3-7b2 的 `test_make_cpu_test_build_records.py` 與 `test_cpu_test_channel_rehearsal.py` 以合成 bundle 呼叫真實打包器，合併後共 50 項錯誤。修正方式：這兩處以 `patch.object(packager, 'verify_ocr_bundle', return_value={})` 跳過該核對；OCR 資產核對由 `test_ocr_model_prepare.PackagedOcrBundleTests` 覆蓋，與 `test_candidate_inventory.py` 同一做法。
- **workflow 靜態測試新增 3 項**（共 30 項）：fetch 在 prepare 之前、無 secret、無 `actions/cache`、使用 CPU venv；prepare 呼叫必帶 `--models out/ocr-models`；模型與 worker-assets 不進 artifact。突變驗證：拿掉 `--models` → 失敗 1 項；fetch 步驟移到 prepare 之後 → 失敗 1 項；還原後檔案與突變前相同，測試通過。
- **合併後回歸（實跑）**：`python scripts/run_mixed_regression.py --expected-count 1317`：run 1317、passed 1316、failures 0、errors 0、skipped 0、expected failures 1，`accepted: true`。`python scripts/check_isolated_tests.py --expected-count 1317`：74 個模組、run 1317、passed 1316、所有子程序退出碼為 0，`accepted: true`。計數構成：1189（B3-7b2 基線）+ 82（B3-7b2-2）+ 43（B3-6a）+ 3（本補充）= 1317。
- **仍未驗證**：hosted Windows 上 `build_and_verify` 的 fetch 與 prepare 實際結果；`actionlint` 未執行；workflow 未觸發。

## 協調者決定的參數與本階段的解讀

- **兩個 job 沒有 `needs`**，依設計。sign job 以 `gh api` 輪詢同 run 的 artifact，最多 60 分鐘；建置 job 失敗、或已完成卻沒有 artifact 時立即失敗。
- **build_and_verify 不等待簽章**。設計要求建置 job 等簽章最多 60 分鐘，是為了後續的 hosted 驗收（讀取簽章目錄再匯入）。本階段沒有那個驗收，因此不實作等待。這是與設計的偏差，見「未做的項目」。
- **PR 演練的合成元資料**：簽署腳本要求 `GITHUB_REF=refs/heads/main` 與 `workflow_dispatch`，PR 無法滿足。演練傳入合成值，報告標明 `synthetic_github_metadata: true`。這只演練金鑰、簽章與驗證路徑；真實閘門由 sign job 與 `test_windows_cpu_test_catalog_workflow` 保證。
- **CPU worker 的隔離**用位元組掃描（`worker-scan`），不含主程式與 `build-profile.json` 核對，因為 worker 目錄沒有 profile。
- **不配對 ZIP**：本階段只做資料層的配對（目錄宣告的 SHA-256 與長度 vs 本次 ZIP；改一個位元組後必須不符）。「同一提交再建置一次、用新 ZIP 配舊目錄，在應用程式內被拒」需要應用程式的匯入介面與第二次建置，未做。

## 驗證結果

| 項目 | 結果 |
| --- | --- |
| 新增單元測試 | 紀錄 42 項、演練 13 項、workflow 27 項，共 82 項，全部通過（演練中原本的一項因本機沒有 `ssh-keygen` 而跳過；改寫成不依賴工具的測試，跳過項目為 0） |
| 混合程序完整回歸 | `python scripts/run_mixed_regression.py --expected-count 1271`：run 1271、passed 1270、failures 0、errors 0、skipped 0、expected failures 1，`accepted: true` |
| 逐模組隔離回歸 | `python scripts/check_isolated_tests.py --expected-count 1271 --output <新目錄>`：72 個模組、run 1271、passed 1270、所有子程序退出碼為 0，`accepted: true` |
| 突變測試（每次只改一處，跑相關測試，還原後核對雜湊） | M1：把 secret 注入不該引用的建置 job → 失敗 2 項。M2：簽署 job 拿掉 `refs/heads/main` 條件 → 失敗 1 項。M3：建置 job 的 artifact 白名單加入 ZIP → 失敗 2 項。M4：兩個 job 之間加入 `needs` → 失敗 1 項。M5：紀錄產生程式拿掉 2048 MiB 提早失敗 → 失敗 1 項。五項皆還原，SHA-256 與突變前一致。 |

注意：突變測試的驅動腳本在共用的 scratchpad 中，之後被另一個工作階段覆寫，因此不附在證據中；本表記錄的是當次執行的結果。

## 未執行與未驗證

- **hosted Windows**：`build_and_verify` 與 `sign_catalog` 都未在 GitHub Actions 執行。Core 基本包 PyInstaller 建置、CPU worker 建置、`check_test_channel_isolation.py` 在 Windows 的實際結果、`packaging/base.spec` 在 `cpu-test` 下的收錄、`ssh-keygen.exe` 在 windows-2022 的可用性、Git Bash 下的路徑與 `set -e` 行為，全部未驗證。
- **GitHub 行為**：`gh api` 輪詢 artifact 與 job 狀態、`download-artifact` 在同一 run 的讀取、環境審核與 `refs/heads/main` 的部署分支限制，只在靜態上檢查。
- **workflow 語法**：只做 YAML 解析與本檔的靜態規則；未用 `actionlint`。
- **簽署實機**：真實私鑰與 secret 未觸碰，`cpu-test-signing` 的 environment 行為未實測。

## 未做的項目（設計要求，本階段範圍外）

1. **應用程式內的 hosted 驗收**：Qt 匯入（非凍結的控制端以內建政策匯入簽署目錄）、受管 CPU 安裝、固定樣本 OCR、移除、`--cli` 基本轉換、凍結包內無測試後門。目前 repo 沒有可在 CI 呼叫的目錄匯入或受管安裝 CLI，需要另外設計 harness。
2. **應用程式內的他鑰與不配對拒絕**：本階段只在資料層與內建政策層驗證。
3. **build_and_verify 等待簽章 60 分鐘**與「建置 job 留在原 runner 接收簽章再驗收」的流程。
4. **Core 版 MarkItDownBaseCore 的正式包隔離**（`--channel none` 的對照建置）。本階段只建 `cpu-test` 版；正式包的排除由 B3-12 release gates 處理。
5. **provenance 檢查**：`check_bundle_provenance.py --profile cpu` 未接入 build_and_verify。

## 需要協調者或使用者決定

- 是否接受「build_and_verify 不等待簽章」，或改由下一個子任務（b2-3）補上應用程式內的驗收與等待。
- 是否改用 `needs: build_and_verify` 取代輪詢（設計禁止 `needs`，理由是避免相互等待；目前 build job 不等待，因此 `needs` 的風險已不存在，但這會改變設計文字）。
- 「同一提交再建置一次，用新 ZIP 配舊目錄」的 hosted 驗收是否放入 b2-3。
- PR 演練用合成的 `GITHUB_REF` 與 `workflow_dispatch` 是否可接受（或改為只在 workflow_dispatch 的 main 執行真實簽署，PR 只做結構與資料層檢查）。

## 限制

- 本證據的 `tested_source` 留空：實作提交的 SHA 要等提交後才知道，請協調者在合併前補入 manifest 的 `tested_source`。
- `scripts/make_cpu_test_build_records.py` 的 `build` 只能在 Windows CI 的真實 packager 輸出上執行；Linux 測試用的描述是把 `platforms` 改寫成 `windows` 的同一份 packager 輸出。
- 本地產生的 ZIP 只用於單元測試，不是實際 CPU 元件，沒有上傳、沒有發布。
