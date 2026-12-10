"""以固定候選與原文清冊產生隨包揭露（A13b、B3-5）。

known-gaps.json 保持 A12c 的封閉格式，另收錄已核准的 CPU 缺口。known-gaps.md 包含基本包對照、
CPU 仍待查的缺口、目前庫內的補充原文與模型授權揭露。缺口共用 gates 的推導，列入揭露不會
變更義務狀態或再散布旗標。使用者是否接受缺口另行登記在 obligations。B3-9 重新固定候選時
再核對隨包位元組。

用法：
  python scripts/known_gaps.py                       產生兩份檔案
  python scripts/known_gaps.py --profile cpu --check 核對兩份檔案（含 CPU 模型授權）
  --source-review 可取代 --profile 指定的來源報告
"""
import argparse
import collections
import hashlib
from pathlib import Path
import json
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import embedded_components
import qt_components
import redistribution_gates as gates

ROOT = gates.ROOT
PROFILE = 'base'
DEFAULT_REPORT = ROOT/'docs/development-records/runs/a13b-fixed-review-2026-11-18/base-source-review.json'
CPU_REPORT = DEFAULT_REPORT.with_name('cpu-source-review.json')
JSON_PATH = ROOT/'src/desktop_app/data/licenses/known-gaps.json'
MARKDOWN_PATH = ROOT/'src/desktop_app/data/licenses/known-gaps.md'
MODEL_OBLIGATION = 'cpu-rapidocr-models'
MODEL_SOURCE = 'docs/development-records/runs/b3b-ppocr-model-review-2026-11-20/current-models.json'
# PP-OCRv6 small（B3-6c2）：固定值只來自 pin，這裡不寫死任何雜湊或大小。
V6_PIN = 'packaging/ocr-models/ppocrv6-small-rec.json'
V6_NOTE = 'packaging/ocr-models/MODEL-NOTICE.md'
V6_LICENSE = 'packaging/ocr-models/PaddleOCR-LICENSE.txt'
V6_EVIDENCE = 'docs/development-records/runs/b3b5-official-onnx-rerun-2026-11-20/official-onnx-check.json'
V6_PACKAGED_ONNX = 'ppocrv6-small-rec.onnx'
V6_CANDIDATE_ONNX = '_internal/worker-assets/models/' + V6_PACKAGED_ONNX
V6_REQUIRED_FIELDS = (
    ('source', 'repo'), ('source', 'revision'), ('source', 'evidence'),
    ('files', 'inference.onnx', 'bytes'), ('files', 'inference.onnx', 'sha256'),
    ('files', 'inference.yml', 'bytes'), ('files', 'inference.yml', 'sha256'),
    ('keys', 'file'), ('keys', 'bytes'), ('keys', 'sha256'), ('keys', 'lines'),
    ('ctc_output_classes',),
    ('license', 'bytes'), ('license', 'sha256'),
    ('note', 'bytes'), ('note', 'sha256'),
)

