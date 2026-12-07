"""把候選報告中「來源未對照」的檔案依可重驗的證據分類；不判定授權、不改報告旗標。

責任與限制：
- 輸入是已保存的 CI artifact ZIP（內含 bundle-provenance.json）與同一 source commit 的 Git 樹。
  只讀取兩者，不需要 Windows、也不重新建置；輸出另存新檔，不覆寫原報告。
- 每個檔案只接受下列證據，依強度由上而下取第一個成立者：
  1. 位元組與 source commit 的某個 Git blob 相同（列出 repo 路徑）；零位元組檔案另列，不當來源證據。
  2. 位元組與同一次 CI artifact 的成員相同。
  3. SHA-256 與 repo 內固定模型清單相同。
  4. SHA-256 與同次 CI 的 native payload 清單相同（專案由固定原始碼建置的原生檔）。
  5. 報告的 Analysis 原生來源標記（來源檔與收集後雜湊相同）：建置用 CPython 或系統路徑。
  6. 安裝工具在安裝時產生的 dist-info/RECORD（由目錄名對回報告的套件表）。
  7. 專案建置腳本產生的 manifest 等（依固定路徑表；內容每次建置不同，無法逐位元對照）。
- 名稱推測不當作已確認擁有者：系統路徑來的 DLL 即使檔名像 Microsoft／OpenSSL，
  也只列為 candidate，註明需在 Windows 上驗簽章／版本資源。
- 新 CPU 分類先核對受管模型路徑與固定指紋。未知 ONNX 不藉由一般 repo／報告雜湊而取得確認。
- status 的意思：confirmed＝來源由雜湊或同次建置清單證明；origin-known＝知道從哪個安裝位置
  收集，但上游版本／再散布條款尚未逐檔核對；candidate＝僅名稱與收集位置；gap＝沒有證據。
  任何 status 都不代表再散布已核准。
"""
import argparse
import collections
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath

from cpython_components import numeric_version
from fetch_ppocrv6_models import ONNX_NAME, YML_NAME
from prepare_worker_assets import OCR_LICENSE, OCR_NOTE, OCR_PIN, OCR_TARGETS

UNRESOLVED = 'source-owner-unresolved'
MODEL_MANIFEST = 'src/desktop_app/data/ocr-four-languages.json'
NATIVE_PAYLOADS = ('acceptance/native-payload.json',)
CPU_MODEL_PREFIX = '_internal/worker-assets/'
V4_REC = '_internal/rapidocr_onnxruntime/models/ch_PP-OCRv4_rec_infer.onnx'
LEGACY_OCR_EVIDENCE = 'docs/development-records/runs/b3b-ppocr-model-review-2026-11-20/current-models.json'
# 固定已審閱的來源文件，拒絕候選自行改一份 pin 再用它替換模型或授權附件。
CPU_OCR_PIN_SHA256 = '0e42d4a71702350eda3ce916bdb438112c13113a70ea6419f6b1668692d31f48'
LEGACY_OCR_EVIDENCE_SHA256 = '14c6026dcd2ac9185e68dbb9363f61e1b5fa0ea3e96a539082028b43feeaaaa1'
CPU_CLASSIFICATION_VERSION = 2
# 專案建置腳本的固定輸出路徑（去掉 _internal/ 前綴後比對）→ 產生它的腳本。
GENERATED = {
    'desktop_app/data/licenses/bootloader/manifest.json': 'scripts/build_provenance.py',
    'desktop_app/data/licenses/installed/manifest.json': 'scripts/prepare_base_assets.py',
    'desktop_app/data/licenses/native/manifest.json': 'scripts/prepare_base_assets.py',
    'desktop_app/data/licenses/native/python-modules.json': 'scripts/python_archive_inventory.py',
    'desktop_app/data/native/source.json': 'scripts/prepare_bundled_ocr.py',
    'desktop_app/data/native/manifest.json': 'scripts/prepare_bundled_ocr.py',
    'desktop_app/data/third-party.md': 'scripts/prepare_base_assets.py',
    'desktop_app/data/build-profile.json': 'scripts/prepare_base_assets.py',
    'worker-assets/bootloader/manifest.json': 'scripts/build_provenance.py',
    'worker-assets/installed-manifest.json': 'scripts/prepare_worker_assets.py',
    'worker-assets/native/manifest.json': 'scripts/prepare_worker_assets.py',
    'worker-assets/native/python-modules.json': 'scripts/python_archive_inventory.py',
    'desktop_app/data/licenses/qt-sources.json': 'scripts/qt_sources.py',
    'desktop_app/data/licenses/native/cpython-components.json': 'scripts/cpython_components.py',
    'worker-assets/native/cpython-components.json': 'scripts/cpython_components.py',
}
PYTHON_LICENSE = ('desktop_app/data/licenses/python-runtime/LICENSE.txt', 'worker-assets/python-runtime/LICENSE.txt')
# 僅用來替 system-native 檔案標示「候選」發行者，不構成已確認擁有者。
NAME_CANDIDATES = (
    (re.compile(r'^(api-ms-win-.*|ucrtbase|msvcp140.*|vcruntime140.*|concrt140|vccorlib140)\.dll$', re.I),
     'Microsoft Universal CRT／Visual C++ runtime'),
    (re.compile(r'^lib(crypto|ssl)-3(-x64)?\.dll$', re.I), 'OpenSSL 3'),
)


