# F8 計畫：快速模式空檔警告與裁切框修正，及候選 Z

2026-12-22，planner 撰寫、協調者整理。使用者已於同日決定開工（見第十一節）；第十節為原待決問題，答案見第十一節。起點：main `9507140`（F 收尾與 PR 152 已合併）。界線不變：不上傳、不簽署、不建 Release／tag、不放寬稽核、不改 obligations 狀態、不動 PR 83。

## 一、範圍

- **必修 1（F8a）**：快速模式轉掃描（純影像）PDF，輸出 0 位元組 `.md` 卻顯示「完成」；勾另存圖片時輸出只剩一行整頁圖片連結。來源：[大階段 C 證據](development-records/runs/stage-c-base-clean-machine-2026-12-22/README.md)。
- **必修 2（F8b）**：快速模式裁切框邊緣被截斷（918761.pdf 第 2 頁，OH 標示被切半、右側結構未完整入鏡）。
- **選配（F8c）**：使用者回饋的小項，挑了才做。
- **F8d**：乾淨機測試包與手冊（只動 docs 與 scripts）。
- **候選 Z**：F8 改動 `src/`，必須出新候選並重走 F7a～d 的等價步驟（Z-a～Z-e）。

## 二、什麼會使 Y 的綁定失效

隨包輸入（改了就必須出新候選）：`src/desktop_app/**`（含 `data/user-guide.md`、`data/licenses/**`、`known-gaps.*`）、`vendor/`、`pyproject.toml`、`packaging/base.spec`／`ocr-worker.spec`／`desktop_entry.py`／`ocr_worker_entry.py`、`packaging/*.iss`、`packaging/profiles/**`、鎖檔、`packaging/native/**`、`packaging/ocr-models/**`、`packaging/qt/**/catalog.json`（K2），以及決定包內位元組的建置腳本（例如 `scripts/build_windows_base_setup.py`、`prepare_worker_assets.py`、`package_cpu_worker.py`）。

不影響綁定（凍結期間仍可合併）：`docs/`（user-guide 除外）、`tests/`、只做稽核或報告的 `scripts/`、`.github/` 改動；例外：workflow 的 12f 常數只能在 Z-c 一併改。

**Z 凍結規則**：最低要求是 F8 最後一個動隨包輸入的 PR 合併、Z 固定之後，到 Z-c（重綁）合併之前，main 不合併任何動隨包輸入的 PR。建議延長到 Z-d 完成，並以 `git diff <Z>..HEAD -- src vendor packaging pyproject.toml` 為空確認（K1）。

## 三、大順序

F8a →（F8b，可與 F8a 並行）→ F8c（選配）→ 固定 Z → Z-a → Z-b＋Z-c（同一個 PR）→ Z-d → F8d →（Z 固定後填入 SHA）→ Z-e（使用者實機）。F8d 只動 docs 與 scripts，可與 Z-a～Z-d 並行，但手冊裡的 Z SHA 要等 Z 固定後才能填。

## 四、F8a 快速模式空輸出偵測（必修 1）

**位置**（`src/desktop_app/conversion.py`）：快速路徑在 `_convert_document` 約 85～106 行，`convert_local()` 後直接 `_write_chunks`；`workers.py:37` 送 `("completed", "")`；`desktop.py:464-471` 標「完成」；勾另存圖片時 `pdf_images.FastPdfImageConverter.convert`（約 293～335 行）把整頁影像連結附在空文字後。

**「無文字」判定**：只看 PDF＋快速模式；去掉空白、`\f`、圖片連結列 `![…](…)` 與 `> 註：` 開頭的列後為空。

**做法選項**：
- A 完成＋警告訊息（仍留 0 位元組檔、CLI 結束碼 0）。
- A′ 完成＋在 `.md` 寫一行說明（不留 0 位元組檔，輸出位元組改變）。
- **B 標失敗、不產生輸出**（拋可辨識例外，建議 `NoTextExtracted`；`raise_if_cancelled()` 之後才檢查，取消優先；不留 0 位元組檔與 `_images`；CLI 結束碼 1）。
- C 自動改用精準模式重轉：不建議（默默換模式，OCR 時間與 RAM 准入不同）。
- D B＋對話框「改用精準模式重轉」：介面工作量大，建議延後。
- **規劃者建議（B＋A 混合）**：無文字且沒有圖片 → B；無文字但另存了圖片 → A（標完成並警告「只另存了 N 張圖片、沒有文字」，圖片是真實產物不丟）。例外類別放在 `conversion.py`，**不要放 `core.py`**（`desktop_app.core` 是 cpu worker 的 14 個應用程式模組之一，不動它 cpu 包的應用程式模組才能與 Y 相同）。

