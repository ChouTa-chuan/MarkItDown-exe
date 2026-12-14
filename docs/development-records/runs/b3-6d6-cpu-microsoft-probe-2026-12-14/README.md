# B3-6d6：cpu 專用 Microsoft 執行期探測（hosted Windows）接進證據與登記表（2026-12-14）

## 做了什麼

1. 取得 hosted 觀測：workflow `microsoft-runtime-evidence.yml`，在 main `6ce8493`（PR 127，B3-6d6a 接線）上以 `workflow_dispatch` 執行，run `49193899373`，job `CPU locked wheel observation`（`151335225576`），結論成功。cpu 專用探測由 Checks 註解 `microsoft-runtime-part`（1 片，分片 sha256 `4ed89f8d…0ba5`）輸出，以 `microsoft_runtime.decode_parts` 還原。
2. 還原後的探測存為 [cpu-microsoft-probe.json](cpu-microsoft-probe.json)，格式與 `microsoft_runtime.py` 的既有慣例相同：`canonical()` 序列化（鍵排序、無縮排、UTF-8）加一個結尾換行，與 [b3-6d3-xp-observations-2026-12-12/microsoft-probe.json](../b3-6d3-xp-observations-2026-12-12/microsoft-probe.json) 同格式。還原後的 canonical 內容雜湊等於分片記載的 `4ed89f8d…0ba5`，`validate_probe` 通過，`decode_parts(encoded_parts(·))` 往返一致。
3. 登記表 `packaging/microsoft/cpu-windows.json` 的 `redist_probe` 由 base 探測改指本目錄：path 與 sha256 更新（舊 `d019556541…5cd38` → 新 `ff1d7872…4456`）。`files` 六個檔的 sha256、bytes、origin、distributions、identity、renamed、official_name、official_sha256、matches_official 與新探測逐項相同，未改動。
4. `packaging/redistribution/obligations.json` 的 `cpu-microsoft` 條目引用 `packaging/microsoft/cpu-windows.json` 的證據 sha 同步更新（舊 `87041680…2ed19`，新 `18131494…cc18`）。
5. `scripts/cpu_native_observation.py` 的 `MS_REFERENCE` 常數由 base 探測改指本目錄（見「限制」第 1 點）。`check_microsoft` 以它做 `check_pin` 與官方 Redist 參考值比對；不改會使 gates 的 cpu 結果失敗。
6. 綁定清單 [candidate-binding-manifest.json](candidate-binding-manifest.json)：由 B3-6d5 清單逐列重生，只替換三列（`cpu-microsoft` 的 `/evidence/0`、`packaging/microsoft/cpu-windows.json` 的 `/@catalog`、`/redist_probe`），列數維持 722。
7. 測試 `tests/test_candidate_binding_audit.py` 的 `test_x_manifest_known_blockers_are_explicit` 改指本目錄清單；已知失敗由 3 列減為 2 列（cpu redist_probe 已通過）。測試數不變。

## 結果

- 綁定稽核 `--git`（本機 X′ 物件存在）：通過 724／失敗 2／未執行 2（前版 723／3／2）。剩餘 2 列都是 `packaging/qt/6.12.0/thirdparty/catalog.json` 的 catalog-source（`base-qt` 的 `/evidence/0` 與目錄自身的 `/@catalog`），依 K2 例外維持已知失敗。
- 不加 `--git`：通過 100／失敗 2／跳過 626。`accepted` 仍為 false。
- 登記表 gates（`scripts/redistribution_gates.py --source-review …/b3-6d3-xp-review-2026-12-12/{base,cpu}-source-review.json`）：兩個 profile 退出碼 0，旗標皆 `(runtime_sbom_complete F, runtime_sbom_disclosed T, redistribution_approved T, release_ready F)`。
- `scripts/known_gaps.py --check`（兩個 profile）：與目錄推導一致；`src/desktop_app/data/licenses/known-gaps.json` sha256 仍為 `db18f348…b144`，未變。

## 檔案雜湊（舊 → 新）

| 項目 | 舊 | 新 |
| --- | --- | --- |
| `packaging/microsoft/cpu-windows.json` | `87041680…2ed19` | `18131494…cc18` |
| cpu `redist_probe` 指向的探測 | `b3-6d3…/microsoft-probe.json` `d0195565…5cd38` | 本目錄 `cpu-microsoft-probe.json` `ff1d7872…4456` |
| 綁定清單 | B3-6d5（722 列，`--git` 723／3／2） | 本目錄（722 列，`--git` 724／2／2） |

## 限制

- **探測來源與審閱基準不同**：探測在 main `6ce8493` 上執行（`selection.source_commit`），但 `basis` 是 X′ 的 cpu 審閱（`69d3a7c4…`，`cpu-source-review.json` sha `7358c96d…`）。這與 base 探測（來源 `a4c6361b`、基準 X′）的做法相同，不影響 `check_catalog`／`check_microsoft` 的基準比對（兩者都以 `basis` 為準），但表示探測的程式碼來源不是 X′ 本身。
- **artifact 7 天到期**：觀測 artifact `cpu-native-observation-reports` 隨 run 保存 7 天，依建立日推算約 **2026-12-21** 到期；精確到期時間本次未查證。本目錄保存的是還原後的探測 JSON，不是 artifact 全部內容，artifact 不在 repo 內。
- **命名與 pin 的例外**：`MS_REFERENCE` 常數是本次唯一超出任務清單的程式碼變更（`scripts/cpu_native_observation.py` 一行）。它不屬於稽核器、`src/`、`vendor/` 或隨包檔。若規劃者不接受，須改為另立 pin 或回退，gates 會失敗。
- **hosted 觀測不是實體使用者機器驗收**，也不代表再散布清除。`redistribution_approved` 仍是登記表條目的決定；探測中的 `redistribution_approved`、`release_ready` 皆為 false，不是 gates 的依據。
- 探測 `installed_terms.documents` 為空：建置機上未找到 VS2022 授權條款，此為觀測事實，不是缺漏的補充。
- `packaging/microsoft` 不進安裝包：安裝包相關的 `spec`、`.iss` 與 prepare 腳本未引用該路徑（以 `grep` 核對）；只有稽核、gates、cpu 觀測腳本與 hosted workflow 的路徑過濾會讀取它。
- 未解的 Qt 目錄 catalog-source 兩列仍為已知失敗，需要規劃者決定 K2 的處理方式。
- 本次沒有觸發 hosted workflow，沒有改 `src/`、`vendor/`、隨包檔、稽核器、spec、.iss 或鎖檔，未推送，未建立 Release、tag 或上傳任何安裝包或模型。

## 來源

- hosted 探測：run `49193899373`（workflow `microsoft-runtime-evidence.yml`，main `6ce8493e809c88d7ec1eb0a7cb2af4c0e2bb85c0`，job `151335225576`）。
- 接線：PR 127（B3-6d6a，commit `2a2ff56`）。
- 前次綁定：[b3-6d5-cryptography-observation-2026-12-13](../b3-6d5-cryptography-observation-2026-12-13/README.md)。
- 審閱基準：[b3-6d3-xp-review-2026-12-12](../b3-6d3-xp-review-2026-12-12/README.md)（cpu `cpu-source-review.json`）。
- base 探測格式比較：[b3-6d3-xp-observations-2026-12-12](../b3-6d3-xp-observations-2026-12-12/README.md)。
