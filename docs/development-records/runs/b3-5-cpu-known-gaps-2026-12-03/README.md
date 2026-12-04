# B3-5 CPU 選配元件揭露

2026-12-03（台北）。從 `main` 的 `ba3e781` 接手。固定候選仍為 `b17d51bc99f8402f16b99f98bbe3b3370530bc6c`。本階段整理已保存的來源和授權證據，模型授權缺漏以回歸測試拒絕。證據的來源、版本或範圍未確認時，揭露保留原有不確定性。

- `known_gaps.py --profile cpu --check` 從固定 CPU 來源盤點、登記表與 inventory 的 supplemental 原文產生並核對同一份 `known-gaps.md` 的 CPU 節。CPU catalog 的 notices 只接受 `<dist>/wheel/`，補充原文從 Windows inventory 的套件列取得並核對 SHA-256，由現有 worker 資產流程帶入 Markdown。[CPU 揭露](../../../../src/desktop_app/data/licenses/known-gaps.md) · [B3-2a](../b3-2a-pillow-pyclipper-notices-2026-11-21/README.md) · [B3-2b](../b3-2b-opencv-onnxruntime-numpy-notices-2026-11-23/README.md) · [B3-2c](../b3-2c-itt-notice-2026-12-03/README.md)
- 依 Decision A，列出 PaddleOCR 與 RapidOCR 原文，對候選的三個 ONNX 逐檔驗證路徑、大小與 SHA-256，並分別揭露兩個 v4 權重與三個 ONNX 轉檔的授權未逐檔確認。反例涵蓋刪除模型列、刪除授權狀態或理由、缺候選成員或摘要不符。[使用者決定](../../../history/status/2026-11-21-b3-decisions.md) · [模型原始查證](../b3b-ppocr-model-review-2026-11-20/current-models.json)
- CPU 授權原文補件與版本盤點分開記錄。Orbbec、onnxruntime 逐成員、NumPy libgfortran 版本、IPP 把原文與建置版本對照、Pillow Raqm／FriBidi／libyuv 各按原證據說明，並保留原固定目錄的缺口狀態。[B3c CPU 目錄](../b3c-cpu-native-review-2026-11-20/README.md)

## 驗證與 B3-9 接手

完整 mixed 與 isolated 回歸結果及來源提交見[進度資料](../../../progress.json)。兩個 gates 都正常結束。

| Profile | `runtime_sbom_complete` | `runtime_sbom_disclosed` | `redistribution_approved` | `release_ready` |
| --- | --- | --- | --- | --- |
| base | false | true | true | false |
| cpu | false | false | false | false |

基本包的 `known-gaps.json` 位元組未變。現有目錄、義務登記表與固定候選未變，因此沒有需要同步的既有揭露引用雜湊。此階段只藉測試強制核對模型授權揭露，四旗標原規則照常。B3-9 定版時須在新實際凍結包重核揭露兩檔、其雜湊與原文成員，並按新候選的模型重新核對 Decision A 的適用範圍和 `known_gaps` 的固定來源。
