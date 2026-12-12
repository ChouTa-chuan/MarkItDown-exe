"""B3-6d1：以公開簡中掃描範例比較 PP-OCRv4（開發用，rapidocr-onnxruntime 1.4.4 內附）與固定版 PP-OCRv6 small。

資料與範圍：
- 主指標（判定用）：XFUND zh.val（50 頁、3629 個標註框）。每框依標註座標裁切，只跑識別（rec），
  偵測與方向分類不參與，兩邊相同。計分沿用 B3b 的 normalized() 與 edit_distance()。
- 輔助指標（只報告，不判定）：
  (a) XFUND 整頁走產品路徑 desktop_app.onnx_ocr.OnnxOCR（含偵測），因閱讀順序未知，以不看順序的字元多重集合誤差計分；
  (b) CC-OCR doc_scan_chn_75（75 頁）整頁走產品路徑，答案先以固定規則轉純文字（見 latex_to_text），同樣用多重集合誤差；
  (c) CC-OCR zh_doc_100（100 頁）整頁走產品路徑，答案本身是純文字，同樣用多重集合誤差。

計分規則（與 2026-12-04 門檻一致）：
- 字元錯誤 = 先 normalized()（NFC、去空白）再去掉 Unicode 類別 P 的標點後的編輯距離；分母為去標點後的參考字數。
- 標點編輯數 = 含標點的編輯距離 − 去標點的編輯距離，另列、不計入判定。
- 逐頁嚴格判定：每一頁 v6 的字元錯誤都不得多於 v4；合計也不得多於 v4。不符的頁面逐頁列出。

安全與拒絕條件（任何一項不符即停止，不產生結果）：
- 樣本壓縮檔、標註檔、TSV 的位元組數與 SHA-256 必須符合登記值。
- v4 識別模型（套件內）與 v6 ONNX、字表的 SHA-256 必須符合；v6 的核對也由 desktop_app.onnx_ocr 再做一次。
- XFUND 頁數必須為 50、標註框必須為 3629；CC-OCR 列數必須為 75 與 100；影像尺寸必須與標註一致。
- 影像與答案文字不寫入輸出；輸出只含數字、雜湊與 ID。

用法（repo 根目錄，PYTHONPATH=src:tests，QT_QPA_PLATFORM=offscreen，OMP_NUM_THREADS=1）：
python docs/development-records/runs/b3-6d1-public-zh-hans-scan-2026-12-12/evaluate_zh_hans_scan.py \
  --xfund-zip DIR/zh.val.zip --xfund-json DIR/zh.val.json \
  --cc-scan-tsv DIR/doc_scan_chn_75.tsv --cc-doc-tsv DIR/zh_doc_100.tsv \
  --v6-onnx DIR/ppocrv6/inference.onnx --v6-keys DIR/ppocrv6/ppocrv6-small-rec-keys.txt \
  --workdir DIR/work --output DIR/results.json
輸出檔必須是新檔；工作目錄內放解出的影像，不得放在 repo 內。
"""
import argparse
import base64
import csv
from collections import Counter
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
import zipfile

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent
ROOT = HERE.parents[3]
B3B_EVALUATE = RUNS/'b3b-ppocr-model-review-2026-11-20/evaluate.py'
B3B5_RUN = RUNS/'b3b5-official-onnx-rerun-2026-11-20/run_official_evaluation.py'
DATE = '2026-12-12'
CHUNK = 1024*1024
csv.field_size_limit(10**9)

# 登記值。來源 URL 與 HF commit 見 README；此處的雜湊與位元組數是實際下載後核對過的結果。
INPUTS = {
    'xfund_zip': dict(sha256='a30e6e5c274ea8236c9b00c46ab96d59829a5bcd08baee966fa433028b644456', bytes=69217820,
                      url='https://github.com/doc-analysis/XFUND/releases/download/v1.0/zh.val.zip'),
    'xfund_json': dict(sha256='b11140881255916a16670ea5006295d0185b8376287aa4aa76ae4e1107f61e3d', bytes=1711142,
                       url='https://github.com/doc-analysis/XFUND/releases/download/v1.0/zh.val.json'),
    'cc_scan_tsv': dict(sha256='cb35531f42eb4608fc6b5e0aa6ee8138dbf380624e8b6a042fb31b51544c9747', bytes=32244365,
                        url='https://huggingface.co/datasets/wulipc/CC-OCR/resolve/c64517e92179991d509776064174776700cdd5a2/doc_parsing/doc/doc_scan_chn_75.tsv'),
    'cc_doc_tsv': dict(sha256='81a4a92e7d34b63d9c14a941b6ac40ad42cbfe56b1eb392a8b6e8fb2cf7d8d25', bytes=45402311,
                       url='https://huggingface.co/datasets/wulipc/CC-OCR/resolve/c64517e92179991d509776064174776700cdd5a2/multi_scene_ocr/document_text/zh_doc_100.tsv'),
}
V4_NAME = 'ch_PP-OCRv4_rec_infer.onnx'
V4_SHA256 = '48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b'
V6_ONNX_SHA256 = '5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634'
V6_ONNX_BYTES = 21159378
V6_KEYS_SHA256 = 'b5f2bfe2bdd9448429e3e82b51c789775d9b42f2403d082b00662eb77e401c5d'
V6_KEYS_BYTES = 74947
XFUND_PAGES = 50
XFUND_BOXES = 3629
CC_SCAN_ITEMS = 75
CC_DOC_ITEMS = 100
LABELS = ('question', 'answer', 'header', 'other')