# 依 B3-2a／2b／2c 調整說明。原固定候選的 unknown id 保留給 B3-9 逐列重核。
CPU_GAP_NOTES = {
    'numpy/gcc-runtime-libgfortran': '靜態併入 OpenBLAS DLL，無獨立 DLL。wheel 內有 GPL-3.0 與 GCC-exception-3.1 原文，精確版本與最終連結範圍待核對（B3-2b）。',
    'numpy/numpy-bundled-sources': 'wheel 內已有原文，個別內含原始碼的版本仍待核對（B3-2b）。',
    'onnxruntime/onnxruntime-third-party-superset': 'wheel 內有 MIT LICENSE 與 ThirdPartyNotices.txt。聲明涵蓋建置超集，實際併入的個別成員及其版本仍待逐成員比對（B3-2b）。',
    'opencv-python/ipp-icv': 'wheel 原文段標示 2021 Update 10，建置宣告為 2026.0.0。原文涵蓋範圍及實際編入版本仍待確認（B3-2b、B3-9d）。',
    'opencv-python/zlib': 'B3-2b 已補 zlib 1.3.2 原文。版本依據為建置設定、二進位字串與 PE 匯入，尚未取得獨立的執行期版本。',
    'opencv-python/libpng': 'B3-2b 已補 libpng 1.6.57 原文。版本依據為建置設定、二進位字串與 PE 匯入，尚未取得獨立的執行期版本。',
    'pillow/raqm': 'B3-2a 已補 Raqm 0.11.0 MIT 原文。wheel SBOM 與上游建置設定提供版本依據，Pillow 有自有補丁，Windows 執行期未取得版本。',
    'pillow/fribidi': 'B3-2a 查明 wheel 只有載入外部 FriBidi 的 shim，FriBidi DLL 未隨 wheel 提供。固定目錄保留舊列供核對。',
    'pillow/libyuv': 'B3-2a 確認輪內已有 BSD 條文，建置設定指向提交 644251f2，未取得執行期版本。依 2026-11-22 決定不補 PATENTS。',
}


def derive(report, registry, *, root=ROOT):
    """回傳該 profile 的 {義務 id: [未知元件 id]}。

    以固定候選的 source-review 為依據；與 gates.assess 使用同一個 collect_catalogs，
    並以不檢查揭露的 validator 呼叫（揭露尚未存在時也要能推導）。
    """
    gates.validate_registry(registry, root)
    profile = report.get('profile')
    gates.require(profile in ('base', 'cpu'), 'Unsupported known-gap report profile')
    config = registry['profiles'][profile]
    gates.require(report.get('selection', {}).get('source_commit') == config['source_commit'],
                  'Known-gap report source differs from the registry basis')
    raw = report['classification_input']['report']
    native = [row['file'] for row in raw['native_files']]
    reasons = collections.Counter()
    for row in raw['candidate_inventory']['files']:
        reasons.update(row['review_reasons'])
    collected = gates.collect_catalogs(report, profile, config, root, native, reasons, lambda entry, unknown: None)
    unknown = collected['unknown']
    profile_ids = {entry['id'] for entry in config['entries']}
    gates.require(set(unknown) <= profile_ids, 'Gap owner is not an obligation for '+profile)
    return {key: sorted(values) for key, values in sorted(unknown.items()) if values}


def cpu_accepted_gaps(registry, unknown):
    """供 JSON 和 CPU 表格共用。唯有已核准且與同候選推導完全一致的清單可列為已接受。"""
    accepted = {}
    for entry in registry['profiles']['cpu']['entries']:
        key = entry['id']
        listed = set(entry['accepted_gaps'])
        gaps = unknown.get(key, [])
        error = 'CPU accepted gaps differ from candidate evidence: ' + key
        if entry['status'] == 'user_approved' and listed:
            gates.require(listed == set(gaps), error)
            accepted[key] = gaps
        else:
            gates.require(listed <= set(gaps), error)
    return accepted


def disclosure(accepted):
    """封閉格式：只有 schema_version 與 accepted_gaps；鍵排序以保證每次產生的位元組相同。"""
    return {'schema_version': 1, 'accepted_gaps': {key: list(values) for key, values in sorted(accepted.items())}}


