"""CPU 元件測試通道的簽署腳本（B3-7b2）。只在隔離的簽署 job 內以 `python -I` 執行。

責任：讀取兩份建置紀錄與已審閱的範本，產生 `cpu-test-catalog.json`（只含 payload 與 signature）。
信任邊界：
- 不 import 工作樹中的任何模組（不 import desktop_app，也不 import scripts 內其他檔案），只用標準函式庫與固定版本的 cryptography。
  所以這裡的常數（金鑰、ID、版次下限、範本雜湊）是複製過來的；測試會核對它們與應用程式端一致。
- 私鑰只來自環境變數 CPU_TEST_ED25519_PRIVATE_KEY_B64，嚴格 Base64 解碼後載入；導出的公鑰須符合固定 KEY_ID 的已審閱公鑰。
- 簽署端不接收 ZIP，只接收兩份建置紀錄（SHA-256、長度與逐檔清單）；兩份紀錄必須彼此一致，並與範本與 GitHub 元資料綁定。
- 所有錯誤訊息都是固定中文字串，不含私鑰、Base64 或例外鏈中的金鑰資料；失敗一律 `from None`，不印 traceback。
- 版次只來自 GITHUB_RUN_ID（run 範圍，不因 workflow 重建而重置），GITHUB_RUN_NUMBER 完全不讀取。
"""
import argparse
import base64
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_ssh_private_key, load_ssh_public_key

# 下列常數須與 desktop_app/components/test_channel.py 及 protocol.py 一致；測試會逐項核對。
CATALOG_ID = 'markitdown-cpu-test'
KEY_ID = 'cpu-test-2026-01'
POLICY_VERSION = 1
MINIMUM_REVISION = 1
PUBLIC_KEY_OPENSSH = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDbRlUf5alq4FS3N7SbdiaNoIJkdUy4GPP7wqn+X/DJW'
# 先保留成對的原始列，才能在建立映射前發現重複 ID。現階段只有上述現行公鑰。
# 真實第二把公鑰、輪替流程、30 天產物保留與公開，均待使用者另行授權上傳後再接線。
ADDITIONAL_REVIEWED_KEYS = ()
MAX_VALIDITY = timedelta(days=30)
SCHEMA_VERSION = 1
COMPONENT_ID = 'onnx-cpu-ocr'
COMPONENT_VERSION = '1.0.1'
PLATFORM = 'windows'
ARCHITECTURE = 'x86_64'
SECRET_ENV = 'CPU_TEST_ED25519_PRIVATE_KEY_B64'
# 已審閱範本的 SHA-256。範本任何一個位元組改變（含固定欄位）都會被拒，改範本時必須同時更新這裡並重新審閱。
REVIEWED_TEMPLATE_SHA256 = 'b13f3b71e345a70afa239429af7b27a8b36b261f462280dbc4ce54106a2bbfe6'
TEMPLATE_KEYS = frozenset({
    'schema_version', 'component_id', 'version', 'kind', 'display_name', 'source_url', 'license_id',
    'license_path', 'package_sha256', 'download_bytes', 'unpacked_bytes', 'files', 'capabilities',
    'platforms', 'architectures', 'app_versions', 'worker_protocols', 'dependencies', 'resources',
    'health_check', 'required', 'signature'})
RECORD_KEYS = frozenset({
    'schema_version', 'record', 'producer', 'run_id', 'run_attempt', 'commit', 'template_sha256',
    'component_id', 'version', 'platform', 'architecture', 'package', 'files'})
# 兩份紀錄中必須逐字相同的欄位（producer 與 record 種類除外）。
BINDING_KEYS = ('run_id', 'run_attempt', 'commit', 'template_sha256', 'component_id', 'version',
                'platform', 'architecture', 'package', 'files')
MAX_SMALL_JSON_BYTES = 64 * 1024
MAX_RECORD_BYTES = 1024 * 1024
MAX_FILES = 4096
MAX_CATALOG_BYTES = 1024 * 1024
MIB = 1024 * 1024
RESERVED_NAMES = re.compile(r'(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])', re.I)


class SigningError(Exception):
    """簽署被拒。訊息只能是固定的中文說明，不得包含私鑰、Base64 或紀錄內容的片段。"""