def _load(name, path):
    """以檔案路徑載入歷史評估模組（與 B3b5 相同做法），不改動原檔。"""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def b3b():
    """B3b 的 normalized() 與 edit_distance()。"""
    return _load('b3b_evaluate', B3B_EVALUATE)


def sha256_file(path):
    digest = hashlib.sha256()
    size = 0
    with Path(path).open('rb') as stream:
        while block := stream.read(CHUNK):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def check_file(path, sha256, nbytes=None, label=''):
    """核對單一輸入：不符即丟出 ValueError，呼叫端不得略過。"""
    actual, size = sha256_file(path)
    if actual != sha256 or (nbytes is not None and size != nbytes):
        raise ValueError(f'輸入檔與登記值不符：{label or Path(path).name}')
    return actual


def normalize(text):
    return b3b().normalized(text)


def strip_punct(text):
    """去掉 Unicode 類別 P（含全形與半形標點）；其餘字元（含符號類 S）保留。"""
    return ''.join(ch for ch in text if not unicodedata.category(ch).startswith('P'))


def score_pair(reference, recognized):
    """一對文字的計分：回傳去標點參考字數、去標點編輯數、含標點編輯數與標點編輯數。"""
    distance = b3b().edit_distance
    nr, nh = normalize(reference), normalize(recognized)
    with_punct = distance(nr, nh)
    sr, sh = strip_punct(nr), strip_punct(nh)
    without = distance(sr, sh)
    return dict(ref_chars=len(sr), edits=without, edits_with_punct=with_punct, punct_edits=with_punct-without)


def multiset_error(reference, recognized):
    """不看順序的字元多重集合誤差（整頁輔助指標）：漏字與多字數量之和，以及參考字數。"""
    cr = Counter(strip_punct(normalize(reference)))
    ch = Counter(strip_punct(normalize(recognized)))
    missed = sum((cr - ch).values())
    extra = sum((ch - cr).values())
    return dict(ref_chars=sum(cr.values()), missed=missed, extra=extra, errors=missed+extra)


_LATEX_SPAN_SPEC = re.compile(r'\\(?:multicolumn|multirow)\{[^{}]*\}\{[^{}]*\}')
_LATEX_ONE_ARG = re.compile(r'\\(?:section\*?|subsection\*?|textbf|textit|mathrm|text)\{([^{}]*)\}')


def latex_to_text(source):
    """CC-OCR 的 LaTeX 答案轉純文字（固定規則，只用於輔助指標）。

    規則：去掉 \\begin/\\end 與 \\hline；\\multicolumn{n}{spec} 與 \\multirow{n}{spec} 去掉前兩個參數，
    \\section*{X}、\\textbf{X} 等保留內容；\\( \\) \\[ \\] $ 只去掉分隔符；\\% \\& 還原；\\\\ 換行；
    & 換成空白；其餘大括號與未知指令去掉。多重集合計分會忽略空白與標點，因此空白差異不影響結果。
    """
    text = source
    text = re.sub(r'\\begin\{[^{}]*\}(\{[^{}]*\})?', ' ', text)
    text = re.sub(r'\\end\{[^{}]*\}', ' ', text)
    text = text.replace('\\hline', ' ')
    text = _LATEX_SPAN_SPEC.sub(' ', text)
    text = _LATEX_ONE_ARG.sub(lambda m: m.group(1), text)
    text = re.sub(r'\\\\(\[[^\]]*\])?', '\n', text)
    text = text.replace('\\%', '%').replace('\\&', '&')
    text = re.sub(r'\\[()\[\]]', ' ', text).replace('$', ' ')
    text = text.replace('&', ' ')
    text = re.sub(r'\\[a-zA-Z]+\*?', ' ', text)
    text = re.sub(r'[{}]', '', text)
    return text