**介面文字**：主程式介面只有繁中（字串寫死在 `desktop.py`），安裝程式只有英文（`packaging/base-installer.iss:45-46`），所以只需繁中字串，並同步 `user-guide.md` 快速模式說明。

**驗收**（自動測試判定）：
1. reportlab＋Pillow 現場合成的純影像 PDF 用快速模式轉、另存關閉：狀態 failed、訊息含「精準」，輸出資料夾沒有 `.md`、`.conversion-*` 暫存、`_images`（若使用者選 A／A′ 則改驗訊息與內容）。
2. 同一份 PDF 另存開啟：completed、摘要含警告，`.md` 只有圖片連結，`_images` 有 1 張圖。
3. 有文字的 PDF（`build_baseline_fixture`）快速模式：輸出仍等於 `BASELINE_FAST_SHA256`，無警告。
4. 只含空白頁的 PDF：行為與第 1 條一致。
5. 取消優先：圖片階段被取消時拋 `Cancelled`，不是新例外。
6. CLI：快速模式轉掃描檔結束碼 1、訊息印出。
7. 確認 `scripts/` 沒有以快速模式轉掃描檔並預期成功的地方（規劃者已查：自我檢查與四語 CLI 都走精準）。
8. 完整回歸通過，同步 `EXPECTED_TESTS`；PR 的 hosted Windows CI 全綠。

**不該動**：`core.py`、`vendor/`、精準模式路徑、非 PDF 格式行為。**風險**：判定太寬會把真正只有圖的 PDF 標失敗。**指派**：coder → reviewer；需先由使用者選做法。

## 五、F8b 裁切框完整度（必修 2）

**位置**（`src/desktop_app/pdf_figures.py`）：`_text_lines`（約 253～266 行）只依垂直中心分組字元、不分欄也不看水平間隙；`_evaluate_cluster`（約 341～346 行）只併入「12pt 內、寬度不超過圖寬 1.2 倍」的文字列，再外擴 `OUTER_MARGIN = 4`；`_cluster` 以 `CLUSTER_PAD = 6` 外擴後相交才合併（間隙超過 12pt 就分群）；分開的小群過不了 `MIN_SIDE`（36pt）或 `MIN_AREA_RATIO`（0.02）會整群丟棄。

**本機重現（合成頁，不是 918761）**：OH 標籤與頁面右側另一段文字同列時，該列被串成整頁寬而超過 1.2 倍門檻，OH 不併入，區域上緣停在 268.0、OH 上緣為 260.1；中間有箭頭且間隙超過 12pt 的兩個結構被切成兩個區域，箭頭不在任何圖中。與實機症狀一致，**但 918761 本身的成因未驗證**（本環境連不到 downloads.hindawi.com，repo 內也沒有這份檔）。

**修正方向**（三項一起做，門檻由 coder 以合成圖調校）：(1) 文字列依水平間隙切段（間隙超過約 1.5～2 倍字高就切開，用片語盒判斷標註是否併入）；(2) 吸收鄰近的小群（距已接受區域核心 ≤ 約 24pt 就併入並重算邊界），**不做區域對區域的合併**（避免兩個獨立圖表被併成一張，如 `test_two_charts_on_one_page_are_ordered_by_visual_top`）；(3) `OUTER_MARGIN` 由 4 調到約 8pt。

**夾具**：repo 內沒有 918761.pdf，也沒有公開替代檔。建議比照 `tests/test_pdf_figures*.py` 在測試裡用 reportlab 現場合成「化學式」頁（兩個六角環、上方 `OH` 標籤、同列有其他文字、中間有箭頭、右側 `COOH`），不把 PDF 存進 repo；918761 是第三方開放存取論文，放進 repo 會新增第三方檔案與授權，不建議。若協調者環境取得得到這份檔，在 repo 外跑修正前後對照，只記錄 SHA-256（`929eca0a…1e5e`）與裁切框座標或「OH 是否全在框內」的布林值於 PR 說明。