def canonical(name):
    return re.sub('[-_.]+', '-', name).lower()


def git_blob_index(repo, commit):
    """回傳 {sha256: [repo 路徑…]}；以 cat-file --batch 讀 blob，不 checkout、不改工作區。"""
    listing = subprocess.run(['git', '-C', str(repo), 'ls-tree', '-r', '-z', commit],
                             capture_output=True, check=True).stdout
    entries = []
    for line in listing.split(b'\0'):
        if line:
            meta, path = line.split(b'\t', 1)
            mode, kind, oid = meta.split()
            if kind == b'blob':
                entries.append((oid, path.decode('utf-8', 'surrogateescape')))
    index = collections.defaultdict(list)
    process = subprocess.Popen(['git', '-C', str(repo), 'cat-file', '--batch'],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        for oid, path in entries:
            process.stdin.write(oid + b'\n')
            process.stdin.flush()
            header = process.stdout.readline().split()
            if len(header) != 3 or header[1] != b'blob':
                raise ValueError('Unexpected git object for ' + path)
            data = process.stdout.read(int(header[2]))
            process.stdout.read(1)
            index[hashlib.sha256(data).hexdigest()].append(path)
    finally:
        process.stdin.close()
        process.stdout.close()
        process.wait()
    return index


def git_file(repo, commit, path):
    return subprocess.run(['git', '-C', str(repo), 'show', f'{commit}:{path}'],
                          capture_output=True, check=True).stdout


def tesseract_models(repo, commit):
    manifest = json.loads(git_file(repo, commit, MODEL_MANIFEST))
    return {digest: name for name, digest in manifest['files'].items()}


def fixed_ocr_source(repo, commit, path, expected_sha256):
    """讀候選提交的原始位元組。即使 JSON 仍合法，與已審閱的指紋不同也拒絕。"""
    try:
        raw = git_file(repo, commit, path)
    except subprocess.CalledProcessError as error:
        raise ValueError('Missing fixed OCR pin or source evidence: ' + path) from error
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError('Fixed OCR pin or source evidence SHA-256 mismatch: ' + path)
    return json.loads(raw)


def cpu_ocr_evidence(report, repo, commit):
    """核對 CPU 模型、字表與來源附件，保留足供重放的欄位，不核准再散布。"""
    if report['profile'] != 'cpu' or report['source_commit'] != commit:
        raise ValueError('CPU OCR evidence must match the selected CPU source')
    pin = fixed_ocr_source(repo, commit, OCR_PIN, CPU_OCR_PIN_SHA256)
    legacy = fixed_ocr_source(repo, commit, LEGACY_OCR_EVIDENCE, LEGACY_OCR_EVIDENCE_SHA256)
    files = report['candidate_inventory']['files']
    paths = {row['path']: row for row in files}
    if len({path.casefold() for path in paths}) != len(files):
        raise ValueError('Duplicate CPU inventory paths')

    expected = {}

    def register(path, ref, data, category, evidence, note, *, required=True):
        expected[path] = (data, category, evidence, note)
        item = paths.get(path)
        if item is None and required:
            raise ValueError(f'Missing CPU OCR file ({ref}): {path}')
        if item is not None and (item['bytes'], item['sha256']) != (data['bytes'], data['sha256']):
            raise ValueError('CPU OCR size or SHA-256 mismatch: ' + path)

    legal_refs = [OCR_NOTE, OCR_LICENSE]
    register(CPU_MODEL_PREFIX + OCR_TARGETS['onnx'], ONNX_NAME, pin['files'][ONNX_NAME], 'pinned-model',
             [OCR_PIN + '#files/' + ONNX_NAME, *legal_refs],
             '與固定官方 ONNX 位元組相同。模型卡 Apache-2.0 僅作揭露依據，逐檔與轉檔授權仍待確認。')
    register(CPU_MODEL_PREFIX + OCR_TARGETS['keys'], 'keys', pin['keys'], 'pinned-model-derived-keys',
             [OCR_PIN + '#keys', OCR_PIN + '#files/' + YML_NAME, *legal_refs],
             '字表與固定衍生指紋相同。YML 是建置輸入，字表的個別授權範圍仍待確認。')
    for name, source in (('note', OCR_NOTE), ('license', OCR_LICENSE)):
        raw = git_file(repo, commit, source)
        if (len(raw), hashlib.sha256(raw).hexdigest()) != (pin[name]['bytes'], pin[name]['sha256']):
            raise ValueError('CPU OCR repository notice SHA-256 or size mismatch: ' + source)
        register(CPU_MODEL_PREFIX + OCR_TARGETS[name], PurePosixPath(source).name, pin[name], 'repo-blob',
                 [source], '與固定的揭露附件位元組相同。')

    # 此分類版本固定 v4 與 v6 並存。B3-6d 移除 v4 時須另定新規則，舊版重放沿用本清單。
    wheel_models = {row['candidate_path']: row for row in legacy['members']
                    if row['candidate_path'].endswith('.onnx')}
    register(V4_REC, 'v4_rec', wheel_models[V4_REC], 'rapidocr-wheel-model',
             [LEGACY_OCR_EVIDENCE + '#members'], '與 RapidOCR 1.4.4 wheel 的 v4 識別模型證據相同。')
    for path, data in wheel_models.items():
        if path != V4_REC:
            register(path, 'RapidOCR', data, 'rapidocr-wheel-model', [LEGACY_OCR_EVIDENCE + '#members'],
                     '與 RapidOCR 1.4.4 wheel 模型證據相同。', required=False)

    known_model_hashes = {item[0]['sha256'] for path, item in expected.items() if path.endswith('.onnx')}
    known_model_hashes.add(pin['keys']['sha256'])
    rows = []
    for path, item in sorted(paths.items()):
        if PurePosixPath(path).name.casefold() == YML_NAME:
            raise ValueError('Unexpected CPU ZIP member: ' + path)
        if path in expected:
            _, category, evidence, note = expected[path]
            status = 'confirmed'
        elif item['sha256'] in known_model_hashes:
            raise ValueError('Unexpected ONNX or keys path: ' + path)
        elif path.casefold().endswith('.onnx'):
            category, status, evidence, note = 'unknown', 'gap', [], '未在 CPU 固定模型路徑清單中。'
        else:
            continue
        rows.append(dict(path=path, bytes=item['bytes'], sha256=item['sha256'], category=category,
                         status=status, evidence=evidence, note=note))
    return dict(pin_sha256=CPU_OCR_PIN_SHA256, revision=pin['source']['revision'],
                build_input=dict(name=YML_NAME, **pin['files'][YML_NAME]), files=rows)


def inner(path):
    """bundle 內路徑去掉 PyInstaller 的 _internal/ 前綴，與 Analysis 清單同一命名。"""
    return path[len('_internal/'):] if path.startswith('_internal/') else path


def closest(path, candidates):
    """同雜湊的多個 repo 路徑中，優先列出結尾路徑段最相近、且不在歷史證據目錄下的來源。"""
    target = PurePosixPath(path).parts[::-1]
    def shared(candidate):
        parts = PurePosixPath(candidate).parts[::-1]
        return next((index for index, (a, b) in enumerate(zip(target, parts)) if a != b), min(len(target), len(parts)))
    return sorted(candidates, key=lambda candidate: (-shared(candidate), candidate.startswith('docs/'), candidate))


def enumerated_archive(report, path):
    """報告列有該封存的路徑，且 members 是非空清單，才算成員已列舉。"""
    library = (report.get('python_archives') or {}).get('base_library') or {}
    return library.get('path') == path and isinstance(library.get('members'), list) and bool(library['members'])


def component_evidence(report, source, digest):
    """只採同份報告內可對到原生檔、載入指紋與隨包原文的 A5 證據；不猜同名元件。"""
    components = report.get('cpython_components') or {}
    if (components.get('applicable') is not True
            or source['source_sha256'] != source['bundled_sha256'] or source['bundled_sha256'] != digest):
        return None
    record = next((r for r in components.get('files', []) if r['file'] == source['file']), None)
    if not record or record.get('source_sha256') != source['source_sha256']:
        return None
    notice = next((r for r in components.get('notices', []) if r['component'] == record['component']), None)
    if not notice or notice['path'] != record.get('notice'):
        return None
    prefix = ('_internal/desktop_app/data/licenses/native/' if report['profile'] == 'base'
              else '_internal/worker-assets/native/')
    path = prefix+notice['path']
    original = next((r for r in report['candidate_inventory']['files'] if r['path'] == path), None)
    if (not original or original['sha256'] != notice['sha256'] or original['bytes'] != notice['bytes']
            or path not in source.get('component_notice_paths', [])):
        return None
    if record['component'] == 'libffi':
        if record.get('observed_version') is not None or record.get('version_status') != 'build-declaration-only':
            return None
        return dict(category='cpython-component-evidence', status='origin-known',
                    evidence=['cpython_components:'+record['file'], path],
                    note='CPython 隨附元件有固定建置宣告與對應原文；libffi 沒有獨立 runtime 版本認證')
    if (record.get('component') not in ('openssl', 'sqlite')
            or record.get('version_status') != 'matched-runtime-probe'
            or record.get('loaded_source_matched') is not True
            or record.get('loaded_source_sha256') != source['source_sha256']
            or not record.get('observed_version') or 'probe_error' in components):
        return None
    try:
        if numeric_version(record['observed_version']) != numeric_version(record.get('declared_version')):
            return None
    except ValueError:
        return None
    return dict(category='cpython-component-evidence', status='confirmed',
                evidence=['cpython_components:'+record['file'], path],
                note='同次建置的元件觀測與來源 hash 匹配，隨包原文 hash 可對照；不等於再散布核准')


def signed_vc_source(source, digest):
    """官方 Redist 路徑、原位元組、版本與 Microsoft 有效簽章必須一起成立；名稱不夠。"""
    directory = source.get('source_directory', '').replace('\\', '/').lower()
    return (source['source_sha256'] == source['bundled_sha256'] == digest
            and source.get('signature_status') == 'Valid'
            and source.get('company') == 'Microsoft Corporation'
            and 'O=Microsoft Corporation' in source.get('signer', '')
            and bool(source.get('file_version'))
            and re.search(r'/vc/redist/msvc/[^/]+/x64/microsoft\.vc\d+\.crt$', directory))


def classify(report, blobs, members, models, payload, *, cpu_ocr=None):
    """回傳逐檔分類列。report 為 bundle-provenance.json 內容；其餘為各證據索引。"""
    native = {item['file']: item for item in report['native_files']}
    packages = {canonical(item['name']): item['version'] for item in report['packages']}
    python = report.get('python_version')
    cpu_rows = {} if cpu_ocr is None else {row['path']: row for row in cpu_ocr['files']}
    rows = []
    for item in report['candidate_inventory']['files']:
        if UNRESOLVED not in (item.get('review_reasons') or []):
            continue
        path, digest, name = item['path'], item['sha256'], PurePosixPath(item['path']).name
        relative, source = inner(path), native.get(inner(path))
        row = dict(path=path, bytes=item['bytes'], sha256=digest, role=item['role'])
        if path in cpu_rows:
            row.update(cpu_rows[path])
        elif item['bytes'] == 0:
            # 空檔的雜湊與任何空檔相同，不能當成來源證據；單獨列出、不指向特定 repo 路徑。
            row.update(category='empty-file', status='confirmed', evidence=[],
                       note='零位元組檔案，沒有可授權的內容；不以雜湊相同推定來源')
        elif digest in blobs:
            row.update(category='repo-blob', status='confirmed', evidence=closest(path, blobs[digest])[:5],
                       note='與 source commit 的 repo 檔案位元組相同')
        elif digest in members:
            row.update(category='ci-artifact-member', status='confirmed', evidence=[members[digest]],
                       note='與同次 CI artifact 成員位元組相同（當次建置產生）')
        elif digest in models:
            row.update(category='pinned-model', status='confirmed', evidence=[MODEL_MANIFEST + '#' + models[digest]],
                       note='與固定模型清單的 SHA-256 相同')
        elif digest in payload:
            row.update(category='project-native-payload', status='confirmed', evidence=[payload[digest]],
                       note='與同次 CI 的 native payload 清單相同；由固定原始碼在 CI 建置')
        elif source and source['origin'] == 'python-runtime':
            unchanged = source['source_sha256'] == source['bundled_sha256'] == digest
            evidence = component_evidence(report, source, digest)
            row.update(category='cpython-runtime', status='origin-known' if unchanged else 'gap',
                       evidence=['native_files:' + source['file']],
                       note='自建置用 CPython 安裝目錄收集，來源與收集後雜湊相同；'
                            '其中可能含 CPython 隨附的第三方元件；版本／簽章與條款依該列證據個別審閱')
            if evidence:
                row.update(evidence)
        elif source and source['origin'] == 'system-native' and signed_vc_source(source, digest):
            row.update(category='microsoft-vc-redist', status='origin-known',
                       evidence=['native_files:'+source['file']],
                       note='來源為 Visual Studio 官方 Redist 路徑，來源 hash 未改、Microsoft 簽章有效且有版本；逐檔再散布條款仍待審')
        elif source and source['origin'] == 'system-native':
            candidate = next((label for pattern, label in NAME_CANDIDATES if pattern.match(name)), None)
            row.update(category='system-native', status='candidate' if candidate else 'gap',
                       evidence=['native_files:' + source['file']],
                       note=('自建置機系統路徑收集；檔名推測為 ' + candidate + '，簽章／版本資源未驗') if candidate
                       else '自建置機系統路徑收集，發行者未知')
        elif name == 'RECORD' and PurePosixPath(path).parent.name.endswith('.dist-info'):
            folder = PurePosixPath(path).parent.name[:-len('.dist-info')]
            package, _, version = folder.rpartition('-')
            known = packages.get(canonical(package)) == version
            row.update(category='installer-generated-record', status='confirmed' if known else 'gap',
                       evidence=[f'packages:{canonical(package)}=={version}'] if known else [],
                       note='安裝工具於安裝時產生的檔案清單，RECORD 不記錄自身雜湊；套件版號與報告套件表相符'
                       if known else 'dist-info 目錄無法對回報告套件表')
        elif relative in GENERATED:
            row.update(category='project-generated', status='origin-known', evidence=[GENERATED[relative]],
                       note='專案建置腳本的固定輸出路徑；內容隨建置產生，未逐位元對照')
        elif relative in PYTHON_LICENSE:
            row.update(category='cpython-license-text', status='origin-known',
                       evidence=['scripts/prepare_base_assets.py', 'scripts/prepare_worker_assets.py'],
                       note='建置用 CPython 的 LICENSE.txt 複本' + (f'（建置 Python {python}）' if python else '')
                            + '；尚未與 python.org 同版原文獨立比對')
        elif item['role'] == 'archive' and enumerated_archive(report, path):
            row.update(category='archive-members-enumerated', status='origin-known',
                       evidence=['python_archives:base_library'],
                       note='封存成員已逐項列於報告的 python_archives（名稱、大小、CRC）；'
                            '成員的上游來源與條款尚未逐檔核對')
        elif item['role'] == 'archive':
            row.update(category='archive-members-not-enumerated', status='gap', evidence=[],
                       note='PyInstaller 產生的 Python 標準庫封存，成員未展開；需另做成員層級 SBOM')
        else:
            row.update(category='unknown', status='gap', evidence=[], note='沒有可用證據')
        rows.append(row)
    return rows


def load(archive_path, repo):
    """讀 artifact 與 Git，組成 classify() 需要的索引。"""
    with zipfile.ZipFile(archive_path) as archive:
        raw = archive.read('bundle-provenance.json')
        report = json.loads(raw)
        members, payload = {}, {}
        for name in archive.namelist():
            if name.endswith('/') or name == 'bundle-provenance.json':
                continue
            body = archive.read(name)
            members.setdefault(hashlib.sha256(body).hexdigest(), name)
            if name in NATIVE_PAYLOADS:
                for file, entry in json.loads(body).get('files', {}).items():
                    payload[entry['sha256']] = f'{name}#{file}'
            if name.endswith('acceptance/build-profile.json') and 'python_version' not in report:
                report['python_version'] = json.loads(body).get('python')
    commit = report['source_commit']
    blobs = git_blob_index(repo, commit)
    # 無 v6 的舊 artifact 仍可直接分類。若來源已有 pin 或清單出現 v6 路徑，必須走新核對。
    cpu_ocr = None
    if report['profile'] == 'cpu' and (
            any(OCR_PIN in names for names in blobs.values())
            or any(row['path'].casefold().startswith(CPU_MODEL_PREFIX + 'models/')
                   for row in report['candidate_inventory']['files'])):
        cpu_ocr = cpu_ocr_evidence(report, repo, commit)
    return raw, report, blobs, members, tesseract_models(repo, commit), payload, cpu_ocr


def summarize(profile, archive_path, raw, report, rows):
    declared = report['candidate_inventory']['summary']['unresolved_files']
    by_category, by_status = collections.Counter(), collections.Counter()
    for row in rows:
        by_category[row['category']] += 1
        by_status[row['status']] += 1
    return dict(
        check='unresolved-source-classification', schema_version=1, profile=profile,
        source_commit=report['source_commit'], source_version=report['source_version'],
        archive=Path(archive_path).name, archive_sha256=hashlib.sha256(Path(archive_path).read_bytes()).hexdigest(),
        report_sha256=hashlib.sha256(raw).hexdigest(),
        unresolved_declared=declared, classified=len(rows),
        # 分類數必須等於報告自述的未對照數；不符即不接受，避免遺漏或重複。
        accepted=len(rows) == declared,
        by_status=dict(sorted(by_status.items())), by_category=dict(sorted(by_category.items())),
        remaining_gap_or_candidate=by_status['gap'] + by_status['candidate'],
        runtime_sbom_complete=False, redistribution_approved=False, release_ready=False,
        files=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--profile', required=True, choices=('base', 'cpu'))
    parser.add_argument('--archive', required=True, type=Path, help='保存的 CI artifact ZIP')
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', required=True, type=Path, help='新的 JSON 輸出；已存在則拒絕')
    arguments = parser.parse_args()
    if arguments.output.exists():
        parser.error('Output already exists; classification evidence is never overwritten')
    raw, report, blobs, members, models, payload, cpu_ocr = load(arguments.archive, arguments.repo)
    if report['profile'] != arguments.profile:
        parser.error('Report profile does not match --profile')
    result = summarize(arguments.profile, arguments.archive, raw, report,
                       classify(report, blobs, members, models, payload, cpu_ocr=cpu_ocr))
    if cpu_ocr is not None:
        result.update(classification_version=CPU_CLASSIFICATION_VERSION, cpu_ocr=cpu_ocr)
    arguments.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('profile', 'accepted', 'unresolved_declared', 'classified',
                                                    'by_status', 'by_category')}, ensure_ascii=False))
    return 0 if result['accepted'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