def read_tsv(path, expected_items):
    """讀 CC-OCR TSV（含引號與多行欄位），確認列數後回傳資料列（不含標題）。"""
    with Path(path).open(encoding='utf-8', newline='') as stream:
        rows = list(csv.reader(stream, delimiter='\t'))
    header, body = rows[0], rows[1:]
    if [h.strip('"') for h in header] != ['index', 'image', 'image_name', 'question', 'answer', 'category',
                                          'l2-category', 'split']:
        raise ValueError(f'CC-OCR 欄位與預期不符：{Path(path).name}')
    if len(body) != expected_items:
        raise ValueError(f'CC-OCR 列數不符：{Path(path).name} 為 {len(body)}，預期 {expected_items}')
    return [dict(image_name=r[2], image=r[1], answer=r[4]) for r in body]


def page_digest(texts):
    """答案文字的 SHA-256（逐框文字依序組成的 JSON），只記雜湊，不保存文字。"""
    return hashlib.sha256(json.dumps(texts, ensure_ascii=False).encode('utf-8')).hexdigest()


def check_pages(documents, expected_pages, expected_boxes):
    """頁數與標註框數必須符合登記值；不符即拒絕（避免用錯樣本）。"""
    boxes = sum(len(doc['document']) for doc in documents)
    if len(documents) != expected_pages or boxes != expected_boxes:
        raise ValueError(f'XFUND 頁數或標註框數不符：{len(documents)} 頁、{boxes} 框')


def load_xfund(zip_path, json_path, workdir):
    """解出 XFUND 影像（只寫入標註檔列出的檔名）並核對尺寸與雜湊。回傳 (文件清單, 每頁影像雜湊)。"""
    check_file(zip_path, INPUTS['xfund_zip']['sha256'], INPUTS['xfund_zip']['bytes'], 'xfund_zip')
    check_file(json_path, INPUTS['xfund_json']['sha256'], INPUTS['xfund_json']['bytes'], 'xfund_json')
    data = json.loads(Path(json_path).read_text(encoding='utf-8'))
    documents = data['documents']
    check_pages(documents, XFUND_PAGES, XFUND_BOXES)
    from PIL import Image
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    image_hashes = {}
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
        for doc in documents:
            fname = doc['img']['fname']
            if fname not in names:
                raise ValueError(f'壓縮檔缺少影像：{fname}')
            target = workdir/fname
            target.write_bytes(archive.read(fname))
            digest, _ = sha256_file(target)
            with Image.open(target) as image:
                if image.size != (doc['img']['width'], doc['img']['height']):
                    raise ValueError(f'影像尺寸與標註不符：{fname}')
            image_hashes[doc['id']] = digest
    return documents, image_hashes


def check_models(v6_onnx, v6_keys):
    """v4 來自套件內檔案，v6 來自指定路徑；雜湊與大小都須符合登記值。"""
    import rapidocr_onnxruntime
    v4 = Path(rapidocr_onnxruntime.__file__).parent/'models'/V4_NAME
    check_file(v4, V4_SHA256, None, V4_NAME)
    check_file(v6_onnx, V6_ONNX_SHA256, V6_ONNX_BYTES, 'v6 ONNX')
    check_file(v6_keys, V6_KEYS_SHA256, V6_KEYS_BYTES, 'v6 字表')
    return v4


def rec_text(engine, crop_rgb):
    """只跑識別：單張裁切、單批次，避免批次內補白互相影響。"""
    import numpy as np
    bgr = np.asarray(crop_rgb)[:, :, ::-1].copy()
    rec_res, _ = engine.text_rec([bgr])
    return rec_res[0][0]


def xfund_boxes(documents, workdir):
    """逐框：回傳 (頁 ID, 標籤, 參考文字, 影像 PIL 物件 的裁切座標)。影像在迴圈內開啟，避免全部常駐記憶體。"""
    from PIL import Image
    for doc in documents:
        with Image.open(Path(workdir)/doc['img']['fname']) as image:
            rgb = image.convert('RGB')
            for entry in doc['document']:
                x1, y1, x2, y2 = entry['box']
                yield doc['id'], entry['label'], entry['text'], rgb.crop((x1, y1, x2, y2))