def describe(report, accepted, *, root=ROOT):
    """為每個缺口 id 組出人讀說明：(義務 id, 元件 id, 名稱, 來源, 為何未知)。

    說明來自同一批來源檔，不手填；找不到說明的 id 直接拒絕，避免揭露檔與說明脫節。
    """
    rows = {}
    profile = report['profile']
    embedded = gates.read_json(root/embedded_components.CATALOG_PREFIX/(profile+'-windows.json'))
    for wheel in embedded['wheels']:
        for component in wheel['components']:
            if component['version_basis'] != 'unknown':
                continue
            gap = wheel['distribution']+'/'+component['id']
            if profile == 'cpu':
                reason = CPU_GAP_NOTES.get(gap, '固定候選盤點仍列為版本或範圍未知。')
            else:
                reason = 'wheel 內無版本文字檔或 METADATA 宣告；A12d 的 Windows 執行期觀測也未取得版本'
            rows[gap] = (component['name'], f"wheel {wheel['distribution']} {wheel['version']}", reason)
    raw = report['classification_input']['report']
    for row in raw.get('cpython_components', {}).get('files', []):
        if row.get('version_status') in ('unknown', 'build-declaration-only') or not row.get('observed_version'):
            gap = 'cpython/'+row['component']
            reason = (f"CPython 官方只宣告建置版本 {row['declared_version']}，沒有執行期版本觀測"
                      if row.get('version_status') == 'build-declaration-only' else '版本未知')
            rows.setdefault(gap, (row['component'], f"CPython {raw['cpython_components']['cpython_version']} 官方安裝（{row['file']}）", reason))
    if profile == 'base':
        qt = gates.read_json(root/qt_components.CATALOG)
        for component in qt['components']:
            rows[component['id']] = (component['name'], f"Qt {qt['version']} 上游來源（{component['qdoc_module']}）",
                                     ('Qt 上游來源未宣告版本' if component['version_basis'] == 'unknown'
                                      else 'Qt 上游來源宣告了版本，但尚未證明已編入 Windows wheel'))
        for native in qt['native_files']:
            if native['version_basis'] == 'unknown':
                rows['qt-native/'+native['file']] = (native['file'], '外部 Mesa 軟體 OpenGL（PySide6 內附）',
                                                     '來源未提供版本，模組來自外部 Mesa')
    out = []
    for obligation, values in accepted.items():
        for gap in values:
            gates.require(gap in rows, 'No human description for gap: '+gap)
            name, source, reason = rows[gap]
            out.append((obligation, gap, name, source, reason))
    return out


