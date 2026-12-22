"""從固定 Windows CPU 候選的原始 provenance 擷取建置工具證據。

B3-9b2b 的責任與設計原因：
- 基準預設改為固定候選 X 的 cpu 來源審閱（--basis）；A13b 審閱仍可用 --basis 指定以重現舊結果。
- 原始 provenance 由 --provenance 讀入，檔案 sha256 必須等於基準審閱的 provenance_report_sha256，
  不符即拒絕；完整清單與 pure_modules 的雜湊仍逐一核對，避免以重算的外層雜湊掩蓋缺列。
- 輸出為 schema 2，頂層綁定 source_commit 與 source_review（路徑與 sha256），供稽核器套用 review-derived。
- --annotate 以 Checks 註解分片輸出（canonical → gzip(mtime=0) → base64，每片 2900 字元），
  因為 hosted artifact 到期後只能讀註解；--restore-parts 在離線環境還原，缺片、重片、宣告數量不符、
  單片或整體雜湊不符都拒絕，不以部分資料輸出。
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import zlib

from candidate_review import canonical

ROOT = Path(__file__).resolve().parents[1]
# B3-9b2b 起的預設基準：固定候選 Y（F7a）的 cpu 審閱（與 microsoft-runtime-evidence.yml 的 cpu 觀測相同）。
BASIS = ROOT/'docs/development-records/runs/f7a-y-review-2026-12-21/cpu-source-review.json'
# A13b 的舊基準，只為重現既有結果而保留，不是預設。
A13B_BASIS = ROOT/'docs/development-records/runs/a13b-fixed-review-2026-11-18/cpu-source-review.json'
LICENSE_INVENTORY = ROOT/'src/desktop_app/data/licenses/windows/inventory.json'
REPO_COPIES = ('_internal/worker-assets/licenses/windows/',
               '_internal/worker-assets/installed/markitdown-desktop/original/desktop_app/data/licenses/windows/')
ROOTS = frozenset(('setuptools', 'pip', 'pyinstaller', '_pyinstaller_hooks_contrib',
                   'pkg_resources', '_distutils_hack', 'distutils', 'ensurepip'))
TOOL_OWNERS = frozenset(('setuptools', 'pip', 'pyinstaller', 'pyinstaller-hooks-contrib'))

SCHEMA_VERSION = 2
CHECK = 'cpu-build-tools-audit'
PART_CHECK = 'cpu-build-tools-audit-part'
# 與 retain_candidate_provenance.py 相同的分片大小；整則註解仍遠低於 3800 位元組。
PART_SIZE = 2900
ANNOTATION_LIMIT = 3800
ANNOTATION_MARKER = '::notice title=CPU build tools audit::'
PART_KEYS = {'check', 'schema_version', 'sha256', 'part', 'parts', 'encoding', 'chunk_sha256', 'data'}
MAX_PROVENANCE = 16 * 1024 * 1024
MAX_REVIEW = 4 * 1024 * 1024
MAX_REPORT = 4 * 1024 * 1024
MAX_PARTS_TEXT = 2 * 1024 * 1024

# 固定錯誤字串：CI 日誌與測試以這些字串判斷拒絕原因，不得隨意改寫。
E_PROVENANCE_SHA = 'Fixed CPU provenance fingerprint mismatch'
E_PROVENANCE_IDENTITY = 'Provenance does not identify the accepted Windows CPU candidate'
E_INVENTORY = 'Fixed CPU physical inventory fingerprint mismatch'
E_PURE = 'Fixed CPU pure module fingerprint mismatch'
E_BASE_LIBRARY = 'Fixed CPU base_library inventory differs'
E_PARTS_FORMAT = 'Audit parts are malformed'
E_PARTS_COUNT = 'Audit parts are missing, duplicated, or their declared count differs'
E_PART_HASH = 'Audit part sha256 mismatch'
E_PART_SIZE = 'Audit parts exceed the size limit'
E_REPORT_HASH = 'Restored audit sha256 differs from the declared value'
E_SOURCE_REVIEW = 'Restored audit is bound to another source review'
E_OUTPUT_MODE = 'Choose one input mode; annotate needs --provenance; output or annotate is required'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_bounded(path, limit):
    """拒絕連結、非一般檔與超過上限的輸入，回傳位元組。"""
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit,
            'Input is missing, linked or oversized')
    return path.read_bytes()


def repo_path(path):
    """基準路徑寫成倉庫相對路徑；倉庫外的路徑（測試用）保留絕對路徑。"""
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        return resolved.as_posix()


def load_basis(path):
    """讀取基準審閱，並回傳輸出要綁定的 source_review（路徑與位元組雜湊）。"""
    raw = read_bounded(path, MAX_REVIEW)
    return json.loads(raw), dict(path=repo_path(path), sha256=sha(raw))


def module_in_scope(name):
    """只接受完整模組根，另保留 PyInstaller 的啟動腳本命名。"""
    root = name.split('.', 1)[0].lower()
    return root in ROOTS or root.startswith(('pyi_rth_', 'pyimod')) or root == 'pyiboot01_bootstrap'


def file_in_scope(row):
    if any(owner['name'] in TOOL_OWNERS for owner in row['owners']):
        return True
    # 路徑只提供待核對的線索，套件歸屬沿用候選清單中的 owners。
    return any(
        part.lower() in ROOTS
        or re.fullmatch(r'(?:setuptools|pip|pyinstaller(?:_hooks_contrib)?)-[^/]+\.dist-info', part, re.I)
        or part.lower().startswith(('pyi_rth_', 'pyimod', 'pyiboot01_'))
        for part in row['path'].split('/')
    )


def extract(raw, review, source_review):
    """先用基準審閱綁原檔與兩份完整清單，再節錄相關列。

    責任：raw 的 sha 必須等於 review 的 provenance_report_sha256；application_modules 另列出應用程式
    自身模組的來源雜湊，供稽核器與 X 的候選審閱對照。
    """
    if sha(raw) != review['provenance_report_sha256']:
        raise ValueError(E_PROVENANCE_SHA)
    report = json.loads(raw)
    if (report['profile'] != review['profile'] or report['profile'] != 'cpu'
            or report['source_commit'] != review['selection']['source_commit']
            or report['accepted'] is not True or report['inventory_reverified'] is not True
            or report['host_platform'] != 'win32'):
        raise ValueError(E_PROVENANCE_IDENTITY)
    inventory = report['candidate_inventory']
    archives = report['python_archives']
    modules = archives['pure_modules']
    library = archives['base_library']
    if sha(canonical(inventory)) != review['inventory_sha256']:
        raise ValueError(E_INVENTORY)
    if sha(canonical(modules)) != review['pure_modules_sha256']:
        raise ValueError(E_PURE)
    if library != review['classification_input']['report']['python_archives']['base_library']:
        raise ValueError(E_BASE_LIBRARY)
    return dict(
        schema_version=SCHEMA_VERSION,
        check=CHECK,
        source_commit=report['source_commit'],
        source_review=source_review,
        candidate_source=report['source_commit'],
        candidate_run=review['selection']['run_id'],
        candidate_sha256=review['candidate']['sha256'],
        provenance_sha256=review['provenance_report_sha256'],
        inventory_sha256=review['inventory_sha256'],
        pure_modules_sha256=review['pure_modules_sha256'],
        counts=dict(files=len(inventory['files']), pure_modules=len(modules), library_members=len(library['members'])),
        build_environment_packages=[dict(name=p['name'], version=p['version'])
                                    for p in report['packages'] if p['name'] in TOOL_OWNERS],
        physical_files=[{k: r[k] for k in ('path', 'bytes', 'sha256', 'role', 'owners')}
                        for r in inventory['files'] if file_in_scope(r)],
        pyz_sources=[r for r in modules if module_in_scope(r['name']) or r.get('distribution') in TOOL_OWNERS],
        base_library_members=[r for r in library['members']
                              if module_in_scope(r['name'].removesuffix('.pyc').replace('/', '.'))],
        application_modules=[dict(name=r['name'], source_sha256=r['source_sha256'], source_bytes=r['source_bytes'])
                             for r in modules if r.get('origin') == 'application'],
    )


def repo_notice_sources(report, inventory, license_root):
    """repo 授權目錄的複本需同時符合封存記錄及實體 bytes，才可補上來源 wheel。"""
    packages = {row['name']: row for row in inventory['packages'] if row['name'] in TOOL_OWNERS}
    bindings = []
    for row in report['physical_files']:
        prefix = next((p for p in REPO_COPIES if row['path'].startswith(p)), None)
        if prefix is None:
            continue
        key = row['path'].removeprefix(prefix)
        name = key.partition('/')[0]
        package = packages.get(name)
        if package is None or inventory['files'].get(key) != row['sha256']:
            raise ValueError('Fixed CPU notice has no matching wheel inventory entry: ' + key)
        data = (license_root/key).read_bytes()
        if (len(data), sha(data)) != (row['bytes'], row['sha256']):
            raise ValueError('Fixed CPU notice bytes differ from repository copy: ' + key)
        bindings.append(dict(path=row['path'], bytes=row['bytes'], sha256=row['sha256'],
                             source_path=key, distribution=name, version=package['version'],
                             wheel=package['wheel'], wheel_sha256=package['wheel_sha256']))
    return bindings


def annotation_lines(report):
    """canonical → gzip(mtime=0) → base64，切成每片 PART_SIZE 字元的 Checks 註解。

    每片宣告總片數、整體 sha256 與本片 chunk_sha256；還原時兩層雜湊都要吻合。
    不截斷、不分頁：若 GitHub 因註解上限丟棄部分則，還原會因缺片而拒絕，不會誤判完整。
    """
    raw = canonical(report)
    encoded = base64.b64encode(gzip.compress(raw, mtime=0)).decode('ascii')
    total = max(1, (len(encoded) + PART_SIZE - 1) // PART_SIZE)
    digest = sha(raw)
    lines = []
    for index in range(total):
        chunk = encoded[index * PART_SIZE:(index + 1) * PART_SIZE]
        part = dict(check=PART_CHECK, schema_version=SCHEMA_VERSION, sha256=digest, part=index + 1, parts=total,
                    encoding='gzip+base64', chunk_sha256=sha(chunk.encode('utf-8')), data=chunk)
        message = json.dumps(part, ensure_ascii=True, separators=(',', ':'))
        require(len(message.encode('ascii')) <= ANNOTATION_LIMIT, E_PART_SIZE)
        lines.append(ANNOTATION_MARKER + message)
    return lines


def restore_parts(text, source_review):
    """從註解文字（可含整份 CI 日誌）還原報告。

    只收取帶 ANNOTATION_MARKER 的行；每片的格式、總數、編號、單片雜湊、整體雜湊與綁定的基準審閱
    都必須吻合，任何一項不符即拒絕，不回傳部分內容。
    """
    parts = []
    for line in text.splitlines():
        at = line.find(ANNOTATION_MARKER)
        if at < 0:
            continue
        try:
            parts.append(json.loads(line[at + len(ANNOTATION_MARKER):]))
        except ValueError as error:
            raise ValueError(E_PARTS_FORMAT) from error
    require(parts, E_PARTS_COUNT)
    require(all(isinstance(p, dict) and set(p) == PART_KEYS for p in parts), E_PARTS_FORMAT)
    first = parts[0]
    require(all(p['check'] == PART_CHECK and p['schema_version'] == SCHEMA_VERSION
                and p['encoding'] == 'gzip+base64' and p['sha256'] == first['sha256'] and p['parts'] == first['parts']
                and type(p['part']) is int and type(p['parts']) is int and isinstance(p['data'], str)
                and isinstance(p['chunk_sha256'], str) for p in parts), E_PARTS_FORMAT)
    declared = first['parts']
    require(type(declared) is int and declared >= 1 and len(parts) == declared, E_PARTS_COUNT)
    require(sorted(p['part'] for p in parts) == list(range(1, declared + 1)), E_PARTS_COUNT)
    ordered = sorted(parts, key=lambda p: p['part'])
    for part in ordered:
        require(sha(part['data'].encode('utf-8')) == part['chunk_sha256'], E_PART_HASH)
    encoded = ''.join(p['data'] for p in ordered)
    require(len(encoded) <= MAX_REPORT * 2, E_PART_SIZE)
    try:
        compressed = base64.b64decode(encoded, validate=True)
        with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
            raw = stream.read(MAX_REPORT + 1)
    except (ValueError, OSError, EOFError, zlib.error) as error:
        raise ValueError(E_PART_HASH) from error
    require(len(raw) <= MAX_REPORT and sha(raw) == first['sha256'], E_REPORT_HASH)
    report = json.loads(raw)
    require(report.get('check') == CHECK and report.get('schema_version') == SCHEMA_VERSION
            and report.get('source_review') == source_review, E_SOURCE_REVIEW)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--provenance', type=Path, help='已下載的 cpu bundle-provenance.json（raw）')
    inputs.add_argument('--repo-copies', type=Path)
    inputs.add_argument('--restore-parts', type=Path, help='含 Checks 註解的文字檔，離線還原用')
    parser.add_argument('--basis', type=Path, default=BASIS, help='基準 cpu source-review；預設為 X')
    parser.add_argument('--output', type=Path, help='寫入新檔（不覆寫）')
    parser.add_argument('--annotate', action='store_true', help='以 ::notice 印出分片（需 --provenance）')
    args = parser.parse_args(argv)
    # 註解只來自原始 provenance；還原與 repo 副本模式都必須寫出檔案，避免結果只留在 CI 日誌。
    require(not args.annotate or args.provenance is not None, E_OUTPUT_MODE)
    require(args.output is not None or args.annotate, E_OUTPUT_MODE)
    if args.restore_parts is not None:
        _, source_review = load_basis(args.basis)
        report = restore_parts(read_bounded(args.restore_parts, MAX_PARTS_TEXT).decode('utf-8'), source_review)
    elif args.provenance is not None:
        review, source_review = load_basis(args.basis)
        report = extract(read_bounded(args.provenance, MAX_PROVENANCE), review, source_review)
    else:
        original = json.loads(args.repo_copies.read_bytes())
        # 原始稽核必須是本基準綁定的 schema 2 輸出；輸出沿用其 source_commit 與 source_review，供 review-derived 規則驗證。
        _, source_review = load_basis(args.basis)
        require(original.get('schema_version') == SCHEMA_VERSION and original.get('check') == CHECK
                and original.get('source_review') == source_review, E_SOURCE_REVIEW)
        inventory = LICENSE_INVENTORY.read_bytes()
        report = dict(source_commit=original['source_commit'], source_review=source_review,
                      candidate_source=original['candidate_source'],
                      original_audit_sha256=sha(canonical(original)), inventory_sha256=sha(inventory),
                      files=repo_notice_sources(original, json.loads(inventory), LICENSE_INVENTORY.parent))
    if args.output is not None:
        with args.output.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    if args.annotate:
        for line in annotation_lines(report):
            print(line)
    return 0


if __name__ == '__main__':
    try:
        main()
    except (KeyError, OSError, ValueError) as error:
        # 使用 CI 註記保留錯誤類型，報告下載站及實際內容不進入訊息。
        message = str(error).replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
        print(f'::error title=CPU build tool audit::{type(error).__name__}: {message}')
        raise SystemExit(1) from error
