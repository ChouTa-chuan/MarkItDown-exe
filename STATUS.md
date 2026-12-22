# 現況

更新：2026-12-22（台北，F 收尾）｜程式 0.19.1／架構 0.4

開工只需要讀 [AGENTS.md](AGENTS.md) 和這份檔案。測試數、里程碑等數字只記在 [docs/progress.json](docs/progress.json)（[進度頁](docs/progress.html)），這裡不重抄。要追溯過去的做法或失敗，查 [歷史索引](docs/history-index.md)。

專案目標：把 Microsoft MarkItDown 做成一般人可安裝使用的 Windows 桌面應用程式，採「基本安裝包＋選配元件管理」。背景與模組責任見 [PROJECT_HANDOFF.md](PROJECT_HANDOFF.md)（背景資料，非必讀）。

## A. 分支與 PR

| 項目 | 狀態 |
| --- | --- |
| `main` | 同步 `9507140`（PR 152、154 亦已合併；F1～F7d 全部合併：F1～F6＝PR 137、139、140、141、142、143、144、145；F7a＝147、F7b＋F7c＝150、F7d＝151；PR 153 大階段 C 證據亦已合併）。B3-6d 全部完成。 |
| 本輪分支 | 開啟中的 PR：GPT 的 PR 83（未動）；F8 計畫分支 `claude/f8-plan`（非編號、純文件，不合併直到使用者說）。固定 Y 分支 `claude/f7a-y-f411afa`、固定 X′ 分支 `claude/b3-6d3-x-69d3a7c` 與固定 X 分支不再推進。 |
| 下一棒 | B3 工程階段完成；B3-13 暫不上傳（使用者 2026-12-12）。稽核 `--git` 已知失敗只剩 Qt 目錄 2 列（K2 例外，Qt 目錄是隨包位元組，不得加來源審閱鍵）。**B4 與大階段 C 缺正式交付途徑**，需使用者決定上傳（B3-13）或另定方式；乾淨機驗收（base、cpu）需使用者的 Windows 機器。X′ 保存 provenance 2027-03-12T20:19:24Z 到期，已排 2027-02-03 提醒請使用者決定。 |
| 固定來源 | **Y ＝ `f411afaa50c3d5358b28c6ff6e5017cbd524e118`**（F7a～d，取代 X′ 為現行候選）：審閱 [f7a-y-review](docs/development-records/runs/f7a-y-review-2026-12-21/README.md)（base run 50716601512、cpu run 50716603500）；觀測與保存 provenance [f7b-y-observations](docs/development-records/runs/f7b-y-observations-2026-12-22/README.md)（run 50987319350，artifact 17516657525，到期 2027-03-22T06:08:14Z）；重綁 [f7c-rebind](docs/development-records/runs/f7c-rebind-2026-12-22/README.md)。固定分支 `claude/f7a-y-f411afa` 不再推進。下方 X′ 為前一候選（歷史）。
| 固定來源 | **X′ ＝ `69d3a7c4655ebf5bcea5aa8023ff6e4e118023d8`**（B3-6d-3；審閱 [b3-6d3-xp-review](docs/development-records/runs/b3-6d3-xp-review-2026-12-12/README.md)：base run 49018963787、cpu run 49018965626；保存 provenance run 49021511671，artifact 16636901959，到期 2027-03-12T20:19:24Z）。X ＝ `4807d0c8…` 與其 provenance（到期 2027-03-10）不再被 main 引用，只留歷史證據。 |

## B. 這個階段完成了什麼

- **大階段 C：base 乾淨機實機驗收完成（2026-12-22，Y 自建 Setup，與 F7e 合併；證據待使用者確認，尚未關閉任何條目）**：使用者用 Y（`f411afa`）自建 Setup（102,542,240 位元組，SHA-256 `38ed9e09…ed87d`，建置摘要 `build_complete: true`），在另一台實體 Windows 11（組建 10.0.26300 預覽版、Defender、無 Python／Git／Inno／WSL、**有 VC++ 執行階段**）的新標準帳戶測試：雜湊相符、無 SmartScreen、無管理員提示、安裝 1 分鐘內、斷網後首次啟動、自我檢查結束碼 0（`complete`、`native_ocr_verified` 皆 true）、**無 cmd 視窗（F1 實機確認）**、檔名去副檔名與自動編號（F2）、四語 OCR 與 X′ 數字相同、中文路徑、PDF 圖片另存、快速模式版面裁切、修復、移除（留空根資料夾）、重開機後離線轉換皆通過。**限制與未驗**：Word／PowerPoint／Excel 圖片另存未測；精準模式裁切無正面案例（測試 PDF 唯一的向量圖在被判為 OCR 的第 2 頁，依設計不裁）；裁切結果範圍被截斷；本機 RAM 64 GB 無法驗證預算限制；單一機器、預覽組建。**缺陷**：快速模式轉掃描檔輸出 0 位元組空檔卻顯示「完成」且無警告（專案總管建議列 F8 必修，待使用者決定）。新回饋（未排程）：檔案清單無 Delete 鍵與右鍵選單、預覽無法清除、輸出資料夾預設不是來源資料夾、另存圖片不適用掃描頁無提示。證據：[stage-c-base-clean-machine-2026-12-22](docs/development-records/runs/stage-c-base-clean-machine-2026-12-22/README.md)。**`base-clean-machine-manual` 維持未關閉**，須使用者看過證據後明確確認（並於 D 節留下原文）才能改狀態；cpu 本次未測。
- **base 冒煙測試（2026-12-15，非乾淨機）**：使用者自建 Setup（X′ 內容，SHA-256 `545a82e1…2338`），在日常機新建標準帳戶安裝：雜湊相符、無 SmartScreen、無管理員提示、自我檢查 complete、離線啟動、原生 PDF 與中文路徑、修復、解除安裝（留空根資料夾）皆通過；OCR 繁中／英通過、日文需手動選語言、韓文有誤字；RAM 低於保留量時逾時失敗。重開機後轉檔未測。**不等於乾淨機驗收**（機器有 Python、Git、VS Build Tools、WSL），`base-clean-machine-manual` 維持未關閉。證據：[b3-win-smoke-2026-12-15](docs/development-records/runs/b3-win-smoke-2026-12-15/README.md)；使用者回饋整理：[user-feedback](docs/user-feedback-b3-win-smoke-2026-12-15.md)（未排程）。
- **B3-6d 完成（6d-1～6d-4）**：公開簡中範例（XFUND 50 頁為主）比較 v4／v6：合計字元錯誤 v6 1738 對 v4 1886，逐頁嚴格判定未通過（18 頁 v6 較多）；使用者決定限制文字改為「簡中僅以公開範例驗證」、v4 保留（見 D 節）。PR 122 改文字；X′（69d3a7c）只改 MODEL-NOTICE 第 47 行與連動雜湊；hosted 審閱、觀測（run 49021511671，含保存 provenance）、cpu 建置工具稽核（run 49021737119）與重綁（6d-3e）已完成：綁定清單 722 列，稽核 `--git` 通過 722／失敗 4（與 9h 相同，含 cpu 專用探測與 cryptography 新觀測 hosted 未產生）／未執行 2；旗標 base、cpu 皆 (F,T,T,F)。證據：[xp-review](docs/development-records/runs/b3-6d3-xp-review-2026-12-12/README.md)、[xp-observations](docs/development-records/runs/b3-6d3-xp-observations-2026-12-12/README.md)、[6d3e-rebind](docs/development-records/runs/b3-6d3e-rebind-2026-12-12/README.md)、[6d-1](docs/development-records/runs/b3-6d1-public-zh-hans-scan-2026-12-12/README.md)。6d-4（[證據](docs/development-records/runs/b3-6d4-xp-report-2026-12-12/README.md)）：X′ 的 base 重建（run 49028474104）與 cpu 報告（run 49026709696，13 項通過，旗標 base、cpu 皆 (F,T,T,F)）已重跑，只報告；cpu 簽署依使用者決定未做並取消 run。未上傳、未簽署。
- **B3-6d5 cryptography 新觀測**：hosted run 49082503964（main `256f167`）的觀測含完整路徑 `cryptography/hazmat/bindings/_rust.pyd`，二進位雜湊與舊 a9b 觀測相同；已接進證據（[b3-6d5](docs/development-records/runs/b3-6d5-cryptography-observation-2026-12-13/README.md)）與登記表，稽核 `--git` 通過 723／失敗 3（Qt 目錄 2 列、cpu microsoft redist_probe）／未執行 2。`packaging/embedded` 不進安裝包，不影響 X′；規則未放寬。
- **B3-6d6 cpu 專用探測**：PR 127 把 `microsoft_runtime.py --profile cpu` 接進 evidence workflow；hosted run 49193899373（main `6ce8493`）產出 6 檔探測，已接進證據（[b3-6d6](docs/development-records/runs/b3-6d6-cpu-microsoft-probe-2026-12-14/README.md)）與 `packaging/microsoft/cpu-windows.json`（不進安裝包）。稽核 `--git` 通過 724／失敗 2（Qt 目錄）／未執行 2；規則未放寬。

- **B3-12 完成（12f1～12f4b，12c2 簽署）**：固定候選 X 的重建與對照已在 hosted runner 實跑，只報告、不上傳。(1) base（12f2，run 48708646825）：1774 檔路徑集合相同、pure modules 雜湊相同、19 條確切路徑生成檔差異、accepted；[證據](docs/development-records/runs/b3-12f2-base-x-rebuild-2026-12-11/README.md)。(2) cpu＋測試通道 base（12f4，run 48960562452）：13 項全通過；第一次實跑（run 48713328775）有 4 項對照未通過，原始失敗保留在證據 README，修正為 PR 117；[證據](docs/development-records/runs/b3-12f4-x-cpu-report-2026-12-12/README.md)。(3) 12c2：使用者 2026-12-12 在 GitHub 核准 `cpu-test-signing`，簽署 job 成功（簽署 JSON 僅為報告，ZIP 未上傳）。限制：X 的 cpu ZIP 描述檔未保存、測試通道 PYZ 未解析、`MarkItDownOCRWorker.exe` 例外為推論；重建 Setup 與原件位元組不同（預期）。

- **B3-11（PR 111；其後 B3-11d 已使 cpu 旗標成為 (F,T,T,F)）**：依使用者 2026-12-10 決定（B3-10b、B3-10c，見 D 節與存檔）把 cpu-microsoft、cpu-geos、cpu-rapidocr-models 轉 user_approved（只代表隨包揭露，不代表允許上傳），各補 evidence，三個決定的 quote 逐字引用存檔。cpu 旗標 (F,T,F,F)：`runtime_sbom_disclosed` 阻擋清空；`redistribution_approved` 只剩 cpu-redistribution-decision；base 不變。綁定稽核（本機 `--git`）通過 709、失敗 4（既有規則限制）、未執行 3。隨包位元組不變（known-gaps 兩檔 sha 不變），不需要重新固定 X。限制：cpu-geos 替換驗收未以 X 重跑；Microsoft DLL 包內目前只有登記表記錄，揭露文字延到 B3-6d。[證據](docs/development-records/runs/b3-11-cpu-approvals-2026-12-10/README.md)

- **B3-9b2 完成**（PR 104、105、107、108、109）：X 的 provenance 已保存（run 48575942719，artifact 16419199061，90 天；[證據](docs/development-records/runs/b3-9b2a-retained-provenance-2026-12-10/README.md)；首次 dispatch 因子集上限 8 MiB 失敗，PR 105 修正）。cpu 內嵌觀測與建置工具稽核經 Checks 註解取回（hosted run 48590085160）：`pyz_sources`、`base_library_members` 皆空，application 13 模組（第 13 個為 `geos_replacement`）逐一對 X 樹相符；cpu-source-attribution 與 cpu-archives 轉 evidence_complete（不需使用者決定）。證據：[b3-9b2b-cpu-attribution](docs/development-records/runs/b3-9b2b-cpu-attribution-2026-12-10/README.md)、[b3-9b2b-cpu-runtime-archives](docs/development-records/runs/b3-9b2b-cpu-runtime-archives-2026-12-10/README.md)。cpu 四旗標仍皆 false；`runtime_sbom_disclosed` 阻擋剩 cpu-geos、cpu-microsoft、cpu-rapidocr-models；base 旗標不變。

- **B3-9 重新固定候選 X（PR 103）**：X＝`4807d0c`，內容只改 `obligations.json`（cpu-cpython、cpu-wheels 依使用者 2026-12-09 決定接線 B3-11a：libffi 1 項、14 項未知元件接受並隨包揭露，**不代表允許上傳**）與 `known-gaps.json`／`.md`（JSON 新增 cpu 兩鍵，base 鍵不變）。9f-R 查驗無必須修正。9g：固定分支上 base（run 48528880299）與 cpu（run 48528884732）hosted 驗證成功，兩份審閱還原後雜湊與分片相同；9g-3 預檢（用 X 審閱重產 known-gaps）與 X 已提交檔逐位元組相同，不必換 X'。9g-4：S1（`0eda06b8`）上跑微軟探測、內嵌執行期與 cpu 原生觀測成功（run 48533228114）。9h：登記表與 embedded／microsoft／qt 目錄 `source_commit` 改為 X，證據換成 X 審閱與 S1 觀測，移除 `rapidocr-onnxruntime`、`flatbuffers` 兩個過期選擇器，重寫 origin-known 與 evidence-assessment，候選綁定清單 688 列。機械檢查：K1（X 之後無 `src/`、`vendor/`、鎖檔、模型、授權、known-gaps 變動）、K2（X 審閱涵蓋的隨包位元組只有 Qt 目錄檔變動，且只差 `source_commit` 一行）、K3（`known_gaps.py --check` 兩個 profile 一致，json sha 仍 `db18f348…b144`）通過；gates base 旗標 (false, true, true, false)、`release_ready` 只被 `base-clean-machine-manual` 擋住；cpu 四旗標皆 false，accepted_gaps 含 cpu-cpython（1）與 cpu-wheels（14），`runtime_sbom_disclosed`、`redistribution_approved` 的阻擋不再含這兩條目。K4（PR CI 重建與 X 審閱逐列比對）通過：路徑集合、每列分類與待審理由、旗標逐列相同，雜湊差異只在建置產生物（base 19、cpu 5，三次建置之間本來就各不相同）與 Qt 目錄檔；計畫寫的「cpu 完全相同」過強，已修正判準，見 [K4](docs/development-records/runs/b3-9-k4-2026-12-10/README.md)。[X 審閱](docs/development-records/runs/b3-9-x-review-2026-12-10/README.md) · [9g-4 觀測](docs/development-records/runs/b3-9g4-runtime-evidence-2026-12-10/README.md) · [9h 重綁](docs/development-records/runs/b3-9h-rebind-2026-12-10/README.md)
- **B3-9c2／B3-9f0 已合併**（PR 101、102）：稽核器 `review-derived` 規則；`known_gaps.py` 在 cpu 條目 `user_approved` 且 `accepted_gaps` 非空時輸出 cpu 鍵並與 `derive(cpu)` 比對，`model_license_rows` 只排除等於 v6 pin 的 ONNX，新增 `--base-review`／`--cpu-review`。

