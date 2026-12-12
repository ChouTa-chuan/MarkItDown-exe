# B3-6d3e 重綁到 X′（69d3a7c4）

## 做了什麼
把登記表、目錄、證據、常數與綁定清單從舊的固定候選 X（4807d0c8eb8e2b0fe65698f8d5489b12dafbda38）重綁到新的固定候選 X′（69d3a7c4655ebf5bcea5aa8023ff6e4e118023d8）。流程與 B3-9 9g-4／9h 相同。

- 基準審閱：`docs/development-records/runs/b3-6d3-xp-review-2026-12-12/base-source-review.json`（base）與 `cpu-source-review.json`（cpu）。
- 候選清單 `candidate-binding-manifest.json`：722 列，依規則計數為 x-tree-blob 624、bundled 22、decision-archive 21、catalog-source 20、candidate-review 14、native-sha 11、review-derived 8、row-hashes 2，與 B3-11d 相同。
- 稽核結果（不加 `--git`）：通過 98、失敗 4、跳過 626；`accepted` 為 false。失敗的 4 列都是已知缺口，見 `tests/test_candidate_binding_audit.py` 的 `test_x_manifest_known_blockers_are_explicit`：
  1. base-wheels-cryptography：a9b 舊觀測的 native-sha（本次沒有 cryptography 觀測）。
  2. base-qt：`packaging/qt/6.12.0/thirdparty/catalog.json` 的 catalog-source（沒有來源審閱鍵，K2 禁止新增）。
  3. `packaging/qt/.../catalog.json` 自身（/@catalog）的 catalog-source，同上。
  4. `packaging/microsoft/cpu-windows.json` 的 redist_probe 指向 base 探測（cpu 探測未產生）。
- 登記表 `packaging/redistribution/obligations.json` 的 source_commit 與證據路徑已改指新目錄；`redistribution_gates.py` 對 X′ 的 base 與 cpu 結果皆 rc 0、旗標 (F,T,T,F)，release_ready 仍為 F。

## 本目錄的檔案
- `origin-known-review.json`：base 逐列來源對照，30 列。B3-9h 的 3 列 sha 更新為 X′ 的值（base_library.zip、desktop_app/data/licenses/native/manifest.json、native/python-modules.json）。
- `evidence-assessment.json`：base 證據評估；pure_modules_sha256 改為 X′ 審閱的值（94f9a152）。摘要計數未重算（A13b／X 為準，完整純模組目錄只在 hosted artifact 中）。
- `current-models.json`：目前模型，source_commit 為 X′，run 49018965626。
- `cpu-origin-known-table.json`、`cpu-origin-known-review.json`：cpu 28 列，4 列 sha 更新（base_library.zip、worker-assets/installed-manifest.json、worker-assets/native/manifest.json、worker-assets/native/python-modules.json）。
- `legacy-evidence-rebind.json`：舊證據 71 對 (path, sha256)，已逐一對到 X′ 的 cpu 審閱，沒有 sha 需要改。
- `cpu-archives-evidence-assessment.json`：base_library.zip 的整檔 sha 改為 48e8ed10，pure_modules_sha256 改為 d75bc5ae；13 個應用程式列對照 X′ 的 git 樹全部相符。
- `repo-notice-sources.json`：由 `scripts/cpu_build_tools_audit.py --repo-copies` 重新產生，44 檔，source 為 X′。

## 限制
- base_library.zip 的成員清單沒有在 X′ 上重新列舉（zip 不在 repo 內）；整檔 sha 改變的原因「未查證」，只沿用 X 的成員比對結果。
- 純 Python 模組的指紋在兩個 profile 都由 X 變為 X′（base 5b6f2e66→94f9a152、cpu bccde2ee→d75bc5ae）。清單變動列數為 base 23、cpu 10；B3-6d3-xp 的 README 原記 21／10，兩者不一致，原因未查證，待規劃者判斷。
- 本目錄只做綁定重算，不是發布，也不代表 Windows 實機驗收；clean-machine 驗收仍為開放項目。
