# B3-9f／9g／9h 細化計畫（planner，2026-12-09）

查對基準：main `16539fd`（PR 99 B3-9b3 已合併）。本檔是 [B3-9 計畫](../b3-9-plan-2026-12-08/README.md)的細化，只記要點；做法與驗收以此為準，實作時再回頭查 planner 原報告所引用的檔案與行號。

## 1. X 的定義與「雞生蛋」解法

- **X** 是 B3-9 分支上「最後一個改到隨包內容的提交」（下稱 9f-2）。協調者在 X 上另推一條固定分支 `claude/b3-9-x-<X 前 7 碼>`，之後不再推進；hosted 驗證以 `workflow_dispatch` 跑在這條分支上，`candidate_source=X`（`candidate_review.py` 要求 checkout 的 HEAD 等於 X 且工作樹乾淨）。先例：A13b。
- 合併只用 Merge 方式，X 會以祖先留在 main 歷史。X 之後 PR 分支禁止 rebase 與 force push。
- X 之後的提交（9h）只改登記表、目錄、證據、腳本常數、測試與文件，用四道機械檢查證明沒有動到隨包位元組：
  - K1：`git diff --name-only X S` 全部落在允許清單內（登記表、目錄、指定腳本常數、`microsoft-runtime-evidence.yml` 的 `--basis`、`EXPECTED_TESTS`、`tests/**`、`docs/**`、STATUS、CHANGELOG），其餘路徑須為空差異。
  - K2：X 審閱 inventory 中「雜湊等於 X 樹內某 repo 檔」的檔案集合在 S 與 X 相同；唯一例外是 Qt 目錄（`packaging/qt/6.12.0/thirdparty/catalog.json` 自己記著 `source_commit`，無法消除），JSON 比對只有 `source_commit` 不同。
  - K3：在 S 上用 X 審閱跑 `known_gaps.py --check` 一致。
  - K4：PR 自身 CI 在最終 head 建包，從 Checks 還原審閱與 X 審閱逐列比對；cpu 完全相同，base 只有 Qt 目錄檔及內含其雜湊的清單檔不同。
- 後果：合併後 main 建出的基本包與 X 只差 Qt 目錄檔，所以 12f／12c2 必須從 X 的 checkout 建包，不能從 main HEAD 建。
- 一次收斂的依據（已實測）：`known-gaps.json/.md` 只依賴審閱的四類輸入（未知元件集合、`cpython_components`、候選 `.onnx` 列、目錄與 inventory），與 A13b 比 X0，前三類除多出 v6 ONNX 外完全相同，所以 9f 可直接用 repo 內 A13b 審閱重產，位元組等於用 X 審閱重產。真正的定點驗證放在 9h（K3）。
- **必須重新固定（X→X'）**：9g-3 預檢或 K3 不一致；X 審閱出現新的未分類列且必須改隨包檔才能解決；X 之後任何改動碰到隨包輸入（`src/`、`vendor/`、鎖檔、spec、`packaging/ocr-models`／`licenses`／`cpython`／`native`、會產生隨包檔的腳本與模板）；必須把改到隨包內容的 main 新提交合進分支。只改登記表、目錄、證據、常數、測試、文件則不必。

## 2. X 之前（獨立 PR，可平行）

| 編號 | 執行者／環境 | 內容 |
| --- | --- | --- |
| B3-9b3（PR 99） | 已合併 | gates 放行審閱 `cpu_ocr.files` 的無原因列 |
| **B3-10a** | 協調者，文件 | D 節記使用者對 U2 的決定，STATUS 存成 `docs/history/status/2026-12-09-b3-10a-decisions.md`，重建 history-index |
| **B3-9c2** | GPT／coder，本機 | `candidate_binding_audit.py` 與 schema 新增規則 `review-derived`（檢查證據 JSON 的 `source_commit`、`source_review` 與清單同 profile 審閱一致、檔內每個在 X inventory 的路徑雜湊相等；`evidence-assessment.json` 只准用此規則），約 +4 項 |
| **B3-9f0** | GPT／coder，本機 | `known_gaps.py`：JSON 在 cpu 條目 `user_approved` 且 `accepted_gaps` 非空時輸出 cpu 鍵（值須等於 `derive(cpu)`，base 區段位元組不變）；改寫 md 中「兩者列出的元件 id 完全相同」；`model_license_rows` 只排除路徑、大小、雜湊都等於 v6 pin 的 ONNX；新增 `--base-review`、`--cpu-review`。cpu 仍 open 時 JSON 位元組不變。約 +5～7 項 |

