# B3-9 重新固定候選 X：planner 計畫（2026-12-08）

查對基準：main `d22bf75`（PR 94 B3-12d 已合併）。現行固定候選 A13b `b17d51bc99f8402f16b99f98bbe3b3370530bc6c`。

## 1. 結論

**現在還不能固定 X。** 沒有待合併的內容變更 PR（唯一開啟的 PR 83 只改文件），但有兩類問題：

1. 三個決定會改到隨包位元組，必須在 X 之前定下來：B3-6d 是否等掃描、cpu 未知元件是否「接受並揭露」、Windows 延後觀測結果是否改揭露文字。
2. 結構限制：`known-gaps.json/.md` 由「候選審閱＋登記表」產生，又同時隨在 base 與 cpu 兩包裡。照目前 STATUS 的順序（X 之後才做 B3-10／11），cpu 拿不到預期旗標向量 (false,true,true,false)，除非再固定一次 X，這違反「重定後不再改授權樹」。因此 B3-10／11 要拆成 a（X 之前）與 b（X 之後）。

判定原則：會改到 base Setup 或 CPU ZIP 內任一位元組的，都是「內容變更」，必須在 X 之前（src、隨包授權與揭露、spec、鎖檔、vendor、模型 pin、會產生隨包檔的腳本）。只改 scripts、workflow、登記表、證據或文件的，可以在 X 之後。

## 2. X 之前的前置條件

| # | 前置條件 | 狀態 | 缺什麼 |
| --- | --- | --- | --- |
| P1 | 內容變更 PR 全部合併（B3-1、2a/2b/2c、3、5、6a/b/c1/c2、7b1/7b2、9b、12a–12e） | 已滿足 | 無 |
| P2 | B3-6d（移除 v4 rec）的去留 | 未滿足 | 使用者決定 U1 |
| P3 | 延後的 Windows 觀測（Orbbec、ORT 建置資訊、ITT/IPP、NumPy OpenBLAS、cv2.pyd） | 未滿足 | 9d；結果可能改 `CPU_GAP_NOTES` 與 Orbbec 段落，那會改到隨包的 known-gaps.md |
| P4 | cpu 帶 accepted_gaps 的條目（cpu-wheels 14 項、cpu-cpython libffi）的使用者決定 | 未滿足 | 使用者決定 U2（B3-10a） |
| P5 | `COMPONENT_VERSION` 維持 1.0.1 或升版 | 未定 | 建議維持 1.0.1：從未公開、最高版次為 0；升版會改 protocol.py 與簽署 pin |
| P6 | 隨包 `test-build-limitations.md` 是否就是 X 要用的版本 | B3-6c 已改 | 確認不再修改（日後再改就要再固定一次） |

P4 為什麼必須在 X 之前：gates 規定 open 條目不能宣告 accepted_gaps，揭露檔須以相同 hash 出現在該候選的 inventory；known-gaps.md 的 CPU 表依登記表的 accepted_gaps 寫「已接受／待確認」，且 base 與 cpu 兩包同一份。cpu 的 accepted_gaps 若在 X 之後才接線，X 內的揭露檔沒有 cpu 鍵，`known_gaps.py --check` 會失敗。實測（a13b 審閱）只有 `cpu-cpython`（1 項）與 `cpu-wheels`（14 項）有未知元件，其餘 cpu 條目沒有 accepted_gaps，只改登記表，可放在 X 之後。

## 3. 分階段計畫

編號避開已用的 B3-9b（未完成的 X 逐列驗收另稱 9b2）。

### 9-I：X 之前（不碰隨包內容，或只做決定）

**B3-9c 證據綁定稽核器**（GPT 或 coder；現在就能做，獨立 PR）
- 目標：把「每個非 open 條目、每份目錄引用的證據都屬於 X」做成可重跑的檢查，避開 A13c 陷阱。
- 範圍：新增 `scripts/candidate_binding_audit.py`、`tests/test_candidate_binding_audit.py`，並定義綁定清單 schema。不改 gates 語意、不改 `obligations.json` 狀態、不碰隨包檔。
- 驗收：
  1. 合成正例通過。
  2. 合成反例逐一被拒：舊 source_commit 的審閱；hash 正確但列內容來自舊候選（重現 A13c）；揭露檔不在候選內；有引用卻沒有規則；清單多列或少列；歷史觀測的原生檔 sha 與候選不符。
  3. 以 b17d51b 為 X 實跑一次報告模式，列出已知會失敗的引用（預期至少 `a12-fixed-review` 被 base-cpython、base-tesseract-models 引用）。此項只產報告。
  4. 完整回歸通過，同步 `EXPECTED_TESTS` 與 progress.json。
