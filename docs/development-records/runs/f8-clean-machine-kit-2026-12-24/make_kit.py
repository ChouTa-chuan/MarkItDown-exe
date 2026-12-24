"""F8d：產生乾淨機測試包（合成檔，不含任何使用者文件），供 Z 候選的 Windows 實機驗收使用。

涵蓋的功能與檔案：
- (a) kit-docx-2images.docx、kit-pptx-2images.pptx、kit-xlsx-2images.xlsx：各含 2 張合成圖，
  用於 F3 的 Office 圖片另存（手冊 4.9）。
- (b) kit-text-vector-chart.pdf：一頁英文正文加向量長條圖（路徑繪製，不是影像），用於精準模式
  的版面裁切正面案例（手冊 4.10），需確認該頁不被判為 OCR 頁。
- (c) kit-chemistry-labels.pdf：合成化學式頁（兩個六角環、紫色標籤、箭頭、同列正文），用於 F8b 的
  裁切框完整度（手冊 4.12），預期兩個裁切框。
- (d) kit-image-only.pdf：純影像 PDF（無文字層），用於 F8a（手冊 4.11）；kit-text-plus-image.pdf：
  有文字層加一張影像的 PDF，對照用。

設計重點（可重現性）：
- 所有圖片以 Pillow 現場畫出固定像素，PNG 不寫時間戳，位元組固定。
- PDF 用 reportlab 的 invariant 模式（不寫入當下時間與隨機 ID）。
- docx／pptx／xlsx 是 ZIP；其中每個條目的時間戳會被改寫為固定值 1980-01-01 00:00:00，
  核心屬性（建立、修改時間）也固定為 2026-12-24 00:00 UTC。
- 同一環境重跑兩次，輸出 sha256 應相同；不同 reportlab／python-docx 版本可能使位元組不同，
  README 記下實際使用的版本，manifest 的雜湊以實際產出為準。

執行：`python make_kit.py [--output-dir 目錄]`，預設寫到本腳本所在目錄。
乾淨機不需要 Python，只需要下載產出的檔案；本腳本只在建置機重跑。
"""
import argparse
import hashlib
import re
import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
BODY_BEFORE = "Body paragraph above the reaction scheme, which stays in the body."
BODY_ROW = "Reaction scheme text continues on the same row here and on toward the margin"
BODY_AFTER = "Closing body paragraph after the reaction scheme."
# 固定的建立與修改時間（UTC）。ZIP 條目時間則固定在 DOS 時間的下限 1980-01-01。
FIXED_DATETIME = datetime(2026, 12, 24, 0, 0, 0, tzinfo=timezone.utc)
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)


# ---------------------------------------------------------------------------
# 合成圖片（PNG 位元組固定）
# ---------------------------------------------------------------------------

def image_checker_disc():
    """圖 A：紅藍格狀底與黃色圓盤，色彩明顯、邊界清楚，便於肉眼確認有無漏圖。"""
    image = Image.new("RGB", (480, 320), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    for row in range(8):
        for col in range(12):
            color = (220, 30, 30) if (row + col) % 2 == 0 else (30, 60, 220)
            draw.rectangle([col * 40, row * 40, col * 40 + 39, row * 40 + 39], fill=color)
    draw.ellipse([170, 90, 310, 230], fill=(255, 220, 0), outline=(0, 0, 0), width=6)
    return _png(image)


def image_stripes_triangles():
    """圖 B：綠色底、橘色斜條與三角形，與圖 A 的色調和形狀都不同。"""
    image = Image.new("RGB", (480, 320), (20, 150, 70))
    draw = ImageDraw.Draw(image)
    for k in range(0, 480, 60):
        draw.line([(k, 0), (k + 160, 320)], fill=(255, 140, 0), width=20)
    draw.polygon([(60, 260), (200, 60), (340, 260)], fill=(250, 250, 250))
    return _png(image)


def image_gray_gradient():
    """純影像 PDF 用的灰階漸層與條紋，不含任何文字。"""
    image = Image.new("L", (1240, 1754), 255)
    draw = ImageDraw.Draw(image)
    for y in range(0, 1754, 4):
        draw.line([(0, y), (1240, y)], fill=int(255 * y / 1754))
    draw.rectangle([200, 300, 1040, 900], outline=0, width=12)
    return _png(image)


def _png(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=False)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Office 檔（ZIP 條目時間與核心屬性固定）
# ---------------------------------------------------------------------------

def _deterministic_zip(blob):
    """把 ZIP 內每個條目的時間戳改為固定值，保留原順序與內容。

    openpyxl 儲存時會把 docProps/core.xml 的 dcterms:modified 覆寫為當下時間，
    這裡把它固定回 FIXED_DATETIME；其他 Office 套件的核心屬性已在建立時設定。
    """
    source = zipfile.ZipFile(io.BytesIO(blob))
    out = io.BytesIO()
    fixed_modified = FIXED_DATETIME.strftime("%Y-%m-%dT%H:%M:%SZ").encode("ascii")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == "docProps/core.xml":
                data = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)",
                              rb"\g<1>" + fixed_modified + rb"\g<2>", data)
            entry = zipfile.ZipInfo(info.filename, date_time=FIXED_ZIP_TIME)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o600 << 16
            target.writestr(entry, data)
    return out.getvalue()