- **B3-6 前置調查**：已完成模型授權證據、字表隨附與 v4 去留的調查及審閱，使用者決定見 D 節。[調查報告](docs/development-records/runs/b3-6-research-2026-12-04/README.md)

- **B3-5**：新增 CPU 已知缺口與補充原文揭露，逐檔核對 Decision A 模型授權。B3-9 會用新候選重新核對實際隨包指紋。[證據](docs/development-records/runs/b3-5-cpu-known-gaps-2026-12-03/README.md)

- **B3-7b1**：信任政策、離線管理、入口與正式包隔離已合併（PR 67）。[證據](docs/development-records/runs/b3-7b1-test-channel-2026-12-03/README.md)

- **B3-7a 設計複查修訂**：將 hosted Windows 與實機交付分開，制定不傳輸 ZIP 的雙 job 簽署與配對驗收，補齊 Windows 金鑰操作及版次復原規則。[設計說明](docs/development-records/runs/b3-7-cpu-channel-design-2026-11-24/README.md)

- **B3-3**：替換預設關閉。選配元件管理立即儲存同意設定，主程式只在明確啟用時傳入參數。hosted Windows 已證明相同檔名、不同 SHA-256 的 GEOS 可預載。凍結 worker 已通過受管改檔拒絕、替換 OCR、損壞拒絕與移除恢復。[驗收證據](docs/development-records/runs/b3-3-geos-replacement-2026-11-21/README.md)

- **B3-2a 已合併**（PR 59）：Pillow 與 pyclipper 原文補件 II。[證據](docs/development-records/runs/b3-2a-pillow-pyclipper-notices-2026-11-21/README.md)

- **B3d**：查證固定 CPU worker 的建置工具檔案、Python 封存與實際啟動。setuptools、pip 和 hook 套件保留授權／套件資料，未見其可匯入封裝；PyInstaller 啟動器負責啟動凍結程式。資產調整留到 B3 確認。[逐檔證據](docs/development-records/runs/b3d-cpu-build-tools-2026-11-21/README.md)

- **B3b4／B3b5**（PR 48、50）：使用者決定識別模型候選改以 PP-OCRv6 small 為主並開放 Hugging Face 主機。官方 v6 small、v5 mobile 的 ONNX 已取得並核對雜湊，模型卡宣告 Apache-2.0（LICENSE 連結失效，屬模型卡宣告、非獨立授權文件）。官方檔與先前評估的 RapidOCR 轉檔版辨識逐字相同（135／135），所以 B3b3 的評估數字同樣適用。官方檔**沒有內嵌字表**，採用時要附外部字表。v6 簡中整體不輸 v4，但三個條件多 6 個編輯（多為全形半形標點）；v5 簡中在雜訊與 JPEG 條件明顯較差，排除。[B3b4](docs/development-records/runs/b3b4-v6-official-provenance-2026-11-20/README.md)、[B3b5](docs/development-records/runs/b3b5-official-onnx-rerun-2026-11-20/README.md)
- **B3c 已合併**（PR 47）：[查驗證據](docs/development-records/runs/b3c-cpu-native-review-2026-11-20/README.md)。LibYAML 0.2.5 原文及其餘待補原文列入 B3；使用者決定 GEOS 設計受支援替換路徑、CPU Microsoft 維持現狀並另存再散布依據。

- **B3c 查證內容**：逐一核對固定 CPU 候選的原生 wheels、GEOS 原文與外部載入、Microsoft DLL 來源及簽章。LibYAML 0.2.5 原文及其餘待補原文列入 B3；LGPL 與 CPU Microsoft 做法待使用者決定。[查驗證據](docs/development-records/runs/b3c-cpu-native-review-2026-11-20/README.md)

- **B3b2**：以固定的繁中、簡中及英文合成圖，對照 PP-OCRv4、v5 mobile、v6 small 及繁中 v3 封存版。涵蓋內文、表格、標題與小字，逐份保留字數、編輯距離和 OCR 原始輸出。使用者選定 v5 mobile 方向，正式採用前先完成 B3b3。[B3b2 評估](docs/development-records/runs/b3b2-expanded-ocr-evaluation-2026-11-20/README.md)
- **B3b3 證據**：PR 46 已合併來源分級與模擬掃描。真實公開掃描與官方權重／字表授權仍待查，現有證據尚不足支持直接換成 v5。[B3b3 證據](docs/development-records/runs/b3b3-v5-provenance-scan-2026-11-20/README.md)

- **B3b**：核對固定 CPU 候選的三個 ONNX 與 `config.yaml`，保存 PaddleOCR 授權原文、Paddle 與 ONNX 來源及尚缺的轉檔與授權適用證據。Linux CPU 對照 v5 mobile、v6 small、繁中 v3 與現有模型。兩 profile 的 gates 皆通過、旗標與阻擋清單維持原值。[B3b 證據](docs/development-records/runs/b3b-ppocr-model-review-2026-11-20/README.md)

- **B3a**：用鎖定 wheel 的版本與 METADATA，將已在固定 CPU 候選裡的兩份原文綁回各自的套件，包內 provenance 也會重驗。比對資產目錄後，只有既有 `installed-manifest.json` 改變。兩 profile 的 gates 通過，`cpu-flatbuffers` 已完成，`cpu-rapidocr-models` 保持 open，CPU 四旗標仍為 false。[證據](docs/development-records/runs/b3a-cpu-original-notices-2026-11-20/README.md)

- **B1b 完成完整逐檔對照試跑**（PR 38，run 44613509068）：已核原始 provenance SHA-256、完整路徑集合及純 Python 模組清單雜湊，逐項列生成檔差異與原因。產品與報告帶對照摘要並由 BUILD-INFO 綁定；實際報告 artifact 已回讀核對。[本輪證據](docs/development-records/runs/b1b-content-equivalence-2026-11-20/README.md)
- **B1b 已從 main 公開一次**（run 44659294752）：完整逐檔對照、安裝生命週期 SHA 與上傳條件通過。API 確認只有測試包及報告，資訊已寫進[證據 README](docs/development-records/runs/b1b-content-equivalence-2026-11-20/README.md)與 manifest。PR 41 已合併，`PUBLIC_UPLOAD_ENABLED` 已關閉。

- **大階段 A 收尾**：Claude planner 2026-11-19 整體複查 A1–A13c 全部通過、無必須修正。gates 以 A13b 審閱實跑：base `runtime_sbom_disclosed`、`redistribution_approved` true，`runtime_sbom_complete`（10 條已接受缺口）與 `release_ready`（只差大階段 C 的 `base-clean-machine-manual`）false；cpu 四旗標 false。基本包每個檔案以「已知或經使用者接受並隨包揭露」說得出來源、版本與授權義務。
- 相關 10 個測試模組 176 項在 planner 環境通過（`test_qt_notice` 1 項因無 PySide6 未執行）；完整 941 項回歸本輪未重跑，沿用 progress.json 來源提交。
- run 44307725980（PR 31 合併後的 main push）Windows 失敗位於升級測試重建前一版 990e600 的驗收；同一棵樹在 PR head 與後續兩次 main push 都通過，判定為間歇性問題，不影響 B1b。2026-11-20 查明：前一版建置成功，只有前一版自己固定的 GUI 視窗開啟檢查在 25 秒內未等到視窗。PR 40 只加診斷：保存前一版 gui.log，目前版本自身的等待放寬為 60 秒；前一版驗收仍為 25 秒，見 C 節（[證據](docs/development-records/runs/run-44307725980-gui-timeout-2026-11-20/README.md)）。
- 順帶修正過時敘述：progress.json m5、`docs/redistribution-gates.md` 的旗標現況、accepted_gaps 與 A16 編號。

- **B2 已補修**：加入受管 CPU OCR 安裝、辨識、移除與使用者資料保留，並補上乾淨機、離線、已知限制、測試樣本與修復／移除雜湊證據。[驗收表](docs/stage-c-acceptance.md)

## C. 未完成、阻擋與下一步

**整體規劃**（每個編號一個 PR，CI 通過且查驗完成即合併）