**驗收**：
1. 合成化學式頁（快速與精準都測，精準要確保該頁走原生文字路徑）：裁切框包含所有 `OH`、`COOH` 字元邊界與箭頭三條線邊界；用 `feature_pixels` 驗證 PNG 標籤附近有墨跡。
2. 同一頁沒有同列干擾文字時結果相同。
3. 既有 F5a／F5b 測試全部通過（兩圖分開、表格、底線、頁首線、有框文字方塊不裁）；預期值要改須逐項列原因，不得放寬斷言。
4. 新增反例：兩個相距 40pt 以上的獨立長條圖仍為 2 個區域。
5. 同頁正文寬列不併入裁切框，框寬不撐到頁寬。
6. 兩個開關都關或只開另存時，輸出與現行基準位元組相同。
7. reviewer 做突變測試（比照 F5a 的 24 項、F5b 的 8 項）：吸收距離、切段門檻、外擴量各改一次，至少一項測試失敗。
8. 完整回歸，同步 `EXPECTED_TESTS`。

**不該動**：F4 內嵌圖規則、表格與底線排除、上限常數、精準模式 OCR 頁邏輯。**風險**：門檻只用合成圖調，真實 PDF 可能多裁進圖說或正文；吸收規則可能吸進頁碼或腳註線。**指派**：coder → reviewer。

## 六、F8c 選配介面小項（使用者挑了才做，挑的併成一個 PR）

| 項目 | 規劃者建議 | 粗估 |
| --- | --- | --- |
| 檔案清單 Delete 鍵移除與右鍵選單（移除、清空） | 做 | 0.5 天，約 +3～4 測試；轉換中鎖定 |
| 預覽區手動清除（按鈕） | 做（「紀錄可留存」延後，需新的資料儲存與隱私考量） | 0.2 天，約 +1～2 |
| 掃描（OCR）頁不存圖時在介面提示 | 做（與 F8a 訊息一起寫，說法一致） | 0.3 天，約 +1～2 |
| 輸出資料夾預設為來源資料夾 | 輕量版或延後（請使用者決定）：輕量版＝輸出欄空白時每個檔案輸出到自己的來源資料夾、不新增設定；完整版要 schema 8→9 | 輕量 0.5 天；完整 1.5 天 |
| RAM 逾時重試 | 延後（動 `application.py` 准入與排隊，本機 64 GB 無法實測） | 1～2 天 |
| cpu 選項未安裝時灰掉 | 傾向延後 | 0.5 天 |
| 安裝程式多語 | 延後（Inno 繁中與韓文語言檔為非官方翻譯，屬第三方授權與來源決定，也是打包變更，**需使用者同意**） | 大 |

每多一項，Z 的變更面與 Z-e 實機項目就多一項；若想讓 Z 盡快出來，F8c 可全部延後。

## 七、F8d 乾淨機測試包與手冊（只動 docs 與 scripts）

目標：讓 Z-e 一次補齊 C 證據的缺口（Office 圖片另存、精準模式裁切正面案例、F8a、F8b），避免重複驗收，並**併入候選 Z 的乾淨機驗收**。
- 新增生成腳本（`docs/development-records/runs/f8-clean-machine-kit-<日期>/` 或 `scripts/`，比照 `b3b6-real-scan-kit-2026-11-21/make_scan_kit_pdf.py`），以 python-docx、python-pptx、openpyxl、reportlab 合成檔案（皆已在鎖檔，不新增相依），內容自製、不含使用者文件：含 2 張圖的 docx／pptx／xlsx 各一份、「文字頁＋向量長條圖」PDF（精準模式裁切正面案例，需確認該頁不被判為 OCR 頁）、合成化學式頁 PDF（F8b）、純影像 PDF（F8a）。連同 SHA-256 與 README 提交；乾淨機沒有 Python，只需從 GitHub 網頁下載。
- 手冊 `docs/clean-machine-test-manual.md` 新增或修改：版本說明改成 Z 的 SHA 並列 Y→Z 差異；第 0 節測試包與雜湊核對；4.9 改用測試包的 docx／pptx／xlsx 並寫明預期圖片數與連結數、保留「重開後勾選仍在」（F6 在 C 未明確驗證）；4.10 新增「精準模式＋文字頁向量圖」；4.11「快速模式轉掃描 PDF」；4.12「裁切完整度」；若做 F8c 則新增對應列；第 7 節結果表同步。
- 驗收：腳本可重跑、雜湊記入 manifest、手冊連結有效、歷史索引重產、無使用者真實文件。

## 八、候選 Z：Z-a～Z-e（以 Y 的 F7a～d 為範本）

Z 的定義：F8a、F8b（與選定的 F8c）全部合併後的 main 合併提交，另推固定分支 `claude/f8z-<sha7>`，之後不再推進。