## 3. B3-9 PR（同一個 PR）

| 步驟 | 執行者／環境 | 內容與驗收 |
| --- | --- | --- |
| 0 凍結 | 協調者 | 通知 GPT：PR 合併前 main 不合併任何改到隨包輸入的 PR；PR 83、97 只改文件不受影響 |
| 9f-1（B3-11a） | coder，本機 | `obligations.json`：cpu-cpython、cpu-wheels 改 `user_approved`、`requires_user_decision` 為 true、`decision_source` 指向固定存檔與 quote、`accepted_gaps` 填 libffi 與 14 項（須與推導結果完全相等）、補 evidence 與 required_evidence；兩個 profile 的 `source_commit` 此時維持 b17d51b |
| 9f-2 ＝ X | coder，本機 | 以預設 A13b 審閱重產 known-gaps.json/.md，把登記表中引用該 json 的 sha 更新；X 對 main 的差異只含 `obligations.json` 與兩個 known-gaps 檔；cpu 鍵新增 `cpu-cpython`、`cpu-wheels`；md 的 CPU 表 15 列標「登記表已接受」 |
| 9f-R | reviewer | 查驗 X；沒有「必須修正」才往下（hosted 跑過後再改成本高） |
| 9g-1／9g-2 | 協調者，hosted | 在固定分支上 dispatch `windows-base-validation.yml`、`windows-cpu-validation.yml`，`candidate_source=X`；保存兩份審閱（從 Checks 還原）、Setup 與 ZIP 的大小與 sha、artifact 的 id／digest／到期 |
| 9g-3 預檢 | 協調者，本機 | 用 X 審閱 render 的 known-gaps 必須與 X 已提交的 json/md 逐位元組相同；不同就回 9f-2 產生 X' |
| 9h-1（S1） | coder | 新證據目錄（名稱先定、之後不改）放兩份 X 審閱；`microsoft_runtime.py` `BASIS_PATH`、`cpu_native_observation.py` `BASIS`、`microsoft-runtime-evidence.yml` `--basis` 指向新審閱 |
| 9g-4 | 協調者，hosted | 在 PR 分支 S1 上 dispatch `microsoft-runtime-evidence.yml`，保存 Microsoft 探測與 cpu 原生觀測 |
| 9h-2～5 | coder，本機 | 重綁（見第 4 節） |
| 9h-V | 協調者 | 跑 K1～K4、gates、`known_gaps.py --check`、稽核器（一般與 `--git`）、完整回歸；開 PR |
| 查驗與收尾 | reviewer，協調者 | STATUS、CHANGELOG、progress.json、history-index；依 AGENTS 合併時機合併 |

## 4. 9h 重綁要點