| 大階段 | 編號與任務 | 狀態 |
| --- | --- | --- |
| A 關閉來源與再散布缺口 | A1–A7（PR 5、6、8–13） | 完成 |
| | A8 義務登記表與旗標判定規則：新增 `packaging/redistribution/obligations.json`（分 base／cpu，每項含 id、對應的 review_reason 或檔案群、所需證據、狀態、使用者決定出處）、`scripts/redistribution_gates.py`、測試與 `docs/redistribution-gates.md`（三旗標定義；寫明 `unresolved_files` 是「無 wheel 擁有者」的計數，不是要歸零的指標）。旗標改由條目推導，不再只是常數。順帶修正 `scripts/license_inventory.py` render() 兩句過時文字（「Tesseract 執行檔尚未隨 Windows 包發佈」「完整 Windows 二進位檔尚未建置」）並重產 `third-party.md`。驗收：以 A6 的 base／cpu source-review 為輸入，每個原生檔與 review_reason 各對到恰好一個條目，未對到者拒絕；標「使用者已核准」卻無決定出處者拒絕；現況輸出三旗標皆 false 並列出未關閉條目；不動 spec、打包內容與既有計數口徑；限制為單一 JSON 加一支檢核腳本，避免過度設計 | 完成（PR 15） |
| | A8b 義務登記檢核補強：決定出處限固定存檔 D 節的使用者決定列、反向檢查 stale selector、release_ready 綁定 `stage-c-` 證據、結構封閉與 schema 2（使用者決定插入於 A9 之前） | 完成（PR 16） |
| | A9 基本包 wheel 內含第三方元件目錄（非 Qt、非 Microsoft）：元件名稱、版本、版本依據分級、來源與隨包原文；未知者保持 open | 完成（PR 18） |
| | A9b cryptography 內含 OpenSSL 原文隨包：A9 查得 `cryptography/hazmat/bindings/_rust.pyd` 有 `OpenSSL 4.0.3` 字串（靜態併入），wheel 未附原文。使用者已同意補：以固定上游來源（OpenSSL 對應版本標籤的 LICENSE 原文，記來源網址、版本依據與 sha256）加入隨包授權資料，接到既有原文管線與目錄（`packaging/embedded/base-windows.json` 的 openssl 元件），補缺檔／改內容反例；版本仍須有依據，不能只憑字串就標成 wheel-declared（可新增分級需先說明）。會改變安裝包內容（使用者已同意） | 完成（PR 21，9360a54）；六項 CI 與查驗通過 |
| | A10 Microsoft 執行期逐檔對照（基本包 14 檔：根目錄 3、PySide6 5、shiboken6 4、numpy.libs 與 pandas.libs 各 1 個改名的 msvcp140）：收集來源、PE 版本、簽章、與官方 Redist 同名檔雜湊比對、適用條款文件；改名複本單獨標示；review_reason 改由登記表狀態控制。條款是否允許由使用者在 A13 決定 | 完成（PR 20）；Microsoft 條款已由 A13 使用者決定，A13b 已接線 |
| | A11 Qt 內含第三方（qt_attribution）、建置資訊（`QLibraryInfo.build()` 等）與「可替換 Qt」驗收（hosted Windows CI：替換 DLL 後可啟動、移除 Qt6Core 後啟動失敗，標明非實體機）；更新 `qt-lgpl-notice.md`。LGPL 做法是否足夠由使用者在 A13 決定 | 完成工程與 hosted Windows 驗證（PR 22）；LGPL 做法已由 A13 使用者接受，A13b 已接線 |
| | A12 以 A8–A11 完成後的 main 重新固定候選，產出基本包出口報告；`runtime_sbom_complete` 依 A8 定義推導，不得人工改寫。**順帶整理 `docs/progress.json`**：把 `previous_*` 等舊紀錄鍵搬到 `docs/history/`（搬移，不刪除內容；使用者已同意）。**不做打包減量**（使用者決定） | 完成（PR 23） |
| | **A12b 證據接線**（使用者已同意）：把已存在的證據接進 `obligations.json`，不改安裝包。(1) `base-source-attribution`、`base-archives`、`base-own-mit-binding` 以既有證據改為 evidence_complete，每條 evidence 用路徑加 hash 引用；30 個 origin-known 列（A12 base-source-review 的 classification）各寫對照理由，存於新證據目錄 `docs/development-records/runs/a12b-evidence-wiring-*/`。(2) `base-cpython`、`base-tesseract-models` 補上 evidence 引用（後者引用 `packaging/native/minimal-windows.json`、minimal-notices、`src/desktop_app/data/ocr-four-languages.json`、A12 classification），狀態維持 open。(3) **`base-cpython` 改為 `requires_user_decision: true`**（使用者同意，供 A13-3）。(4) 從微軟官方取回 **VS2022 Community 授權原文**（記來源網址、取得日期、sha256），存入證據目錄，並寫白話摘要標出與再散布有關的段落（可散布程式碼、使用資格）；只陳述條文，不判斷是否適用。(5) 順帶修正：`base-wheels-cryptography` required_evidence 裡已過時的 openssl 字樣、progress.json m5 描述、`packaging/microsoft/base-windows.json` limitations 的「fixed A6 source」敘述（只改敘述，事實欄位不動並同步 hash）、`base-exit-report.json` 註明 `base-clean-machine-manual` 要到大階段 C、測試名稱 `test_actual_a6_profiles_have_exact_coverage_and_false_flags` 改成符合實際輸入。驗收：gates 重跑 base／cpu exit 0、三旗標 false，runtime_sbom 阻擋清單由 14 條減少並在 PR 列出；改 evidence hash 的反例被拒；完整回歸與 EXPECTED_TESTS 同步；不動 spec、打包內容、鎖檔、既有計數，以及任何已是 `requires_user_decision: true` 條目的狀態 | 完成並 Merge（PR 26，4f30196）；五條 CI 與查驗通過 |
| | **A12c 揭露式關閉規則**（使用者已同意，A13-0）：`runtime_sbom_complete` 維持嚴格（有任何未知元件就是 false）。新增推導旗標 `runtime_sbom_disclosed`：不得有 open 條目；凡含 unknown 或僅建置宣告的條目，必須是 `user_approved`，並且有 `decision_source`、`requires_user_decision: true`、新鍵 `accepted_gaps`（逐一列出被接受的元件 id，必須與目錄的 unknown 清單完全相等），evidence 至少一筆指向隨包揭露檔（例如 `src/desktop_app/data/licenses/known-gaps.json`），且該檔以相同 hash 出現在候選 source-review 中。`redistribution_approved` 的前提由 `runtime_sbom_complete` 改為 `runtime_sbom_disclosed`；gates 輸出列出 accepted_gaps。`embedded_components` 的「unknown 必須 open」改為「open，或符合上述條件的 user_approved」。schema 升為 3、結構仍封閉；規則同時適用 cpu。驗收：合成反例（accepted_gaps 與 unknown 不等、缺 decision_source、缺揭露檔、揭露檔不在候選或 hash 不同）皆拒絕；合成全揭露正例 `runtime_sbom_complete` false、`runtime_sbom_disclosed` 與 `redistribution_approved` true；實際 A12 輸入三旗標仍 false；現有條目狀態不改 | 規則及回歸完成（PR 27）；最終整合見 PR，完成後停止 |
| | **A12d wheel 內含元件執行期版本觀測**（使用者 A13-4 選 b）：對有版本 API 的元件（例如 lxml 的 libxml2／libxslt、Pillow 的 raqm／fribidi，coder 先查哪些真的有 API）以 hosted Windows CI 觀測，比照 A9b 以 bytes 綁回 A12 原生檔，改為 runtime-observed；查不到者維持 unknown。不改安裝包。驗收：每個改為 runtime-observed 的元件都有 Windows 觀測且對應 .pyd／.dll 的 sha256 等於 A12 原生檔；反例（bytes 不符、未觀測卻標已知）被拒；gates 兩 profile exit 0、三旗標 false | 完成（PR 30） |
| | A13 使用者確認基本包門檻：A13-0～A13-7 **已由使用者決定（2026-11-18，見 D 節逐條）**。各條目已於 A13b 依決定接線 | 決定已記錄並由 A13b 實作 |
| | **A13b 依決定調整並重新固定候選**（使用者已同意以下打包變更）：(1) 根目錄 `vcruntime140.dll`、`vcruntime140_1.dll` 改用 Visual Studio 官方 Redist 版本（A13-1 b），在 CI 驗證程式仍正常執行；numpy／pandas 改名複本與 Qt 9 份照現狀揭露。(2) 新增隨包揭露檔 `src/desktop_app/data/licenses/known-gaps.json`：依 A12c 規格逐條列出被接受的未知元件（A12d 之後的 wheel unknown、libffi 建置宣告、Qt 85 個未知 attribution 等），並新增測試版限制說明（A13-6 草稿，見 D 節）。(3) 依 D 節決定列寫入各條目的 `decision_source`（引用本輪存檔）、`accepted_gaps`，改為 `user_approved`；每個條目各引用一列，查驗時人工比對條目 id 與範圍。(4) 以 workflow_dispatch 重新固定候選、重組 source-review；在新候選上重跑 Microsoft 探測，把 A12 放寬的 `check_catalog` 收回為「探測基準等於登記表來源」並補反例。(5) gates：base `runtime_sbom_disclosed` 與 `redistribution_approved` 推導為 true（cpu 仍 false），`runtime_sbom_complete` 仍 false，`release_ready` 仍 false（需大階段 C）。不做 B1 上傳 | 完成（PR 31） |
| | **A13c 以 A13b 候選重產逐列來源對照**（reviewer 建議）：`base-source-attribution`、`base-archives`、`base-own-mit-binding` 本輪前引用 A12 審閱與 A12b `origin-known-review.json`；本候選 30 個 origin-known 列中 6 列 sha256 已變（4 個建置產生檔、2 個根目錄 vcruntime——後兩列 A12b 的理由「來自 CPython、PE 14.42」已不正確，實際 bytes 由 base-microsoft 目錄涵蓋）。以 b17d51b 審閱重產逐列對照並更新三條 evidence；不改條目狀態與旗標。gates 不會偵測此類過期 | 完成（PR 33）；大階段 A 經 planner 複查無必須修正，2026-11-19 收尾 |
| B 測試版安裝包 | **B1a 測試版產出準備**：寫好以 CI artifact 產出基本包測試版的流程，來源固定為 A13b 候選 b17d51b，產物附提交、版本、安裝包 sha256、隨包授權原文清單、`known-gaps`、測試版限制說明；artifact 保留 **30 天**（使用者決定）。以 workflow_dispatch 試跑驗證產物內容，**試跑不上傳安裝包**（只上傳報告），不建 Release 或 tag | 完成（PR 34）；公開上傳仍停用 |
| | **B1b 測試版公開產出**（交 Codex）：以 B1a 流程從 main 產出並公開上傳安裝包 artifact（保留 30 天）。驗收（planner 建議、使用者 2026-11-19 同意做法）：(1) **逐檔對照**：下載 run 44295039865 `windows-base-validation-reports` 的 `bundle-provenance.json`（sha256 `b7fa49e6df55…`，即 base-source-review.json 的 `provenance_report_sha256`；**2026-11-25T11:45Z 到期**），先核 sha，再與重建 bundle 的 inventory 比對：路徑集合相等、明列且附理由的生成檔例外外 bytes 全同、`pure_modules_sha256` 相同；多檔、少檔、改檔、清單外生成檔、provenance sha 不符皆拒絕並有反例測試。結果寫 `CONTENT-EQUIVALENCE.json` 放進產品與報告，BUILD-INFO 引用其 sha。來不及在到期前完成時，改用 repo 內較弱依據（264 列分類、153 原生檔、原文、模組雜湊、檔案數），並在公開說明寫明（使用者已接受此退路）。(2) 公開上傳只在 `github.ref == refs/heads/main`、`PUBLIC_UPLOAD_ENABLED=True`、gates 四旗標等於預期、逐檔對照通過、lifecycle 安裝包 sha 等於上傳安裝包時執行；腳本同步檢查 `GITHUB_REF`；非 main 要求公開被拒並有反例。(3) 產品含 Setup、BUILD-INFO（含 `byte_identical_installer_to_original` 與對照摘要 sha）、CONTENT-EQUIVALENCE.json、LICENSE-FILES.json、known-gaps.json／.md、test-build-limitations.md、SHA256SUMS.txt 與中文 README（測試版非正式版、需登入 GitHub 下載且 30 天到期、`certutil -hashfile … SHA256` 核對、未簽章與 SmartScreen、安裝與移除、授權與已知缺口位置、Issues 連結、安裝程式由同一固定來源重建且容器與審閱時不同）。(4) 報告 artifact 寫明 SHA256SUMS 對應產品目錄。(5) 合併後從 main dispatch 一次：記錄 artifact 名稱、digest、大小、到期日；API 核對只有預期兩份 artifact。dispatch 前先跑一般驗證取得當天有效的 OCR 輸入（只保留 1 天）。(6) **公開後立即另開小 PR 把 `PUBLIC_UPLOAD_ENABLED` 改回 False**，並更新 STATUS。(7) 完整回歸、EXPECTED_TESTS 與 progress.json 同步；PR CI 全過、reviewer 無必須修正。不動 spec、鎖檔、登記表狀態、gates 規則與固定候選，不碰 `windows-build.yml`，不建 Release 或 tag | PR 38 已合併，run 44659294752 已公開。PR 41 已合併，公開開關已關 |
| | **B2 驗收表**（交 Codex，與 B1b 平行，獨立 PR）：依 C1–C3 逐項列乾淨 Windows 10／11 安裝、離線首次啟動、四語 OCR、中文路徑、修復、移除與人工操作的勾選表；每項有預期結果與證據格式，填寫結果放 `docs/development-records/runs/stage-c-…/`（符合 `base-clean-machine-manual` 前綴）。依使用者決定，大階段 C 用 **B3 後的新版本**，表格以「待填安裝包 SHA」欄位綁定，不寫死 B1b 的 SHA。只改文件，不改程式 | [補修驗收表](docs/stage-c-acceptance.md)已完成，PR 37 經 Claude reviewer 複查，無必須修正項目；B3 後再實際驗收 |
| | B3a CPU：flatbuffers、rapidocr 原文綁定（接線 `prepare_worker_assets.py`；錯綁、缺檔及改檔反例）（原 A14） | 完成並合併（PR 42） |
| | B3b CPU：PP-OCR 模型來源、版本、雜湊與授權原文（不以套件的 Apache 宣告代替）；授權範圍需使用者確認（原 A15）。**另評估改用繁體中文識別模型以解決 ONNX 繁中已知缺口**（`tests/test_onnx_ocr.py` 的 `test_traditional_chinese_quality_known_gap` 預期失敗）：候選為 PP-OCRv5、PP-OCRv6 的繁中能力與專用 chinese_cht_PP-OCRv3_rec（需查證授權、ONNX 可用性與大小），以該固定繁中測試圖比較準確度；台灣聯發科 Breeze2 屬 3B／8B 多模態大型語言模型（Llama 社群授權），不適合 CPU 選配元件，若要採用改列大階段 E 或另立 GPU 選配元件。換模型屬更換模型與打包內容，需使用者同意；評估結果列表交使用者選擇。**驗收須含簡體中文準確度不退步**（目前 PP-OCRv4 中文模型以簡中為主；可選同時涵蓋簡繁的單一模型，或保留現模型另加繁中模型供選擇） | 來源與評估完成；授權範圍使用者選 A（2026-11-20），選定 v5 mobile 方向，須經 B3b3 查證 |
| | B3b2 CPU：擴大繁中、簡中與英文識別評估。各語言使用自製的內文、表格及含小字標題樣本，依 B3b 方法逐份列字數及字元正確率。對照現行 v4、v5 mobile、v6 small 與專用繁中 v3 封存版。評估腳本僅離線使用 | 評估完成並合併（PR 45），v5 mobile 方向確定，須經 B3b3 複驗 |
| | B3b3 CPU：逐檔查證 PP-OCRv5 mobile ONNX 的轉檔來源與授權。用公開文件印出後掃描，或直接取公開掃描樣本，複驗 v4 與 v5 的繁中、簡中及英文。樣本須來自公開來源，排除使用者文件。通過後於 B3 確認打包變更，再換模型 | 完成（PR 46）：v5 授權只到第三方宣告，簡中在雜訊與 JPEG 條件較 v4 差；真實公開掃描樣本未取得 |
| | B3b4 CPU：查證 PP-OCRv6 small 官方 ONNX、授權與字表（使用者 2026-11-20 決定候選改以 v6 small 為主，開放 `huggingface.co`、`paddle-model-ecology.bj.bcebos.com`、`us.aws.cdn.hf.co` 等主機） | 完成（PR 48）：官方模型卡宣告 Apache-2.0；官方 ONNX 與 RapidOCR 轉檔版不同檔 |
| | B3b5 CPU：以官方 ONNX 重跑評估（含不裁切畫布的旋轉條件） | 完成（PR 50）：官方與轉檔版逐字相同；v6 簡中整體不輸 v4、三條件多 6 個編輯；v5 排除；官方檔無內嵌字表，打包需外部字表 |
| | B3c CPU：Shapely／GEOS（LGPL）與 CPU wheel 內含元件（沿用 A9 格式），CPU Microsoft 6 檔（沿用 A10）；LGPL 做法需使用者確認（原 A16） | 完成並合併（PR 47）。使用者決定：GEOS 設計受支援替換路徑（受管雜湊目前阻擋直接替換）；CPU Microsoft 維持現狀並另存 CPython 與 wheel 各自的再散布依據 |
| | B3d CPU：查明 setuptools、pip、pyinstaller 等建置工具是否真的進了 worker；若要排除屬打包變更，需使用者同意（原 A17） | 完成並合併（PR 52）：只有授權與 metadata，沒有可匯入的建置工具模組；PyInstaller 啟動器必需；不排除（約 0.2%），B3-D5 決定不處理 |
| | **B3b6 真實掃描複驗**（使用者 2026-11-21 決定換 v6 前先做）：Claude coder 產生可列印測試 PDF（沿用 B3b2 的 9 段虛構文字，繁中、簡中、英文各內文、表格、含小字標題），使用者列印並以掃描機或手機掃描後交回；以現行 v4 與官方 v6 各辨識一次比較，結論如實寫（真實掃描、小樣本）。依 2026-12-04 決定，真實簡中掃描驗證通過後才排除 v4 rec | 第一步完成並合併（PR 54）：列印 PDF 與使用者說明已交給使用者；**等使用者列印掃描後交回影像**，再以 v4 與官方 v6 評估，以真實簡中掃描驗證 v6 未退步後才排除 v4 rec；2026-11-24 使用者另交一份真實掃描（繁中，答案檔不完整）初測 v6 較佳（LCS 召回 58.5% 對 51.3%，僅供參考、未入 repo），並決定直接採用 v6（見 D 節）；模擬掃描乾跑（`docs/development-records/runs/b3b6-real-scan-kit-2026-11-21/dry-run-summary.json`）v6 整體 91.8% 對 v4 88.8%，簡中 91.9% 持平，仍是模擬、非真實簡中掃描 |
| | **B3 CPU 元件重新定版**（planner 2026-11-21 計畫，詳細驗收條件見該次回報；順序：決定 → 內容變更 → 一次重定 X → 逐列來源對照 → CPU 門檻確認 → 接線 → 產出 → 公開並關回）。**內容變更 PR 全部合併後才做 B3-9 重定，重定後不再改授權樹。** | B3-1～B3-12 工程完成並合併；B3-6d 待使用者的簡中掃描；B3-13 依使用者 2026-12-12 決定暫不上傳 |
| | B3-0 決定收集與存檔：D 節新增 2026-11-21 決定並存固定檔 [`2026-11-21-b3-decisions.md`](docs/history/status/2026-11-21-b3-decisions.md)；修正 A 節 | 完成（PR 53） |
| | B3-1 原文補件 I：LibYAML 0.2.5 與 PaddleOCR 授權原文（比照 A9b：supplemental 原文、`sources.json` 固定上游來源、綁定 PyYAML；PaddleOCR 綁定方式由 coder 先提方案）；base 也會改到，使用者已同意（B3-D3）| 完成並合併（PR 57） |
| | B3-2 原文補件 II：Pillow（libaom、dav1d；libyuv、Raqm、FriBidi 先查是否編入）、OpenCV（zlib、libpng）、pyclipper（Clipper 與 BSL-1.0）；onnxruntime、NumPy 只查證。依 B3c `notice-audit.json` 優先順序；可拆 B3-2a（Pillow，影響 base）、B3-2b（OpenCV、pyclipper、查證）；排在 B3-1 之後避免 `sources.json` 衝突 | **B3-2a（Pillow、pyclipper）完成並合併（PR 59）**：補 libaom（LICENSE、PATENTS）、dav1d、Raqm、Clipper 標頭與 BSL-1.0；libyuv PATENTS 依使用者決定不補；FriBiDi 未編入 wheel；使用者決定 B3-2a 交 Claude coder。**B3-2b 已合併（PR 63）**：補 OpenCV zlib 與 libpng 原文，查證 onnxruntime、NumPy。**B3-2c 已合併（PR 64）**：依使用者決定補 Intel ITT BSD-3-Clause 原文。Orbbec 與 onnxruntime 逐成員待 Windows 觀測，IPP 原文版本留 B3-9 |
| | B3-3 GEOS 受支援替換路徑（B3-D4 選 (a)）：受管目錄之外放使用者替換目錄，worker 在匯入 shapely 前以完整路徑預先載入；不放寬受管完整性檢查；標示「使用者替換、未驗證」；hosted Windows 驗收（可辨識、覆蓋受管 DLL 被拒、放入不同 bytes 但相容的 GEOS 能運作、損壞時清楚失敗），標明非實體機；先做可行性實驗，失敗回報使用者 | 完成並合併（PR 58）：預設關閉，使用者在設定勾選才載入；hosted Windows 驗收通過（非實體機）；Claude reviewer 查驗無必須修正。風險與限制見 `geos-lgpl-notice.md` |
| | B3-4 CPU Microsoft 再散布依據（只做證據）：CPython 14.42 vcruntime 對 python.org 官方安裝檔、delvewheel 改名 msvcp140 的依據與 RECORD、兩份 MSVCP 與官方一致沿用；不換 DLL | 完成並合併（PR 55）；B3-4b（PR 56）：兩個根 `vcruntime` 與 python.org 官方 3.12.10 embeddable 包逐位元相同，仍非 Microsoft 直接授權，由使用者在 B3-10 決定 |
| | B3-5 CPU 揭露檔與揭露規則補強：`known_gaps.py` 支援 cpu、`known-gaps.md` 加 CPU 一節；補一道檢查讓模型授權揭露（決定 A）被 gates 或測試核對（目前 gates 對 `cpu-rapidocr-models` 推導缺口為空，不強制）。排在 B3-1、B3-2 之後 | 完成並合併（PR 66）：CPU 缺口揭露、模型授權及補充原文缺漏反例均通過查驗與 CI。B3-9 重核隨包揭露、雜湊及模型 |
| | B3-6 識別模型更換為官方 PP-OCRv6 small ONNX＋外部字表（`rec_model_path`、`rec_keys_path`）；移除 ONNX 繁中預期失敗並改寫已知缺口與限制文字；Windows 驗收。| 6a、6b、6c 完成並合併；**6d（真實簡中掃描驗證、重新固定 X′）待使用者提供掃描**，動工前須回答的問題見 planner 2026-12-12 複查 |
| | B3-7 CPU 交付通道（B3-D2 方案 1）：程式內固定「測試通道」Ed25519 公鑰與離線匯入信任政策，私鑰由使用者建立並存為 GitHub Actions secret，CI 簽署 CPU 元件目錄；不內建私鑰、不讓使用者輸入金鑰；錯簽、過期、版次倒退、他鑰簽名皆拒絕；hosted Windows 安裝、辨識、移除；改寫 `docs/component-management.md`「未發布正式目錄」敘述。**使用者需依逐步教學建立金鑰與 secret（教學隨 B3-7 設計提供）** | b1、b2、b3 完成並合併；12c2 簽署（run 48960562452）已於 2026-12-12 完成；簽署 JSON 僅為報告 |
| | B3-9 以內容變更合併後的提交 X 重新固定候選（base 與 cpu 一起）：重綁目錄與登記表 `source_commit`、重新審閱；必須附 evidence 逐條綁定稽核表；揭露檔 hash 與 `known_gaps.py --check` 用 X 的審閱重驗；base 四旗標須維持 | **已合併（PR 103）。** 稽核 `--git`：688 列，687 通過、5 失敗、4 未執行；5 個失敗是稽核規則的既有限制（A13b 基準已有其中 4 個同類：cryptography 觀測鍵不含路徑、qt 目錄無來源審閱鍵 2 列、cpu 微軟 redist probe 含 PySide／shiboken；第 5 個是 cpu-wheels 的內嵌執行期含 lxml 而 cpu 候選沒有），測試逐列明列，**不是放寬**；改進規則留給之後。內嵌執行期觀測的基準審閱仍是 A13b（依 `packaging/embedded` 目錄原本的 `source_review`），程式不要求兩者一致，但 12f 前建議重跑一次。**協調者接受的偏離（計畫 §4 要求「只剩 open 條目引用舊證據」）**：非 open 條目 cpu-wheels（b3c 的 `notice-audit.json`、`libyaml-gap.json`，內部綁舊候選）、base-wheels-cryptography（a9b-openssl）、base-microsoft（a12b）與 cpu-flatbuffers（b3a）仍引用舊目錄檔，這些檔案在 X 樹內且 gates 未要求替換，稽核以 x-tree-blob 通過；須在 9b2／12f 前補新證據或重新評估。cpu 專用的內嵌執行期觀測（只含 cpu 候選元件、基準為 X）也待 12f 前重產，一併消除第 5 個稽核失敗。[計畫](docs/development-records/runs/b3-9fgh-plan-2026-12-09/README.md) · **B3-9 已合併（PR 103）；cpu 內嵌觀測與第 5 個稽核失敗已於 B3-9b2 解決，稽核失敗剩 4 列** |
| | B3-9b CPU 逐列來源對照（28 個 origin-known 列，比照 A12b／A13c）與 `cpu-archives` 改 evidence_complete | v6 模型、字表與隨附文件分類已實作，PR #75 的歷史報告已重放。待 PR 查驗及候選 X 的逐列驗收，`cpu-archives` 維持既有狀態。[實作證據](docs/development-records/runs/b3-9b-impl-2026-12/README.md) · [勘查](docs/development-records/runs/b3-9b-survey-2026-12/README.md) · **逐列驗收與 cpu-archives 結案已完成（B3-9b2，PR 104–109，見 B 節）** |
| | B3-10 CPU 門檻確認（比照 A13，不寫程式）：cpu-microsoft、cpu-geos、cpu-cpython（libffi）、cpu-wheels（unknown 清單）、cpu-rapidocr-models（含 v6 模型卡授權）、cpu-redistribution-decision 逐條請使用者決定，寫入 D 節並存固定檔；B3-11 依此接線 `decision_source`、`accepted_gaps`、`requires_user_decision` 與狀態（只改登記表與證據，加反例） | 完成：U1（B3-10b）、B3-10c、U2（2026-12-11）皆已由使用者決定並由 B3-11、B3-11d 接線，見 D 節 |
| | B3-12 測試版產出流程更新：來源改為 X，對照基準換成 X 的 provenance；新增 CPU 產品（zip、簽章目錄、BUILD-INFO、SHA256SUMS、中文 README，含離線匯入步驟與已知限制）與 `CPU_PUBLIC_UPLOAD_ENABLED=False`；只從 main、四旗標等於預期、逐檔對照通過才可公開；分支 dispatch 只產出報告；B3-13 才公開一次並關回開關 | 完成：12f1～12f5 已合併，base 與 cpu／測試通道 base 於 hosted runner 以 X 重建並對照通過，只報告不上傳；12c2 簽署完成。證據見 B 節 |
| | B3-13 從 main 公開一次（base 與 CPU 測試包）並另開 PR 關回開關；在此之前由使用者決定 B3-D6 公開意向、A13 決定是否沿用，以及是否放寬 AGENTS.md 對測試包上傳的限制。取得與目錄成對的 ZIP 後才開始實機 CPU 驗收 | **暫不上傳**（使用者 2026-12-12『先不上傳』）：不上傳任何測試包，公開開關維持關閉；之後要上傳時再詢問。連帶：B4 與大階段 C 需要使用者取得 B3 之後安裝包，上傳授權前沒有正式交付途徑 |
| | B4 使用者確認測試版結果（綁定所測安裝包的 SHA，並在其 artifact 30 天期限內完成，否則重新產出） | 需使用者實機測試 |
| F1 冒煙測試回饋：cmd 視窗 | 使用者 2026-12-16 指示排進下一階段（只排程，尚未實作）。內容：base 啟動時多出黑色 cmd 視窗（`packaging/base.spec` 第 80 行 `console=True`；舊 `desktop.spec` 為 `False`），關掉它程式會一起關。做法待計畫確認：改 `console=False`，並確認 `--self-test`、離線啟動與錯誤回報（無主控台時 stdout／stderr 為空）不受影響。**注意**：會改變 base 輸出位元組，與固定候選 X′（`69d3a7c…`）脫鉤，須重做候選綁定與 hosted 驗證；改打包方式依 AGENTS.md 須使用者同意，開工前請使用者確認。 | 待排計畫 |
| F1 實作狀態（2026-12-16） | 分支 `claude/f1-no-console`：`base.spec` 改 `console=False`；五處子程序補 `CREATE_NO_WINDOW`（新模組 `process_flags.py`）；`desktop_entry.py` 安裝未完成提示在 Windows 顯示對話框，`GITHUB_ACTIONS=true` 時改寫 stderr（避免 hosted CI 卡住）；stdio 為 None 時接 devnull；新增 40 測試，`EXPECTED_TESTS` 1853。reviewer 複查通過。hosted 第一輪（PR 137）於 Qt 替換驗收第三階段逾時失敗（視窗模式缺 Qt6Core 時對話框卡住、無 stderr）；使用者 2026-12-16 決定維持做法 A、改驗收判定：`base.spec` 加 `disable_windowed_traceback`，缺 Qt6Core 判為『逾時算失敗、結束碼非 0、啟動前後 DLL 不存在』，錯誤文字僅記錄為 `loader_message_observed`。第二輪 hosted 仍於同處逾時（45 秒）；已改為輸出導向檔案（排除管線 EOF 假逾時），並在逾時時蒐集程序樹與視窗診斷（`missing-timeout-diagnostics.json`），第三輪 hosted 診斷證實缺 Qt 時卡在 PyInstaller 的『Unhandled exception in script』對話框（`disable_windowed_traceback` 只去 traceback 文字，無法避免對話框；管線假說排除）；改在 `desktop_entry.py` 的 GUI 分支自行攔截啟動例外：stderr 完整 traceback、結束碼 1，非 CI 的 Windows 顯示簡短中文對話框，CI 不開對話框。reviewer 建議 `--self-test`／`--cli`／`--verify-*` 的未處理例外也改為非互動處理（尚未做，待第四輪 hosted 結果）；一般使用者機器不寫啟動日誌檔（避免新增資料外洩面，待使用者回饋）。另有風險：`cpu_test_channel_acceptance.py` 的凍結端 rejected 驗收讀 base exe 的 `--cli` 輸出，視窗模式下可能讀不到，待 hosted 實測，必要時改讓 CLI 寫結果檔（reviewer 建議）。**待 hosted Windows 驗證**：視窗程式在管線下的 stdout（CI 診斷與 cpu 驗證腳本讀 stdout 處）、不彈窗實效；PE Subsystem 檢查未加。已知取捨：從 cmd 執行 `--cli` 看不到輸出。與 X′ 脫鉤，併入新候選 Y | 已合併（PR 137） |
| F2 實作狀態（2026-12-17） | 分支 `claude/f2-output-naming`：輸出檔名去掉原副檔名；輸出已存在時一律自動編號 `名稱(1).md`（上限 9999，`os.link`／`os.mkdir` 排他、競態安全）；CLI 明確目的地維持存在即拒絕；實際輸出路徑由工作程序回傳至介面預覽與狀態列；預留與 .md 同組提交的 `<主檔名>_images` 資產交易（目前只由測試使用，`Request.save_images` 預設關）；路徑超過 259 字元於轉換前以中文訊息失敗；`user-guide.md` 同步（打包資料，併入新候選 Y）；六處依賴舊檔名的驗收程式已同步；`EXPECTED_TESTS` 1874。reviewer 一次必須修正已處理並複查通過。待 hosted Windows 驗證。已知：乾淨機測試手冊 4.7 描述 X′ 行為（FileExistsError），F2 上線後需更新，測 X′ Setup 時仍適用 | 已合併（PR 139） |
| F3a 共用基礎（2026-12-17，F3、F4 的前置） | 分支 `claude/f3-image-foundation`：新增 `image_assets.py`（收集器：sha256 去重、`img-0001` 命名、副檔名正規化、單張 50 MiB／總計 512 MiB／2000 張上限、超限停止收集並警告不中斷）；連結以隨機佔位 `\x01ASSETDIR-…\x01/` 寫入 .md，提交時依最終（含自動編號）資料夾名稱串流改寫，連結用 `<…>` 並編碼 `% # ? < > \ &` 與控制字元；`save_images` 為假或無圖片時輸出逐位元組不變；contextvar 取得當前收集器（轉換器若另開執行緒須明確傳入）；沒有任何格式的真實圖片來源。新增 35 測試，`EXPECTED_TESTS` 1909。reviewer 通過（三項建議已套用）。新模組會改變候選 pure_modules，併入新候選 Y 重綁 | 已合併（PR 140） |
| F3／F4 實作狀態（2026-12-17） | F3（PR 141 已合併）：新增 `office_images.py`，docx／pptx／xlsx 覆寫上游 `_image_to_html` 掛鉤，圖片連結為 `![alt](<資料夾/img-0001.ext>)`；掛鉤例外退回原生表示並警告；提交前確認最終 .md 含佔位才建圖片資料夾（`file_contains`）；alt 的方括號、反斜線、反引號換成空白；關閉時三格式輸出與基準位元組相同。F4（PR 142 已合併）：新增 `pdf_images.py`，精準模式於原生頁面文字後附圖片連結，快速模式以包裝器附圖；直存 JPEG 條件嚴格（無遮罩、Decode 預設、RGB／灰階、通道數一致），其餘渲染 PNG；失敗降級為「註」且不留孤兒資料夾；快速模式取消由包裝器記旗標、conversion 於 convert_local 後重拋。兩者 reviewer 兩輪通過。限制：向量圖表待 F5；開關於 F6 才接上；EMF/WMF/SVG 原樣保存；docx／xlsx 無 alt；真實 PDF／Office 與 Windows 提交未實測。合併後 `EXPECTED_TESTS` 1957 | 已合併（PR 141、142） |
| F5a 實作狀態（2026-12-17） | 分支 `claude/f5a-pdf-figure-crop`：新增 `pdf_figures.py`（純函式偵測：剔除背景／表格／底線／頁首尾線／文字底色，union-find 聚類，保留條件，軸標併入，外留 4pt；pypdfium2 裁切 150 DPI PNG，最長邊 4000、12 MP 上限，每頁 8 張、每份 300 張，單頁 5000 圖形物件以上略過並加註）；`Request.crop_figures`（預設關，只在 `save_images` 為真時生效）；先偵測、渲染成功後才排除被涵蓋的內嵌圖；座標由 pdfium 的 MediaBox／CropBox／Rotate 自算（pdfplumber 的 `page.cropbox` 在旋轉頁與 pdfium 不符）；裁切後以「已裁切 N 個向量圖表區域」取代 VECTOR_NOTE，關閉時一字不改；兩開關關閉與只開圖片另存時輸出與 F4 逐位元組相同。reviewer 通過（建議四項已套用，24 項突變皆被擊殺）。限制：門檻只用合成圖調校，真實 PDF 誤判未知（多線組成的有框文字方塊會被裁成多餘圖片，正文不受影響）；Windows 未驗證；快速模式屬 F5b、設定／UI／CLI 屬 F6。`EXPECTED_TESTS` 2020 | 已合併（PR 143） |
| F5b 實作狀態（2026-12-18） | 分支 `claude/f5b-fast-figure-crop`：快速模式的向量圖表裁切；`FastPdfImageConverter` 與 `register_fast_pdf_images` 增 `crop_figures`，每份文件一個 `FigureBudget`；每頁先 checkpoint、`find_tables` 取表格 bbox、再 checkpoint，之後呼叫 `figure_page_links(strict=True)`（偵測或內嵌圖非取消例外原樣外拋，包裝器整份 discard 並加含例外類型的註；單區域渲染失敗只略過）；取消沿用 F4 旗標與 conversion 重拋；關閉裁切時輸出與 F4 位元組相同。reviewer 通過（建議已套用，8 項突變皆擊殺）。限制：快速模式表格排除只用 `find_tables`（無無框線表格推論）；`find_tables` 無法中斷，取消延遲約等於單頁耗時（80×60 格線約 0.4 秒）；快速模式失敗整份丟棄圖片，精準模式只降級單頁；真實 PDF、Windows 未驗證。`EXPECTED_TESTS` 2041 | 已合併（PR 144） |
| F6 實作狀態（2026-12-18） | 分支 `claude/f6-image-settings`：設定 schema 8 新增 `save_images_separately`、`crop_figures`（預設關；v1–v7 載入補預設，v<8 首次儲存寫備份，型別非布林拒絕）；新 `figure_options.py`（無 Qt 規則）；主視窗兩個核取方塊（裁切需另存勾選且閒置，轉換中鎖定，持久化還原）；CLI `--save-images/--no-save-images`、`--crop-figures/--no-crop-figures`（明確 `--crop-figures` 而另存為關→報錯、結束碼 2；已存設定帶入的裁切在另存關時靜默忽略，與介面灰掉一致；CLI 明確目的地既有檔仍拒絕）；user-guide 新節（如實寫明誤判風險與 Windows／真實 PDF 未驗證）；README 設定版本改 v8。reviewer 通過。限制：4 個 Qt 測試（`FigureControlTests`）本機缺 libEGL 未能實跑，以 CI 為準；`docs/onboarding.md`、`docs/four-language-ocr.md`、`docs/architecture-guide.md` 的 v7 敘述為歷史／版本快照，未改；上限值仍是程式常數。`EXPECTED_TESTS` 2063 | 已合併（PR 145） |
| F1～F7 狀態（2026-12-22 收尾） | **F1～F7d 完成，F7e 由 C 證據取代**：F7a～d 為新候選 Y（`f411afa`）的審閱、觀測、重綁與 base／cpu 重建報告（證據目錄 f7a-y-review、f7b-y-observations、f7c-rebind、f7d-y-report；義務狀態未動、稽核未放寬、未簽署、未上傳）；F7e 實機冒煙與乾淨機驗收合併成一次，結果只記在 [大階段 C 證據](docs/development-records/runs/stage-c-base-clean-machine-2026-12-22/README.md)（含供 F 階段引用的 F1～F6 對照表，本檔不重抄）。**F3 的 Word／PowerPoint／Excel 圖片另存沒有實機證據**（C 證據中未測）；F5a 精準模式裁切沒有正面案例。**尚未處理**：(1) 快速模式轉掃描 PDF 輸出 0 位元組 `.md` 卻顯示「完成」（缺陷，至少需警告或標失敗）；(2) 裁切框邊緣被截斷（回歸夾具 918761.pdf 第 2 頁）。F8 已於 2026-12-22 由使用者決定開工並出候選 Z（見 D 節與 [F8 計畫](docs/f8-plan.md) 第十一節）；2026-12-22 已寫 [F8 計畫](docs/f8-plan.md)（含 F8a～d、候選 Z 的 Z-a～Z-e、Z 凍結規則與八項待使用者決定）。仍開著的限制：內嵌執行期觀測的 basis 指 X′ 審閱（`b3-6d3-xp-review`、`b3-9-x-review` 不得刪；新候選時要重新處理）；base_library.zip 成員未在 Y 重列舉。已解決：`markitdown-desktop` metadata_sha256 `4ebc13ea…` 與 Y 審閱 `packages` 欄位相同（先前說「審閱找不到」是找錯欄位）。F7a～d 歷程見 [STATUS 存檔](docs/history/status/2026-12-22-f-closeout.md) | F1～F7d 完成；F8 已決定開工（F8a、F8b 各一個 PR） |
| F2–F7 圖片獨立儲存與新候選 Y（規劃中；原 IMG-1～6） | 使用者 2026-12-16 決定見 D 節。planner 評估分階段：IMG-1 輸出交易擴充（資產目錄與 .md 一起提交、整組衝突、自動編號、路徑長度預檢）→ IMG-2 docx／pptx／xlsx 掛鉤子類別 → IMG-3 PDF pypdfium2 擷取內嵌影像（精準與快速模式）→ IMG-4 PDF 版面裁切（含向量圖表偵測，工作量大）→ IMG-5 設定開關（預設關）與介面 → IMG-6 與 cmd 視窗修正合成同一輪新候選（排在 X′ 交付之後）。不新增相依套件，不用 PyMuPDF（AGPL）。第 5 點已決定（關閉時維持現況，無效連結另開小項目）。原規劃已在 F1～F7 實作，現況見上一列「F1～F7 狀態」 | 已實作（歷史規劃，保留供追溯） |
| F 計畫要點（planner 2026-12-16） | F1 console=False 並補四處子程序 `CREATE_NO_WINDOW`（`pdf_pipeline.py` 兩處、`devices.py`、`component_workers/client.py`），`desktop_entry.py` 的安裝未完成提示改對話框，`ocr-worker.spec` 維持 console=True；F2 輸出命名與交易（`desktop.py:38` 組檔名，需回傳實際路徑給預覽）→ F3 Office、F4 PDF 內嵌影像（可並行）→ F5 版面裁切 → F6 設定（schema 8）→ F7a～e 新候選 Y。待使用者決定：F1 同意與做法（A：console=False＋CREATE_NO_WINDOW；B：hide-early）、F7 開始時點、是否去掉原副檔名（F2 前決定）、關閉時是否自動編號、OCR 頁是否存整頁影像、快速模式圖片位置、資料夾命名、是否併入 RAM 訊息與灰掉 cpu 選項。已知：docs/progress.json 的 tests_run 1789 與 `EXPECTED_TESTS` 1812 不一致，待以實際回歸校正（尚未驗證）。其中 EXPECTED_TESTS 現為 2063（以實際回歸為準，見 docs/progress.json） | 歷史規劃；F1 做法 A 已實作，其餘決定見 D 節 |
| C 乾淨機與人工驗收 | C1 乾淨 Windows 10／11 安裝與離線首次啟動；C2 四語、中文路徑、修復移除；C3 人工操作 | 需使用者或實體 Windows；2026-12-15 日常機新帳戶冒煙（非乾淨機，不算關閉）；**2026-12-22 已用 Y 在另一台實機新標準帳戶完成 base 乾淨機測試（證據 stage-c-base-clean-machine-2026-12-22，附帶限制，待使用者確認後才可關閉 `base-clean-machine-manual`）**；cpu 未測 |
| D 功能擴充 | D1 圖片檔走本機 OCR；D2 影音獨立選配元件 | 等使用者決定 |
| | **D3 Tesseract 官方語言包（選配下載）**：簡體中文 chi_sim、法 fra、俄 rus、西 spa、德 deu，取自與四語相同的 tessdata_fast 固定提交（Apache-2.0），固定來源與雜湊、可個別下載與移除；不放進基本包（避免改打包內容與重新審閱）。需調整：`languages.py`／`bundled_ocr.py` 的四語寫死與最多 4 種的限制改為「內建、官方語言包、使用者加裝」三層；Tesseract 單一 tessdata 目錄的組合方式；各語合成測試圖與反例。CPU（PP-OCR）多語模型暫不擴充 | 已排入（使用者 2026-11-20 同意）；開工前交 planner 寫計畫 |
| | **D4 使用者自行加裝模型**：第一版只接受 Tesseract `.traineddata`（ONNX 需字典與架構相容、風險較高，暫不開放）；放在獨立的使用者目錄、不覆蓋內建或受管模型、標示「未經驗證、授權由使用者負責」、格式檢查與載入失敗提示、只移除使用者加入的檔案 | 已排入（使用者 2026-11-20 同意）；開工前交 planner 寫計畫 |
| E GPU | 實卡驗收 | 延後 |

