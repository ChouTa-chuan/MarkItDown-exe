# B3-6c2｜CPU 揭露新增「已準備 v6 識別模型」並更新 MODEL-NOTICE

2026-12-06（台北）。承接 [B3-6a](../b3-6a-v6-pin-2026-12-04/README.md) 與 [B3-6b](../b3-6b-v6-recognition-2026-12-04/README.md)，依 STATUS D 節 2026-12-04 的使用者決定，為受管 CPU 揭露補上 PP-OCRv6 small 段落。基底為 origin/main `866636c`，分支 `claude/b3-6c2-impl`，只在本機作業，未推送、未開 PR。提交的完整 SHA 見 git log，不寫在本檔內。

## 1. 做了什麼

- **`scripts/known_gaps.py`**（只動 `render_cpu` 與新增的函式）：
  - 新增 `v6_pin_fields`、`v6_disclosure_rows`、`v6_disclosure`。列由 `packaging/ocr-models/ppocrv6-small-rec.json` 推導，列出檔名、大小、SHA-256、revision 與授權附件雜湊，不寫死任何固定值。
  - pin 缺任一必要欄位即拒絕產生。
  - 推導時同時核對三個獨立來源：b3b5 官方核對證據（revision、ONNX、yml、字表、CTC 類別數）、`MODEL-NOTICE.md` 與 `PaddleOCR-LICENSE.txt` 的實際位元組。任一不符即失敗，竄改 pin 或只改其中一邊都無法產生。
  - 授權狀態只寫「模型卡宣告 Apache-2.0（使用者 2026-12-04 決定，僅限受管 CPU ZIP 揭露）」；LICENSE 連結現況、逐檔授權、轉檔授權、字表授權範圍維持「待確認」。
  - `render()` 與 `disclosure()` 未動，原 v4 `model_license_rows` 保留。
- **`src/desktop_app/data/licenses/known-gaps.md`**：由 `python scripts/known_gaps.py` 重新產生，新增 PP-OCRv6 段落，其餘內容不變。
- **`src/desktop_app/data/licenses/known-gaps.json`**：位元組未變，SHA-256 仍為 `933165bf…9b7`（obligations 鎖定值）。
- **`packaging/ocr-models/MODEL-NOTICE.md`**：
  - §2 揭露依據補上「僅限受管 CPU ZIP 揭露」。
  - §3 改為切換狀態：受管 CPU 已改用 v6 small，v4 rec 暫並存至真實簡中掃描驗證後，開發用非受管 onnx 維持 v4。
  - §4 改為核准限制句，取代過時的「ONNX 繁體已知缺口仍存在」。
- **`packaging/ocr-models/ppocrv6-small-rec.json`**：`note.bytes` 3588 → 3812，`note.sha256` 同步為 `d1d33903…8138`。其餘固定值未動。
- **`tests/test_known_gaps.py`**：新增 3 個測試（`test_known_gaps` 由 12 項增為 15 項）：
  - `test_v6_disclosure_rows_equal_the_pin_values`：v6 列的 SHA-256、大小與 revision 等於 pin。
  - `test_v6_pin_tampering_or_missing_field_fails_generation`：竄改 ONNX／revision／note／license 雜湊或缺欄位時產生失敗（6 種情況）。
  - `test_v6_open_items_stay_pending_and_are_not_claimed_as_confirmed`：四項「待確認」存在，且段落內不出現「已確認」或「已核對授權」。
- **證據**：本目錄的 `manifest.json`（日期、基底提交、結果、檔案雜湊）。

## 2. 結果

| 項目 | 結果 |
| --- | --- |
| `python scripts/known_gaps.py --profile cpu --check` | 與目錄推導一致，rc 0 |
| known-gaps.json 雜湊 | `933165bf3485e9aea99f7608a64d0f0f4173dca56b9c9bce004e258b9399e3b7`，與鎖定值相同 |
| `test_known_gaps`、`test_ocr_model_fetch`（含 `test_model_notice_matches_pin`）、`test_ocr_model_prepare`、`test_bundle_provenance` | 101 項，101 通過，0 失敗、0 錯誤、0 跳過 |
| 相關模組：`test_base_test_build`、`test_build_profile`、`test_bundled_ocr`、`test_candidate_review`、`test_redistribution_gates`、`test_onnx_ocr`、`test_ocr_v6_worker` | 157 項，154 通過，3 跳過（皆為 `test_onnx_ocr` 的 v6 真實辨識測試，本機缺 v6 模型，屬預期，未算通過） |
| `PUBLIC_UPLOAD_ENABLED` | `scripts/base_test_build.py` 內仍為 `False` |
| 測試數變化 | 新增 3 項。`EXPECTED_TESTS` 與 `docs/progress.json` 由協調者同步 |

## 3. 未驗證與限制

- **真實 v6 模型**：本機沒有模型檔，雲端無法連 huggingface.co，真實檔案取得與辨識未驗證。
- **簡中真實掃描**：未驗（MODEL-NOTICE §4 已註明）。v4 因此暫不移除。
- **Windows 與容量**：PyInstaller 收集 `worker-assets/models`、CPU ZIP 容量與 Windows 實機核對留待 B3-9。
- **授權**：模型倉庫 LICENSE 連結、逐檔授權、轉檔授權、字表授權範圍仍為「待確認」。段落中的「模型卡宣告 Apache-2.0」只代表依模型卡宣告，不代表逐檔授權已核對。
- **known-gaps.md 固定來源**：`scripts/base_test_build.py` 的 `DISCLOSURES` 會把 known-gaps.md 與固定候選來源比對（build 時執行，不在單元測試內）。本階段改了 known-gaps.md，與固定候選不再相同；`test_base_test_build` 本機通過，但實際的固定來源比對未在本階段執行。是否需要在下一個固定候選處理，由協調者判斷，本階段未修改固定候選，也未繞過該比對。
- **完整回歸未執行**：本階段只跑上面列出的模組，未跑整體回歸。

## 4. 檔案

- [manifest.json](manifest.json)：日期、基底提交、結果與檔案雜湊。
