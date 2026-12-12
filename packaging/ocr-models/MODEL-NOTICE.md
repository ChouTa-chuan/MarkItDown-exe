# PP-OCRv6 small 識別模型：模型說明與授權附件

本說明隨受管 CPU 選配元件的 `worker-assets/models/` 一同保存，對應 B3-6a 階段。它記錄模型來源、固定值與授權揭露的依據，並明列尚未確認的事項。本說明不是法律意見。

## 1. 來源與固定值

| 項目 | 值 |
| --- | --- |
| 官方倉庫 | `PaddlePaddle/PP-OCRv6_small_rec_onnx`（Hugging Face） |
| 固定版本（commit） | `b8f84f0b80c529de40b4fbb3544b84fa7233a513` |
| 模型檔 | `inference.onnx`，21,159,378 bytes，SHA-256 `5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634` |
| 設定檔（僅用於推導字表，不隨包） | `inference.yml`，150,579 bytes，SHA-256 `ab078671bb49f06228eadccd34f1bb501e157f7a047095ffb943ba81512c77d1` |
| 字表檔 | `ppocrv6-small-rec-keys.txt`，74,947 bytes，18,708 行，SHA-256 `b5f2bfe2bdd9448429e3e82b51c789775d9b42f2403d082b00662eb77e401c5d` |
| 輸出類別 | 18,710（字表 18,708 項 + CTC blank + 空白） |

ONNX 檔內沒有嵌入字表。字表由 `inference.yml` 的 `PostProcess.character_dict` 推導：每項一行、UTF-8、LF 結尾。推導與核對程式為 `scripts/fetch_ppocrv6_models.py`；固定值為 `packaging/ocr-models/ppocrv6-small-rec.json`。

固定值的來源證據：

- `docs/development-records/runs/b3b4-v6-official-provenance-2026-11-20/`（HF tree 的 LFS 雜湊與大小）
- `docs/development-records/runs/b3b5-official-onnx-rerun-2026-11-20/official-onnx-check.json`（檔案核對與字表回讀）
- `docs/development-records/runs/b3-6-research-2026-12-04/`（前置調查）

## 2. 授權揭露

**揭露依據**：模型卡宣告 Apache-2.0（README 檔頭 YAML 為 `license: apache-2.0`）。使用者於 2026-12-04 決定採此宣告作為受管 CPU ZIP 內的授權揭露依據，僅限受管 CPU ZIP 揭露。

**隨附原文**：`PaddleOCR-LICENSE.txt` 是 PaddleOCR 專案根目錄 LICENSE 的副本（Apache License 2.0 全文，11,376 bytes，SHA-256 `3840c5c0c61c294264d2dd77b8777be6ddd90121ef4e0e64abcd22edea581d6e`），取自固定 commit `b03f46425e8ff4442b268ce449e3eef758146cd4`。

### 待確認（尚未核對，不得視為已確認）

1. **模型倉庫 LICENSE 連結現況**：模型卡的 `./LICENSE` 在固定版 tree 中不存在；`resolve/main/LICENSE` 於 2026-11-20 回 404。2026-12-04 的雲端環境無法連到 huggingface.co，今天的現況未知。
2. **逐檔授權**：`inference.onnx`、`inference.yml` 與字表各自適用的授權範圍未逐檔確認。模型卡與 PaddleOCR 專案 LICENSE 都沒有逐檔說明。
3. **字表與轉檔的授權範圍**：字表由官方 yml 推導，這個轉換本身的授權範圍未確認。
4. **上游 NOTICE**：是否另有 NOTICE 或其他要求，未查到。

在以上事項確認前，此揭露只代表「依官方模型卡宣告」，不代表逐檔授權已核對。

## 3. 驗證狀態

- 離線驗證（大小、SHA-256、字表行數、字表與 yml 的一致性）：由 `scripts/prepare_worker_assets.py --models` 執行，可在本機完成。
- 真實檔案取得：2026-12-04 的雲端環境無法連到 huggingface.co，真實下載**未驗證**，待 hosted Windows 實跑。
- 切換狀態（B3-6c2）：受管 CPU 已改用 PP-OCRv6 small 識別模型。v4 rec 暫與之並存，待真實簡中掃描驗證後才移除；開發用非受管 onnx 後端維持 v4。揭露列見 `src/desktop_app/data/licenses/known-gaps.md` 的 PP-OCRv6 段落。

## 4. 限制

- 選配 CPU OCR 已改用 PP-OCRv6 small；固定繁中、簡中、英文合成樣本通過，真實掃描驗證有限（簡中僅以公開範例驗證，不等於您自己的簡中文件），結果請核對。
- 本說明不改變選配元件的 PUBLIC_UPLOAD_ENABLED（維持 False），也不授權對外上傳任何 Setup、worker 或模型。