**執行順序**：大階段 A 已收尾 → **B1b 已公開且開關已關，B2 已複查** → B3a–B3d（CPU，原 A14–A17，含 B3b3 的來源授權及掃描樣本複驗；B3 確認換模時同步更新 ONNX 繁中缺口揭露）→ B3 → B4 → 大階段 C。各編號一個 PR。

**大階段 B 的進入條件**

- B1b：條件已全部達成（gates 推導 base `redistribution_approved` true、A13c 完成、planner 2026-11-19 複查無必須修正）。CPU 不必先關閉。
- B3：B3a–B3d（原 A14–A17）完成並經使用者確認。
- `release_ready` 在大階段 C 的乾淨機與人工驗收之前維持 false。

**A7 查驗留下的小問題**（已在 A8 第一個提交處理）：兩個 Windows workflow 的 pwsh 預檢共 14 處改用 `-cmatch '^[0-9a-f]{40}\z'`（`-match` 不分大小寫，`$` 允許結尾換行；後面的 Python 檢查會擋，沒有安全缺口）；`tests/test_candidate_review.py` 再加一個「只有越界」的反例（保留其餘各片、把最後一片改成 part=N+1）；`progress.json` 的 m5 描述與 `a7_mit_notice.status` 更新；CHANGELOG 補一句 `full_regression.baseline_environment_identical` 欄位移除的原因（或還原）。