- **Z-a 審閱（證據 PR，比照 f7a）**：固定分支上各跑一次 `windows-base-validation.yml`、`windows-cpu-validation.yml`；用 `candidate_review.decode_parts` 從 Checks 註解 `Candidate review metadata` 還原兩份審閱，存入新目錄；與 Y 逐列比較（路徑集合、unresolved：Y 為 base 264／cpu 272、未知元件集合）；暫存副本跑 `known_gaps.py --check` 預檢，須與已提交 `known-gaps.json`（`db18f348…`）逐位元組相同。**出現新未知元件或有義務條目需改狀態時，停下問使用者。** cpu 一律重審。
- **Z-b 觀測與保存 provenance（比照 f7b 的 S1、S2）**：S1 把 `microsoft-runtime-evidence.yml` 的 `EXPECTED_SOURCE`、`cpu_native_observation --basis`、保存 job 的審閱路徑改指 Z 審閱；S2 把 `RETAINED_RUN_ID` 改成 S1 的 run 後跑 cpu 建置工具稽核；還原 7 份 JSON 存入新目錄，記 artifact id、digest 與 90 天到期日。觀測要在 Y 的保存 provenance 到期（2027-03-22T06:08:14Z）之前完成（Z 若半途放棄要回頭用 Y，過期就無法再跑 Y 的 12f）。
- **Z-c 重綁（與 Z-b 同一個 PR，比照 f7c／PR 150）**：預估改 `packaging/redistribution/obligations.json`（只改 `source_commit` 與證據路徑／sha）、`packaging/embedded/{base,cpu}-windows.json`、`packaging/microsoft/{base,cpu}-windows.json`、`packaging/qt/6.12.0/thirdparty/catalog.json` 的 `source_commit` 一行（K2）；腳本常數（`base_content_equivalence.py`、`base_test_build.py`、`cpu_fixed_candidate_report.py`、`cpu_build_tools_audit.py`、`cpu_native_observation.py`、`embedded_components.py`、`known_gaps.py`、`microsoft_runtime.py`）；workflow（`microsoft-runtime-evidence.yml`、`windows-base-validation.yml`、`windows-cpu-test-catalog.yml`）；約 15 個測試檔的固定值；`docs/base-test-build.md`、`docs/redistribution-gates.md`；新證據目錄 `f8z-rebind-…/`（9 個 JSON 與綁定清單，Y 為 722 列）。驗收：gates 兩個 profile rc 0、旗標 (F,T,T,F)；`known_gaps.py --check` 兩 profile 一致；綁定稽核 `--git` 只剩 Qt 目錄 2 列失敗；義務狀態、`accepted_gaps`、`requires_user_decision` 不變。
  - **Y 的兩個待辦在 Z 一併處理**：(1) 內嵌執行期觀測的 basis 指向 X′ 審閱（成因：S1 觀測時 `packaging/embedded/*.json` 的 `source_review` 還沒重綁）。建議 Z-c 合併後再跑一次內嵌執行期觀測（只跑 S1 的 evidence job），讓 `basis_review` 指向 Z 審閱，再開只換證據引用的小 PR（不動隨包輸入，凍結期間可合併）；另一做法是 S1 時先改 `packaging/embedded` 的 `source_review`，但要先確認中間狀態 gates 與測試不失敗（未驗證）。(2) base_library.zip 成員未重新列舉：請 coder 先查 `scripts/python_archive_inventory.py` 能否從 Z 的保存 provenance 列出成員，或比照 cpu 建置工具稽核加 base 版本；做不到就照實寫「未列舉」。
  - **舊目錄一律不刪**：f7a、f7b、f7c、f7d、`b3-6d3-xp-review`、`b3-9-x-review`、stage-c；即使 basis 改指 Z，X′／X 審閱仍被歷史證據與測試引用（例如 `tests/test_embedded_runtime.py:151-158`）。
- **Z-d 在 main 重建報告（比照 f7d，只報告）**：base 先跑一般驗證取得 OCR 輸入，再以 `prepare_test_build=true`、`publish_test_build=false` 對照 Z 的保存 provenance；cpu 以 `fixed_candidate_report=true`，簽署 job 由協調者在等待核准時取消（依 2026-12-12「先不簽署」）；驗收：CONTENT-EQUIVALENCE accepted、`pure_modules_sha256` 等於 Z-c 指紋、cpu 13 項全過、`publish_allowed: False`、不上傳。**危險：Z-c 合併之前跑 12f（Z-d）只會重現 Y 而看似成功**，絕不提前跑；同理 Z-a 之前不跑 Z-b 的觀測。
- **Z-e 乾淨機補測（使用者實機）**：用 Z 自建 Setup 依 F8d 手冊做「精簡全流程加新增項」：安裝、離線首次啟動、自我檢查、一份原生 PDF、一份 OCR、Office 三格式圖片另存、精準與快速裁切（含完整度）、F8a 掃描檔、修復與移除、重開機後轉換；四語 OCR 品質不必重比。結果存新的 `stage-c-base-clean-machine-z-…/`。**`base-clean-machine-manual` 先不關**，要等使用者看過證據並明確確認、原文記入 D 節後才能改狀態。

