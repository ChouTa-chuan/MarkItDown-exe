# F7c 重綁到固定候選 Y（f411afa，2026-12-22）

## 做了什麼
把登記表、隨包目錄、12f 建置與報告常數、known-gaps 與 workflow 的綁定，從舊候選 X′（69d3a7c4）改指固定候選 Y（`f411afaa50c3d5358b28c6ff6e5017cbd524e118`）。流程與 B3-6d3e（[b3-6d3e-rebind-2026-12-12](../b3-6d3e-rebind-2026-12-12/README.md)）相同，依據為：

- 來源審閱：[f7a-y-review-2026-12-21](../f7a-y-review-2026-12-21/README.md)（base `28629a5d…`、cpu `6b62eeda…`）。
- hosted 觀測與保存 provenance：[f7b-y-observations-2026-12-22](../f7b-y-observations-2026-12-22/README.md)（cpu 專用微軟探測、內嵌執行期、cpu 原生觀測、cpu 建置工具稽核；保存 run `50987319350`）。
- 本目錄的 9 個 JSON 由 X′ 重綁檔逐項改寫而成；`repo-notice-sources.json` 由 `scripts/cpu_build_tools_audit.py --repo-copies` 重新產生（44 檔，全部與 X′ 相同）；`legacy-evidence-rebind.json` 的 71 對逐一以 Y 的 cpu 審閱重算，零不符。

登記表與目錄的改動只限 `source_commit`、證據路徑與雜湊（見 [manifest.json](manifest.json) 的來源）。義務的 `status`、`gates`、`accepted_gaps`、`requires_user_decision` 皆未改。

## 本目錄的檔案
- `origin-known-review.json`：base 逐列來源對照，30 列。3 列雜湊依 Y 審閱更新：`_internal/base_library.zip`、`desktop_app/data/licenses/native/manifest.json`、`native/python-modules.json`。
- `evidence-assessment.json`：base 證據評估。`base_library.zip` 整檔 sha 改為 Y 值 `078cd163…`；pure modules 由 1558 變為 1564，指紋 `df7d2048…`；application 模組 51→57。
- `current-models.json`：目前模型；固定候選改為 Y，cpu 驗證 run `50716603500`（原為 X′ 的 `49018965626`）。
- `cpu-origin-known-table.json`：cpu 機械對照表（28 列）。欄位名 `x_sha256` 沿用舊命名，值為 Y。相對 A13b 改變的列 4 列。
- `cpu-origin-known-review.json`：cpu origin-known 逐列對照，28 列；3 列雜湊依 Y 審閱更新（`base_library.zip`、`worker-assets/native/manifest.json`、`worker-assets/native/python-modules.json`）。
- `cpu-archives-evidence-assessment.json`：cpu 歸檔證據。pure modules 563→564，應用程式模組 13→14（新增 `desktop_app.process_flags`）；14 個應用程式模組的雜湊已逐一對 Y 的 git 樹以 `git show` 重算，全部相符。
- `legacy-evidence-rebind.json`：舊證據 71 對 (path, sha256)，逐一對回 Y 的 cpu 審閱，`unmatched` 為 0。
- `repo-notice-sources.json`：cpu 隨包 notice 來源（44 檔），見上。
- `candidate-binding-manifest.json`：綁定清單，722 列，由 B3-6d6 清單依 `(profile, owner, location)` 逐列重生；規則與 `x-tree-blob` 的 Git blob 不變（624 列；X′ 與 Y 之間這些檔案的 blob 相同，已核對）。

## 驗收結果
1. 來源 gates（`scripts/redistribution_gates.py --source-review …/f7a-y-review-2026-12-21/{base,cpu}-source-review.json`）：base 與 cpu 退出碼皆為 0，旗標皆為 `runtime_sbom_complete` F、`runtime_sbom_disclosed` T、`redistribution_approved` T、`release_ready` F（與 X′ 相同）。base 的 `runtime_sbom_complete` 阻擋 10 條目、cpu 阻擋 2 條目，皆為既有義務。
2. `scripts/known_gaps.py --check`（base 與 cpu 兩個 profile）：皆輸出「known-gaps 與目錄推導一致」。`src/desktop_app/data/licenses/known-gaps.json` 的 sha256 仍為 `db18f348…b144`，`known-gaps.md` 仍為 `f3fa88d4…4343`，未改動。
3. 綁定稽核：
   - 不加 `--git`：通過 100、失敗 2、跳過 626，`accepted` 為 false。
   - 加 `--git`（本機有 Y 物件）：通過 724、失敗 2、未執行 2。
   - 兩次失敗的列相同，都是 `packaging/qt/6.12.0/thirdparty/catalog.json` 的 catalog-source（`base-qt` 的 `/evidence/0` 與目錄自身的 `/@catalog`），屬 K2 已知缺口，未放寬。cpu 專用 Microsoft 探測（`cpu-microsoft-probe.json`）的 redist_probe 列已通過，已不再是已知缺口。
4. 測試：測試總數未變（`EXPECTED_TESTS` 不需改）。`tests/test_candidate_binding_audit.py` 的已知失敗清單維持 2 列（未新增、未放寬）。

## 尚未處理與限制
- **沒有 Y 的 base_library.zip 成員列舉**：整檔 sha 由 X′ 的 `f4991d52…` 變為 Y 的 `078cd163…`（cpu 為 `95b3a73a…`），成員數 155 與 pure modules 指紋由 Y 的審閱給出；成員清單沿用 X 的比對結果，成因未查證。
- **`markitdown-desktop` 的 metadata sha256（`4ebc13ea…`）未重算**：它不是審閱清單中的路徑，無法由 Y 審閱直接核對；沿用 X′ 值，請規劃者判斷是否需要另行核對。自有授權通知與 LICENSE（`93953f88…`）已通過審閱清單核對。
- **supporting_evidence 維持歷史 pin**：列出的腳本（`scripts/python_archive_inventory.py` 等）仍記 X 的提交 `4807d0c8` 或 `b17d51bc`，是各證據當時的內容，未改寫。
- **本目錄不是發布**：未建立 Release 或 tag，未上傳 Setup、worker 或模型，未簽署，`release_ready` 仍為 false。
- 審閱與觀測仍是 CI 註解還原與 hosted 觀測，不等於使用者機器的乾淨機驗收。
- 乾淨機驗收（`base-clean-machine-manual`、`cpu-clean-machine-manual`）仍為開放條目，依使用者決定與 F7e 合併。

## 來源
- 登記表與目錄綁定前：X′ 的重綁 [b3-6d3e-rebind-2026-12-12](../b3-6d3e-rebind-2026-12-12/README.md)（歷史，未改）。
- 綁定清單前一版：[b3-6d6-cpu-microsoft-probe-2026-12-14](../b3-6d6-cpu-microsoft-probe-2026-12-14/README.md)（歷史，未改）。
- 本次改指目標：Y（`f411afaa50c3d5358b28c6ff6e5017cbd524e118`），固定分支 `claude/f7a-y-f411afa`。
