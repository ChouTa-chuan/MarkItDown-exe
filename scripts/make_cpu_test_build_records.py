"""CPU 元件測試通道的建置紀錄產生與核對（B3-7b2-2）。

責任（由 windows-cpu-test-catalog.yml 的 build_and_verify 呼叫）：
- `build`：讀取 packager 產生的描述（component.json）與 ZIP，核對描述與實際 ZIP 的 SHA-256、長度、逐檔清單與範本識別，寫出 build-record.json。
- `verify`：不讀描述，只重新開 ZIP 讀取成員，獨立算出 SHA-256、長度與逐檔清單，寫出 verify-record.json。
- `compare`：兩份紀錄的綁定欄位必須逐字相同（與簽署腳本的 BINDING_KEYS 一致）。
- `check-artifact`：上傳前與下載後檢查目錄只含白名單內的 JSON，且大小有上限、可解析。
- `scan-text`：掃描輸出目錄，確認沒有私鑰標記。只回報檔名，不回報內容。
- `worker-scan`：CPU worker 凍結目錄不得含測試通道的政策模組或公鑰形式（沿用 check_test_channel_isolation 的掃描）。

設計原因與限制：
- 只用標準函式庫。簽署腳本與本檔的路徑規則、紀錄欄位與常數相同；測試會逐項核對，避免兩邊漂移。
- 總解包量超過範本 `resources.disk_mib`（2048 MiB）即提早失敗，不等到簽署步驟才被拒絕。
- 紀錄只含路徑、大小、雜湊與 run 元資料，不含 ZIP 位元組、私鑰或模型。
- 所有寫入採獨占建立（'x'），既有檔案不覆寫。錯誤訊息只用固定中文字串，不印 traceback 與輸入內容。
- `build` 只能在 CI 的 Windows 建置後執行；本檔本身不檢查平台，平台與架構由範本決定。
- 不替代簽署腳本的檢查：簽署仍會再次核對紀錄、範本、版次與 GitHub 元資料。
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile
import zlib

SCHEMA_VERSION = 1
COMPONENT_ID = 'onnx-cpu-ocr'
PACKAGE_FILE_NAME = 'onnx-cpu-ocr-development.zip'
PRODUCER_BUILD = 'build_and_verify'
PRODUCER_VERIFY = 'verify_zip_independent'
MAX_TEMPLATE_BYTES = 64 * 1024
MAX_DESCRIPTOR_BYTES = 4 * 1024 * 1024
MAX_RECORD_BYTES = 1024 * 1024
MAX_ARTIFACT_BYTES = 1024 * 1024
MAX_SCAN_BYTES = 64 * 1024 * 1024
MAX_FILES = 4096
MAX_PATH_CHARS = 240
CHUNK = 64 * 1024
MIB = 1024 * 1024
# 與 scripts/sign_cpu_test_catalog.py 的 RECORD_KEYS／BINDING_KEYS 相同；tests 會核對。
RECORD_KEYS = frozenset({
    'schema_version', 'record', 'producer', 'run_id', 'run_attempt', 'commit', 'template_sha256',
    'component_id', 'version', 'platform', 'architecture', 'package', 'files'})
BINDING_KEYS = ('run_id', 'run_attempt', 'commit', 'template_sha256', 'component_id', 'version',
                'platform', 'architecture', 'package', 'files')
# 與簽署腳本的 _safe_path 相同的保留名稱規則。
RESERVED_NAMES = re.compile(r'(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])', re.I)
RUN_ID_PATTERN = re.compile(r'[1-9][0-9]{0,17}')
PRIVATE_KEY_MARKER = b'PRIVATE KEY'
WORKER_REPORT_CHECK = 'cpu-worker-test-channel-isolation'
# 各 workflow 步驟允許的產物名稱；測試會核對 workflow 的 upload 路徑與這些常數一致。
BUILD_ARTIFACT_FILES = frozenset({
    'build-record.json', 'verify-record.json', 'isolation-report.json',
    'worker-isolation-report.json', 'rehearsal-report.json', 'cpu-test-acceptance-report.json'})
SIGN_ARTIFACT_FILES = frozenset({'cpu-test-catalog.json', 'sign-summary.json'})


class RecordError(Exception):
    """紀錄或產物被拒絕。訊息只能是固定的中文說明，不得包含 ZIP 內容、路徑以外的輸入或金鑰。"""


def _reject_constant(_name):
    raise RecordError('JSON 含 NaN 或 Infinity。')


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise RecordError('JSON 含重複欄位。')
        result[key] = value
    return result


def parse_json(raw, label):
    """解析已讀入的位元組；編碼或語法錯誤只回報固定訊息。"""
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError):
        raise RecordError(f'{label}不是有效的 UTF-8 JSON。') from None


def read_limited(path, limit, label):
    """讀取一般檔案，拒絕符號連結與超過上限的檔案。"""
    if path.is_symlink() or not path.is_file():
        raise RecordError(f'{label}不存在或不是一般檔案。')
    size = path.stat().st_size
    if not 0 < size <= limit:
        raise RecordError(f'{label}大小超出限制。')
    return path.read_bytes()


def file_digest(path):
    """串流計算檔案的 SHA-256 與位元組長度，不把整份 ZIP 放進記憶體。"""
    digest = hashlib.sha256()
    size = 0
    with path.open('rb') as source:
        while block := source.read(CHUNK):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def load_template(path):
    """讀取範本的識別與容量欄位，回傳紀錄要用的值與整檔 SHA-256。

    整檔雜湊由簽署腳本固定核對；這裡只需要同一份位元組的雜湊，讓紀錄與範本綁定。
    """
    raw = read_limited(path, MAX_TEMPLATE_BYTES, '範本')
    template = parse_json(raw, '範本')
    if not isinstance(template, dict):
        raise RecordError('範本格式無效。')
    try:
        component_id = template['component_id']
        version = template['version']
        platforms = template['platforms']
        architectures = template['architectures']
        disk_mib = template['resources']['disk_mib']
    except (KeyError, TypeError):
        raise RecordError('範本缺少識別或資源欄位。') from None
    if (component_id != COMPONENT_ID or not isinstance(version, str) or platforms != ['windows']
            or architectures != ['x86_64'] or type(disk_mib) is not int or disk_mib < 1):
        raise RecordError('範本的識別、平台、架構或磁碟上限不符合本通道。')
    return dict(sha256=hashlib.sha256(raw).hexdigest(), component_id=component_id, version=version,
                platform='windows', architecture='x86_64', disk_mib=disk_mib)


def check_member_path(value):
    """與簽署腳本的 _safe_path 相同：相對路徑、無 Windows 不安全字元與保留名稱。"""
    if (not isinstance(value, str) or not 0 < len(value) <= MAX_PATH_CHARS or '\\' in value or ':' in value
            or value.startswith('/') or any(ord(char) < 32 for char in value)):
        raise RecordError('ZIP 含不安全的檔案路徑。')
    for part in value.split('/'):
        if (part in ('', '.', '..') or part.endswith(('.', ' ')) or any(char in part for char in '<>"|?*')
                or RESERVED_NAMES.fullmatch(part.split('.')[0])):
            raise RecordError('ZIP 含不安全的檔案路徑。')


def read_package(zip_path, disk_mib):
    """獨立讀取 ZIP：整檔雜湊與長度，以及逐一解壓成員算出的大小與雜湊。

    任何規則不符即拒絕：目錄成員、加密成員、重複（大小寫摺疊後）、不安全路徑、缺 NOTICE.txt、
    成員數超過上限、CRC 或解壓失敗，以及解包總量超過範本上限（提早失敗）。
    """
    if zip_path.is_symlink() or not zip_path.is_file():
        raise RecordError('ZIP 不存在或不是一般檔案。')
    if zip_path.name != PACKAGE_FILE_NAME:
        raise RecordError('ZIP 檔名與本通道的固定名稱不符。')
    package_sha, package_bytes = file_digest(zip_path)
    limit = disk_mib * MIB
    try:
        archive = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError):
        raise RecordError('ZIP 無法開啟。') from None
    members = []
    seen = set()
    total = 0
    with archive:
        infos = archive.infolist()
        if not 0 < len(infos) <= MAX_FILES:
            raise RecordError('ZIP 成員數量超出範圍。')
        for info in infos:
            name = info.filename
            if info.is_dir() or info.flag_bits & 0x1:
                raise RecordError('ZIP 含目錄或加密成員。')
            check_member_path(name)
            folded = name.casefold()
            if folded in seen:
                raise RecordError('ZIP 成員路徑重複。')
            seen.add(folded)
            digest = hashlib.sha256()
            size = 0
            try:
                with archive.open(info) as source:
                    while block := source.read(CHUNK):
                        # 解壓中途就檢查總量，避免單一成員把磁碟撐爆後才發現超限。
                        if total + size + len(block) > limit:
                            raise RecordError(f'解包總量超過範本 disk_mib（{disk_mib} MiB），提早失敗。')
                        digest.update(block)
                        size += len(block)
            except RecordError:
                raise
            except (zipfile.BadZipFile, zlib.error, NotImplementedError, OSError):
                raise RecordError('ZIP 成員無法解壓或 CRC 不符。') from None
            if size != info.file_size:
                raise RecordError('ZIP 目錄宣告的大小與實際解壓結果不符。')
            total += size
            members.append(dict(path=name, size=size, sha256=digest.hexdigest()))
    members.sort(key=lambda item: item['path'])
    if not any(item['path'] == 'NOTICE.txt' and item['size'] > 0 for item in members):
        raise RecordError('ZIP 缺少可驗證的授權檔案 NOTICE.txt。')
    package = dict(file_name=PACKAGE_FILE_NAME, sha256=package_sha, bytes=package_bytes)
    return package, members


def check_run(run_id, run_attempt, commit):
    """run 元資料的格式檢查；attempt 必須為 1，失敗後應開新 run（與簽署腳本一致）。"""
    if not isinstance(run_id, str) or not RUN_ID_PATTERN.fullmatch(run_id):
        raise RecordError('run_id 須為正整數字串。')
    if run_attempt != '1':
        raise RecordError('run_attempt 必須等於 1；失敗後請開新 run。')
    if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise RecordError('commit 須為 40 位小寫十六進位。')
    return dict(run_id=run_id, run_attempt=run_attempt, commit=commit)


def make_record(kind, producer, template, run, package, files):
    """組出一份紀錄；欄位與順序固定，與簽署腳本的 validate_record 相容。"""
    return dict(schema_version=SCHEMA_VERSION, record=kind, producer=producer, run_id=run['run_id'],
                run_attempt=run['run_attempt'], commit=run['commit'], template_sha256=template['sha256'],
                component_id=template['component_id'], version=template['version'],
                platform=template['platform'], architecture=template['architecture'],
                package=package, files=files)


def check_descriptor(descriptor, template):
    """packager 描述的識別欄位必須與範本一致；不一致代表打包內容與已審閱範本不同。"""
    if not isinstance(descriptor, dict):
        raise RecordError('封裝描述格式無效。')
    if (descriptor.get('component_id') != template['component_id'] or descriptor.get('version') != template['version']
            or descriptor.get('platforms') != [template['platform']]
            or descriptor.get('architectures') != [template['architecture']]):
        raise RecordError('封裝描述的元件識別、版本、平台或架構與範本不符。')


def _normalized_files(items, label):
    """把描述或 ZIP 的逐檔清單轉成可比較的 (path, size, sha256) 集合，欄位不符即拒絕。"""
    if not isinstance(items, list):
        raise RecordError(f'{label}的逐檔清單格式無效。')
    result = set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {'path', 'size', 'sha256'}:
            raise RecordError(f'{label}的逐檔項目欄位無效。')
        result.add((item['path'], item['size'], item['sha256']))
    return result


def check_descriptor_against_zip(descriptor, package, members):
    """描述宣告的雜湊、長度與逐檔清單必須等於本次 ZIP 的實際內容。"""
    if (descriptor.get('package_sha256') != package['sha256'] or descriptor.get('download_bytes') != package['bytes']):
        raise RecordError('封裝描述的 ZIP 雜湊或長度與實際 ZIP 不符。')
    unpacked = sum(item['size'] for item in members)
    if descriptor.get('unpacked_bytes') != unpacked:
        raise RecordError('封裝描述的解包大小與實際成員總和不符。')
    if _normalized_files(descriptor.get('files'), '封裝描述') != _normalized_files(members, 'ZIP'):
        raise RecordError('封裝描述的逐檔清單與實際 ZIP 不符。')


def write_new_json(path, value):
    """新檔獨占建立；已存在即拒絕，不覆寫既有紀錄。"""
    if path.exists():
        raise RecordError('輸出檔已存在，拒絕覆寫。')
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n'
    if len(text.encode('utf-8')) > MAX_RECORD_BYTES:
        raise RecordError('紀錄超過大小上限。')
    with path.open('x', encoding='utf-8', newline='\n') as target:
        target.write(text)


def build_mode(template, component_path, zip_path, run, output):
    """packager 描述與 ZIP 必須互相一致；通過後才寫 build-record.json。"""
    descriptor = parse_json(read_limited(component_path, MAX_DESCRIPTOR_BYTES, '封裝描述'), '封裝描述')
    check_descriptor(descriptor, template)
    package, members = read_package(zip_path, template['disk_mib'])
    check_descriptor_against_zip(descriptor, package, members)
    record = make_record('build', PRODUCER_BUILD, template, run, package, members)
    write_new_json(output, record)
    return dict(mode='build', record='build', files=len(members), package_bytes=package['bytes'],
                package_sha256=package['sha256'])


def verify_mode(template, zip_path, run, output):
    """不讀描述，只重新開 ZIP 讀取成員，寫出獨立的 verify-record.json。"""
    package, members = read_package(zip_path, template['disk_mib'])
    record = make_record('verify', PRODUCER_VERIFY, template, run, package, members)
    write_new_json(output, record)
    return dict(mode='verify', record='verify', files=len(members), package_bytes=package['bytes'],
                package_sha256=package['sha256'])


def compare_records(build_path, verify_path):
    """兩份紀錄的種類與產生者必須正確，綁定欄位必須逐字相同。"""
    build = parse_json(read_limited(build_path, MAX_RECORD_BYTES, '建置紀錄'), '建置紀錄')
    verify = parse_json(read_limited(verify_path, MAX_RECORD_BYTES, '獨立驗證紀錄'), '獨立驗證紀錄')
    for label, record in (('建置紀錄', build), ('獨立驗證紀錄', verify)):
        if not isinstance(record, dict) or set(record) != RECORD_KEYS:
            raise RecordError(f'{label}欄位增減，與格式不符。')
    if build['record'] != 'build' or verify['record'] != 'verify':
        raise RecordError('紀錄種類與檔案角色不符。')
    if build['producer'] != PRODUCER_BUILD or verify['producer'] != PRODUCER_VERIFY:
        raise RecordError('紀錄的產生者與預期不符。')
    for key in BINDING_KEYS:
        if build[key] != verify[key]:
            raise RecordError(f'兩份紀錄的 {key} 不一致。')
    return dict(mode='compare', files=len(build['files']), package_sha256=build['package']['sha256'])


def check_artifact_directory(directory, allowed):
    """產物目錄只能有白名單內的一般 JSON 檔；不接受子目錄、符號連結或其他副檔名。"""
    if directory.is_symlink() or not directory.is_dir():
        raise RecordError('產物目錄不存在或不是一般目錄。')
    names = []
    for entry in sorted(directory.iterdir()):
        if entry.is_symlink() or not entry.is_file():
            raise RecordError('產物目錄含非一般檔案或子目錄。')
        if entry.name not in allowed:
            raise RecordError('產物含不在白名單內的檔案。')
        parse_json(read_limited(entry, MAX_ARTIFACT_BYTES, '產物'), '產物')
        names.append(entry.name)
    if not names:
        raise RecordError('產物目錄沒有任何檔案。')
    return dict(mode='check-artifact', files=names)


def scan_directory(directory):
    """輸出目錄不得含私鑰標記；只回報檔名，不回報任何內容。"""
    if directory.is_symlink() or not directory.is_dir():
        raise RecordError('掃描目錄不存在或不是一般目錄。')
    scanned = 0
    for entry in sorted(directory.rglob('*')):
        if entry.is_symlink():
            raise RecordError('掃描目錄含符號連結。')
        if not entry.is_file():
            continue
        if entry.stat().st_size > MAX_SCAN_BYTES:
            raise RecordError('掃描檔案超過大小上限，無法確認內容。')
        scanned += 1
        if PRIVATE_KEY_MARKER in entry.read_bytes():
            raise RecordError('輸出中找到私鑰標記，拒絕保存或上傳。')
    if scanned == 0:
        raise RecordError('掃描範圍為零，不視為通過。')
    return dict(mode='scan-text', scanned_files=scanned)


def worker_isolation(bundle):
    """CPU worker 凍結目錄不得含測試通道的政策模組或公鑰形式。

    重用 check_test_channel_isolation 的掃描（它不匯入測試模組）。worker 沒有 build-profile.json，
    因此只做模組與位元組掃描，不做主程式與宣告核對。
    """
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import check_test_channel_isolation as isolation
    if not bundle.is_dir() or bundle.is_symlink():
        raise RecordError('worker 目錄不存在或不是一般目錄。')
    try:
        needles = isolation.key_needles(isolation.SOURCE.read_text(encoding='utf-8'))
        counts = {name: 0 for name in isolation.COUNTER_NAMES}
        hits, _evidence, names = isolation.scan_bundle(bundle, needles, counts)
    except ValueError:
        raise RecordError('worker 目錄無法完成測試通道掃描。') from None
    reasons = []
    if names:
        reasons.append('CPU worker 含測試通道政策模組。')
    if hits:
        reasons.append('CPU worker 含測試通道公鑰的位元組、Base64 或 OpenSSH 形式。')
    if counts['loose_files_scanned'] == 0:
        reasons.append('掃描範圍為零。')
    return dict(check=WORKER_REPORT_CHECK, schema_version=SCHEMA_VERSION, expected='none',
                module_present=bool(names), key_present=bool(hits),
                key_forms_found=sorted({name.split('@', 1)[0] for name in hits}),
                loose_files_scanned=counts['loose_files_scanned'], accepted=not reasons, reasons=reasons)


def _required(args, *names):
    for name in names:
        if getattr(args, name) is None:
            raise RecordError(f'缺少必要參數 --{name.replace("_", "-")}。')
    return [getattr(args, name) for name in names]


def run_mode(args):
    mode = args.mode
    if mode in ('build', 'verify'):
        template_path, zip_path, output = _required(args, 'template', 'zip', 'output')
        run = check_run(args.run_id, args.run_attempt, args.commit)
        template = load_template(template_path)
        if mode == 'build':
            component_path = _required(args, 'component')[0]
            return build_mode(template, component_path, zip_path, run, output)
        return verify_mode(template, zip_path, run, output)
    if mode == 'compare':
        build_path, verify_path = _required(args, 'build_record', 'verify_record')
        return compare_records(build_path, verify_path)
    if mode == 'check-artifact':
        directory = _required(args, 'dir')[0]
        allowed = frozenset(item for item in args.allow.split(',') if item)
        if not allowed or any(not name.endswith('.json') or '/' in name or '\\' in name for name in allowed):
            raise RecordError('--allow 須為逗號分隔的 JSON 檔名。')
        return check_artifact_directory(directory, allowed)
    if mode == 'scan-text':
        return scan_directory(_required(args, 'dir')[0])
    if mode == 'worker-scan':
        bundle, output = _required(args, 'bundle', 'output')
        report = worker_isolation(bundle)
        write_new_json(output, report)
        if not report['accepted']:
            raise RecordError('CPU worker 含測試通道內容，拒絕。')
        return report
    raise RecordError('未知的模式。')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--mode', required=True,
                        choices=('build', 'verify', 'compare', 'check-artifact', 'scan-text', 'worker-scan'))
    parser.add_argument('--template', type=Path)
    parser.add_argument('--component', type=Path)
    parser.add_argument('--zip', type=Path)
    parser.add_argument('--run-id')
    parser.add_argument('--run-attempt')
    parser.add_argument('--commit')
    parser.add_argument('--build-record', type=Path)
    parser.add_argument('--verify-record', type=Path)
    parser.add_argument('--dir', type=Path)
    parser.add_argument('--allow', default='')
    parser.add_argument('--bundle', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(argv)
    try:
        summary = run_mode(args)
    except RecordError as exc:
        print(f'紀錄被拒絕：{exc}', file=sys.stderr)
        return 1
    except Exception as exc:  # 未預期錯誤只回報類別名稱，避免訊息夾帶輸入內容。
        print(f'紀錄產生失敗：未預期的錯誤（{type(exc).__name__}），細節已隱藏。', file=sys.stderr)
        return 2
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
