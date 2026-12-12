# B3-6d1：公開簡中掃描範例的 OCR 識別比較（PP-OCRv4 開發用 vs PP-OCRv6 small）

日期：2026-12-12。依據：STATUS.md D 節 2026-12-12 四列（使用者決定：用公開範例、XFUND 為主、CC-OCR 為輔、沿用 2026-12-04 門檻、流程只在本環境手動跑、不上傳、不進 CI）。

## 這是什麼、不是什麼

- 公開範例**不是使用者自己的文件**。本結果只代表「公開簡中範例」上的表現，不等於使用者的繁中真實掃描，也不等於簡中文件在任何情況下都可靠。
- 結論的正確寫法是「簡中以公開範例驗證」，不寫「已驗證」。
- 這個目錄只放數字、雜湊與說明。影像、答案文字與 OCR 原文都沒有放進 repo，也不在 CI artifact 中。
- 只在本環境的 Linux 手動跑，沒有在 Windows 或 hosted runner 上跑。Linux 結果不等於 Windows 結果。
- 與先前合成樣本（B3b2、B3b5）性質不同：那些是合成劣化圖，這裡是真實掃描／拍攝的表單與文件，但版面、字型與內容都是公開資料集的，與使用者文件不同。

## 做了什麼

1. 取得樣本（實際探測結果）：
   - **XFUND zh.val（主樣本）**：GitHub `doc-analysis/XFUND` release `v1.0`，`zh.val.zip`（50 張 JPG）與 `zh.val.json`（逐框文字、座標、標籤）。直接下載 release 資產可用（github.com 的 repo 頁面對本環境回 403，但 release 下載會 302 到 release-assets，實際可取得）。授權依使用者決定記為 CC BY-NC-SA 4.0；本次未另行核對授權原文。
   - **CC-OCR（輔助）**：Hugging Face `wulipc/CC-OCR`，commit `c64517e92179991d509776064174776700cdd5a2`，資料卡授權 MIT。使用 `doc_parsing/doc/doc_scan_chn_75.tsv`（75 列，答案為 LaTeX）與 `multi_scene_ocr/document_text/zh_doc_100.tsv`（100 列，答案為純文字，無閱讀順序）。
2. 模型：
   - v4 ＝ rapidocr-onnxruntime 1.4.4 套件內附的 `ch_PP-OCRv4_rec_infer.onnx`，SHA-256 `48fc40f2…`（已核對，與 `src/desktop_app/onnx_ocr.py` 登記值相同）。
   - v6 ＝ `scripts/fetch_ppocrv6_models.py` 以固定 revision `b8f84f0b…` 實際下載（huggingface.co 本次可連線），ONNX `5435fd74…`、字表 `b5f2bfe2…`，大小與雜湊全部通過。
3. 主指標（判定用）：XFUND 每框依標註座標裁切，**只跑識別**（`RapidOCR.text_rec`，單張單批次），偵測與方向分類不參與；兩個模型用同一批裁切。引擎建立沿用 B3b5 的 `build_engine()`。計分沿用 B3b 的 `normalized()` 與 `edit_distance()`：先 NFC、去空白，再去掉 Unicode 類別 P 的標點後計算編輯距離；標點編輯數＝含標點編輯數－去標點編輯數，另列，不計入判定。
4. 輔助指標（只報告，不判定）：
   - XFUND 整頁、CC-OCR 兩組整頁，走產品路徑 `desktop_app.onnx_ocr.OnnxOCR`（v4 為 `recognizer=None`，v6 為 `V6Paths`），含偵測。因閱讀順序不可靠，改用不看順序的字元多重集合誤差（漏字加多字）。
   - CC-OCR LaTeX 答案以 `latex_to_text()` 轉純文字（規則見腳本 docstring：去 `\begin/\end/\hline`，`\multicolumn`、`\multirow` 去掉前兩個參數，`\section*{}` 等保留內容，`\( \)` 去分隔符，`\%` 還原，`\\` 換行，`&` 換空白，其餘指令與大括號去掉）。這是固定規則，不是人工校對，答案轉換本身有誤差。
5. 逐頁嚴格判定：每頁 v6 的去標點字元錯誤都不得多於 v4，合計亦同。

## 結果

主指標（XFUND zh.val，50 頁、3629 框、去標點參考字數 28560）：

| 項目 | v4（開發用） | v6 small（固定版） |
| --- | ---: | ---: |
| 字元錯誤（去標點） | 1886（6.60%） | 1738（6.09%） |
| 標點編輯數（另列） | 1224 | 1162 |
| 含標點編輯數 | 3110 | 2900 |

- 合計：v6 的字元錯誤少於 v4（1738 < 1886），合計條件符合。
- 逐頁：v6 較少 27 頁，相同 5 頁，**較多 18 頁**。
- **逐頁嚴格判定：未通過。** 下列 18 頁 v6 的字元錯誤多於 v4（頁 ID：v4→v6）：
  zh_val_1（15→20）、zh_val_2（9→10）、zh_val_3（9→25）、zh_val_7（47→51）、zh_val_10（31→35）、zh_val_11（25→26）、zh_val_12（1→2）、zh_val_15（0→1）、zh_val_19（19→24）、zh_val_20（186→210）、zh_val_22（100→108）、zh_val_23（2→4）、zh_val_35（37→38）、zh_val_38（55→69）、zh_val_39（27→28）、zh_val_45（49→52）、zh_val_46（272→282）、zh_val_47（108→110）。
  這些是否翻盤、如何解讀，由使用者決定；本文件不替使用者決定。