**PR 切法**：F8a、F8b 各一個 PR（範圍與風險不同，reviewer 分開做突變測試）；F8c 挑選項目一個 PR；Z-b＋Z-c 一個 PR；Z-a、Z-d、F8d 各一個 PR；內嵌觀測 basis 重做一個小 PR。

**版號**：Y 時使用者決定維持 0.19.1，Z 須另問：維持（改動最少，靠 SHA 與 BUILD-INFO 區分，但 Y、Z 檔名相同易混淆）或升 0.19.2（改 `pyproject.toml` 與 workflow、測試、文件中的 Setup 檔名與升級測試設定，必須在 Z 固定前完成）。規劃者傾向維持 0.19.1 並在手冊強調核對 SHA；cpu `COMPONENT_VERSION` 1.0.1 建議不動。

**EXPECTED_TESTS**：目前 2063。粗估 F8a +8～12、F8b +6～10、F8c（全挑）+6～10、F8d +0～3、Z-c 不變；以實際回歸為準，每個 PR 同步 `docs/progress.json`。

## 九、未驗證

- 918761.pdf 的實際成因（本環境連不到來源主機，repo 內也沒有）。
- 「無文字」判定對真實掃描 PDF 的誤判率（要等 Z-e）。
- Z-c「先改 `packaging/embedded` 的 `source_review` 再觀測」在中間狀態能否通過 gates 與測試。
- `release_ready` 綁定 `stage-c-` 證據時，是否要求該證據對應現行候選（Y 或 Z），這影響 `base-clean-machine-manual` 要用 Y 或 Z 的證據關閉。
  - 已由 C-close 依使用者決定關閉：base 以 Y 的 stage-c 證據關閉，Z-c 重綁帶 6 列（stage-c 5 檔＋decision archive 1 列，見 `c-close-base-rebind-2026-12-22`）。
- 本計畫階段沒有跑任何測試或回歸。

## 十、待使用者決定

1. 要不要做 F8，並同意因此出候選 Z（重走 Z-a～Z-d，期間 main 凍結隨包輸入）。
2. F8a 做法：A、A′、B、B＋A 混合（建議）或 D。
3. F8b：同意三項修正方向，以及不把 918761 放進 repo、改用合成夾具（建議）；若要用 918761 對照，請提供 repo 外副本或允許相應主機。
4. F8c 各項做、不做或延後（建議做：Delete 鍵與右鍵選單、清除預覽、OCR 頁提示；輸出資料夾預設選輕量版或延後；RAM 逾時重試、cpu 灰掉、安裝程式多語延後，安裝程式多語做的話需另外同意）。
5. Z 的版號：維持 0.19.1（傾向）或升到 0.19.2。
6. `base-clean-machine-manual` 的關閉依據：用現有 Y 證據關閉、Z 只補新增項；或等 Z-e 做完精簡全流程後再以 Z 證據關閉（建議後者）。
7. Z-e 補測範圍是否同意「精簡全流程加新增項」，以及合成測試包可否提交進 repo。
8. 「精準模式裁切沒有 Windows 正面案例」併入 Z-e 補測，不另開實機輪次。

## 十一、使用者決定與總管補充（2026-12-22，定案）

使用者 2026-12-22 回覆「照總管建議開工」（經專案總管對話轉達）。八項決定如下；原文與來源見 STATUS D 節。