def canonical_json(value):
    """與 desktop_app.components.catalog.canonical_json 逐 byte 相同：UTF-8、鍵排序、無空白、拒絕 NaN。"""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def _no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SigningError('JSON 含重複欄位。')
        result[key] = value
    return result


def _reject_constant(_name):
    raise SigningError('JSON 含 NaN 或 Infinity。')


def _parse_json_bytes(raw, label):
    """把已讀入的位元組解析為 JSON；只做解碼與語法檢查，不重新讀檔。"""
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError):
        # SigningError 不是 ValueError，會直接向上傳遞；這裡只處理編碼與 JSON 語法錯誤。
        raise SigningError(f'{label}不是有效的 UTF-8 JSON。') from None


def _read_json(path, limit, label):
    """讀取有大小上限的 UTF-8 JSON，回傳資料、SHA-256 與位元組長度。"""
    raw = _read_bytes(path, limit, label)
    return _parse_json_bytes(raw, label), hashlib.sha256(raw).hexdigest(), len(raw)


def reviewed_public_keys():
    """驗證每個已審閱項目，再以 ID 建表。公鑰限標準 OpenSSH Ed25519 格式。"""
    keys = {}
    public_lines = set()
    for entry in ((KEY_ID, PUBLIC_KEY_OPENSSH), *ADDITIONAL_REVIEWED_KEYS):
        if not isinstance(entry, tuple) or len(entry) != 2:
            raise SigningError('已審閱公鑰表項目格式無效。') from None
        key_id, line = entry
        if (not isinstance(key_id, str) or len(key_id) > 96
                or not re.fullmatch(r'[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*', key_id)):
            raise SigningError('已審閱公鑰的 key_id 格式無效。') from None
        if key_id in keys:
            raise SigningError('已審閱公鑰表含重複的 key_id。') from None
        if not isinstance(line, str) or not re.fullmatch(r'ssh-ed25519 [A-Za-z0-9+/]+={0,2}', line):
            raise SigningError('已審閱公鑰的 OpenSSH Ed25519 格式無效。') from None
        try:
            public = load_ssh_public_key(line.encode('ascii'))
            canonical = public.public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode('ascii')
        except Exception:
            raise SigningError('已審閱公鑰的 OpenSSH Ed25519 格式無效。') from None
        if not isinstance(public, Ed25519PublicKey) or canonical != line:
            raise SigningError('已審閱公鑰的 OpenSSH Ed25519 格式無效。') from None
        if canonical in public_lines:
            raise SigningError('已審閱公鑰表含重複的公鑰。') from None
        keys[key_id] = canonical
        public_lines.add(canonical)
    return keys


def load_private_key(environ):
    """從環境變數載入私鑰：嚴格 Base64、CRLF 正規化為 LF、Ed25519、公鑰必須等於已審閱的公鑰。

    任何錯誤都只拋出固定訊息；例外鏈以 from None 切斷，避免金鑰內容經 traceback 外洩。
    """
    # 由固定的 ID 選鑰；即使表中有第二把，環境變數與命令列也不能切換。
    expected_public = reviewed_public_keys()[KEY_ID]
    text = environ.get(SECRET_ENV)
    if not text:
        raise SigningError('缺少簽署私鑰 secret（CPU_TEST_ED25519_PRIVATE_KEY_B64）。') from None
    try:
        data = base64.b64decode(text.encode('ascii'), validate=True)
    except ValueError:
        raise SigningError('私鑰 secret 不是嚴格的標準 Base64。') from None
    if not data:
        raise SigningError('私鑰 secret 解碼後為空。') from None
    # OpenSSH 私鑰文字若經 Windows 編輯，可能是 CRLF；只正規化成對的 CRLF，單獨的 CR 視為損毀。
    data = data.replace(b'\r\n', b'\n')
    if b'\r' in data:
        raise SigningError('私鑰行尾無效（含單獨的 CR）。') from None
    try:
        key = load_ssh_private_key(data, password=None)
    except Exception:
        raise SigningError('私鑰無法以 OpenSSH 格式載入。') from None
    if not isinstance(key, Ed25519PrivateKey):
        raise SigningError('私鑰不是 Ed25519。') from None
    try:
        derived = key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode('ascii')
    except Exception:
        raise SigningError('無法導出私鑰對應的公鑰。') from None
    if derived != expected_public:
        raise SigningError('私鑰導出的公鑰與已審閱的測試通道公鑰（含 key_id）不匹配。') from None
    return key