- **登記表**：兩個 profile 的 `source_commit` 改為 X；指向 known-gaps.json 與三類目錄的 sha 更新；舊審閱引用一律換掉（base-source-attribution、base-archives、base-own-mit-binding、base-redistribution-decision 的 A13b 審閱改 X；**base-cpython 與 base-tesseract-models 的 `a12-fixed-review` 改成 X 的 base 審閱**）；a13c 的 `origin-known-review.json`、`evidence-assessment.json` 換成新目錄的同名檔（`base_library_sha256` 已變）；cpu-wheels、cpu-microsoft、cpu-geos 的 b3c 觀測換成新觀測；**過期選擇器**：cpu-rapidocr-models 移除 `package-original-notice-pending:rapidocr-onnxruntime`（維持 open）、cpu-flatbuffers 移除 `package-original-notice-pending:flatbuffers`（建議保留條目、維持 evidence_complete）。改完 grep 舊審閱目錄，只能剩 open 條目引用或完全沒有。
- **目錄**：`packaging/embedded/{base,cpu}-windows.json`、`packaging/microsoft/{base,cpu}-windows.json` 的 `source_commit`、`source_review`、探測與觀測改指新證據；`packaging/qt/6.12.0/thirdparty/catalog.json` 只改 `source_commit`（K2 的例外）。
- **基準常數歸屬**：9h：`known_gaps.py` 的 `DEFAULT_REPORT`／`CPU_REPORT`／`MODEL_SOURCE`、`embedded_components.py` 寫死的 a13b 路徑、`cpu_native_observation.py` 的 `MS_REFERENCE`、S1 的三個基準；9b2：`cpu_build_tools_audit.py`；**12f**：`base_test_build.py`、`windows-base-validation.yml` 的 B1b 固定值、`cpu_test_build.py`、`tests/test_cpu_test_build.py`。例外：`base_test_build.policy()` 要求登記表 `source_commit` 等於 b17d51b，9h 後測試必轉紅，建議改成「明確拒絕：B1b 候選已被 B3-9 取代，待 12f」並改該測試。
- **origin-known**：base 30 列、cpu 28 列路徑與 A13b 相同；base 4 列（`base_library.zip`、`licenses/installed/manifest.json`、`licenses/native/manifest.json`、`licenses/native/python-modules.json`）與 cpu 4 列內容雜湊改變。base 另寫新的 `origin-known-review.json`（26 列沿用理由、4 列重寫依據）並重產 `evidence-assessment.json`；cpu 只產機械對照表，逐列理由與 `cpu-archives` 留給 9b2。
- **9c 稽核器綁定清單**：用輔助程式列舉證據後依規則指定（X 審閱→candidate-review、揭露檔與附件→bundled、origin-known→row-hashes、觀測與探測→native-sha、`docs/history/status/*`→decision-archive、三類目錄→catalog-source、`evidence-assessment`／X 版 `current-models`→review-derived、其餘 X 樹內檔案→x-tree-blob）；驗收：`--git` 結束碼 0、failed 為 0、completed 為真；一般模式只有 x-tree-blob 列為「未執行」；a13b 基準測試改用 X 的清單；a13b fixture 保留不刪（刪除須使用者同意）。
- **9h 驗收**：K3；base gates exit 0、旗標 (false, true, true, false)、`release_ready` 只被 `base-clean-machine-manual` 擋住；cpu gates exit 0、旗標寫實際值（預期全 false）、`accepted_gaps` 含兩條目、`blocked_by_gate.runtime_sbom_disclosed` 不再含它們；v6 ONNX 與字表 sha 等於稽核準備表記載、`inference.yml` 不在 ZIP 內、v4 識別模型仍在；K1～K4；完整回歸與同步。

## 5. 測試數、平行、批准、風險

- 測試數：9b3 後 1578 → 9c2 約 +4 → 9f0 約 +5～7 → B3-9 PR 約 +4～8，預估 1591～1597，一律以實跑為準。
- 可平行：9c2、9f0、10a；9g-1 與 9g-2（含 H4）。必須序列：凍結 → 10a／9c2／9f0 合併 → 9f-1 → X → 9f-R → 9g → 9g-3 → S1 → 9g-4 → 9h → 9h-V → 查驗 → 合併。
- 使用者批准：不需要新的批准（U2 已答要）；不需要 Environment；不上傳、不刪檔、不改授權原文、vendor 或鎖檔。
- 風險：定點不收斂就回 9f-2 產生 X' 並重跑 hosted；base 四旗標掉落先分辨是登記表或證據問題（只在 9h 修）還是 X 審閱出現新的未分類列（必須改隨包內容就換 X'）；artifact 報告保留 7 天，審閱與觀測一律從 Checks 還原並在第 5 天前入庫，base 完整 `bundle-provenance.json` 只在 artifact 內，12f 只能在期限內跑或改用較弱的 repo 證據（屆時要明確選擇並記錄）；hosted 基礎設施失敗就重新 dispatch 同一個 X，內容問題才換 X'；放棄就關閉 PR，9c2、9f0 留在 main 無害。
- 未驗證：K4 中 base 連帶差異的清單檔、隨包檔是否內含提交 SHA（X0 base 有 21 列雜湊變動未逐檔查）、`microsoft-runtime-evidence` 探測是否以 Checks 分片輸出、cpu 的 CPython profile 是否與 base 同一份。
- 待協調者確認：`COMPONENT_VERSION` 維持 1.0.1（要改須在 X 之前）；cpu-flatbuffers 保留空選擇器；base-redistribution-decision 沿用 A13-7；9c2、9f0 兩個新編號寫入 STATUS C 節。