**A9、A10、A11 共同注意事項**（A8 查驗提出）：三者平行修改 `packaging/redistribution/obligations.json` 的不同條目。各自的 PR 要把要在 A13 由使用者決定的條目改為 `requires_user_decision: true`（base：`base-microsoft`、`base-qt`、`base-tesseract-models`；cpu 的 GEOS 與 rapidocr 模型條目留給 A15、A16）。元件細節（名稱、版本、版本依據分級、來源、隨包原文）放在另一個由 `evidence[]` 以路徑加 hash 引用的目錄 JSON，不塞進登記表；原生檔仍只對到一個條目。合併順序依完成先後，後合併者先把 main 合併進自己的分支並重跑 `redistribution_gates.py` 兩個 profile 再合併。

**補充換手來源**

- 使用者已同意補 cryptography 內含 OpenSSL 原文，列為 A9b（見上表）；A9b 已於 PR 21 完成原文隨包。
- A10 的 Microsoft 條款適用與再散布許可仍由使用者在 A13 決定；官方候選原始檔與 REDIST 全頁已取得；不把原文取得、簽章有效或 hash 相同當成已核准。

**有期限的資料**：PR 上的 Windows 報告保留七天，以暫時合併提交執行，不是候選證據。artifact 儲存主機常被本環境網路政策擋下，需要的資料請讓 CI 寫進公開摘要。

**升級測試的前一版 GUI 檢查**：升級測試以前一版 990e600 自己固定的 `check_windows_base.py` 驗收，GUI 開啟等待仍為 25 秒，hosted runner 冷啟動慢時可能再次間歇失敗（run 44307725980）。再發生時先看報告內 `previous-build/acceptance/gui.log` 判斷是逾時還是程序結束；previous-source 固定點往後移後才會改用 60 秒。不改前一版程式。

**既有限制**：ONNX 繁中缺口、RAM 軟性預算、Windows 實機／GPU 未驗收。B1b 只交付 GitHub Actions 測試版 artifact。

## D. 新增規則與決定

使用者親自做的決定逐筆保留，不因精簡而合併或刪除；工具專用設定的適用範圍說明不能取代原決定。以下恢復原文自 [A4 現況存檔](docs/history/status/2026-11-16-a4-before-a5.md)。