def run_primary(documents, workdir, engines, image_hashes):
    """主指標：逐框裁切、只跑識別，逐頁與逐標籤累計。"""
    pages = {}
    for doc in documents:
        pages[doc['id']] = dict(boxes=0, ref_chars=0, texts=[], by_label={}, **{
            f'{m}_{k}': 0 for m in engines for k in ('edits', 'edits_with_punct', 'punct_edits')})
    for page_id, label, reference, crop in xfund_boxes(documents, workdir):
        page = pages[page_id]
        page['boxes'] += 1
        page['texts'].append(reference)
        row = page['by_label'].setdefault(label, dict(boxes=0, ref_chars=0, **{
            f'{m}_edits': 0 for m in engines}))
        row['boxes'] += 1
        for name, engine in engines.items():
            scored = score_pair(reference, rec_text(engine, crop))
            if name == next(iter(engines)):
                page['ref_chars'] += scored['ref_chars']
                row['ref_chars'] += scored['ref_chars']
            page[f'{name}_edits'] += scored['edits']
            page[f'{name}_edits_with_punct'] += scored['edits_with_punct']
            page[f'{name}_punct_edits'] += scored['punct_edits']
            row[f'{name}_edits'] += scored['edits']
    out = []
    for doc in documents:
        page = pages[doc['id']]
        out.append(dict(page_id=doc['id'], image_sha256=image_hashes[doc['id']],
                        reference_sha256=page_digest(page['texts']), boxes=page['boxes'],
                        ref_chars=page['ref_chars'],
                        **{k: page[k] for k in page if k.endswith(('_edits', '_edits_with_punct', '_punct_edits'))},
                        by_label=page['by_label']))
    return out


def run_product_page(ocr, image):
    text, _ = ocr.recognize(image)
    return text


def run_aux(name, items, product):
    """整頁輔助指標：items 為 (ID, 影像 PIL 物件, 參考文字)，product 為 {模型名: OnnxOCR}。"""
    rows = []
    for item_id, image, reference in items:
        row = dict(id=item_id, reference_sha256=page_digest([reference]))
        for model, ocr in product.items():
            recognized = run_product_page(ocr, image)
            scored = multiset_error(reference, recognized)
            row[f'{model}_errors'] = scored['errors']
            row['ref_chars'] = scored['ref_chars']
        rows.append(row)
    totals = {m: sum(r[f'{m}_errors'] for r in rows) for m in product}
    refs = sum(r['ref_chars'] for r in rows)
    return dict(name=name, items=len(rows), ref_chars=refs,
                errors={m: totals[m] for m in product},
                error_rate={m: round(totals[m]/refs, 6) if refs else None for m in product},
                per_item=rows)


def aux_items_from_rows(rows, decode_latex):
    from PIL import Image
    items = []
    for row in rows:
        image = Image.open(io.BytesIO(base64.b64decode(row['image']))).convert('RGB')
        reference = latex_to_text(row['answer']) if decode_latex else row['answer']
        items.append((row['image_name'], image, reference))
    return items


