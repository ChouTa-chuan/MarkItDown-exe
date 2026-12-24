"""在 Linux 上用本專案的轉換程式跑一次測試包，記錄每個檔案、每種選項的結果（只作預期，不是 Windows 實機結果）。

用法（於專案根目錄）：
    PYTHONPATH=src:tests:vendor/markitdown/src QT_QPA_PLATFORM=offscreen \
        python docs/development-records/runs/f8-clean-machine-kit-2026-12-24/check_kit_on_linux.py \
        --kit-dir docs/development-records/runs/f8-clean-machine-kit-2026-12-24 \
        --output <repo 外的路徑>/linux-check-results.json

每個檔案跑下列選項：快速（不另存、另存、另存＋裁切）、精準（不另存、另存＋裁切）。
轉換寫到暫存資料夾，用完即刪；不會寫入測試包目錄。

注意：精準模式遇到 OCR 頁需要 Tesseract；本機沒有時該檔會失敗並記錄原因，這不代表 Windows 上失敗。
"""
import argparse
import json
import re
import shutil
import tempfile
from pathlib import Path

from desktop_app.conversion import convert_document
from desktop_app.core import Quality, Request

IMAGE_LINK = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
MODES = [
    (Quality.FAST, False, False),
    (Quality.FAST, True, False),
    (Quality.FAST, True, True),
    (Quality.PRECISE, False, False),
    (Quality.PRECISE, True, True),
]


def run_once(source, quality, save_images, crop_figures):
    """跑一次轉換並摘要結果；失敗時記錄例外類別與訊息，不中斷其他檔案。"""
    workdir = Path(tempfile.mkdtemp(prefix="kit-check-"))
    destination = workdir / "out.md"
    record = dict(file=source.name, quality=quality.value, save_images=save_images, crop_figures=crop_figures)
    try:
        warning = convert_document(Request(source, destination, quality=quality, save_images=save_images,
                                           crop_figures=crop_figures), lambda: None)
        record.update(status="completed", warning=warning)
    except Exception as exc:  # 記錄即可，後續檔案照跑
        record.update(status="failed", error=f"{type(exc).__name__}: {exc}"[:240])
    if destination.exists():
        markdown = destination.read_text(encoding="utf-8")
        record["md_bytes"] = len(markdown.encode("utf-8"))
        record["image_links"] = len(IMAGE_LINK.findall(markdown))
        record["crop_notes"] = [line for line in markdown.splitlines() if "裁切" in line]
        assets = destination.with_name(destination.stem + "_images")
        record["asset_files"] = sorted(p.name for p in assets.iterdir()) if assets.exists() else None
    else:
        record["md_bytes"] = None
    shutil.rmtree(workdir, ignore_errors=True)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kit-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="結果 JSON 的路徑（須為新檔）")
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit(f"輸出已存在，請換新路徑：{args.output}")
    results = []
    for source in sorted(args.kit_dir.iterdir()):
        if source.suffix not in {".docx", ".pptx", ".xlsx", ".pdf"}:
            continue
        seen = set()
        for quality, save_images, crop_figures in MODES:
            if source.suffix != ".pdf":
                crop_figures = False  # 裁切只適用於 PDF；Office 檔的兩種品質都走同一條 markitdown 路徑
            if (quality, save_images, crop_figures) in seen:
                continue
            seen.add((quality, save_images, crop_figures))
            results.append(run_once(source, quality, save_images, crop_figures))
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已寫入 {len(results)} 筆結果：{args.output}")


if __name__ == "__main__":
    main()