def load_template(path):
    """範本固定欄位檢查：整份範本的 SHA-256 必須等於已審閱值，並只允許 ComponentSpec 的欄位與變數佔位值。

    範本只讀一次：同一份位元組同時用於雜湊與解析，避免讀取之間檔案被換掉造成雜湊與內容不一致。
    回傳 (範本資料, 範本整檔 SHA-256)，後者供建置紀錄綁定使用。
    """
    raw = _read_bytes(path, MAX_SMALL_JSON_BYTES, '範本')
    template_sha256 = hashlib.sha256(raw).hexdigest()
    if template_sha256 != REVIEWED_TEMPLATE_SHA256:
        raise SigningError('範本與已審閱的版本不符（固定欄位或結構被改動）。')
    template = _parse_json_bytes(raw, '範本')
    if not isinstance(template, dict) or set(template) != TEMPLATE_KEYS:
        raise SigningError('範本欄位增減，與 ComponentSpec 不符。')
    if (template['package_sha256'] != '' or template['download_bytes'] != 0 or template['unpacked_bytes'] != 0
            or template['files'] != []):
        raise SigningError('範本的可變欄位必須保持佔位值。')
    return template, template_sha256


def _read_bytes(path, limit, label):
    try:
        size = path.stat().st_size
    except OSError:
        raise SigningError(f'{label}不存在或無法讀取。') from None
    if not 0 < size <= limit:
        raise SigningError(f'{label}大小超出限制。')
    return path.read_bytes()


def _safe_path(value):
    """與 ComponentSpec 的路徑規則一致：相對路徑、無 Windows 不安全字元與保留名稱。"""
    if (not isinstance(value, str) or not 0 < len(value) <= 240 or '\\' in value or ':' in value
            or value.startswith('/') or any(ord(char) < 32 for char in value)):
        raise SigningError('建置紀錄含不安全的檔案路徑。')
    for part in value.split('/'):
        if (part in ('', '.', '..') or part.endswith(('.', ' ')) or any(char in part for char in '<>"|?*')
                or RESERVED_NAMES.fullmatch(part.split('.')[0])):
            raise SigningError('建置紀錄含不安全的檔案路徑。')


def _is_int(value, minimum=0, maximum=2**40):
    return type(value) is int and minimum <= value <= maximum


def _is_hex(value, length):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{%d}' % length, value) is not None


def validate_record(record, kind):
    """檢查單份建置紀錄的結構與內容，不與範本或環境比對（那是 cross_check 的工作）。"""
    if not isinstance(record, dict) or set(record) != RECORD_KEYS:
        raise SigningError(f'{kind} 紀錄欄位增減，與格式不符。')
    if record['schema_version'] != SCHEMA_VERSION or record['record'] != kind:
        raise SigningError(f'{kind} 紀錄的版本或種類不符。')
    if not isinstance(record['producer'], str) or not 0 < len(record['producer']) <= 64:
        raise SigningError(f'{kind} 紀錄的產生者欄位無效。')
    if not isinstance(record['run_id'], str) or not isinstance(record['run_attempt'], str):
        raise SigningError(f'{kind} 紀錄的 run 欄位無效。')
    if not _is_hex(record['commit'], 40) or not _is_hex(record['template_sha256'], 64):
        raise SigningError(f'{kind} 紀錄的提交或範本雜湊無效。')
    package = record['package']
    if not isinstance(package, dict) or set(package) != {'file_name', 'sha256', 'bytes'}:
        raise SigningError(f'{kind} 紀錄的封包欄位無效。')
    if not _is_hex(package['sha256'], 64) or not _is_int(package['bytes'], 1):
        raise SigningError(f'{kind} 紀錄的封包摘要或長度無效。')
    files = record['files']
    if not isinstance(files, list) or not 0 < len(files) <= MAX_FILES:
        raise SigningError(f'{kind} 紀錄的檔案清單數量無效。')
    seen = set()
    previous = None
    for item in files:
        if not isinstance(item, dict) or set(item) != {'path', 'size', 'sha256'}:
            raise SigningError(f'{kind} 紀錄的檔案項目欄位無效。')
        _safe_path(item['path'])
        if not _is_int(item['size']) or not _is_hex(item['sha256'], 64):
            raise SigningError(f'{kind} 紀錄的檔案大小或雜湊無效。')
        folded = item['path'].casefold()
        if folded in seen:
            raise SigningError(f'{kind} 紀錄的檔案路徑重複。')
        seen.add(folded)
        if previous is not None and item['path'] <= previous:
            raise SigningError(f'{kind} 紀錄的檔案清單未依路徑排序。')
        previous = item['path']
    if not any(item['path'] == 'NOTICE.txt' and item['size'] > 0 for item in files):
        raise SigningError(f'{kind} 紀錄缺少可驗證的授權檔案 NOTICE.txt。')