def make_docx(png_a, png_b):
    from docx import Document
    from docx.shared import Inches

    document = Document()
    props = document.core_properties
    props.author = ""
    props.last_modified_by = ""
    props.created = FIXED_DATETIME.replace(tzinfo=None)
    props.modified = FIXED_DATETIME.replace(tzinfo=None)
    props.revision = 1
    props.title = "F8 test kit docx"
    document.add_heading("F8 測試包：Word 圖片另存", level=1)
    document.add_paragraph("本檔含兩張合成圖：圖 A 為紅藍格與黃色圓盤，圖 B 為綠底橘條與白色三角形。"
                           "預期另存 2 張圖，Markdown 內有 2 個圖片連結。")
    document.add_picture(io.BytesIO(png_a), width=Inches(4))
    document.add_paragraph("圖 A 之後的正文段落。")
    document.add_picture(io.BytesIO(png_b), width=Inches(4))
    document.add_paragraph("圖 B 之後的正文段落，文件到此結束。")
    buffer = io.BytesIO()
    document.save(buffer)
    return _deterministic_zip(buffer.getvalue())


def make_pptx(png_a, png_b):
    from pptx import Presentation
    from pptx.util import Inches, Pt

    presentation = Presentation()
    props = presentation.core_properties
    props.author = ""
    props.last_modified_by = ""
    props.created = FIXED_DATETIME.replace(tzinfo=None)
    props.modified = FIXED_DATETIME.replace(tzinfo=None)
    props.revision = 1
    props.title = "F8 test kit pptx"
    for index, png in enumerate((png_a, png_b), start=1):
        slide = presentation.slides.add_slide(presentation.slide_layouts[5])
        slide.shapes.title.text = f"投影片 {index}：合成圖 {'A' if index == 1 else 'B'}"
        slide.shapes.add_picture(io.BytesIO(png), Inches(1.5), Inches(2.0), width=Inches(5))
        box = slide.shapes.add_textbox(Inches(1.5), Inches(6.2), Inches(5), Inches(0.5))
        box.text_frame.text = "預期：本頁含 1 張圖，另存後連結 1 個。"
        box.text_frame.paragraphs[0].runs[0].font.size = Pt(14)
    buffer = io.BytesIO()
    presentation.save(buffer)
    return _deterministic_zip(buffer.getvalue())


def make_xlsx(png_a, png_b):
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XLImage

    workbook = Workbook()
    workbook.properties.creator = ""
    workbook.properties.lastModifiedBy = ""
    workbook.properties.created = FIXED_DATETIME.replace(tzinfo=None)
    workbook.properties.modified = FIXED_DATETIME.replace(tzinfo=None)
    workbook.properties.title = "F8 test kit xlsx"
    sheet = workbook.active
    sheet.title = "圖片"
    sheet["A1"] = "F8 測試包：Excel 圖片另存"
    sheet["A2"] = "本工作表含兩張合成圖（圖 A 與圖 B），預期另存 2 張圖。"
    sheet.add_image(XLImage(io.BytesIO(png_a)), "A4")
    sheet.add_image(XLImage(io.BytesIO(png_b)), "A24")
    buffer = io.BytesIO()
    workbook.save(buffer)
    return _deterministic_zip(buffer.getvalue())


# ---------------------------------------------------------------------------
# PDF（reportlab 的 invariant 模式，不寫入當下時間）
# ---------------------------------------------------------------------------

def _canvas(path):
    from reportlab import rl_config
    from reportlab.pdfgen import canvas

    rl_config.invariant = 1
    document = canvas.Canvas(str(path), pagesize=(595.2, 841.92), invariant=1)
    document.setTitle("F8 test kit pdf")
    document.setAuthor("")
    document.setCreator("make_kit.py")
    document.setFont("Helvetica", 10)
    return document


def make_text_vector_chart(path):
    """文字頁加向量長條圖：三個藍色長條、一個紅色長條、座標軸與軸標，全部是路徑而非影像。"""
    document = _canvas(path)
    document.drawString(72, 790, "Body paragraph above the vector chart. This line stays in the body text.")
    x, y = 150, 380
    document.setFillColorRGB(26 / 255, 102 / 255, 230 / 255)
    for i, height in enumerate([60, 110, 80]):
        document.rect(x + i * 50, y, 30, height, fill=1, stroke=0)
    document.setFillColorRGB(1, 0, 0)
    document.rect(x + 150, y, 30, 90, fill=1, stroke=0)
    document.setStrokeColorRGB(0, 0, 0)
    document.line(x - 10, y, x + 190, y)
    document.line(x - 10, y, x - 10, y + 130)
    document.setFillColorRGB(0, 0, 0)
    document.setFont("Helvetica", 8)
    for i, label in enumerate(["Q1", "Q2", "Q3", "Q4"]):
        document.drawString(x + i * 50, y - 12, label)
    document.setFont("Helvetica", 10)
    document.drawString(72, 250, "Closing body paragraph after the chart.")
    document.showPage()
    document.save()