| 日期 | 來源 | 內容 |
| --- | --- | --- |
| 2026-11-16 | 使用者本輪指示 | API 存取恢復後完成 A4 PR、Windows CI 與合併等阻擋項目，再依現況接續；沿用既有查驗與 Merge 條件，沒有新增產品發行授權 |
| 2026-11-16 | 使用者本輪接手指示 | Codex 從 C 節 A4 開始；更新 STATUS、推送自己的新分支、開 PR；CI 通過即可依 AGENTS 的查驗條件 Merge。不直接推 main、不推別人分支。A4 任務內排除已驗證非必要的 setuptools，不擴及其他打包調整 |
| 2026-11-12 | 使用者指示 | 工作分支＋PR，不直接推 main；不強制推送；門檻未關閉前不對外交付安裝包（含 CI artifact）；暫不建立 Release 或 tag |
| 2026-11-13 | 使用者同意 | 現況與歷史分開、自動索引、數字單一來源、階段完成才整體更新、新證據移出 repo（舊證據原地保留）、暫緩擴充元件系統、動到的檔案順手拆開壓縮的程式行 |
| 2026-11-13 | 使用者決定 | 自有程式採 MIT，著作權人「周大詮 (ChouTa-chuan)」，涵蓋以不同 AI 工具產生的全部自有內容 |
| 2026-11-13 | 使用者同意 | 排除 Qt TLS 外掛與來源不明的 OpenSSL；從 CPU 文字辨識元件排除 OpenCV 內附的 FFmpeg，影音日後另做獨立選配元件；微軟執行期改用官方來源 |
| 2026-11-14 | 使用者指示 | 專案由 Claude 與 Codex 輪流進行，每個 AI 至少完成一個小階段（PR）才換手；規則見 AGENTS.md「多個 AI 輪替」 |
| 2026-11-16 | 使用者指示 | A3 完成後 Claude 暫停，換手給 Codex（GPT）從 A4 繼續 |
| 2026-11-16 | 使用者指示 | 合併 PR 4、PR 5；之後每完成一個編號（如 A4、A5）視為小階段完成即可合併；`main` 已由使用者設定分支保護 |
| 2026-11-14 | 使用者指示 | Claude 採三角色分工：規劃者（主對話）、編程者 `coder`、查驗者 `reviewer`，流程見 CLAUDE.md；主對話推理強度為中 |
| 2026-11-16 | 使用者決定 | 規劃者改為子代理 `planner`（`claude-fable-5-2`），只在大階段開始前寫計畫、完成後整體複查；主對話改為不屬於角色的協調者，預設模型 `claude-opus-5-5`。原因：主對話會隨工作階段切換模型，角色模型應固定在子代理定義檔 |
| 2026-11-16 | 使用者本輪指示 | A4 已由 Claude reviewer 查驗通過；開始 A5，並在同一 PR 修正 A4 完成／main 已合併 PR 1–8 的現況與 next；補充 A4 unresolved_files=109 的計數口徑與基準，找不到寫未保存 |
| 2026-11-16 | 本輪明確授權的保存補註 | 僅對指定 A4 證據 README 追加說明；先保存原版 README／manifest，再更新該 README 的 hash。其他舊證據及原始 CI JSON 不變，不擴大成任意改寫歷史的授權 |
| 2026-11-16 | 既有使用者指示／AGENTS | 各編號一個 PR，全部 CI 與查驗通過即可一般 Merge；不直接推 main、不推別人分支、不 force push 或刪分支 |
| 2026-11-13 | 已確認授權決定 | 自有程式 MIT，著作權人「周大詮 (ChouTa-chuan)」，涵蓋以不同 AI 工具產生的全部自有內容 |
| 2026-11-13 | 已確認打包決定 | 排除 Qt TLS／來源不明 OpenSSL、CPU OCR 的 OpenCV FFmpeg；VC runtime 取官方來源，影音另行規劃 |
| 2026-11-13–16 | 已確認維護方式 | 現況／歷史分開，數字單一來源，階段完成才整體更新，原文／模型／圖及原始失敗保留；優先基本包，暫緩擴充元件系統 |
| 既有規則 | AGENTS／使用者 | 來源與再散布門檻未關閉前不發 Setup／worker／模型（含產品 artifact）、不建 Release 或 tag；ONNX 繁中、RAM 軟性預算、實機／GPU 限制維持 |
| 2026-11-14–16 | Claude 專用分工 | CLAUDE.md 與 .claude/ 保存其角色與模型；不把工具專用設定視為所有 AI 的規則 |
| 2026-11-16 | 使用者本輪指示 | A5 已由 Claude reviewer 查驗通過；開始 A5b，第一個提交恢復使用者決定、修正 main 已合併 PR 1–9／next、補 A5 最終四個 CI run；D 節精簡不合併或刪除使用者親自做的決定。指定 A5 README 補註前保存原版及原始 manifest，其他舊證據不變 |
| 2026-11-16 | 使用者補充 A5c | A5 的 runtime probe 接受條件、缺失 OpenSSL 原文反例與 extension 版本說明列入 C 節待辦；獨立 PR、全部 Windows CI 通過才合併，A5b 不處理 |
| 2026-11-17 | 使用者決定 | 之後在 D 節新增紀錄時，不要再加原文已涵蓋的摘要列。 |
| 2026-11-17 | 使用者指示 | 之後不要再保存重複的舊嘗試完整 JSON，只留 hash 與 run 編號。 |
| 2026-11-17 | 使用者指示 | A7 完成後先停，大階段 A 的整體複查與剩餘義務的重新規劃，交由 Claude planner 處理。 |
| 2026-11-17 | 使用者決定 | 採用 Claude planner 的大階段 A 重新規劃：A 續編 A8–A17，使用者確認門檻由原 B4 前移為 A13（B1 之前）；A12 不做打包減量；A12 整理 `docs/progress.json`，把舊紀錄鍵搬到歷史目錄（搬移不刪除）；CPU 的 A14–A17 排在基本包 B1 之後；A8 交給 Codex（GPT） |
| 2026-11-17 | 使用者本輪指示 | A8 限制為單一 JSON 加一支檢核腳本，不動 spec、打包內容與既有計數口徑；三旗標現況仍為 false。A8 完成後先停，回報使用者。 |
| 2026-11-17 | 使用者決定 | 在 A9 之前插入 A8b（A8 檢核補強）；GPT 用量已滿，A8b 改由 Claude coder 接手 |
| 2026-11-17 | 使用者決定 | Claude 角色模型改為：規劃者 `planner` 用 `claude-opus-5-5`、編程者 `coder` 用 `claude-haiku-5-5`、查驗者 `reviewer` 用 `claude-sonnet-5-5`；協調者（主對話）預設 `claude-opus-5-5`；推理強度維持中。原因：Fable 5.2 在使用者方案中無法使用。取代 2026-11-16 planner 用 `claude-fable-5-2` 的設定 |
| 2026-11-17 | 使用者決定 | cryptography Windows wheel 靜態併入的 OpenSSL 要補授權原文隨包（列為 A9b，會改變安裝包內容）；A10 換手交給 Codex（GPT） |
| 2026-11-17 | 使用者本輪 A10 指示 | 從最新 main 開自己的新分支做 Microsoft 基本包逐檔證據；細節由 evidence 路徑加 hash 引用目錄，obligations.json 只改 Microsoft 條目並標 A13 使用者決定；base／cpu 三旗標維持 false。不動 spec、打包內容、鎖檔與既有計數，條款是否允許由使用者在 A13 決定。A10 完成後先停。 |
| 2026-11-18 | 使用者本輪指示 | 依序做 A9b 與 A11，各自一個 PR；先完成 A9b 並合併，再從最新 main 開新分支做 A11。A9b 已同意原文隨包內容變更；A11 hosted Windows 可替換驗收，base-qt 需 A13 使用者決定；不動 spec、鎖檔與既有計數口徑，不做 A12；A11 完成後先停。 |
| 2026-11-18 | 使用者補充授權 | 允許必要的 hash 同步：只更新共用目錄（或 A11 的共用來源）的 sha256 引用，其他條目的 status、選擇器、required_evidence、requires_user_decision 一律不變；並在 PR 說明與 CHANGELOG 列出哪些條目只做了 hash 同步。改完重跑 base、cpu 兩個 profile 的 gates，三旗標仍須為 false。 |
| 2026-11-18 | 使用者決定 | 同意插入 A12b（證據接線），並同意把 `base-cpython` 條目改為 `requires_user_decision: true`（libffi 僅建置宣告等留待 A13-3） |
| 2026-11-18 | 使用者決定 | A13-0：同意採用「接受並揭露」的關閉規則（A12c）；`runtime_sbom_complete` 維持嚴格，`redistribution_approved` 改依 `runtime_sbom_disclosed` |
| 2026-11-18 | 使用者說明 | 使用者判斷自己適用 Visual Studio Community（免費）授權；A12b 取回 Community 授權原文供 A13-1 參考 |
| 2026-11-18 | 使用者決定 | A12b 與 A12c 交給 Codex（GPT）接手，依序各一個 PR |
| 2026-11-18 | 使用者本輪指示 | A12c 完成後先停，回報使用者。 |
| 2026-11-18 | 使用者 A13 決定 | A13-1（base-microsoft）：選 b。根目錄 vcruntime140.dll、vcruntime140_1.dll 換成 Visual Studio 官方 Redist 版本；numpy／pandas 改名複本與 PySide6／shiboken6 的 9 份照現狀接受並揭露。同意此打包變更。使用者判斷適用 Visual Studio Community 授權 |
| 2026-11-18 | 使用者 A13 決定 | A13-2（base-qt）：接受現行 LGPL 做法（動態連結、隨包原文與固定上游原始碼連結、hosted Windows 可替換驗收），未知項目接受並揭露 |
| 2026-11-18 | 使用者 A13 決定 | A13-3（base-cpython、base-wheels-cffi）：libffi 僅有建置宣告，接受並在揭露檔註明版本為官方建置宣告 |
| 2026-11-18 | 使用者 A13 決定 | A13-4（base-wheels-numpy、pandas、pillow、lxml、cryptography、onnxruntime、pypdfium2、cffi）：選 b。先做 A12d 以 Windows 執行期觀測縮短未知清單，剩下的未知元件接受並揭露 |
| 2026-11-18 | 使用者 A13 決定 | A13-5（base-tesseract-models）：接受 CI 以固定來源靜態建置的 tesseract.exe 5.5.3 與固定提交的四語 tessdata_fast 模型 |
| 2026-11-18 | 使用者 A13 決定 | A13-6（base-clean-machine-manual）：同意測試版限制說明草稿：測試版非正式版；ONNX 繁中準確度已知缺口（內建 Tesseract 不受影響）；RAM 為軟性預算；未在乾淨 Windows 10／11 實機完整驗收；GPU 未在實卡驗證；部分內含元件版本未知並列於 known-gaps.json；安裝程式與 tesseract.exe 無程式碼簽章；問題回報到 GitHub Issues。該條目仍需大階段 C 證據才能關閉 |
| 2026-11-18 | 使用者 A13 決定 | A13-7（base-redistribution-decision）：同意 B1 以 CI artifact 公開產出基本包測試版 |
| 2026-11-18 | 使用者決定 | A12d 與 A13b 交給 Codex（GPT），依序各一個 PR |
| 2026-11-18 | 使用者決定 | GPT 用量耗盡、A12d 只完成一半：由 Claude reviewer 確認現況後交 Claude coder 收尾；A13b 也改交給 Claude coder |
| 2026-11-19 | 使用者決定 | 重新排程：CPU 的 A14–A17 移入大階段 B，改編號為 B3a（原 A14）、B3b（原 A15）、B3c（原 A16）、B3d（原 A17），作為 B3 的前置；A13c 完成後大階段 A 收尾並交 Claude planner 複查。D 節舊列中的「A14–A17」依此對照 |
| 2026-11-19 | 使用者決定 | B1 拆成 B1a（準備與試跑，不公開）與 B1b（公開產出）；A13c 與 B1a 可平行，B1b 待 planner 複查大階段 A 無必須修正後才做。測試版以 CI artifact 公開產出、保留 30 天，不建 Release 或 tag。A13c 與 B1a 交給 Codex（GPT） |
| 2026-11-19 | 使用者決定 | B3b 加入評估：以繁體中文識別模型（PP-OCRv5／v6 繁中、chinese_cht_PP-OCRv3_rec 等）解決 ONNX 繁中已知缺口；實際更換模型仍需使用者同意 |
| 2026-11-19 | 使用者決定 | B1b 採 planner 建議：以同一固定來源重建的安裝包公開，依據為與 A13b 固定候選完整逐檔清單的對照，並在公開說明聲明安裝程式容器與審閱時不同；若逐檔清單過期來不及，接受改用 repo 內較弱依據並在說明寫清楚 |
| 2026-11-19 | 使用者決定 | 公開上傳限定只從 main 觸發；B1b 公開完成後把 `PUBLIC_UPLOAD_ENABLED` 關回，之後需要重新公開時另開 PR 打開 |
| 2026-11-19 | 使用者決定 | 大階段 C 乾淨機驗收使用 B3 CPU 重新定版後的新版本，不使用 B1b 的公開包 |
| 2026-11-19 | 使用者決定 | B1b 交給 Codex（GPT），B2 同時進行 |
| 2026-11-20 | 使用者決定 | 簡體中文也常用，B3b 改模型時不可移除或降低簡中能力 |
| 2026-11-20 | 使用者決定 | 大階段 D 新增 D3（Tesseract 官方語言包選配下載：簡中、法、俄、西、德）與 D4（使用者自行下載模型加裝）；同意協調者的評估與架構調整方向 |
| 2026-11-20 | 使用者決定 | B1b（PR 38）合併，合併後的公開觸發與關回上傳開關交給 Codex（GPT）；B2（PR 37）的三項建議修正在合併前由 Codex 補上 |
| 2026-11-20 | 使用者決定 | B3a 交給 Codex（GPT） |
| 2026-11-20 | 使用者決定 | B3a 不走補原文同意流程：flatbuffers 與 rapidocr-onnxruntime 的原文已在 repo 與固定 CPU 候選 worker 內，B3a 沿用既有原文與路徑（不重抓、不改寫）、只接套件對應並加反例；`cpu-flatbuffers` 可關，`cpu-rapidocr-models` 只補 RapidOCR 套件原文部分、維持 open，PP-OCR 模型與 config.yaml 留給 B3b；若必須在 worker 內新增檔案路徑須先停下回報 |
| 2026-11-20 | 使用者決定 | B3b 交給 Codex（GPT） |
| 2026-11-20 | 使用者決定 | B3b 現有三個 PP-OCR 模型授權範圍選 A：接受 PaddleOCR 與 RapidOCR 的 Apache-2.0 涵蓋，隨 CPU 元件附兩份授權原文，並在揭露檔註明兩個 v4 權重與三個 ONNX 轉檔的授權未逐檔確認 |
| 2026-11-20 | 使用者決定 | 識別模型暫不更換；先以較大的繁中、簡中、英文樣本再評估 v4、v5 mobile、v6 small（必要時含繁中 v3），結果交使用者決定 |
| 2026-11-20 | 使用者決定 | 識別模型方向定為 PP-OCRv5 mobile（單一簡繁模型）；正式更換前先查明 v5 ONNX 轉檔來源與授權、以掃描類公開樣本複驗，通過後在 B3 更換；更換屬打包內容變更，B3 時再確認 |
| 2026-11-20 | 使用者決定 | B3c、B3d 交給 Codex（GPT） |
| 2026-11-20 | 使用者決定 | LibYAML 原文隨包列入 B3 重新定版；B3c 繼續完成查證，並系統性列出 CPU wheel 的待補原文清單 |
| 2026-11-20 | 使用者決定 | 協調者（主對話）預設模型改為 `claude-sonnet-5-5`，取代 2026-11-16 與 2026-11-17 決定中的 `claude-opus-5-5`；規劃者 `planner` 用 `claude-opus-5-5`、編程者 `coder` 用 `claude-haiku-5-5`、查驗者 `reviewer` 用 `claude-sonnet-5-5` 維持不變；推理強度維持中 |
| 2026-11-20 | 使用者決定 | 識別模型候選改以 PP-OCRv6 small 為主（v5 保留比較）；開放 `huggingface.co`、`paddle-model-ecology.bj.bcebos.com` 及 Hugging Face 下載主機（含 `us.aws.cdn.hf.co`）；後續查證交給 Claude coder |
| 2026-11-20 | 使用者決定 | B3c 的 GEOS（LGPL）選 A：設計受支援的替換路徑（例如放自備 DLL 的目錄並加驗收）；CPU Microsoft 六檔選 B：維持現狀，另外保存 CPython 與 wheel 各自的再散布依據；B3 待補原文照 reviewer 優先順序（LibYAML、Pillow、OpenCV、pyclipper，再查 onnxruntime、NumPy）。上述工作列入 B3 |
| 2026-11-20 | 使用者決定 | B3d 交給 Codex（GPT） |
| 2026-11-21 | 使用者決定 | B3-D2：CPU 交付通道選方案 1：程式內固定「測試通道」公鑰，私鑰由使用者建立並存為 GitHub Actions secret，CI 簽署 CPU 元件目錄；要求 Claude 提供逐步教學 |
| 2026-11-21 | 使用者決定 | B3-D1：識別模型換用 PP-OCRv6 small；換模型之前先做真實掃描複驗（由使用者列印並掃描 Claude 提供的測試 PDF）；簡中差異是否接受、模型卡授權、字表附檔方式、是否排除 v4 rec 於複驗後再確認 |
| 2026-11-21 | 使用者決定 | B3-D3：同意補原文（LibYAML、PaddleOCR、Pillow libaom／dav1d、OpenCV、pyclipper 等）改變安裝包內容；base 也一併補 |
| 2026-11-21 | 使用者決定 | B3-D4：GEOS 替換路徑採 (a)：受管目錄之外放使用者替換目錄並預先載入，不放寬完整性檢查 |
| 2026-11-21 | 使用者決定 | B3-D5：B3d 發現的重複授權檔與兩個 vendored `.py` 不處理；B3-D6（新 base 測試版是否重新公開、A13 決定是否沿用）等 B3 後半再問 |
| 2026-11-22 | 使用者決定 | B3-3 GEOS 使用者替換預設關閉，只有使用者明確啟用後，主程式才傳入替換參數。PR 58 由使用者確認後合併，B3-7 須等合併後先提交設計 |
| 2026-11-21 | 使用者決定 | 開放 `www.python.org`，用來核對 CPU worker 內 CPython 的 vcruntime 與官方發行包是否相同 |
| 2026-11-21 | 使用者決定 | B3-2 拆開：B3-2a（Pillow、pyclipper 原文）交 Claude coder，B3-2b（OpenCV zlib／libpng、onnxruntime、NumPy 查證，需 Windows 觀測）交 Codex（GPT） |
| 2026-11-22 | 使用者決定 | 開放 `aomedia.googlesource.com`（取得 libaom v3.14.1 的 LICENSE 與 PATENTS）；libyuv 的 PATENTS 不補 |
| 2026-11-23 | 使用者決定 | Claude 協調者每次 reviewer 複查完成後，要同步更新線上視覺進度頁（`docs/progress.json` 與 `docs/progress.html`）；寫入 CLAUDE.md 流程 |
| 2026-11-24 | 使用者決定 | 之後直接採用 v6（官方 small）（使用者初測一份真實繁中掃描後的指示；模型卡授權、字表附檔方式、是否排除 v4 rec 仍於 B3-6 開工前確認） |
| 2026-12-03 | 使用者決定 | OpenCV 靜態編入的 Intel ITT（ittnotify）採用 BSD-3-Clause 授權（選擇 BSD-3-Clause，不選 GPL-2.0-only、不兩者並附）；由 Claude coder 補入該授權原文（B3-2c） |
| 2026-12-03 | 使用者決定 | Windows 觀測（Orbbec、onnxruntime 建置資訊、ITT 與 IPP 建置行、numpy OpenBLAS 版本、cv2.pyd 雜湊）延到 B3-9 重新固定候選時一起做，現在不另排暫時 job |
| 2026-12-03 | 使用者決定 | B3-7b 實作決定（planner 計畫後詢問）：D1 同意基本包新增「通道」建置輸入（`base.spec` 與 build profile 各加一個輸入），只有測試版收錄測試政策與公鑰，正式版排除，release gates 查成品；D2 hosted 驗收用 Core 版基本包（不含 Tesseract，與 CPU worker 在同一 runner 建置，無模型跨 job）；D3 簽署 job 在無 secret 的前置步驟以 `--require-hashes --only-binary` 安裝固定版 cryptography，secret 只注入簽署步驟，不自建 GHCR 映像；D4 GUI 驗收採「同提交非凍結控制端以內建政策跑 Qt 匯入，凍結包驗模組收錄、指紋、`--cli` 受管 CPU 轉換與他鑰被拒」，不替凍結包加測試入口 |
| 2026-12-03 | 使用者決定 | B3-7 金鑰已建立並設定：Environment `cpu-test-signing`（Required reviewers 為使用者本人、未勾 Prevent self-review、部署分支限 `main`、保留「管理員可略過保護規則」預設）與 Environment secret `CPU_TEST_ED25519_PRIVATE_KEY_B64`；本機私鑰已刪除；公鑰 `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDbRlUf5alq4FS3N7SbdiaNoIJkdUy4GPP7wqn+X/DJW`、指紋 `SHA256:WvmpCMIoCohrXB4McVTQaZfh2ePsAGEa64cbXqH761E`、key_id `cpu-test-2026-01` |
| 2026-12-03 | 協調者選擇（非使用者決定） | B3-7b 其餘參數沿用 planner 建議：D5 建置 job 等簽章最多 60 分鐘、整個 job 90 分鐘，簽署 job 等建置紀錄最多 60 分鐘；D6 從原始碼執行不啟用測試通道，只有 profile 宣告測試通道的凍結包才啟用；D7 簽署目錄與報告 artifact 保留 7 天。「不配對 ZIP」做法留到 B3-7b2 實作時再定 |
| 2026-12-04 | 使用者在對話中回覆『三題照建議』 | 授權依據：先請上游確認授權是否涵蓋固定版 ONNX 與外部字表，在確認前不把模型卡宣告當成已確認。字表附檔：字表與 v6 ONNX 一起放進受管 CPU ZIP，兩檔各自驗 SHA-256，使用者只需一次離線安裝。v4 識別模型：等真實簡中掃描確認 v6 未退步，再從 CPU ZIP 排除 v4 識別模型；在此之前兩者並存。 |
| 2026-12-04 | 使用者在對話中回覆『直接選接受模型卡宣告』 | 取代同日「三題照建議」的授權依據一項。接受官方模型卡宣告的 Apache-2.0 作為受管 CPU ZIP 內揭露的依據；此決定只影響受管 ZIP 內的揭露，不解除不得上傳 CPU 元件的限制（`PUBLIC_UPLOAD_ENABLED` 維持 `False`，上傳仍須 B3-12／13 另行授權），也不代表 LICENSE 連結現況或轉檔授權範圍已逐檔確認。 |
| 2026-12-04 | 使用者在對話中回覆『三題照建議』（針對 B3-6 計畫的三個問題，與前述同日同句的前三題不同） | (1) 限制文字：選配 CPU OCR 改用 PP-OCRv6 small 後，使用者核准的限制文字改為「選配 CPU OCR 已改用 PP-OCRv6 small；固定繁中、簡中、英文合成樣本通過，真實掃描驗證有限（簡中真實掃描未驗），結果請核對」，實作於 B3-6c。 (2) 簡中掃描：排除 v4 識別模型的門檻為「逐頁與合計字元錯誤都不增加」（標點差異另列）；掃描評估在哪裡跑、B3-9 是否等待掃描，依 Claude 建議處理，並在 B3-6d 前向使用者確認。 (3) 開發用非受管 `onnx` 後端維持 v4，保留其「未達標」標籤與文件說明，預期失敗移除後不另設追蹤。 |
| 2026-12-06 | 使用者決定 | 同意改寫 AGENTS.md「保存品質限制」為：選配 CPU OCR（PP-OCRv6 small）真實掃描驗證有限（簡中未驗）、開發用 ONNX（v4）繁體未達標、Windows／GPU 未實機驗收、RAM 為軟性預算；B3-6c1、B3-6c2 兩個 PR 在 CI 通過後即可合併。B3-6c 的修改屬固定候選檔，要等 B3-9 重新固定後才進入測試版 |
| 2026-12-07 | 使用者在對話中回覆『七題全照建議』（針對 [B3-13 七題](docs/development-records/runs/b3-13-decision-pack-2026-12/README.md)） | 依該文件各題「建議」：Q1 選 A（維持現有限制，只保留報告，不上傳）；Q2 選 A（重新確認新版限制與公開範圍，模型卡授權宣告目前只供隨包揭露）；Q3 選 A（四語 Tesseract＋CPU 測試通道，前提是補齊該組合的來源清單與安裝驗收）；Q4 選 A（同一個下載拿齊兩包，前提是 Q1 批准兩包，Q1 為 A 時暫不適用）；Q5 選 A（先批准打開開關，只跑一次，最後關回）；Q6 選 A（例行換鑰短期接受兩把公鑰，前提是過渡驗收完成；懷疑金鑰外洩時先停止簽署與公開並依 B 的撤銷方式處理）；Q7 選 C（30 天）。Q1 為 A，所以 Q2 至 Q7 的答案只在日後另獲上傳授權後才適用；授權與再散布門檻未關閉前仍不對外上傳。B3-12 實作依此答案進行 |
| 2026-12-07 | 使用者在對話中回覆『N1 照建議選 a，N2、N3 照建議，現在開 12a 和 12b1』（針對 planner 的 B3-12 實作計畫三個問題） | N1 選 (a)：同意同一次執行內跨 job 傳遞公開上游的 tessdata 與 native candidate（B1b 先例），保留 1 天，不含 Setup、worker、v6 模型，作為 D2「驗收無模型跨 job」的例外，僅限四語基本包建置輸入。N2 與 N3 照 planner 建議：N2 B3-7b3 之後以四語取代 Core 為主（Core 對照是否保留，依 planner 建議，B3-12b2 時確認）；N3 多公鑰過渡準備（B3-12e）在授權前先做，不改 `test_channel.py`、不影響 X。同時指示開始 B3-12a、B3-12b1 |
| 2026-12-07 | 協調者選擇（非使用者決定） | B3-12b2 移除 Core 對照建置，改以四語基本包為主；簽署鏈重驗併入 12c2 的 main 實跑（12b2 的 PR 觸發不簽署）。native-inputs 只存公開上游輸入，保留 1 天 |
| 2026-12-07 | 協調者選擇（非使用者決定） | B3-12c1 的組裝腳本依各產生腳本的 `SCHEMA_VERSION` 驗證紀錄（isolation 為 3，其餘 1）；為此新增 `scripts/cpu_test_report_schema.py`，rehearsal 與 acceptance 改由它匯入常數，值不變，接受此超出原交辦範圍的小改動。B3-12e 的 `main()` 未預期錯誤訊息改為固定字串（reviewer 建議項，不退回）。 |
| 2026-12-08 | 使用者在對話中回覆『U1 不等，U2 等 9e 清單，9c 和 9d 指令給我』（針對 planner 的 B3-9 計畫兩題） | U1：B3-9 不等 B3-6d（真實簡中掃描），先以 v4 與 v6 並存固定 X；掃描交回後再做 B3-6d，base 與 cpu 屆時再固定一次。U2：cpu-wheels 14 項與 cpu-cpython（libffi）是否接受並隨包揭露，等 9e 乾跑清單出來後再答，不是現在決定。9c、9d 交 GPT 做 |
| 2026-12-08 | 協調者選擇（非使用者決定） | 接受 B3-12e 的 `main()` 未預期錯誤訊息改為固定字串（reviewer 建議項，超出原交辦但無測試依賴舊訊息）；B3-12d 的接線建議（真實 API 回應投影與快照測試、`expires_at` 格式、`-h` 結束碼）留到授權上傳後的接線階段；B3-9 計畫採 planner 建議的 B3-10／11 拆 a／b |
| 2026-12-09 | 使用者在對話中回覆『U2 要』（針對 [B3-9e 乾跑清單](docs/development-records/runs/b3-9e-x0-dry-run-2026-12-09/README.md)，B3-10a-1：cpu-cpython） | libffi 僅有建置宣告：接受並在 CPU 元件隨包揭露檔註明，且在固定 X 之前決定。不代表允許上傳，PUBLIC_UPLOAD_ENABLED 與 CPU_PUBLIC_UPLOAD_ENABLED 維持關閉 |
| 2026-12-09 | 使用者在對話中回覆『U2 要』（針對 [B3-9e 乾跑清單](docs/development-records/runs/b3-9e-x0-dry-run-2026-12-09/README.md)，B3-10a-2：cpu-wheels） | 14 項未知元件接受並在隨包揭露：numpy（gcc-runtime-libgfortran、numpy-bundled-sources）、onnxruntime（onnxruntime-third-party-superset）、opencv-python（ipp-icv、libjpeg-turbo、libpng、libtiff、libwebp、openjpeg、protobuf、zlib）、pillow（fribidi、libyuv、raqm），且在固定 X 之前決定。不代表允許上傳 |
| 2026-12-09 | 協調者選擇（非使用者決定） | B3-9 細化採 planner 計畫：9c2、9f0 兩個新編號、內容凍結、X 為 9f-2 並以固定分支驗證、K1～K4 機械檢查；`COMPONENT_VERSION` 維持 1.0.1（要改須在 X 之前）；cpu-flatbuffers 條目保留、移除過期選擇器。B3-9b3 reviewer 兩項建議（cpu_ocr 項目 status／路徑範圍加深、舊格式非空 cpu_ocr 邊界無測試）留待日後 |
| 2026-12-10 | 使用者在對話中回覆『現在暫時優先在這邊作業這邊TOKEN剩比較多』與『CI 過了就合併 PR 102，之後全部都在這邊跑，直到需要我下決定才停』 | 作業方式：暫時優先由 Claude 在本環境推進，不再每步交 GPT；協調者連續執行直到需要使用者決定才停。不改變合併規則：編號項目 CI 全綠且查驗無必須修正即合併，非編號文件 PR 須使用者說合併；不推送 GPT 的分支。GPT 的 PR 101、102 已依此合併 |
| 2026-12-10 | 使用者在對話中選擇『A．全部照現狀接受並揭露（推薦）』（AskUserQuestion，針對 B3-10b：cpu-microsoft 的 6 個 CPU Microsoft 執行期檔案） | 6 個檔案照現狀接受並在隨包揭露，不改套件內容，與 base A13-1 一致。接受只代表隨包揭露，不代表允許上傳，PUBLIC_UPLOAD_ENABLED 與 CPU_PUBLIC_UPLOAD_ENABLED 維持關閉 |
| 2026-12-10 | 使用者在對話中選擇『A．接受並隨包揭露（推薦）』（AskUserQuestion，針對 B3-10c：cpu-rapidocr-models，依 2026-11-20 B3b 選 A 與 2026-12-04 接受模型卡宣告，照 known-gaps.md 現行揭露，含 LICENSE 連結失效、逐檔授權、轉檔授權、字表四項待確認） | cpu-rapidocr-models 接受並隨 CPU 包揭露，揭露內容不變。只代表隨包揭露，不代表允許上傳，PUBLIC_UPLOAD_ENABLED 與 CPU_PUBLIC_UPLOAD_ENABLED 維持關閉 |
| 2026-12-10 | 使用者在對話中選擇『A．接受並隨包揭露（推薦）』（AskUserQuestion，針對 B3-10c：cpu-geos，GEOS 3.14.1 照現行 LGPL 做法，含動態連結、隨包 LICENSE_GEOS 與 geos-lgpl-notice.md、固定上游原始碼連結、預設關閉的使用者替換路徑、hosted Windows 驗收而非實體機，X 的凍結 worker 尚未再複驗替換功能） | cpu-geos 接受並隨 CPU 包揭露。只代表隨包揭露，不代表允許上傳；替換驗收尚未以 X 重跑須在證據說明中寫明 |
| 2026-12-10 | 使用者在對話中選擇『比對 base，只登記，併到之後 B3-6d 重新固定時再處理（推薦）』（AskUserQuestion，針對 cpu-microsoft 六個 DLL 的隨包揭露文字目前只有登記表記錄、包內沒有列出它們的文字） | 現在不改隨包位元組，不在包內新增 Microsoft DLL 揭露文字；於 B3-6d 重新固定候選時再處理。同日另回覆『同意合併 PR 110』（STATUS 同步與 B3-10b 決定存檔，非編號文件 PR） |
| 2026-12-11 | 使用者在對話中選擇『A．同意（推薦）』（AskUserQuestion，針對 U2：cpu-redistribution-decision，CPU 再散布門檻視為已達成） | cpu-redistribution-decision 轉 user_approved，只代表再散布門檻關閉，不代表允許上傳；PUBLIC_UPLOAD_ENABLED 與 CPU_PUBLIC_UPLOAD_ENABLED 維持關閉，B3-13 上傳授權另行詢問 |
| 2026-12-11 | 使用者在對話中選擇『A．批准，併入 12f4 的 main dispatch（推薦）』（AskUserQuestion，針對 12c2：Environment cpu-test-signing 的簽署執行） | 批准以 X 建出的 ZIP 做一次簽署執行，併入 12f4 的 main dispatch；簽署 JSON 只是報告，ZIP 不上傳。尚未給日期：12f3 已合併且 dispatch 備妥時，須告知使用者到 GitHub 核准該次 Environment 執行 |
| 2026-12-12 | 使用者在對話中回覆『先不上傳』（B3-13 上傳授權的選擇：選項 1，由另一個對話轉達） | B3-13 暫不上傳：維持現狀，不上傳任何測試包（Setup、worker、模型、CI artifact 皆然），PUBLIC_UPLOAD_ENABLED 與 CPU_PUBLIC_UPLOAD_ENABLED 維持關閉；之後要上傳時再詢問使用者。先做 B3-6d 與其他選配項目 |
| 2026-12-12 | 使用者透過另一個對話以 Allow 傳達：『B3-6d 的簡體中文掃描檔驗證，可以用網路上找到的公開範例，不用等使用者提供自己的檔案。上傳的決定不變，仍然先不上傳。』並同意合併等待同意的 STATUS 文件 PR（PR 119 已合併） | B3-6d 改用公開簡中範例，不再等使用者的掃描檔；上傳仍不變。取代 2026-12-08 U1 中「掃描交回後再做 B3-6d」的等待條件（U1 其餘不變） |
| 2026-12-12 | 使用者在對話中選擇『A．用 XFUND 為主，CC-OCR 為輔（推薦）』（AskUserQuestion，針對 B3-6d 公開簡中樣本來源與授權；XFUND 簡中驗證集為 CC BY-NC-SA 4.0，只用於評估、repo 只保存雜湊與逐頁數字，不保存影像或答案文字） | 樣本：XFUND zh.val 為判定用主樣本，CC-OCR 為輔助；OmniDocBench（僅限研究）不用；影像、答案文字與 OCR 原文不進 repo 與 CI artifact |
| 2026-12-12 | 使用者在對話中選擇『A．照建議（推薦）』（AskUserQuestion，針對 B3-6d 判定解讀：沿用 2026-12-04 門檻，主指標為 XFUND 逐框裁切只跑識別，字元錯誤先去空白再去標點後計算，標點差異另列，整頁產品路徑結果只當輔助） | 判定解讀依此寫死於評估腳本與 README |
| 2026-12-12 | 使用者在對話中選擇『A．可以（推薦）』（AskUserQuestion，針對 B3-6d 流程：在本環境 Linux 手動跑、不上傳、不進 CI，只提交數字摘要與限制說明〔寫明以公開範例驗證，不等於使用者自己的簡中文件〕；結果交使用者判定是否排除 v4 識別模型、新限制文字句子、cpu-rapidocr-models 揭露文字改動，核准後才改） | 6d-1 只做取樣與評估；排除 v4、限制文字、揭露文字改動、X′ 都等使用者核准結果後才進行 |
| 2026-12-12 | 使用者在對話中回覆『改成「簡中僅以公開範例驗證」，v4 先保留』（針對 6d-1 結果：合計 v6 較少、逐頁嚴格判定未通過；使用者在看過「簡中限制文字」現行原文與擬改寫法後核准） | 限制文字中的「（簡中真實掃描未驗）」改為「簡中僅以公開範例驗證」，並同步使用者指南、限制文件、MODEL-NOTICE、已知缺口、測試與 AGENTS.md「保存品質限制」；**v4 識別模型保留，不排除**，cpu-rapidocr-models 揭露文字與 package_cpu_worker 的 v4 規則都不改；因會動到隨包程式位元組，後續須重新固定 X′（6d-3，簽署須使用者重新核准）。不宣稱已驗證使用者自己的簡中文件 |
| 2026-12-12 | 使用者在對話中選擇『維持只登記，與基本包一致（推薦）』（AskUserQuestion，針對 B3-6d-3 重新固定 X′ 前，cpu 包 Microsoft 執行庫〔DLL〕是否加入隨包揭露文字；原 2026-12-10 決定延到 B3-6d 重新固定時再處理） | cpu Microsoft DLL 維持只在登記表登記、不新增隨包揭露文字，與基本包一致；X′ 不因此改任何檔案，旗標仍 (F,T,T,F) |
| 2026-12-12 | 使用者在對話中選擇『先不簽署（推薦）』（AskUserQuestion，針對 X′ 完成後測試通道簽署 12c2 是否再做） | 6d-4 只跑 hosted 報告，不簽署；到簽署核准階段由協調者取消該 run，不請使用者操作；之後要簽署須使用者另行核准 |
| 2026-12-14 | 使用者在對話中（跨工作階段訊息，原文引用） | 乾淨機驗收取得安裝包選「1 自己建置」，並要求「先寫建置手冊」；不上傳 Setup。後續於日常機新建標準帳戶做冒煙測試（非乾淨機） |
| 2026-12-15 | 使用者在對話中 | 「兩個 PR 都合併」（PR 129、130，已合併）；「PR 83 先不動」；冒煙測試後說「沒有要補測的，開始整理證據」（重開機後轉檔、降低 RAM 保留量實驗皆未測）；對四項已知限制回答「四項都已知悉」 |
| 2026-12-16 | 使用者在對話中 | 「把回饋項目裡的 cmd 視窗問題先排進下一階段」；圖片獨立儲存先請 planner 評估後，使用者答覆：「排在 X′ 交付後，並和 cmd 視窗修正合成同一輪新候選」；功能範圍「都做，都要」（含 PDF 快速模式、PDF 版面裁切）；預設與設定「預設關，寫」（預設關閉，寫入設定檔）；衝突處理「自動編號」。第 5 點（開關關閉時 pptx、docx 無效連結是否清除）使用者要求先說明 |
| 2026-12-16 | 使用者在對話中 | 針對 F1 做法答覆：「選 A，合併 PR 135」。即同意改打包方式為 A：`packaging/base.spec` 改 `console=False`，並對子程序補 `CREATE_NO_WINDOW`；`ocr-worker.spec` 不動。其餘待決事項（F7 開始時點、去掉原副檔名、關閉時是否自動編號等）仍未決定 |
| 2026-12-16 | 使用者在對話中 | PR 137 hosted 驗證在 Qt 替換驗收失敗後，選擇『改驗收判定方式』並確認維持做法 A（問：「不能維持A?」）；並指示「等 reviewer 查驗後推 PR 137」 |
| 2026-12-17 | 使用者在對話中 | 答覆 F2 前的兩個問題：「去掉副檔名，關閉時也自動編號」。即輸出檔名去掉原副檔名（`01_native.pdf.md` → `01_native.md`），並且不論圖片另存開關是否開啟，輸出檔已存在時一律自動編號為 `名稱(1).md`（不再回報 FileExistsError）；`a.pdf` 與 `a.docx` 同名衝突靠自動編號解決。取代 2026-12-16 紀錄中「關閉時輸出與現況逐位元組相同」對檔名與衝突行為的部分（.md 內容仍逐位元組相同） |
| 2026-12-16 | 使用者在對話中 | 針對上列第 5 點答覆：「維持現況，之後再另開小項目處理」（開關關閉時輸出與現況逐位元組相同，pptx 的 `Picture1.jpg` 懸空連結與 docx 截斷連結暫不處理，另開小項目） |
| 2026-12-17 | 使用者在對話中 | F5 規劃後答覆：PDF 版面裁切「獨立開關，預設關（建議）」；OCR 掃描頁整頁圖片「F5 先不做（建議）」。planner 建議並由協調者沿用（未問使用者）：裁切框內圖表文字仍保留在正文、渲染 150 DPI | 見 STATUS C 的 F5a／F5b |
| 2026-12-21 | 使用者在對話中 | F7 規劃後答覆：新候選 Y 版號「維持 0.19.1（建議）」，不改版號、cpu `COMPONENT_VERSION` 1.0.1 不動，Setup 以 SHA 與 BUILD-INFO 區分；使用者並要求「現在開始 F7a～d」。乾淨機驗收改用 Y 或沿用 X′：使用者詢問兩者差別、尚未開始跑，協調者建議改用 Y 與 F7e 合併（待使用者確認） | 見 STATUS C 的 F7a～d 規劃 |
| 2026-12-21 | 使用者在對話中 | 針對協調者的提問「乾淨機驗收要改用候選 Y 自建的 Setup，並與 F7e 實機冒煙合併成一次嗎？」選擇「改用 Y 並合併」。取代上一列「待使用者確認」的部分：乾淨機驗收（base-clean-machine-manual）改用 Y 自建 Setup，與 F7e 合併成一次；手冊 `docs/clean-machine-test-manual.md` 的 4.7、第 0 節、4.1、第 3 節需更新 | 見 STATUS C 的 F7a～d 規劃 |
| 2026-12-22 | 使用者在對話中（經專案總管對話轉達，原文引用） | 看過 F8 計畫與總管建議後回覆：「照總管建議開工」。依總管整理的八項決定：(1) 做 F8、出候選 Z，Z 固定後到 Z-c（建議延到 Z-d）凍結隨包輸入；(2) F8a 採 B＋A 混合（無文字無圖標失敗不留檔；無文字但有圖標完成加警告；例外放 conversion.py、不動 core.py）；(3) F8b 照三項修正、合成夾具、不放 918761 進 repo；(4) F8c 做 Delete 鍵與右鍵選單、預覽清除鈕、OCR 頁不存圖提示、輸出資料夾預設輕量版（不動 settings schema），RAM 逾時重試、cpu 灰掉、安裝程式多語延後；(5) 版號維持 0.19.1；(6) base-clean-machine-manual 等 Z-e 後以 Z 證據關閉；(7) Z-e 精簡全流程加新增項、合成測試包可提交；(8) 精準模式裁切正面案例併入 Z-e。細節見 [docs/f8-plan.md](docs/f8-plan.md) 第十一節 | 見 docs/f8-plan.md |
| 2026-12-22 | 使用者在對話中（經專案總管對話轉達，原文引用） | 補充目標：「另外補充說明一下，現階段目標是先產出一版堪用的成品(版本號1.0.0(第一版正式版))之後再繼續滾動修正。此外之後還想規劃免裝檔版本、安裝檔要能切換語言(目前只是中文，我想要點擊安裝檔時一開始頁面能選擇操作語言如中文、日文、韓文)等」；並答覆三項：「1. 1.0.0 的意思： 只是自建版號的里程碑　2.去掉 Preview　3.照總管建議」。總管建議（使用者同意）：F8a／F8b（與 F8c）全部合併後、固定 Z 前插入「升版 1.0.0＋去 Preview」PR，cpu COMPONENT_VERSION 1.0.1 不動；免安裝版與安裝檔語言選擇延後到 1.0 之後。取代上方 2026-12-21「維持 0.19.1」對 Z 的適用（Y 仍是 0.19.1）。細節見 [docs/f8-plan.md](docs/f8-plan.md) 第十二節 | 見 docs/f8-plan.md |
| 2026-12-22 | 使用者在對話中（經專案總管對話轉達，原文引用） | 升版 1.0.0＋去 Preview 時的安裝升級語意：「換掉 AppId」；新舊版並存，舊 Preview 版需手動解除安裝，手冊與 Z-e 要寫明。另一則：base-clean-machine-manual「現在就關」，用 Y 的證據關閉、不等 Z-e（由 C 對話規劃，會動 EXPECTED_FLAGS 等，順序由總管排；本列取代 [docs/f8-plan.md](docs/f8-plan.md) 第十一節第 6 項的「等 Z-e」）。升版 PR 開工前須先確認設定實際存放位置不含 Preview、不需搬移使用者資料；若需搬移或解除安裝行為有變化，停下回報 | 見 docs/f8-plan.md |
| 2026-12-22 | 使用者在對話中 | 乾淨機測試後，針對協調者列出的第 8 項「對四項限制的確認：ONNX v4 繁中未達標、RAM 為軟性預算、GPU 未驗、簡中僅以公開範例驗證」答覆：「有」。即使用者對乾淨機結果再確認一次這四項限制 | 見 stage-c-base-clean-machine-2026-12-22 |
| 2026-12-22 | 使用者在對話中 | 針對協調者的提問「要我開始整理 `stage-c-` 證據目錄並開 PR 嗎？這一步只存證據，不會改 `base-clean-machine-manual` 的狀態」答覆：「開始整理 stage-c 證據目錄並開 PR」。這不是關閉條目的確認，關閉須另行明確確認 | 見 STATUS B 節與證據目錄 |
| 2026-12-10 | 協調者選擇（非使用者決定） | B3-9 的候選綁定稽核（`--git`）有 5 列失敗（cryptography 觀測鍵不含路徑、qt 目錄無來源審閱鍵 2 列、cpu 微軟 redist probe 含 cpu 候選沒有的 PySide／shiboken DLL、cpu-wheels 內嵌執行期含 lxml）：A13b 基準已有前四類，判定為稽核規則的既有限制，不放寬規則、不改隨包檔，改在測試中逐列明列並在 C 節記錄，不當作通過；規則改進留待後續。同時接受 base 的 10 個條目只改 `known-gaps.json` 那筆 evidence sha（登記表要求同步）。X 之後只改登記表、目錄、證據、腳本常數與測試（K1），隨包位元組只有 Qt 目錄的 `source_commit` 不同（K2）|
| 2026-12-06 | 協調者選擇（非使用者決定） | 合併 PR 75 時：等待 CI 以 gh api 輪詢而不用 `needs`；測試通道「不配對 ZIP」採「同一提交再建置一次」；PR 80 修正 `test_managed_session_on_offline_channel_issues_no_request` 用真實時鐘驗證固定目錄視窗（2026-12-05 到期）造成的 CI 紅燈，使用者於同日同意合併。受管 CPU 限制短標籤「受管 CPU OCR（選配、PP-OCRv6 small，結果請核對）」為協調者措辭，完整句放提示與使用說明 |

接手先列 PR，再讀最新分支的 AGENTS.md 與 STATUS.md。B3-3 已合併；下一步 Codex 做 B3-7 設計說明，B3-2b、B3-2c 已完成並合併，B3b6 等使用者交回掃描檔。每次查驗完成要同步線上進度頁。不建 Release／tag。