def cross_check(build, verify, template, template_sha256):
    """兩份紀錄必須完全一致（綁定欄位與逐檔清單），並與範本的識別欄位相符。"""
    for key in BINDING_KEYS:
        if build[key] != verify[key]:
            raise SigningError(f'兩份建置紀錄的 {key} 不一致。')
    if build['template_sha256'] != template_sha256:
        raise SigningError('建置紀錄綁定的範本雜湊與本次範本不符。')
    if (build['component_id'] != template['component_id'] or build['version'] != template['version']
            or template['platforms'] != [build['platform']] or template['architectures'] != [build['architecture']]):
        raise SigningError('建置紀錄的元件識別、版本、平台或架構與範本不符。')
    if build['platform'] != PLATFORM or build['architecture'] != ARCHITECTURE:
        raise SigningError('建置紀錄的平台或架構不是本通道允許的值。')
    if build['component_id'] != COMPONENT_ID or build['version'] != COMPONENT_VERSION:
        raise SigningError('建置紀錄的元件識別或版本不是本通道允許的值。')


def check_environment(environ, build):
    """把紀錄綁定到本次 GitHub run：run ID、attempt、提交，並要求 main 上的 workflow_dispatch。"""
    if environ.get('GITHUB_REF') != 'refs/heads/main' or environ.get('GITHUB_EVENT_NAME') != 'workflow_dispatch':
        raise SigningError('簽署只允許從保護分支 main 的 workflow_dispatch 執行。')
    if environ.get('GITHUB_RUN_ATTEMPT') != '1':
        raise SigningError('GITHUB_RUN_ATTEMPT 必須存在且等於 1；失敗後請開新 run。')
    if build['run_attempt'] != '1' or build['run_id'] != environ.get('GITHUB_RUN_ID'):
        raise SigningError('建置紀錄的 run 與本次 GitHub run 不符。')
    if build['commit'] != environ.get('GITHUB_SHA'):
        raise SigningError('建置紀錄的提交與本次 GitHub 提交不符。')


def revision_from_environment(environ, published):
    """版次候選值只取 GITHUB_RUN_ID：須為正整數、不小於下限，且嚴格大於已發布的最高版次。"""
    run_id = environ.get('GITHUB_RUN_ID')
    if not isinstance(run_id, str) or not re.fullmatch(r'[1-9][0-9]{0,17}', run_id):
        raise SigningError('GITHUB_RUN_ID 須為正整數。')
    revision = int(run_id)
    if revision < MINIMUM_REVISION:
        raise SigningError('版次低於內建的最低版次。')
    if revision <= published:
        raise SigningError('版次未大於已發布的最高版次，拒絕簽署。')
    return revision


def load_published_revision(path):
    """讀取受保護 main 中的已發布版次紀錄；來源缺失或該 catalog_id 沒有紀錄即拒絕。"""
    value, _, _ = _read_json(path, MAX_SMALL_JSON_BYTES, '已發布版次紀錄')
    if (not isinstance(value, dict) or set(value) != {'schema_version', 'catalogs'}
            or value['schema_version'] != SCHEMA_VERSION or not isinstance(value['catalogs'], dict)):
        raise SigningError('已發布版次紀錄格式無效。')
    entry = value['catalogs'].get(CATALOG_ID)
    if not isinstance(entry, dict) or set(entry) != {'highest_published_revision'}:
        raise SigningError('已發布版次紀錄缺少本通道的紀錄，拒絕簽署。')
    highest = entry['highest_published_revision']
    if not _is_int(highest, 0, 2**40):
        raise SigningError('已發布版次紀錄的數值無效。')
    return highest