def markdown(rows):
    """人讀對照表；由 disclosure 同一批資料產生，與 JSON 一致。"""
    lines = ['# 基本包已知缺口（隨包揭露）', '',
             '本表與同目錄的 known-gaps.json 由 scripts/known_gaps.py 產生。JSON 收錄本表的元件 id，'
             '以及 CPU 節中標為「登記表已接受」的元件 id。',
             '列出的是版本未知、只有建置宣告，或來源未證明已編入 Windows wheel 的元件。列入本表不代表已取得',
             '再散布核准；它只說明這些元件目前知道什麼、不知道什麼。', '',
             f'共 {len(rows)} 項。', '',
             '| 義務條目 | 元件 id | 名稱 | 來源或所屬 | 為何未知 |', '| --- | --- | --- | --- | --- |']
    for obligation, gap, name, source, reason in rows:
        cells = [obligation, gap, name, source, reason]
        gates.require(not any('|' in cell for cell in cells), 'Table cell contains a separator: '+gap)
        lines.append('| ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)+'\n'


def render(report, registry, *, cpu_report=None, root=ROOT):
    """回傳共用的 JSON 與基本包表格。CPU 未核准缺口時，JSON 保留原有位元組。"""
    gates.require(report.get('profile') == PROFILE, 'Expected base source-review for the machine-readable disclosure')
    accepted = derive(report, registry, root=root)
    rows = describe(report, accepted, root=root)
    covered = {gap for _, gap, *_ in rows}
    gates.require(covered == {gap for values in accepted.values() for gap in values}, 'Description does not cover every gap')
    if any(entry['status'] == 'user_approved' and entry['accepted_gaps']
           for entry in registry['profiles']['cpu']['entries']):
        if cpu_report is None:
            cpu_report = gates.read_json(root / CPU_REPORT.relative_to(ROOT))
        gates.require(cpu_report.get('profile') == 'cpu', 'Expected CPU source-review')
        # gates 以跨 profile 唯一的義務 id 讀取共用揭露，無須另建 CPU 巢狀區段。
        accepted.update(cpu_accepted_gaps(registry, derive(cpu_report, registry, root=root)))
    text = json.dumps(disclosure(accepted), ensure_ascii=False, indent=2)+'\n'
    return text, markdown(rows)


def table_lines(rows):
    for cells in rows:
        gates.require(not any('|' in value or '\n' in value or '\r' in value for value in cells),
                      'Invalid CPU disclosure table cell: '+cells[0])
        yield '| ' + ' | '.join(cells) + ' |'


def cpu_notices(root):
    """補充原文由 inventory 的 wheel 擁有者產生，CPU catalog 的 notices 仍只讀 wheel 內原文。"""
    catalog = gates.read_json(root/embedded_components.CATALOG_PREFIX/'cpu-windows.json')
    locked = embedded_components.read_lock(root/catalog['lock']['path'])
    inventory = gates.read_json(root/catalog['inventory']['path'])
    rows = []
    for package in sorted(inventory['packages'], key=lambda row: row['name']):
        owner = embedded_components.canon(package['name'])
        if owner not in locked:
            continue
        for notice in sorted(package['supplemental_sources'], key=lambda row: row['path']):
            path, digest = notice['path'], notice['sha256']
            gates.require(package['version'] == locked[owner]['version'] and path.startswith('supplemental/'),
                          'CPU supplemental notice differs from the lock: '+owner)
            embedded_components.check_notice(
                {'path': embedded_components.LICENSES_PREFIX + path, 'sha256': digest},
                root, inventory['files'], owner)
            rows.append((owner, package['version'], path, digest, notice['url']))
    return rows


def model_license_rows(report, entries, notices, root):
    """逐檔與固定候選對照，缺少模型、授權範圍或未確認原因即拒絕產生。"""
    gates.require(any(ref['path'] == MODEL_SOURCE for ref in entries[MODEL_OBLIGATION]['evidence']),
                  'Missing CPU model license evidence binding')
    details = gates.read_json(root/MODEL_SOURCE)
    gates.require(details['fixed_candidate']['source_commit'] == report['selection']['source_commit'],
                  'CPU model evidence is for another fixed candidate')
    available = {path: digest for owner, _, path, digest, _ in notices if owner == 'rapidocr-onnxruntime'}
    for path, identity in (('supplemental/paddleocr.txt', 'paddleocr-v2.9.1'),
                           ('supplemental/rapidocr-onnxruntime.txt', 'rapidocr-v1.4.4')):
        license_doc = details['original_licenses'][identity]
        gates.require(license_doc['expression'] == 'Apache-2.0' and available.get(path) == license_doc['sha256'],
                      'Missing or mismatched Decision A notice: '+path)
    raw = report['classification_input']['report']
    candidates = {row['path']: (row['sha256'], row['bytes']) for row in raw['candidate_inventory']['files']
                  if row['path'].lower().endswith('.onnx')}
    if V6_CANDIDATE_ONNX in candidates:
        digest, size = candidates[V6_CANDIDATE_ONNX]
        fields = v6_pin_fields(gates.read_json(root / V6_PIN))
        gates.require(type(size) is int and (digest, size) == (fields['files.inference.onnx.sha256'],
                                                            fields['files.inference.onnx.bytes']),
                      'CPU candidate PP-OCRv6 ONNX differs from the fixed pin')
        # v6 另按官方 pin 揭露，只有固定路徑及兩項指紋全等才從 v4 的成員集合排除。
        del candidates[V6_CANDIDATE_ONNX]
    members = [row for row in details['members'] if row['candidate_path'].lower().endswith('.onnx')]
    gates.require(candidates and len(members) == len(candidates)
                  and {row['candidate_path']: (row['sha256'], row['bytes']) for row in members} == candidates,
                  'CPU model license evidence must cover all candidate ONNX files with matching hashes')
    rows = []
    for row in sorted(members, key=lambda value: value['candidate_path']):
        name = Path(row['candidate_path']).name
        for field in ('paddle_model', 'license_scope', 'conversion_limits'):
            gates.require(isinstance(row.get(field), str) and row[field].strip(),
                          'Missing model license status or reason: '+name+' '+field)
        rows.append((name, row['paddle_model'], row['sha256'], '轉檔授權未逐檔確認',
                     row['license_scope']+' '+row['conversion_limits']))
    return rows


def v6_pin_fields(pin):
    """取出 v6 pin 的必要欄位；缺任一欄位即拒絕，不以預設值補。"""
    gates.require(isinstance(pin, dict), 'PP-OCRv6 pin must be a JSON object')
    values = {}
    for path in V6_REQUIRED_FIELDS:
        value = pin
        for key in path:
            gates.require(isinstance(value, dict) and key in value, 'PP-OCRv6 pin missing field: '+'.'.join(path))
            value = value[key]
        values['.'.join(path)] = value
    return values


def v6_disclosure_rows(pin, root=ROOT):
    """PP-OCRv6 small 揭露列由 pin 推導，並與三個獨立來源核對，任一不符即拒絕產生。

    1. b3b5 官方核對證據（revision、ONNX／yml／字表的大小與雜湊、CTC 類別數）：竄改 pin 的固定值會在這裡失敗。
    2. MODEL-NOTICE.md 與 PaddleOCR-LICENSE.txt 實際位元組：pin 記的雜湊與大小必須等於檔案。
    3. 固定值格式：revision 必須是 40 位十六進位 commit。
    """
    fields = v6_pin_fields(pin)
    gates.require(pin['source']['evidence'] == V6_EVIDENCE, 'PP-OCRv6 pin evidence path differs from the B3-6c2 basis')
    gates.require(re.fullmatch(r'[0-9a-f]{40}', fields['source.revision']) is not None,
                  'PP-OCRv6 revision must be a full commit SHA')
    check = gates.read_json(root/V6_EVIDENCE)['models']['v6']
    gates.require(fields['source.revision'] == check['commit'] and fields['source.repo'] == check['repo'],
                  'PP-OCRv6 pin revision differs from the official check')
    gates.require((fields['files.inference.onnx.bytes'], fields['files.inference.onnx.sha256'])
                  == (check['onnx_bytes'], check['onnx_sha256']), 'PP-OCRv6 ONNX differs from the official check')
    gates.require((fields['files.inference.yml.bytes'], fields['files.inference.yml.sha256'])
                  == (check['yml_bytes'], check['yml_sha256']), 'PP-OCRv6 yml differs from the official check')
    gates.require((fields['keys.bytes'], fields['keys.sha256'], fields['keys.lines'])
                  == (check['chars_file_bytes'], check['chars_file_sha256'], check['yml_character_entries']),
                  'PP-OCRv6 keys differ from the official check')
    gates.require(fields['ctc_output_classes'] == check['ctc_output_classes'], 'PP-OCRv6 CTC classes differ from the official check')
    for label, relative, expected_bytes, expected_sha in (
            ('MODEL-NOTICE', V6_NOTE, fields['note.bytes'], fields['note.sha256']),
            ('PaddleOCR-LICENSE', V6_LICENSE, fields['license.bytes'], fields['license.sha256'])):
        data = (root/relative).read_bytes()
        gates.require((len(data), hashlib.sha256(data).hexdigest()) == (expected_bytes, expected_sha),
                      'PP-OCRv6 pin differs from the file: '+label)
    return [
        ('ONNX 模型（隨包名 '+V6_PACKAGED_ONNX+'）', 'inference.onnx', fields['files.inference.onnx.bytes'],
         fields['files.inference.onnx.sha256']),
        ('字表（隨包名 '+pin['keys']['file']+'）', '由 inference.yml 推導', fields['keys.bytes'], fields['keys.sha256']),
        ('設定檔（僅推導字表，不隨包）', 'inference.yml', fields['files.inference.yml.bytes'],
         fields['files.inference.yml.sha256']),
        ('授權附件 PaddleOCR-LICENSE.txt', 'PaddleOCR 專案 LICENSE 副本', fields['license.bytes'], fields['license.sha256']),
        ('模型說明 MODEL-NOTICE.md', '本揭露的來源說明', fields['note.bytes'], fields['note.sha256']),
    ], fields


def v6_disclosure(pin, root=ROOT):
    """CPU 揭露的 PP-OCRv6 段落；授權狀態只有「依模型卡宣告」與四項「待確認」，不得寫成已核對。"""
    file_rows, fields = v6_disclosure_rows(pin, root)
    lines = ['### PP-OCRv6 small 識別模型（B3-6c2）', '',
             '受管 CPU 選配元件已準備改用 PP-OCRv6 small 識別模型，v4 識別模型暫與之並存，待真實簡中掃描驗證後才移除。'
             '開發用非受管 onnx 後端仍用 v4。下表的大小與 SHA-256 是 pin 的固定值，已與 b3b5 官方核對證據及檔案位元組核對；'
             '實際隨包檔案須以對應候選的 Windows 審閱核對。', '',
             f"固定來源：`{pin['source']['repo']}`，revision `{fields['source.revision']}`。", '',
             '| 檔案 | 來源或用途 | 大小（bytes） | SHA-256 |', '| --- | --- | --- | --- |']
    lines.extend(table_lines([(name, source, str(size), digest) for name, source, size, digest in file_rows]))
    lines += ['', '授權狀態：', '',
              '| 項目 | 狀態 |', '| --- | --- |']
    lines.extend(table_lines([
        ('揭露依據', '模型卡宣告 Apache-2.0（使用者 2026-12-04 決定，僅限受管 CPU ZIP 揭露）；'
                     '附 PaddleOCR Apache-2.0 原文，見上表授權附件'),
        ('LICENSE 連結現況', '待確認'),
        ('逐檔授權', '待確認'),
        ('轉檔授權', '待確認'),
        ('字表授權範圍', '待確認'),
    ]))
    return lines


def render_cpu(report, registry, *, root=ROOT):
    """CPU 人讀揭露由原文盤點、固定候選 unknown 與模型資料共同推導。"""
    gates.require(report.get('profile') == 'cpu', 'Expected CPU source-review')
    unknown = derive(report, registry, root=root)
    entries = {item['id']: item for item in registry['profiles']['cpu']['entries']}
    accepted = cpu_accepted_gaps(registry, unknown)
    notices = cpu_notices(root)
    models = model_license_rows(report, entries, notices, root)
    lines = ['## CPU 選配元件已知缺口（B3-5）', '',
             '本節用固定 CPU 候選的來源盤點列出仍待核對的缺口，並另列目前 Windows inventory 的補充原文。'
             '隨包原文及本揭露的 SHA-256 以對應候選審閱為準。登記表已接受只適用於隨包揭露，不代表允許上傳。', '',
             '### 已準備隨新包保留的補充原文', '',
             '原文路徑相對於 licenses/windows。PaddleOCR 與 RapidOCR 的 Apache-2.0 原文綁 rapidocr-onnxruntime。'
             'PyYAML 補 LibYAML 0.2.5，pyclipper 補 Clipper 標頭與 BSL-1.0，Pillow 補 libaom 授權與 PATENTS、dav1d 及 Raqm。'
             'OpenCV 補 zlib、libpng 及 Intel ITT BSD-3-Clause，ITT 版本仍為建置宣告（B3-1、B3-2a／2b／2c）。', '',
             '| 擁有者 | wheel 版本 | 原文 | SHA-256 | 來源 |', '| --- | --- | --- | --- | --- |']
    lines.extend(table_lines(notices))
    lines += ['', '### 固定 CPU 候選的來源缺口', '',
              '| 義務條目 | 元件 id | 名稱 | 來源或所屬 | 目前狀態 | 依據與待核對事項 |',
              '| --- | --- | --- | --- | --- | --- |']
    gaps = ((key, gap, name, source, '登記表已接受' if gap in accepted.get(key, []) else '待確認', reason)
            for key, gap, name, source, reason in describe(report, unknown, root=root))
    lines.extend(table_lines(gaps))
    lines += ['', 'OpenCV Orbbec 已在 hosted Windows 觀測（B3-9d）。建置宣告為 Orbbec: YES，'
              '但當次載入清單未觀測到獨立 Orbbec 模組。未接硬體，仍不能排除靜態併入或其他時間載入。'
              'wheel 的 Orbbec 原文段只說明 macOS arm64（B3-2b）。', '',
              '### PP-OCR 模型授權（使用者決定 A）', '',
              '使用者選 A，接受 PaddleOCR 與 RapidOCR 的 Apache-2.0 涵蓋作為此項揭露的依據，'
              '隨 CPU 元件附兩份原文。兩個 PP-OCRv4 原始權重及三個 ONNX 轉檔的授權未逐檔確認。'
              '專案原文不代替權重授權證明。RapidOCR 的 config.yaml 屬於套件設定，沒有模型權重。'
              '本表以固定候選附件為準，模型或授權證據變更時須重新核對。', '',
              '| 模型檔 | Paddle 模型 | 固定候選 SHA-256 | 授權狀態 | 未確認原因 |',
              '| --- | --- | --- | --- | --- |']
    lines.extend(table_lines(models))
    lines += ['']
    lines.extend(v6_disclosure(gates.read_json(root/V6_PIN), root))
    return '\n'.join(lines)+'\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--profile', choices=('base', 'cpu'), default=PROFILE,
                        help='指定 --source-review 要取代哪一份報告')
    parser.add_argument('--source-review', type=Path)
    parser.add_argument('--base-review', type=Path, help='指定基本包來源審閱')
    parser.add_argument('--cpu-review', type=Path, help='指定 CPU 來源審閱')
    parser.add_argument('--registry', type=Path, default=gates.REGISTRY)
    parser.add_argument('--check', action='store_true', help='只比對，不寫入')
    args = parser.parse_args(argv)
    paths = {'base': args.base_review or DEFAULT_REPORT, 'cpu': args.cpu_review or CPU_REPORT}
    if args.source_review is not None:
        if getattr(args, args.profile + '_review') is not None:
            parser.error('同一 profile 不可同時指定 --source-review 與個別來源審閱。')
        paths[args.profile] = args.source_review
    registry = gates.read_json(args.registry)
    base_report = gates.read_json(paths['base'])
    cpu_report = gates.read_json(paths['cpu'])
    text, markdown_text = render(base_report, registry, cpu_report=cpu_report)
    markdown_text += '\n' + render_cpu(cpu_report, registry)
    if args.check:
        current = JSON_PATH.read_text(encoding='utf-8') if JSON_PATH.is_file() else None
        current_md = MARKDOWN_PATH.read_text(encoding='utf-8') if MARKDOWN_PATH.is_file() else None
        if current != text or current_md != markdown_text:
            print('known-gaps 與目錄推導不一致，請執行 python scripts/known_gaps.py 重新產生')
            return 1
        print('known-gaps 與目錄推導一致')
        return 0
    JSON_PATH.write_text(text, encoding='utf-8')
    MARKDOWN_PATH.write_text(markdown_text, encoding='utf-8')
    print('寫入', JSON_PATH.relative_to(ROOT), 'and', MARKDOWN_PATH.relative_to(ROOT))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
