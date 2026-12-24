# 授權缺口補查（Intel IPP、libiconv、libgfortran），2026-12-23

**做了什麼**：唯讀查證三項授權缺口，沒有修改任何隨包檔、登記表或上傳旗標。三方獨立查證：reviewer（先看 repo 內檔案，再連外）、協調者（Linux 環境）、使用者另一邊（另一個 AI）。
**候選**：Y ＝ `f411afaa50c3d5358b28c6ff6e5017cbd524e118`（版號 0.19.1）。查證對象是 PyPI 上的固定版本；隨包 licenses 與 Y 是否逐位元相同**未比對**。

## 結果

| 項目 | 結論 | 證據分級 |
| --- | --- | --- |
| Intel IPP ICV（opencv-python 5.0.0.93） | Windows x64 編入 IPPICV **2026.0.0**；授權為 Intel Simplified Software License（October 2022），與隨包段落條款相同。隨包段落標題「2021 Update 10」是 opencv-python 上游過期字樣，repo 檔與 sdist 同名檔只差換行字元 | 版本與授權：已確認（sdist 的 `ippicv.cmake`、zip 內 EULA）；wheel 確實用這包建出：高度推定（未直接檢查 wheel 二進位的版本標頭，使用者側查證另稱 zip 版本標頭與 cv2.pyd 建置宣告一致，協調者未重現） |
| libiconv（lxml 6.1.3 cp312 win_amd64） | **靜態併入** `etree.pyd`：wheel 無 DLL、匯入表無 iconv、二進位含 libiconv 編碼別名表；授權為 LGPL 2.1（lxml `LICENSES.txt` 只寫一行加網址，隨包沒有全文與替換說明） | 靜態併入：已確認；版本 1.17.1（winlibs 包裝，標頭 1.17）：高度推定，來自建置設定與預建庫，發布建置日誌取不到（HTTP 403） |
| libgfortran（numpy 2.5.4） | GPL-3.0-or-later WITH GCC-exception-3.1，原文齊全、揭露正確 | 授權型別：已確認；例外條款的「Eligible」條件（OpenBLAS 由 GCC 編譯）為上游宣告，未獨立驗證 |

**不是**已核准再散布；登記表的「接受並揭露」只代表隨包揭露，不代表允許上傳。

## 來源與雜湊（協調者與 reviewer 實際下載；皆未進 repo）

- opencv-python 5.0.0.93 sdist（files.pythonhosted.org）：SHA-256 `66aac3e5b5faa48d4025816592f3af19e4bfc2c68dec067bae2dbb4ca10aa9e2`。
- IPPICV 2026.0.0 Windows x64 zip（raw.githubusercontent.com/opencv/opencv_3rdparty，提交 `406d398c436d0465c8e53dd432d9ecd9301d5f4a`）：MD5 `73bc67cd5e4c8da706fa88fe84630231`（與 `ippicv.cmake` 相符）、SHA-256 `cf1560b05cc67795852d4ec32ce58ceee466a8d996404af27dfaaea5f1da2760`（與使用者側查證相同，已重現）。
- lxml 6.1.3 cp312 win_amd64 wheel：SHA-256 `3e9a00d1c2c30936f7add097c41afc5da6556c580909104aafd382cac92a855c`（與使用者側相同，已重現）；sdist SHA-256 `45222d94ddd511536f3b2f7d9deae3b2339b4ce0f075f1ca25703b07cad9dd21`。
- libiconv 1.17.1 Windows 預建庫與 winlibs 提交：使用者側查證，lxml/libxml2-win-binaries release 2026.05.17 的 `iconv-1.17.1.win64.zip`（SHA-256 `090225898fc0b37fe1f0d3ecc3938c926de77cd7f8c3636a5c9712b61e7af849`），winlibs/libiconv 提交 `880a1fa8b5581e37e136a7b051947d3ea39097b6`；**協調者未重現**（`ftp.gnu.org`、`www.gnu.org` 不在本環境允許清單）。
- LGPL 2.1 官方純文字（gnu.org，26,419 bytes）SHA-256 `20e50fe7aae3e56378ebf0417d9de904f55a0e61e4df315333e632a4d3555d95`：使用者側查證，**協調者未重現**；協調者取得的 GCC 鏡像版不採用。

## 限制

- 只看了固定版本的 PyPI 檔案與 main 的 licenses，未比對 Y 逐位元；未做 Windows 執行期觀測。
- libiconv 的 winlibs 提交與 GNU 官方 1.17.1 tarball 是否等價、函式庫檔頭是否為「LGPL 2.1 或更新」尚未確認。
- 本目錄只存文字與雜湊，下載檔未保存。

## 本機測試備註

- 本 PR 只動文件與進度資料；執行 `tests/test_history_index.py`（5 個）通過；其餘引用 progress.json 的測試檔在本機因缺 psutil 或 PyInstaller 無法收集，**未執行**（reviewer 清點為 25 個檔案：23 個缺 psutil、2 個缺 PyInstaller）。
- `tests/test_assemble_cpu_test_release.py` 在本機（含乾淨 main）收集失敗：`ModuleNotFoundError: No module named 'psutil'`（以 CI 相同的 `PYTHONPATH=src:tests` 執行也一樣）。原因是本機環境未安裝 psutil，與本 PR 無關；STATUS 與 CLAUDE.md 既有的本機已知限制（缺 libEGL、`test_a12b_origin_known_assessment_covers_the_preserved_rows` 失敗、markitdown-desktop metadata 缺失）**沒有**記載這一項，這是新發現的本機缺件，CI 環境有安裝。
