# B3-6d5：cryptography OpenSSL 新觀測（hosted Windows）與綁定清單重綁（2026-12-13）

## 做了什麼

1. 取得 hosted 觀測：workflow `cryptography-openssl-evidence.yml`，在 main `256f167` 上執行，run `49082503964`，job `150980480088`，結論成功。觀測結果由 Checks 註解 `cryptography OpenSSL observation` 取得（單行 JSON），經解析確認內容與本機 `scripts/cryptography_notice.py` 的寫檔格式等價後，存為 [windows-observation.json](windows-observation.json)（本機寫檔格式，縮排 2、值逐一相同；注解原文（含尾端換行）sha256 `8cdad119…ff58`，未另存）。
2. 登記表 `packaging/redistribution/obligations.json`：`base-wheels-cryptography` 的觀測證據由 A9b 舊觀測改指本目錄（路徑與 sha256 同步）。
3. 內嵌目錄 `packaging/embedded/base-windows.json`：`openssl` 元件的 `version_source` 同步改指本目錄。嵌入目錄檔案內容因此只改這一行，sha256 由 `b405f1c0…aa99` 變為 `5557f284…3f24`；登記表中引用該目錄的 10 處證據雜湊同步更新。
4. 綁定清單重生：`candidate-binding-manifest.json`（本目錄）由 B3-6d3e 清單逐列重生，只替換 12 列的路徑或 sha256（cryptography 的 native-sha 列、cryptography 與其他 9 個 wheel 的目錄列、`packaging/embedded/base-windows.json` 的 `@catalog` 列）。列數維持 722，規則計數不變（x-tree-blob 624、bundled 22、decision-archive 21、catalog-source 20、candidate-review 14、native-sha 11、review-derived 8、row-hashes 2）。以稽核器的 `enumerate_evidence` 核對，證據列集合與清單完全相同。
5. 測試 `tests/test_candidate_binding_audit.py`：`test_x_manifest_known_blockers_are_explicit` 改指本目錄清單，已知失敗清單由 4 列減為 3 列（cryptography 列已通過）。測試數不變。

## 結果

- 綁定稽核 `--git`（本機 X′ 物件存在）：通過 723／失敗 3／未執行 2（前版 722／4／2）。`accepted` 仍為 false，原因是剩餘 3 個已知失敗。
- 剩餘失敗（與規則無關，未放寬）：
  - `base-qt` 與 `packaging/qt/6.12.0/thirdparty/catalog.json` 自身（catalog-source）：目錄沒有來源審閱鍵，K2 禁止新增欄位。
  - `packaging/microsoft/cpu-windows.json` 的 `redist_probe`（native-sha）：hosted 流程只產生 base 14 檔探測，沒有 cpu 專用探測。
- 未執行 2 列為開放條目 `base-clean-machine-manual`、`cpu-clean-machine-manual`，沒有證據可綁。
- 登記表 gates（`scripts/redistribution_gates.py --source-review …/b3-6d3-xp-review-2026-12-12/{base,cpu}-source-review.json`）：兩個 profile 退出碼 0，旗標皆 `(runtime_sbom_complete F, runtime_sbom_disclosed T, redistribution_approved T, release_ready F)`。
- `scripts/known_gaps.py --check`（兩個 profile）：與目錄推導一致。揭露檔 `known-gaps.json` sha256 不變（`db18f348…b144`）。

## 檔案雜湊（舊 → 新）

| 項目 | 舊 | 新 |
| --- | --- | --- |
| cryptography 觀測（登記表 `base-wheels-cryptography` 證據） | a9b `windows-observation.json` `2aba9e5d…9a34ed` | 本目錄 `windows-observation.json` `d4b92e19…483060` |
| `packaging/embedded/base-windows.json` | `b405f1c0…aa99` | `5557f284…3f24` |
| 綁定清單 | B3-6d3e `candidate-binding-manifest.json`（722 列，98／4／626） | 本目錄（722 列，非 git 99／3／626；`--git` 723／3／2） |

觀測內容：`cryptography` 50.0.2、OpenSSL 4.0.3（`version_number` 1073741872）、`_rust.pyd` 的 `binary_path` 為 `cryptography/hazmat/bindings/_rust.pyd`、`binary_sha256` `1d4332a4…7156`，與 A6 候選原生檔與舊觀測相同。

## 消費者與舊證據

新觀測格式與 A9b 相容（同一 `check`、`schema_version`、`observed`、`profile_sha256`、`notice_sha256` 欄位），新增 `binary_path`（PR 123 的規則要求）。讀取者：
- `scripts/embedded_components.py`：`check_crypto_observation` 核對版本、`_rust.pyd` sha 與 profile 雜湊。
- `scripts/candidate_binding_audit.py`：`observed_hashes` 以 `binary_path` 為鍵，`native-sha` 規則對 A6 原生檔。
- `scripts/cryptography_notice.py`：`validate_observation` 驗證 `binary_path` 是候選路徑。

舊觀測 `docs/development-records/runs/a9b-openssl-2026-11-18/windows-observation.json` 原地保留，未改內容。仍有一個測試（`test_legacy_observation_keeps_basename_key_and_does_not_match_candidate_row`）以它證明舊格式只記檔名、不能對上候選列。B3-6d3e 清單與其他歷史清單也原地保留。

## 限制

- hosted 觀測不是實體使用者機器驗收，也不代表再散布清除；`redistribution_approved` 在觀測檔中為 false，此欄位不是 gates 的依據。
- 觀測 artifact `cryptography-openssl-evidence-reports`（id `16662477878`，digest `sha256:e7a244c6…c12b`）**7 天後到期（2026-12-20）**。本目錄保存的是觀測 JSON 本身，不是 artifact 全部內容；artifact 不在 repo 內。
- `packaging/embedded/base-windows.json` 有一行內容變更（`version_source`），它不屬於 X′ 的 git 樹內容。綁定稽核的 `catalog-source` 規則只檢查目錄的 `source_commit` 與審閱指紋，不核對 git blob，因此稽核未擋；這是規劃者需要確認的地方（是否視為需要重新固定候選）。
- 本次沒有重跑 X′ 的 hosted workflow、沒有改 `src/`、`vendor/`、隨包檔、spec 或鎖檔。
- 未解的 `rust-dependencies`（Rust 相依）仍為 unknown、`cryptography/rust-dependencies` 仍在接受缺口清單。
- 未觸發 hosted workflow，未推送，未建立 Release、tag 或上傳任何安裝包或模型。

## 來源

- hosted 觀測：run `49082503964`（workflow `cryptography-openssl-evidence.yml`，main `256f167c6b31c78de1017aacbbe2fa2d25e267bb`，job `150980480088`）。
- 前次觀測（A9b）：[a9b-openssl-2026-11-18](../a9b-openssl-2026-11-18/README.md)。
- 前次綁定重綁：[b3-6d3e-rebind-2026-12-12](../b3-6d3e-rebind-2026-12-12/README.md)。
- 欄位與規則：PR 123（B3-9b2c，`binary_path` 與 `observed_hashes` 的鍵）。