def make_chemistry_labels(path):
    """合成化學式頁，座標與 tests/test_pdf_figures_labels.py 的 write_scheme 相同。

    兩個六角環（逐邊 line 物件，每環加一條雙鍵短線）、左環上方紫色 OH、右環右上方紫色 COOH、
    中間三段線組成的箭頭，以及與 OH 同列的正文（BODY_ROW）。逐線繪製是為了讓 pdfplumber 得到與
    實機 PDF 相同的線段物件；若改用單一路徑，偵測結果會不同。
    """
    import math

    document = _canvas(path)
    document.setFont("Helvetica", 10)
    document.drawString(72, 790, BODY_BEFORE)
    document.setStrokeColorRGB(0, 0, 0)
    document.setLineWidth(1)
    for cx in (170, 400):
        pts = [(cx + 50 * math.cos(math.radians(a)), 470 + 50 * math.sin(math.radians(a)))
               for a in (90, 30, -30, -90, -150, 150)]
        for i in range(6):
            document.line(pts[i][0], pts[i][1], pts[(i + 1) % 6][0], pts[(i + 1) % 6][1])
        # 雙鍵：環內平行於一條邊的短線。
        document.line(pts[2][0] * 0.2 + cx * 0.8, pts[2][1] * 0.2 + 470 * 0.8,
                      pts[3][0] * 0.2 + cx * 0.8, pts[3][1] * 0.2 + 470 * 0.8)
    document.setStrokeColorRGB(1, 0.5, 0)
    document.setLineWidth(1.5)
    document.line(232, 470, 340, 470)
    document.line(340, 470, 331, 476)
    document.line(340, 470, 331, 464)
    document.setLineWidth(1)
    document.setFillColorRGB(0.5, 0, 0.627)   # 紫色標籤，與黑色結構線區分
    document.setFont("Helvetica", 10)
    document.drawCentredString(170, 526, "OH")
    document.drawString(452, 492, "COOH")
    document.setFillColorRGB(0, 0, 0)
    document.setFont("Helvetica", 9)
    document.drawString(240, 526, BODY_ROW)
    document.setFont("Helvetica", 10)
    document.drawString(72, 250, BODY_AFTER)
    document.showPage()
    document.save()


def make_image_only(path):
    """純影像 PDF：整頁一張灰階影像，沒有文字層。"""
    from reportlab.lib.utils import ImageReader

    document = _canvas(path)
    document.drawImage(ImageReader(io.BytesIO(image_gray_gradient())), 0, 0, width=595.2, height=841.92)
    document.showPage()
    document.save()


def make_text_plus_image(path, png_b):
    """有文字層加一張影像（圖 B）的 PDF，作為對照：有文字時不應出現 F8a 的空輸出警告。"""
    from reportlab.lib.utils import ImageReader

    document = _canvas(path)
    document.drawString(72, 790, "Text layer present on this page, followed by one embedded picture.")
    document.drawImage(ImageReader(io.BytesIO(png_b)), 120, 380, width=360, height=240)
    document.drawString(72, 250, "Closing text after the picture.")
    document.showPage()
    document.save()


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def sha256_of(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build(output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    png_a = image_checker_disc()
    png_b = image_stripes_triangles()
    (output_dir / "kit-docx-2images.docx").write_bytes(make_docx(png_a, png_b))
    (output_dir / "kit-pptx-2images.pptx").write_bytes(make_pptx(png_a, png_b))
    (output_dir / "kit-xlsx-2images.xlsx").write_bytes(make_xlsx(png_a, png_b))
    make_text_vector_chart(output_dir / "kit-text-vector-chart.pdf")
    make_chemistry_labels(output_dir / "kit-chemistry-labels.pdf")
    make_image_only(output_dir / "kit-image-only.pdf")
    make_text_plus_image(output_dir / "kit-text-plus-image.pdf", png_b)
    artifacts = sorted(p.name for p in output_dir.iterdir()
                       if p.suffix in {".docx", ".pptx", ".xlsx", ".pdf"})
    return {name: dict(bytes=(output_dir / name).stat().st_size, sha256=sha256_of(output_dir / name))
            for name in artifacts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=HERE, help="輸出目錄（預設為本腳本所在目錄）")
    args = parser.parse_args()
    summary = build(args.output_dir)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