def totals_of(pages):
    keys = [k for k in pages[0] if k.endswith(('_edits', '_edits_with_punct', '_punct_edits'))] if pages else []
    total = {k: sum(p[k] for p in pages) for k in keys}
    total['ref_chars'] = sum(p['ref_chars'] for p in pages)
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--xfund-zip', type=Path, required=True)
    parser.add_argument('--xfund-json', type=Path, required=True)
    parser.add_argument('--cc-scan-tsv', type=Path, required=True)
    parser.add_argument('--cc-doc-tsv', type=Path, required=True)
    parser.add_argument('--v6-onnx', type=Path, required=True)
    parser.add_argument('--v6-keys', type=Path, required=True)
    parser.add_argument('--workdir', type=Path, required=True, help='解出的影像，必須在 repo 外')
    parser.add_argument('--output', type=Path, required=True, help='新的結果 JSON，已存在則拒絕')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('輸出檔已存在；證據不覆蓋')
    if str(args.workdir.resolve()).startswith(str(ROOT)):
        parser.error('工作目錄不得位於 repo 內')

    sys.path.insert(0, str(ROOT/'src'))
    b3b5 = _load('b3b5_run_official', B3B5_RUN)
    from desktop_app.onnx_ocr import OnnxOCR, V6Paths

    v4_path = check_models(args.v6_onnx, args.v6_keys)
    check_file(args.cc_scan_tsv, INPUTS['cc_scan_tsv']['sha256'], INPUTS['cc_scan_tsv']['bytes'], 'cc_scan_tsv')
    check_file(args.cc_doc_tsv, INPUTS['cc_doc_tsv']['sha256'], INPUTS['cc_doc_tsv']['bytes'], 'cc_doc_tsv')
    scan_rows = read_tsv(args.cc_scan_tsv, CC_SCAN_ITEMS)
    doc_rows = read_tsv(args.cc_doc_tsv, CC_DOC_ITEMS)

    documents, image_hashes = load_xfund(args.xfund_zip, args.xfund_json, args.workdir)

    # 主指標：只跑識別的引擎（det、cls 由 B3b5 的 build_engine 設定，與 B3b 相同，只替換 rec）。
    v4_engine = b3b5.build_engine(v4_path, None)[0]
    v6_engine = b3b5.build_engine(args.v6_onnx, args.v6_keys)[0]
    engines = {'v4': v4_engine, 'v6': v6_engine}
    pages = run_primary(documents, args.workdir, engines, image_hashes)
    del v4_engine, v6_engine

    # 輔助：產品路徑（含偵測），v4 為 recognizer=None，v6 為 V6Paths。
    product = {'v4': OnnxOCR('cpu', 1, recognizer=None),
               'v6': OnnxOCR('cpu', 1, recognizer=V6Paths(onnx=args.v6_onnx, keys=args.v6_keys))}
    xfund_pages = []
    for doc in documents:
        from PIL import Image
        with Image.open(args.workdir/doc['img']['fname']) as image:
            rgb = image.convert('RGB')
        reference = '\n'.join(e['text'] for e in doc['document'])
        row = dict(page_id=doc['id'])
        for model, ocr in product.items():
            scored = multiset_error(reference, run_product_page(ocr, rgb))
            row[f'{model}_errors'] = scored['errors']
            row['ref_chars'] = scored['ref_chars']
        xfund_pages.append(row)
    aux_xfund = dict(name='XFUND 整頁（產品路徑，多重集合誤差）', items=len(xfund_pages),
                     ref_chars=sum(p['ref_chars'] for p in xfund_pages),
                     errors={m: sum(p[f'{m}_errors'] for p in xfund_pages) for m in product},
                     per_item=xfund_pages)
    aux_scan = run_aux('CC-OCR doc_scan_chn_75（LaTeX 轉純文字，產品路徑，多重集合誤差）',
                       aux_items_from_rows(scan_rows, decode_latex=True), product)
    aux_doc = run_aux('CC-OCR zh_doc_100（產品路徑，多重集合誤差）',
                      aux_items_from_rows(doc_rows, decode_latex=False), product)

    strict_failures = [dict(page_id=p['page_id'], v4_edits=p['v4_edits'], v6_edits=p['v6_edits'])
                       for p in pages if p['v6_edits'] > p['v4_edits']]
    punct_worse = [p['page_id'] for p in pages if p['v6_punct_edits'] > p['v4_punct_edits']]
    label_totals = {}
    for label in LABELS:
        rows = [p['by_label'][label] for p in pages if label in p['by_label']]
        label_totals[label] = dict(boxes=sum(r['boxes'] for r in rows), ref_chars=sum(r['ref_chars'] for r in rows),
                                   v4_edits=sum(r['v4_edits'] for r in rows), v6_edits=sum(r['v6_edits'] for r in rows))
    totals = totals_of(pages)
    result = dict(
        date=DATE,
        method=('主指標：XFUND zh.val 逐框裁切、只跑識別；字元錯誤＝normalized() 後去除 Unicode P 類標點的編輯距離；'
                '標點編輯數＝含標點編輯數－去標點編輯數（另列）。逐頁嚴格判定：每頁 v6 字元錯誤不得多於 v4，合計亦同。'),
        inputs={k: dict(sha256=v['sha256'], bytes=v['bytes']) for k, v in INPUTS.items()},
        models={'v4': dict(source='rapidocr-onnxruntime 1.4.4 內附', sha256=V4_SHA256),
                'v6': dict(source='PP-OCRv6 small 固定 revision b8f84f0b…', onnx_sha256=V6_ONNX_SHA256,
                           keys_sha256=V6_KEYS_SHA256)},
        primary=dict(
            pages=len(pages), boxes=sum(p['boxes'] for p in pages), totals=totals,
            strict_failures=strict_failures, strict_failure_count=len(strict_failures),
            pages_v6_better=sum(1 for p in pages if p['v6_edits'] < p['v4_edits']),
            pages_equal=sum(1 for p in pages if p['v6_edits'] == p['v4_edits']),
            punct_worse_pages=punct_worse, label_totals=label_totals,
            per_page=[{k: v for k, v in p.items() if k != 'by_label'} for p in pages]),
        auxiliary=dict(xfund_fullpage=aux_xfund, cc_ocr_scan=aux_scan, zh_doc_100=aux_doc),
    )
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(dict(pages=len(pages), totals=totals, strict_failures=len(strict_failures)), ensure_ascii=False))


if __name__ == '__main__':
    main()