def build_component(template, build):
    """從範本產生 ComponentSpec：只替換 package_sha256、download_bytes、files 與由檔案推算的 unpacked_bytes。"""
    component = copy.deepcopy(template)
    package = build['package']
    files = [{'path': item['path'], 'sha256': item['sha256'], 'size': item['size']} for item in build['files']]
    unpacked = sum(item['size'] for item in files)
    if unpacked < 1 or unpacked > template['resources']['disk_mib'] * MIB:
        raise SigningError('檔案總大小超出範本宣告的磁碟需求。')
    component['package_sha256'] = package['sha256']
    component['download_bytes'] = package['bytes']
    component['unpacked_bytes'] = unpacked
    component['files'] = files
    return component


def build_payload(component, revision, now):
    """產生 payload。時間只由 CI 時鐘決定，格式為 UTC YYYY-MM-DDTHH:MM:SSZ，有效期固定 30 天。"""
    issued = now.astimezone(timezone.utc).replace(microsecond=0)
    expires = issued + MAX_VALIDITY
    return {
        'schema_version': SCHEMA_VERSION,
        'catalog_id': CATALOG_ID,
        'revision': revision,
        'trust_policy_version': POLICY_VERSION,
        'issued_at': issued.strftime('%Y-%m-%dT%H:%M:%SZ'),
        'expires_at': expires.strftime('%Y-%m-%dT%H:%M:%SZ'),
        'components': [component],
    }


def sign_payload(key, payload):
    """簽署 canonical_json(payload) 的 UTF-8 bytes，封套只含 payload 與 signature 兩個欄位。"""
    signature = base64.b64encode(key.sign(canonical_json(payload))).decode('ascii')
    return {'payload': payload, 'signature': {'algorithm': 'ed25519', 'key_id': KEY_ID, 'value': signature}}


def run(args, environ, now):
    key = load_private_key(environ)
    # 範本只讀一次，雜湊與內容同源（見 load_template）。
    template, template_sha256 = load_template(args.template)
    build, _, _ = _read_json(args.build_record, MAX_RECORD_BYTES, '建置紀錄')
    verify, _, _ = _read_json(args.verify_record, MAX_RECORD_BYTES, '獨立驗證紀錄')
    validate_record(build, 'build')
    validate_record(verify, 'verify')
    cross_check(build, verify, template, template_sha256)
    check_environment(environ, build)
    published = load_published_revision(args.published_revisions)
    revision = revision_from_environment(environ, published)
    component = build_component(template, build)
    payload = build_payload(component, revision, now)
    envelope = sign_payload(key, payload)
    text = json.dumps(envelope, ensure_ascii=False, sort_keys=True, indent=2) + '\n'
    if len(text.encode('utf-8')) > MAX_CATALOG_BYTES:
        raise SigningError('簽署後的目錄超過大小上限。')
    if args.output.exists():
        raise SigningError('輸出檔已存在，拒絕覆寫。')
    with args.output.open('x', encoding='utf-8', newline='\n') as target:
        target.write(text)
    return dict(catalog_id=CATALOG_ID, key_id=KEY_ID, revision=revision, issued_at=payload['issued_at'],
                expires_at=payload['expires_at'], files=len(component['files']),
                package_sha256=component['package_sha256'])


def main(argv=None, environ=None, now=None):
    parser = argparse.ArgumentParser(description='簽署 CPU 元件測試通道目錄（只在隔離的簽署 job 執行）。')
    parser.add_argument('--template', type=Path, required=True)
    parser.add_argument('--build-record', type=Path, required=True)
    parser.add_argument('--verify-record', type=Path, required=True)
    parser.add_argument('--published-revisions', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    environ = os.environ if environ is None else environ
    now = datetime.now(timezone.utc) if now is None else now
    try:
        summary = run(args, environ, now)
    except SigningError as exc:
        print(f'簽署被拒：{exc}', file=sys.stderr)
        return 1
    except Exception:
        print('簽署失敗：未預期的錯誤，細節已隱藏。', file=sys.stderr)
        return 2
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