- 測試數預估 +10～14。
- 風險：CI 為淺層 checkout，拿不到 X 的 git 樹；「X 樹內 blob」規則分兩種模式：`--git` 在完整 clone 跑，CI 只驗清單內記錄的值。
- 可與 9d、12c2 程式部分平行；三者都會改 `EXPECTED_TESTS`，衝突時以實跑數字為準。

**B3-9d 延後的 Windows 觀測（工具＋hosted 實跑）**（GPT；現在就能做，獨立 PR）
- 目標：在固定鎖檔上實測稽核準備表的五項，事後比對 cv2.pyd、OpenBLAS DLL、ORT 原生檔的 sha 是否等於 X 審閱的列。
- 範圍：`scripts/cpu_native_observation.py`（基準改為參數；保存完整 `Trace:`、`Intel IPP:`、Orbbec 行；加 `onnxruntime.get_version_string()/get_build_info()`、`numpy.show_config(mode='dicts')`；記錄已載入模組路徑與 SHA）、對應 Linux 測試（假模組）、必要時 `microsoft-runtime-evidence.yml`。不改 `packaging/embedded/cpu-windows.json` 的版本分級，除非觀測另有結論。
- 驗收：hosted Windows run 成功並存入新證據目錄（README 記 run 編號、artifact digest、到期日）；cv2.pyd sha 與 b3c 舊值 `f1e76ab0…` 一致或差異有說明；結論只寫「建置宣告／實際載入／未觀測到」，不把字串當版本確認；若需改 `CPU_GAP_NOTES` 或 Orbbec 段落，**同一 PR 完成**。
- 只能在 hosted Windows 做（PR 觸發即可，不需 Environment）。測試數預估 +4～6。
- 風險：artifact 在本環境下載回 403，要讓 CI 把結果寫進 Checks 摘要，沿用 `candidate_review.decode_parts` 分片做法。

**B3-9e 預備候選 X0 乾跑**（協調者，hosted；只記錄，可不開 PR）
- 目標：在 9c、9d 合併後的 main 上找出「固定 X 會改到什麼」，提供 B3-10a 決定所需清單。
- 做法：推一個指向 main HEAD 的新分支；對 `windows-base-validation.yml` 與 `windows-cpu-validation.yml` 以 `workflow_dispatch` 跑，`candidate_source` 設該 SHA；從 Checks 還原兩份審閱；在 scratchpad 用暫時登記表副本（只換 `source_commit`）跑 `known_gaps.py --check`、gates、9c 稽核器；列出差異。
- 驗收：兩個 run 成功；產出四份清單：(a) cpu-wheels／cpu-cpython 的 unknown、(b) base 的 origin-known 列與 A13c 的差異、(c) known-gaps 重產差異、(d) 稽核器失敗清單；數字寫入給使用者的 B3-10a 決策表。
- 只能在 hosted Windows 做。測試數不變。

**B3-10a（使用者）**：只決定 cpu-wheels 與 cpu-cpython 的缺口是否接受並揭露，依據是 X0 清單與 9d 觀測。決定寫入 D 節並另存固定檔，供 `decision_source` 使用。

### 9-II：固定 X（一個 PR，比照 A13b 的 2a＋2b）

三步不能拆成不同 PR：若 X 的內容提交單獨合併，CI 仍用 a13b 審閱跑 `known_gaps --check` 與 gates，會轉紅。

**B3-9f 內容收斂提交（即 X）**（coder）
- 範圍：`scripts/known_gaps.py` 讓 known-gaps.json 也輸出 cpu 的 accepted_gaps 鍵（gates 已逐條目查鍵，base 不受影響）；用 X0 審閱加「目標登記表」（含 B3-11a：cpu-wheels、cpu-cpython 改 user_approved、accepted_gaps、decision_source）重產 known-gaps.json/.md。若 9e 顯示無差異且使用者不要 cpu 揭露，X 可直接是 X0。
- 驗收：重產後位元組等於 X 內版本（定點）；不改 vendor、授權原文、spec、鎖檔。

**B3-9g 在 X 上實跑**（協調者，hosted Windows）
- base 與 cpu validation 以 `candidate_source=X` 各跑一次（attempt 1）；下一個控制提交 S 加入 X 審閱後，跑 `microsoft-runtime-evidence.yml`（Microsoft 探測基準改成 X 審閱、cpu 原生觀測一起重跑）；建議再於指向 X 的分支以 `workflow_dispatch` 跑 `windows-cpu-test-catalog.yml`（簽署 job 因非 main 跳過），保存「四語＋測試通道」基本包的 bundle-provenance 摘要供 12f 使用。
- 驗收：run、job、artifact digest 與 UTC 到期日寫入 README；Setup 與 ZIP 的 sha 入表；沒有上傳任何產品。