1. 做 F8，同意出候選 Z；Z 固定後到 Z-c（建議延到 Z-d）凍結隨包輸入。
2. F8a 採 B＋A 混合：無文字且無圖標失敗、不留檔；無文字但有另存圖片標完成加警告。例外類別放 `conversion.py`，不動 `core.py`。
3. F8b 照三項修正；夾具用合成檔，不把 918761 放進 repo。
4. F8c 做：Delete 鍵與右鍵選單、預覽清除鈕、OCR 頁不存圖提示、輸出資料夾預設的輕量版（輸出欄空白時存回各檔的來源資料夾，不動 settings schema）。RAM 逾時重試、cpu 選項灰掉、安裝程式多語延後。
5. 版號維持 0.19.1，手冊強調核對 SHA。
6. ~~`base-clean-machine-manual` 等 Z-e 之後以 Z 證據關閉~~　**已被取代**：（已由 C-close 依使用者決定關閉，Z-c 重綁帶這 6 列；Z-e 後仍須追加 Z 證據並請使用者確認一列新 D。）使用者 2026-12-22「現在就關」，以 Y 的 stage-c 證據關閉，由 C／planner 另列的關閉 PR 執行（改 gate 腳本與測試，不是隨包輸入，與 F8a／F8b 並行，在升版 PR 與固定 Z 之前合併）。Z-e 改為補充證據（Office 圖片、精準裁切、F8a、918761 完整度），不再是關閉依據。
7. Z-e 採精簡全流程加新增項；合成測試包可提交進 repo。
8. 精準模式裁切正面案例併入 Z-e。

總管補充（寫入計畫並照做）：
- **真實檔驗收**：Z-e 明列用使用者手上公開的 918761.pdf（SHA-256 `929eca0a…`）第 2 頁以快速模式重跑，回報 OH 與右側結構是否完整入鏡，記為 F8b 的實機驗收；仍截斷就列為已知限制，不阻擋 Z。
- **警告要看得到**：F8a 開工前先確認介面有顯示警告的通道（F5 的「註：」列只寫進輸出檔），否則 F8a 驗收第 2 條不可驗。
- **user-guide**：快速模式說明放在 F8a 的 PR 內一起改，避免 Z 固定後再動。
- **關閉依據**：Z-c 之前先讀 gates 程式，確認 `release_ready` 綁定哪個候選的 `stage-c-` 證據。
- **協調**：F8d 手冊交 C 對話審一次操作順序；B 無動作。

PR 順序：本計畫 PR 合併後依序開 F8a、F8b（各自一個 PR），再 F8c。遇到新未知元件、義務狀態要改或其他重大變更時停下回報。

## 十二、1.0.0 路線（使用者 2026-12-22 補充）

**目標**：先產出一版堪用的成品（版號 1.0.0，第一版）之後再滾動修正。使用者決定（原文見 STATUS D 節）：

1. **1.0.0 的意思**：只是自建版號的里程碑，不對外發布；上傳、簽署、Release／tag、授權揭露等維持不做（B3-13 仍是先不上傳）。
2. **去掉 Preview**：安裝程式名、安裝路徑 `%LOCALAPPDATA%\Programs\MarkItDownBasePreview`、開始功能表名稱等都去掉 Preview。使用者知道舊的測試版安裝會變成另一個程式，**不會被升級取代**，舊 Preview 版需另行移除（手冊與 Z-e 要提醒）。
3. **免安裝版與安裝檔開頭選語言（中／日／韓）延後到 1.0 之後（1.0.x／1.1）**。完整做法需要程式介面多語、安裝多語語言檔需先確認授權（Inno 的繁中與韓文語言檔為非官方翻譯），屬打包變更，做之前再另外同意。

**做法（總管建議，使用者「照總管建議」）**：F8a、F8b、F8c 範圍不變照做；它們全部合併後、固定 Z 之前，插入一個**「升版 1.0.0＋去 Preview」PR**，改 `pyproject.toml` 版號，以及 workflow、測試與文件中的 Setup 檔名（`MarkItDownBase-Setup-0.19.1-windows-x64.exe` → 1.0.0）、安裝路徑與開始功能表名稱、升級測試設定；cpu `COMPONENT_VERSION` 1.0.1 不動。此 PR 動隨包輸入，因此必須在 Z 固定之前合併；之後固定 Z 作為 1.0.0 候選，Z 凍結規則照舊。第八節「版號維持 0.19.1」的決定由此取代為 1.0.0。F8d 手冊與 Z-e 改用新名稱與新版號。

**需先查清再做（升版 PR 開工前）**：Preview 字樣在 `packaging/`（`.iss`、spec）、`scripts/`、`.github/workflows/`、`tests/`、`docs/` 的分布；是否牽涉稽核綁定、義務狀態或證據雜湊（若牽涉，停下回報使用者）；升級測試（跨版本升級與中斷恢復）的版本設定；舊 Preview 安裝路徑與新路徑並存時自我檢查、修復、解除安裝的行為。

### 十二之一、升版 PR 開工前補查（協調者 2026-12-22，依總管補充）

