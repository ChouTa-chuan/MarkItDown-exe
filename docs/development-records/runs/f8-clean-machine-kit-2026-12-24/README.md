# F8 乾淨機測試包（2026-12-24）

這個目錄是候選 Z（固定分支 `claude/f8z-adee77e`，SHA `adee77e6ddb569de5444ba299319e82885da7652`）的乾淨機補充測試包，供使用者在 Windows 實機驗收 F8a（快速模式空輸出）、F8b（裁切框完整度）與 F3（Office 圖片另存）使用。**全部是自製的合成檔，不含任何使用者文件，也不含公開論文（918761.pdf）**。乾淨機不需要 Python，只要下載檔案即可使用；手冊見 [clean-machine-test-manual.md](../../../clean-machine-test-manual.md)。

這裡的預期結果是 **Linux 上用本專案程式跑出來的結果**，只作為 Windows 實機結果的對照，不能取代實機驗收。

## 檔案

| 檔名 | 用途 | 手冊 |
| --- | --- | --- |
| [kit-docx-2images.docx](kit-docx-2images.docx) | Word，2 張合成圖（圖 A、圖 B），各一段正文 | 4.9 |
| [kit-pptx-2images.pptx](kit-pptx-2images.pptx) | PowerPoint，2 頁，每頁 1 張圖 | 4.9 |
| [kit-xlsx-2images.xlsx](kit-xlsx-2images.xlsx) | Excel，同一工作表內 2 張圖 | 4.9 |
| [kit-text-vector-chart.pdf](kit-text-vector-chart.pdf) | 一頁英文正文加向量長條圖（路徑繪製，不是影像） | 4.10 |
| [kit-chemistry-labels.pdf](kit-chemistry-labels.pdf) | 合成化學式頁：兩個六角環、紫色 OH、COOH，中間箭頭，同列正文 | 4.12 |
| [kit-image-only.pdf](kit-image-only.pdf) | 純影像 PDF（整頁一張灰階影像，沒有文字層） | 4.11 |
| [kit-text-plus-image.pdf](kit-text-plus-image.pdf) | 有文字層加一張圖，作為對照 | 4.11 |
| [make_kit.py](make_kit.py) | 生成上述檔案的腳本（只在建置機重跑） | — |
| [check_kit_on_linux.py](check_kit_on_linux.py) | 用專案程式跑一次每份檔，產生 [linux-check-results.json](linux-check-results.json) | — |
| [linux-check-results.json](linux-check-results.json) | 上述核對的原始結果（32 筆） | — |
| [manifest.json](manifest.json) | 各檔 bytes 與 sha256 | — |

## 做了什麼

- `make_kit.py` 用 Pillow 畫出兩張固定像素的合成圖（圖 A：紅藍格與黃色圓盤；圖 B：綠底橘條與白色三角形）；docx／pptx／xlsx 用 python-docx 1.2.0、python-pptx 1.0.2、openpyxl 3.1.5 寫出；PDF 用 reportlab 以 invariant 模式寫出。
- 化學式頁的座標與逐線繪製方式，取自 `tests/test_pdf_figures_labels.py` 的 `write_scheme`（只參考合成方式，沒有引入該測試的程式碼）。
- 可重現性：同一環境連跑兩次，七份檔的 sha256 完全相同（先修正了 openpyxl 會把 `dcterms:modified` 覆寫為當下時間的問題）。另外用釘定的 reportlab 4.4.9 重跑，四份 PDF 與倉庫內的位元組一致；產生時 venv 內是 reportlab 5.0.1，兩者結果相同。docx／pptx／xlsx 的套件版本與鎖檔一致。
- 生成的 ZIP 條目時間固定為 1980-01-01，核心屬性（建立、修改時間）固定為 2026-12-24 00:00 UTC。

## Linux 上的預期結果

核對指令與環境見 [check_kit_on_linux.py](check_kit_on_linux.py) 的說明。Linux 測試用的 markitdown 是 `vendor/markitdown/src`（UPSTREAM 0.1.9），並另外安裝了 `mammoth==1.13.0`（鎖檔已釘）。

**F8a（手冊 4.11）**

| 檔案與選項 | 結果 |
| --- | --- |
| kit-image-only.pdf，快速，不另存 | **失敗**：「快速模式沒有取得任何文字（這份 PDF 可能是掃描檔或純影像），因此未產生輸出。若為掃描檔，請改用精準模式（OCR）處理。」不產生 .md，不留 _images |
| kit-image-only.pdf，快速，另存圖片 | **完成，帶警告**：「快速模式沒有取得任何文字，只另存了 1 張圖片；若為掃描檔請改用精準模式。」`.md` 內一個連結 `![img-0001](<img_images/img-0001.png>)`，`img_images` 內 1 張 img-0001.png |
| kit-text-plus-image.pdf，快速，不另存 | 完成，**沒有警告**，`.md` 只有正文，0 個圖片連結 |
| kit-text-plus-image.pdf，快速，另存圖片 | 完成，**沒有警告**（因為有文字），另存 1 張 img-0001.png，`.md` 內 1 個連結 |