- 依標籤（XFUND 標註自帶，非手寫判斷）：question 框 v4 1264、v6 1346（v6 較多）；answer 框 387 對 194；other 框 233 對 198；header 框 2 對 0。
- 標點：逐頁標點編輯數 v6 多於 v4 的有 18 頁（列於 results.json 的 `punct_worse_pages`），標點另列，未納入判定。

輔助指標：

| 樣本（整頁，產品路徑） | v4 | v6 | 說明 |
| --- | ---: | ---: | --- |
| XFUND 50 頁（多重集合誤差／參考字數） | 1143（4.00%） | 775（2.71%） | 不看順序 |
| CC-OCR doc_scan_chn_75（75 項） | 5539（7.75%） | 5309（7.43%） | 答案為 LaTeX 轉換後 |
| CC-OCR zh_doc_100（100 項） | 5917（16.13%） | 5184（14.13%） | 答案為純文字 |

輔助指標均為 v6 較少錯誤，但它們不參與判定。

## 限制（請一併閱讀）

- 手寫：XFUND 標註沒有手寫／印刷的標記，本次**沒有**做手寫與印刷體分開列。目視抽查的 2 頁（zh_val_0、zh_val_20）都是印刷表單或打字填寫，只有勾選符號為手繪，沒有看到明顯手寫文字框。其餘 48 頁未逐頁目視，因此不能宣稱「無手寫」。
- 「是否真為掃描」：只目視抽查 2 頁。zh_val_0 呈現掃描件的灰底與微歪斜；zh_val_20 的填寫內容像數位列印字型。整批 50 頁是否都是掃描、或混有數位輸出，未逐頁確認。
- 版面：XFUND 為表單，內容虛構，版面單一；CC-OCR 的 doc_scan 為文件與表格，答案為 LaTeX 經固定規則轉換。
- 主指標只跑識別（不含偵測），與產品整頁流程不同；整頁結果只當輔助。
- 單一 Linux 環境、CPU 單執行緒；Windows 與 GPU 未驗證。
- 逐框裁切的上下文不同於整頁：裁切不含鄰近文字與版面脈絡。
- 標點統計依 Unicode 類別 P，符號類（如 ￥、＋）不算標點；全形與半形差異計入標點。
- 測試結果不代表模型在使用者的繁中真實掃描上的表現。B3-9 與 B3-6d 的後續決定（排除 v4、限制文字、揭露文字）仍須使用者核准，本次不做。

## 檔案

- `evaluate_zh_hans_scan.py`：評估腳本。拒絕條件：樣本位元組數與 SHA-256、v4／v6 模型雜湊、XFUND 頁數 50 與框數 3629、CC-OCR 列數 75 與 100、影像尺寸與標註不符，任一不符即停止。輸出檔必須是新檔。
- `results.json`：只有數字、雜湊與頁 ID，逐頁與合計，不含影像與文字。
- `manifest.json`：日期、來源提交、結果摘要、輸入來源與雜湊、檔案雜湊、keywords。
- `tests/test_b3_6d1_zh_hans_scan.py`（在 repo 的 tests 目錄）：12 項，含自製小樣本的計分、拒絕條件與證據目錄檢查（無影像副檔名、無超過 1MB 的檔案、摘要與逐頁一致、manifest 雜湊相符）。CI 不連網、不需模型。

## 重現

環境：Python 3.12.3，`packaging/requirements-linux.txt` 以 `--require-hashes` 安裝（含 rapidocr-onnxruntime 1.4.4、onnxruntime 1.31.1、numpy 2.5.4、opencv-python 5.0.0.93、pillow 13.0.0）。rapidocr 1.4.4 的 wheel 要求 Python <3.13，因此不能用 3.13 環境。

```
PYTHONPATH=src:tests QT_QPA_PLATFORM=offscreen OMP_NUM_THREADS=1 python \
  docs/development-records/runs/b3-6d1-public-zh-hans-scan-2026-12-12/evaluate_zh_hans_scan.py \
  --xfund-zip DIR/zh.val.zip --xfund-json DIR/zh.val.json \
  --cc-scan-tsv DIR/doc_scan_chn_75.tsv --cc-doc-tsv DIR/zh_doc_100.tsv \
  --v6-onnx DIR/ppocrv6/inference.onnx --v6-keys DIR/ppocrv6/ppocrv6-small-rec-keys.txt \
  --workdir DIR/work --output DIR/results.json
```

`DIR/work` 必須在 repo 外。

## 來源提交

基底：`origin/claude/b3-6d1`（9b02de2）。本次新增的檔案尚未提交，由協調者決定提交與 PR。