**(a) 「Preview」出現處**（搜尋範圍：`git grep -i Preview`，排除 `docs/history/`、`docs/development-records/`、`vendor/`、鎖檔；以及 `MarkItDownBasePreview`、`MarkItDown Base Preview` 全文）。需要改名的（Z 固定前一次改完）：
- `packaging/base-installer.iss`：`AppName`、`DefaultDirName`（`{localappdata}\Programs\MarkItDownBasePreview`）、`DefaultGroupName`、`SetupMutex`（`MarkItDownBasePreviewInstaller`）、`[Icons]` 開始功能表名稱，檔頭註解。
- `scripts/check_windows_base_installer.py`：捷徑名稱 `MarkItDown Base Preview.lnk`（第 22 行）與「Existing preview registration」訊息。
- 文件：`docs/clean-machine-test-manual.md`（6 處）、`docs/clean-machine-acceptance.md`（4 處）；舊證據目錄與 `docs/user-feedback-b3-win-smoke-2026-12-15.md` 的 Preview 路徑是歷史，**不改**。
- 與命名無關、**不改**：`desktop.py` 的 `preview`（預覽區元件）、`settings.py` 與測試的 `update_channel='preview'`（更新通道值）、`windows-common.ps1` 與舊 `windows-installer.iss`／`windows-build.yml`（舊 MarkItDownDesktop 手動發行流程，不觸發也不動）、Qt `.gitmodules`。
- 版號 0.19.1 出現處：`pyproject.toml`、`packaging/profiles/{base-closure,cpu-windows-closure}.json` 的 `source_version`、`scripts/cpu_content_equivalence.py` 的 `markitdown_desktop-0.19.1`，以及多個測試（`test_base_test_build.py`、`test_bundle_provenance.py`、`test_assemble_cpu_test_release.py` 等）與 Setup 檔名；cpu `COMPONENT_VERSION` 1.0.1 不動。

**(b) 升級語意（需使用者決定，開工前停下問）**：`AppId` 目前為 `{DB61BCA4-7678-4BEA-9140-27B548460D75}`。
- **AppId 沿用**：Inno 會把新版視為舊 Preview 的升級，`UsePreviousAppDir=yes` 沿用舊安裝路徑 `…\MarkItDownBasePreview`（路徑字樣仍含 Preview），開始功能表捷徑名稱改變後留下舊捷徑；與使用者「舊測試版會變成另一個程式、不會被升級取代」的說法不一致。
- **AppId 改掉（建議）**：新舊並存，各自的安裝路徑、解除安裝項目與開始功能表獨立；使用者設定與輸出資料夾路徑不含 Preview（`git grep` 顯示 `src/` 沒有以 Preview 命名的資料路徑，設定位置待 coder 確認），因此不涉及使用者資料搬移；舊版需手動解除安裝。代價：`base-installer.iss` 的升級／過渡規則（`TransitionRules`、`PreviousVersion`）以 AppId 為單位，新 AppId 沒有舊版可升級，升級測試設定須以 1.0.0 之後的版本為準。
- 若涉及使用者資料搬移或解除安裝行為變化，停下回報使用者決定，不自行處理。

**(c) 綁定影響**：改名只動安裝程式腳本、檢查腳本與文件；`.iss` 與 `src/`／`pyproject.toml` 版號屬隨包輸入，會使 Y 的綁定失效，由 Z 的 Z-a～Z-c 一併重綁。manifest 路徑鍵或 `pure_modules` 指紋若受影響，在 Z-c 一併重綁；需動義務狀態或放寬 `EXPECTED_FLAGS` 就停下回報。
**(d) 舊證據不改名**：Y 與更早的證據目錄名稱與內容不變，新手冊註明它們是 Preview 時代的路徑與檔名。
**凍結規則**：自「升版 PR 合併」起算，到 Z-c（建議 Z-d）合併為止，main 不合併動隨包輸入的 PR。

### 十二之二、乾淨機手冊關閉的影響（2026-12-22）

`base-clean-machine-manual` 現在以 Y 的證據關閉（使用者原文「現在就關」，見 STATUS D 節）。因此第八節 Z-e 中「`base-clean-machine-manual` 先不關」與第九節對應的未驗證項作廢；Z-e 只補充 Y 證據沒涵蓋的項目。關閉 PR 動 `EXPECTED_FLAGS` 等 gate 腳本與測試，若與升版 PR 或 Z-c 改同一批常數衝突，回報總管。