**B3-9h 重綁與定點驗證**（coder）
- 範圍：新證據目錄 `docs/development-records/runs/b3-9-fixed-review-2026-12-xx/`（兩份審閱、gates、base 出口報告、綁定清單、稽核器輸出、manifest）；`obligations.json` 兩個 profile 的 `source_commit`；`packaging/embedded/{base,cpu}-windows.json`、`packaging/qt/6.12.0/thirdparty/catalog.json`、`packaging/microsoft/{base,cpu}-windows.json` 的 `source_commit` 與 source_review 引用；依綁定規則換掉過期證據；**base 依 A13c 方法重產逐列 origin-known**；同步基準常數與受影響測試（`tests/test_redistribution_gates.py`、`tests/test_microsoft_runtime.py` 內的 b17d51b／a13b 路徑）。**不改**：`base_test_build.py`、`windows-base-validation.yml` 的 B1b 固定值，與 `cpu_test_build.py` 的固定值（屬 12f）。
- 驗收：
  1. `known_gaps.py --check` 以 X 審閱通過，known-gaps.json/.md 的 sha 等於 X 審閱 inventory 中兩 profile 的對應列。
  2. gates：base exit 0，四旗標 (false,true,true,false)，`release_ready` 只被 `base-clean-machine-manual` 擋住；cpu exit 0，旗標寫實際值。
  3. 9c 稽核器對兩 profile 所有非 open 條目零失敗；open 條目只產報告。
  4. v6 ONNX 與字表在 X 的 cpu inventory 中 sha 等於稽核準備表記載；`inference.yml` 不在 ZIP 內；v4 rec 仍在且記明（除非先做 B3-6d）。
  5. 完整回歸通過，`EXPECTED_TESTS` 與 progress.json 同步，history-index 重建。
- 測試數預估 +2～5。
- 風險：md 重產後與 X 不同 → 回 9f 換新 X 再跑；base 新增列沒有分類會讓 base disclosed 掉成 false，合併前必須修正；CI artifact 只保留 7 天，純文字證據要在到期前存下。

### 9-III：X 之後（只改登記表與證據）

- **B3-9b2**（GPT 或 coder）：用 X 的 cpu 審閱做 28 列逐列對照（比照 A13c），`cpu-archives`、`cpu-source-attribution` 依證據改 evidence_complete。
- **B3-10b（使用者）／B3-11b（coder）**：決定並接線 cpu-microsoft（含 vcruntime）、cpu-geos、cpu-rapidocr-models、cpu-redistribution-decision；這些沒有 accepted_gaps，不必再固定 X。之後確認 cpu 預期向量，回寫 `cpu_test_build.py`。
- **B3-12c2** main 實跑排在 B3-9 之後（核准才用在 X 的內容上）；**12f** 排在 B3-9 與 12c2 之後。
- B3-6d 若在 X 之後才做：CPU ZIP 與 known-gaps.md 的模型表都會改，**兩個 profile 都要再固定一次**。

## 4. 稽核表逐條綁定 X 的機械化檢查

綁定清單（JSON，放 B3-9 證據目錄）規定：每個非 open 條目的每筆 evidence，以及每份目錄內部引用的 evidence，**恰好一列**，各指定一種規則；稽核器拒絕缺列、多列、未知規則、規則失敗。

| 規則 | 檢查內容 | 適用例子 |
| --- | --- | --- |
| `candidate-review` | `selection.source_commit == X`、`explicitly_pinned`、事件為 workflow_dispatch | 新的 base/cpu-source-review |
| `bundled` | 檔案 sha 等於 X 審閱 inventory 對應 bundle 路徑的 sha | known-gaps.json/.md、test-build-limitations.md、MODEL-NOTICE、PaddleOCR-LICENSE |
| `row-hashes` | 證據內每列 (path, sha256) 等於 X 審閱的列，且列集合與 X 的 origin-known 集合完全相等 | origin-known-review、evidence-assessment、b3a worker-originals |
| `native-sha` | 歷史觀測中被觀測檔的 sha 等於 X 的 native_files | a12d、a9b、b3c、9d 新觀測 |
| `x-tree-blob` | X 的樹中同一路徑 blob sha 等於引用的 sha（`--git` 模式） | LICENSE、原文、Microsoft Community 授權原文 |
| `decision-archive` | 只允許 `docs/history/status/` 的固定存檔 | A13、B3-10 決定存檔 |
| `catalog-source` | 目錄自身 `source_commit == X` 且 source_review 引用指向 X 審閱 | embedded、qt、microsoft 目錄 |