注意：f8-plan 只要求「純影像加另存」才警告；kit-text-plus-image.pdf 是對照用。F8a 的程式只在「沒有任何文字」時才發警告（見 `conversion.py` 的 `_markdown_has_text`），這份檔有文字層，所以不會警告。這是依程式行為記錄的結果，不是失敗；Windows 實機要照這裡的預期核對。

精準模式對純影像 PDF 會進入 OCR 路徑。本機 Linux 的 `Request` 預設 OCR 後端是 tesseract 且沒有安裝，所以兩個精準組合都失敗（「本頁需要 OCR，但找不到 Tesseract」）。這是本機環境造成的，不代表 Windows 安裝包上的結果；安裝包實際使用的 OCR 後端不同，精準模式的 OCR 結果以 Windows 實機為準，不在本測試包的預期範圍內。

**Office 圖片另存（手冊 4.9，F3）**

| 檔案 | 不勾另存 | 勾另存 |
| --- | --- | --- |
| kit-docx-2images.docx | 完成；`.md` 內有 2 個佔位 `![](data:image/png;base64...)`，**不是檔案連結**，沒有 _images 資料夾（既有的 markitdown 行為，見限制） | 完成；`kit-docx-2images_images` 內 2 張（img-0001.png、img-0002.png）；`.md` 內 2 個連結 `![img-0001](<…/img-0001.png>)` |
| kit-pptx-2images.pptx | 完成；`.md` 內 2 個 `![image.png](Picture2.jpg)`，指向不存在的檔案，**不是另存的連結**（既有行為） | 完成；`kit-pptx-2images_images` 內 2 張；`.md` 內 2 個連結，alt 為 `image.png` |
| kit-xlsx-2images.xlsx | 完成；`.md` 沒有圖片連結（既有行為：xlsx 不輸出圖片位置） | 完成；`kit-xlsx-2images_images` 內 2 張；`.md` 內 2 個連結 |

Office 檔的精準與快速兩種品質走同一條 markitdown 路徑，核對結果相同。

**版面裁切（手冊 4.10，F5a 精準、F5b 快速）**

| 檔案與選項 | 結果 |
| --- | --- |
| kit-text-vector-chart.pdf，精準，另存＋裁切 | 完成，**裁切 1 區域**：「第 1 頁：已裁切 1 個向量圖表區域（含其中文字），正文仍保留原文字，請對照原頁。」`img_images` 內 1 張 img-0001.png，內容是完整的四組長條圖（Q1–Q4，紅色長條在內） |
| kit-text-vector-chart.pdf，快速，另存＋裁切 | 完成，裁切 1 區域，同樣的註記與圖 |
| kit-text-vector-chart.pdf，快速，另存、不裁切 | 完成，沒有裁切註記，沒有 _images 資料夾（這份檔沒有內嵌圖） |
| kit-text-vector-chart.pdf，精準，不另存 | 完成，OCR 0 頁，沒有圖片輸出 |

**化學式頁（手冊 4.12，F8b）**

| 檔案與選項 | 結果 |
| --- | --- |
| kit-chemistry-labels.pdf，精準，另存＋裁切 | 完成，**裁切 2 區域**：「第 1 頁：已裁切 2 個向量圖表區域」。img-0001.png 含左環與紫色 OH（完整）；img-0002.png 含箭頭、右環與紫色 COOH（完整） |
| kit-chemistry-labels.pdf，快速，另存＋裁切 | 完成，裁切 2 區域（與精準的區域數相同） |

img-0002.png 的上緣可見**同列正文**的字形（約一整行 "Reaction scheme text continues…" 文字，部分被切），框的位置與沒有正文時相同。另外，兩個環的中央各有一小段短線，是合成檔的雙鍵繪圖殘留，不是化學結構，不影響判定。F8b 的測試只斷言框不變，沒有斷言框內不含正文字形。這是目前行為的觀察，記為已知限制，請 Windows 實機時照實記錄（見限制）。

## 限制與未驗證

- 本次只在 Linux 上跑專案程式；**Windows 的顯示、安裝包內的執行環境與 OCR 元件都未驗證**，預期結果只能當對照。
- 精準模式的 OCR 路徑（純影像 PDF）在本機沒有 Tesseract，未驗證。
- kit-chemistry-labels.pdf 的 img-0002.png 上緣可見約一整行同列正文（部分被切，見上）；兩環中央的短線是合成檔的雙鍵繪圖殘留。兩者都是已知觀察，不判不通過。
- 不另存時，docx 的 `.md` 內會出現 `![](data:image/png;base64...)` 佔位字樣（markitdown 既有行為，不是檔案），手冊 4.9 已寫明不以它當成連結。
- kit-text-plus-image.pdf 不會觸發 F8a 警告（有文字即不警告）；它是對照用，見上。
- 這些合成檔只代表「可辨識、可重現」的情況，不代表真實掃描、真實 Office 文件或真實論文 PDF 的品質。
- 不含任何使用者文件；918761.pdf 的完整度另由手冊的實機步驟處理，不放進 repo。