### 十二之三、升版 1.0.0 的實作與前版（協調者 2026-12-22，分兩個提交）

- **提交一（去 Preview＋換 AppId，版號仍 0.19.1）**：`a87db4227906a4edd423b20a469650f0efa0dc63`。安裝程式名稱、路徑、開始功能表與 SetupMutex 去掉 Preview；AppId 換為 `{ABF68D18-C5DF-4930-9BA7-692A7B1F0AC6}`（新產生的 v4 GUID）。舊 Preview（`{DB61BCA4-…}`）與舊 Desktop 預覽（`{28905A59-…}`）各自獨立，新舊並存、互不升級，舊 Preview 需另行解除安裝。
- **提交二（升 1.0.0）**：`pyproject.toml`、profiles、CPU 範本上限由 `<1.0.0` 放寬到 `<2.0.0`（只改 `app_versions` 一處）、`REVIEWED_TEMPLATE_SHA256` 更新為 `c5ab712e…e29`（仍不簽署）、隨包文字與文件版號。
- **升級與回復的前版**：由 0.16 Preview（`990e600…`）改為提交一的完整 SHA `a87db42…63`，前版版號固定為 `0.19.1`（`check_windows_base_upgrade.py` 的 `PREVIOUS_COMMIT`／`PREVIOUS_VERSION`、`run_windows_base_ci.py`、workflow 的 checkout ref 同步）。升級與回復斷言保留；前版仍須是真實 source commit，不可改標現行 payload。
- **轉換規則**：Inno 的版本比較為四段 packed 版本，0.19.1→1.0.0 不需特別處理；轉換規則以前版與現行 payload 的差異計算。
- **凍結**：與第十二之一（c）一致，升版 PR 合併後到 Z-c 為止，不合併動隨包輸入的 PR。
- **未在 Linux 驗證**：前版建置、原版與升級後的 Inno 安裝／回復，只有 hosted Windows CI（`windows-base-validation.yml`）才會執行。

### 十二之四、CPU 元件升到 1.0.2 與前版改指（協調者 2026-12-23）

**原因**：PR 164 的 hosted Windows `cpu-component` 失敗。CPU 跨版驗收的前版固定為舊提交 `fd69854`，其 CPU 範本主程式版本上限為 `<1.0.0`，在 1.0.0 主程式下判定「元件與目前主程式版本不相容」。使用者答「同意升到 1.0.2」（經專案總管轉達，見 STATUS D 節 2026-12-23 列）。

**變更**：
- CPU 元件 `COMPONENT_VERSION` 1.0.1→1.0.2（`src/desktop_app/component_workers/protocol.py`；`SUPPORTED_COMPONENT_VERSIONS` 加入 1.0.2，1.0.0、1.0.1 仍保留接受）。範本內容改變（相容上限已是 `<2.0.0`），故元件版本一併更新。
- 範本 `packaging/cpu-test-channel/component-template.json` 只改 `version` 一處，`REVIEWED_TEMPLATE_SHA256` 由 `c5ab712e…e29` 改為 `940f60ad…ac46b`。`git diff` 相對提交 `22eff21` 只有 `version` 一行。仍未簽署、未上傳。
- 前版改指提交 `22eff211a4ac65bdc3847c357831f8116ee88fcb`（應用程式 1.0.0、CPU 元件 1.0.1、範本上限 `<2.0.0`）。`scripts/run_windows_cpu_ci.py` 與 `.github/workflows/windows-cpu-validation.yml` 同步改指；前版應用程式版號核對改為 1.0.0；跨版與回復的版號對改為 1.0.1→1.0.2。
- 檢查強度不變：跨版 8 案、回復 6 案、原功能 13 項的斷言與旗標不變，只換版號字面值與前版提交。

**對 Z 的影響**：
- `protocol.py` 屬 cpu worker 隨包輸入，既有 cpu 綁定會失效，預期由 Z-c 重綁。Z 的 cpu 元件版本為 1.0.2（不再是 1.0.1）。
- 固定 Z 的 cpu 範本雜湊以 `940f60ad…ac46b` 為準；簽署腳本的版本常數同步為 1.0.2。
- 本次不簽署，`cpu-test-catalog.json` 不產生。若 Z 階段需要簽署，另行規劃與授權。

**未在 Linux 驗證**：前版建置（commit `22eff21` 的 PyInstaller 與 `package_cpu_worker.py`）、新版 1.0.2 的 frozen 執行、跨版與回復的原生 OCR，只有 hosted Windows CI（`windows-cpu-validation.yml`）才會執行。