硬性規則：
1. 非 open 條目不得引用 `a12-fixed-review`、`a13b-fixed-review` 等舊審閱目錄，除非該列規則是 `row-hashes` 或 `native-sha` 並通過。目前 `base-cpython`、`base-tesseract-models` 仍引用 `a12-fixed-review-2026-11-18/base-source-review.json`，是 A13c 型殘留風險。
2. 稽核器輸出逐列結果表（通過／失敗／未執行）作為稽核準備表的填寫內容，人工只補「驗證方式」敘述。
3. 加一個 Linux 測試：以 repo 內 X 的證據跑稽核器，之後任何人改 evidence 卻沒重綁，CI 就轉紅（gates 抓不到，這是主要防線）。

## 5. 順序與平行

建議順序：**9c ∥ 9d ∥ 12c2 程式部分** → 9e（X0）→ 使用者 U1、U2 →（若 U1 選等待：B3-6d）→ **B3-9 PR（9f→9g→9h）** → 9b2 ∥ B3-10b/11b → 12c2 main 實跑（需 Environment 核准）→ 12f。

現在就能派 GPT 平行做：9c、9d、12c2 程式部分、PR 83 收尾。

## 6. 計畫層問題（planner 提出）

| 嚴重度 | 位置 | 問題 |
| --- | --- | --- |
| 必須修正（計畫層） | STATUS.md B3-10 列「B3-9 之後」與 B3-9 順序 | 與 gates 揭露規則衝突（見 P4）；B3-10/11 要拆 a（X 之前）與 b（X 之後） |
| 必須修正（B3-9 範圍） | `obligations.json` 的 base-cpython、base-tesseract-models evidence | 非 open 條目仍引用 A12 審閱；9h 要重綁或以 `row-hashes` 證明 |
| 建議修正 | STATUS.md A、C 節 | 未反映 PR 94 已合併 |
| 建議修正 | progress.json 測試總數 | 與 `EXPECTED_TESTS`（1543）不同步 |
| 小問題 | `cpu_native_observation.py`、`microsoft_runtime.py`、`known_gaps.py` | 基準寫死為 a13b 路徑，重綁時一起改 |

## 7. 未驗證

- X0／X 的 known-gaps 重產是否與現有檔案相同（要看 9e）。
- 鎖檔沒變，a12d、a9b、b3c 的原生檔 sha 很可能仍等於 X 對應檔，僅為推論，靠 9e 或 9h 的 `native-sha` 規則確認。
- base 審閱在 X 會多出幾列 origin-known。
- 測試通道版基本包的 bundle-provenance 能否在非 main 分支由 `windows-cpu-test-catalog.yml` 取得完整摘要（該 workflow 無 `candidate_source` 輸入，綁定方式是 `GITHUB_SHA == X`）。

## 8. 需要使用者決定

**U1：B3-9 要不要等 B3-6d（真實簡中掃描）？**
- 建議：**不等**。先用「v4 與 v6 並存」固定 X，掃描交回後再做 B3-6d，之後把 base 與 cpu 再固定一次（9c 稽核器可重用，成本低）。若掃描幾天內就能交回，改「等」比較省事。
- 另需回答掃描在哪裡跑：建議在本環境離線跑，掃描檔不放進 repo。

**U2：cpu 的 14 項 wheel 未知元件與 libffi 只有建置宣告，要不要比照基本包 A13-3／A13-4「接受並在隨包揭露」，且在固定 X 之前決定？**
- 建議：**要，在 X 之前決定**（依 9d 觀測與 9e 清單；可等清單出來再答）。
- 這不代表允許上傳（B3-13 Q1 仍 A，公開開關關閉）。
- 若選「暫不決定」：cpu 在 X 上維持全 false，12f 只能出報告，日後要公開必須再固定一次。

## 9. 建議下一步

1. 更新 STATUS（PR 94 已合併；B3-10/11 拆 a／b；寫入本計畫順序要點）與 progress.json 測試總數。
2. 9c、9d 交 GPT（或 coder），兩個獨立 PR 平行；12c2 程式部分可同時進行。
3. 向使用者問 U1、U2。
4. 9c、9d 合併後，協調者跑 9e（X0）。
