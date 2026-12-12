"""B3-12f3：CPU 測試包與候選 X 保存紀錄的內容對照，以及測試通道基本包的結構對照（只報告，不上傳）。

責任：
- compare_cpu_bundle：在 runner 內重建的 cpu bundle，與 X 保存的 cpu 子集（完整 candidate_inventory 與
  pure_modules）逐項對照。路徑集合必須完全相等（多檔、少檔皆拒絕）；非生成檔的長度與 sha256 必須逐一相同；
  生成檔只准許 GENERATED_CPU 列出的確切路徑，不用萬用字元。pure_modules 的雜湊必須相等。
  base_library.zip 即使雜湊不同，也要求成員名稱、長度與 CRC32 與審閱保存的清單完全相同。
- compare_cpu_archive：cpu ZIP 解開後的成員，與 ZIP 描述檔及同次重建 bundle 的 inventory 互相核對。
- compare_test_channel_base：cpu-test 基本包與 X 的正式 base 子集對照。只允許 desktop_app.components.test_channel
  這一個 pure module 新增，以及 build-profile.json（test_channel 必須為 cpu-test）與 PYZ 承載檔 MarkItDownBase.exe 改變；
  其餘生成檔只准許 BASE_GENERATED 的確切路徑，另加兩類有理由的例外：python-modules.json（內容必須與同次重建的
  純模組清單逐列相同）與路徑恰為 _internal/<名稱>.dist-info/RECORD 的檔案。另核對測試模組的來源指紋與 sign_cpu_test_catalog 的公鑰相同。

12f4 修正（2026-12-12，依 hosted 實跑 run 48713328775 的四項未通過）：
- cpu 的 PyInstaller 入口 MarkItDownOCRWorker.exe 比照 base 的承載檔例外列入確切路徑白名單。
- compare_cpu_archive 的描述檔只要求必要欄位存在；component.json 另有 schema_version、component_id 等欄位，
  先前「欄位必須恰好四個」的規則拒絕了所有真實描述檔。成員集合仍要求逐一相同。
- 錯誤訊息列出差異細節（缺少、多出與大小或雜湊不同的成員，各最多 20 筆與總數），方便下次實跑直接判讀。

限制（重要，回報時要照實說明）：
- X 的 cpu ZIP 描述檔沒有保存在 repo 或 retained 子集中，因此 ZIP 不能與 X 的 ZIP 逐位元組比對，compare_cpu_archive
  只做內部一致性檢查。
- 測試通道的 PYZ 內容（zlib 壓縮的 bytecode）不在此解析。公鑰的「包內位置」是間接證明：PYZ 內模組的 source_sha256
  必須等於 repo 中 test_channel.py 的指紋，而該檔的公鑰常數又必須等於簽署端的常數。
- build-profile.json 只保留 X 的雜湊，無法讀到 X 的 test_channel 值（應為 none），因此只能確認測試版為 cpu-test 且內容已改變。
- 本模組不建置、不簽署、不上傳，也不決定任何旗標；任何不符一律拋出 ValueError，錯誤訊息為固定字串。

設計原因：
- 生成檔（RECORD、manifest、base_library.zip 等）在同一提交的不同建置之間本來就不位元組相同（B3-9 K4 實測），
  所以不能要求雜湊全部相等；但也不能以樣式放寬，因此只列 K4 實測過的確切路徑。
- 路徑集合與非生成檔仍逐一要求相同，才能抓到多檔、少檔與悄悄改動。
- 審閱（cpu-source-review.json）與 X 的 provenance 以雜湊綁定；綁定不成立就不比對，避免拿錯的基準放行。
"""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import base_channel  # noqa: E402  標準庫模組；只讀取測試模組的名稱與路徑
from candidate_inventory import verify_inventory  # noqa: E402
from candidate_review import canonical  # noqa: E402
from python_archive_inventory import SCHEMA_VERSION as MANIFEST_SCHEMA, zip_members  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = 1
CHECK_BUNDLE = 'cpu-content-equivalence'
CHECK_ARCHIVE = 'cpu-archive-consistency'
CHECK_TEST_BASE = 'test-channel-base-structure'
# 與 candidate_inventory／retain_candidate_provenance 的 retained 子集 check 字串相同（以字串比對，不匯入避免耦合）。
RETAINED_CHECK = 'retained-candidate-provenance'
CPU_PROFILE = 'cpu'
BASE_PROFILE = 'base'
TEST_CHANNEL_VALUE = 'cpu-test'
TEST_MODULE = base_channel.TEST_MODULE
TEST_SOURCE = ROOT/base_channel.TEST_MODULE_PATH
SIGNER_SOURCE = ROOT/'scripts/sign_cpu_test_catalog.py'
KEY_NAME = 'PUBLIC_KEY_OPENSSH'
MAX_MEMBERS = 20000
CHUNK = 1024 * 1024
NOTICE = 'NOTICE.txt'
BASE_LIBRARY = '_internal/base_library.zip'
DATA = '_internal/desktop_app/data/'
BUILD_PROFILE = DATA + 'build-profile.json'
CARRIER = 'MarkItDownBase.exe'
# 描述檔（component.json）必須含有的欄位；其他欄位（schema_version、component_id 等）屬於完整描述，允許存在。
ZIP_DESCRIPTOR_KEYS = {'package_sha256', 'download_bytes', 'unpacked_bytes', 'files'}
CARRIER_CPU = 'MarkItDownOCRWorker.exe'
# 測試通道的純 Python 模組清單（與 python_archive_inventory.write_pure_manifest 的輸出相同格式）。
TEST_MANIFEST = DATA + 'licenses/native/python-modules.json'
MANIFEST_KEYS = {'schema_version', 'scope', 'modules'}
# pip 安裝時重建的 RECORD；名稱只允許套件名的字元，路徑必須恰好是一層 dist-info 目錄下的 RECORD。
DIST_INFO_RECORD = re.compile(r'_internal/[A-Za-z0-9_.+-]+\.dist-info/RECORD')
DETAIL_LIMIT = 20
NAME_LIMIT = 200

# 固定錯誤字串：測試以這些字串判斷拒絕原因，不得隨意改寫。
E_IDENTITY = 'Profile or source commit differs from the expected CPU/test-channel identity'
E_BINDING = 'Retained subset is not bound to the reviewed hashes'
E_SHAPE = 'Inventory rows are malformed, empty or duplicated'
E_PATHS = 'Bundle paths differ from the retained X inventory'
E_COUNT = 'Rebuilt path count differs from the reviewed inventory summary'
E_PURE = 'Pure modules SHA-256 differs from the reviewed pure_modules_sha256'
E_UNEXPECTED = 'Unexpected changed files outside the exact generated allowlist: '
E_ARCHIVE_NAMES = 'base_library.zip member names differ from the reviewed list'
E_ARCHIVE_CRC = 'base_library.zip member size or CRC32 differs from the reviewed list'
E_ZIP = 'CPU ZIP is missing, linked, malformed or fails to decode'
E_ZIP_DESCRIPTOR = 'CPU ZIP members differ from the descriptor file list'
E_ZIP_DESCRIPTOR_FIELDS = 'CPU ZIP descriptor is missing a required field (package_sha256, download_bytes, unpacked_bytes or files)'
E_TEST_MANIFEST = 'Test-channel python-modules.json differs from the rebuilt pure module list'
E_ZIP_PACKAGE = 'CPU ZIP sha256 or length differs from the descriptor'
E_ZIP_UNPACKED = 'CPU ZIP unpacked size differs from the descriptor'
E_ZIP_NOTICE = 'CPU ZIP must contain exactly one NOTICE.txt'
E_ZIP_BUNDLE_PATHS = 'CPU ZIP payload paths differ from the rebuilt bundle inventory'
E_ZIP_BUNDLE_CONTENT = 'CPU ZIP payload size or sha256 differs from the rebuilt bundle inventory'
E_ZIP_PATH = 'CPU ZIP member path is unsafe'
E_TEST_DIFF = 'Test-channel base differs from X outside the allowed test-module change'
E_TEST_MODULE = 'Test-channel module row is missing or its source fingerprint differs from the repository file'
E_TEST_PROFILE = 'build-profile.json must declare test_channel cpu-test and differ from X'
E_TEST_FILES = 'Test-channel base changed files outside the allowed list: '
E_KEY = 'Embedded public key differs from the signer public key'

# 允許的生成檔確切路徑與理由。來源：docs/development-records/runs/b3-9-k4-2026-12-10/k4-summary.json（cpu 五列）。
# 不用萬用字元；新增路徑必須先有 K4 或之後的實測證據，並獨立審查。
GENERATED_CPU = {
    BASE_LIBRARY: 'PyInstaller 從固定 CPython 重建的啟動 bytecode ZIP。成員名稱、長度與 CRC32 另行逐一核對。',
    '_internal/numpy-2.5.4.dist-info/RECORD': 'pip 安裝時重建的套件檔案清單（K4 實測差異）。',
    '_internal/onnxruntime-1.31.1.dist-info/RECORD': 'pip 安裝時重建的套件檔案清單（K4 實測差異）。',
    '_internal/rapidocr_onnxruntime-1.4.4.dist-info/RECORD': 'pip 安裝時重建的套件檔案清單（K4 實測差異）。',
    '_internal/worker-assets/native/manifest.json': 'worker 原生資產清單，內含建置產生的指紋（K4 實測差異）；引擎與模型檔仍逐檔對照。',
    # 2026-12-11 hosted 實跑 run 48713328775 觀察到；K4 未列出，屬推論的 PyInstaller 入口差異（與 base 的承載檔例外同性質）。
    # 只有這一個確切路徑；其他 exe 或同名的其他位置仍會被拒絕。大小變化目前沒有已知門檻，只在報告中列出原大小與重建大小。
    CARRIER_CPU: 'PyInstaller 入口可執行檔（2026-12-11 hosted 實跑 run 48713328775 觀察到；K4 未列出，屬推論的入口差異）。',
}
# 測試通道基本包的允許生成檔。RECORD 與 manifest 等沿用 B3-9 K4 基本包的實測路徑；承載檔與 profile 另有專門理由。
_BASE_RECORDS = ('cffi-2.1.1', 'charset_normalizer-3.5.2', 'idna-3.20', 'mammoth-1.13.0', 'markdownify-1.2.3',
                 'markitdown-0.1.9', 'markitdown_desktop-0.19.1', 'numpy-2.5.4', 'onnxruntime-1.31.1',
                 'pdfplumber-0.11.9', 'pypdfium2-5.14.0', 'pyside6_essentials-6.12.0')
BASE_GENERATED = {
    BASE_LIBRARY: GENERATED_CPU[BASE_LIBRARY],
    CARRIER: 'PYZ 承載檔：測試模組進入 PYZ 後，PE 內容必然改變；PYZ 內容不在此解析（見模組限制）。',
    BUILD_PROFILE: '建置 profile，test_channel 必須為 cpu-test；另行核對其值與是否已改變。',
    DATA + 'native/source.json': 'OCR 輸入建置收據的 SHA-256（K4 基本包實測差異）。',
    DATA + 'native/manifest.json': '含本次生成 native/source.json 的指紋（K4 基本包實測差異）。',
    DATA + 'licenses/native/manifest.json': '本機 PyInstaller 收集來源目錄的紀錄（K4 基本包實測差異）。',
    'base-install-catalog.json': '安裝器由本次 bundle 生成的路徑及指紋索引（K4 基本包實測差異）。',
}
BASE_GENERATED.update({'_internal/%s.dist-info/RECORD' % name: 'pip 安裝時重建的套件檔案清單（K4 基本包實測差異）。'
                       for name in _BASE_RECORDS})


def sha_json(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        while block := stream.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def _rows(files):
    """把 inventory 的逐檔列轉成 {路徑: (長度, sha256)}；欄位型別錯誤、空清單或大小寫摺疊後重複都拒絕。"""
    if not isinstance(files, list) or not files or len(files) > MAX_MEMBERS:
        raise ValueError(E_SHAPE)
    result, folded = {}, set()
    for row in files:
        if (not isinstance(row, dict) or not isinstance(row.get('path'), str) or not isinstance(row.get('sha256'), str)
                or type(row.get('bytes')) is not int or row['bytes'] < 0):
            raise ValueError(E_SHAPE)
        if row['path'] in result or row['path'].casefold() in folded:
            raise ValueError(E_SHAPE)
        folded.add(row['path'].casefold())
        result[row['path']] = (row['bytes'], row['sha256'])
    return result


def _bind(subset, review, profile, source):
    """保存子集必須與審閱的 profile、來源與三個雜湊完全綁定；任何一項不符就不進入比對。"""
    if (not isinstance(subset, dict) or subset.get('check') != RETAINED_CHECK or subset.get('profile') != profile
            or subset.get('source_commit') != source or not isinstance(review, dict)
            or review.get('profile') != profile or review.get('accepted') is not True
            or review.get('selection', {}).get('source_commit') != source):
        raise ValueError(E_IDENTITY)
    if (subset.get('provenance_report_sha256') != review.get('provenance_report_sha256')
            or subset.get('inventory_sha256') != review.get('inventory_sha256')
            or subset.get('pure_modules_sha256') != review.get('pure_modules_sha256')):
        raise ValueError(E_BINDING)
    if (sha_json(subset['candidate_inventory']) != review['inventory_sha256']
            or sha_json(subset['pure_modules']) != review['pure_modules_sha256']):
        raise ValueError(E_BINDING)


def _rebuilt_inventory(bundle, rebuilt, profile, source):
    """重建結果必須是同一 profile 與來源；inventory 必須與磁碟上的 bundle 逐檔一致（verify_inventory 失敗即拒絕）。"""
    if not isinstance(rebuilt, dict) or rebuilt.get('profile') != profile or rebuilt.get('source_commit') != source:
        raise ValueError(E_IDENTITY)
    inventory = rebuilt.get('candidate_inventory')
    if not isinstance(inventory, dict) or 'files' not in inventory:
        raise ValueError(E_SHAPE)
    verify_inventory(bundle, inventory)
    try:
        pure = rebuilt['python_archives']['pure_modules']
    except (KeyError, TypeError):
        raise ValueError(E_PURE) from None
    return inventory, pure


def _names(items):
    """錯誤訊息用的名稱清單：總數加上前 DETAIL_LIMIT 筆，每筆截斷到 NAME_LIMIT 字，避免訊息過長。"""
    shown = [str(item)[:NAME_LIMIT] for item in sorted(items)[:DETAIL_LIMIT]]
    return f'{len(items)} 個：' + ', '.join(shown)


def _diff_detail(missing=(), extra=(), changed=None):
    """差異細節：缺少與多出的成員必列出；大小或雜湊不同的成員只在有傳入時列出。"""
    parts = [f'缺少 {_names(set(missing))}', f'多出 {_names(set(extra))}']
    if changed is not None:
        parts.append(f'大小或雜湊不同 {_names(set(changed))}')
    return '；' + '；'.join(parts)


def _same_paths(original, current):
    missing = set(original) - set(current)
    extra = set(current) - set(original)
    if missing or extra:
        raise ValueError(E_PATHS + _diff_detail(missing, extra))


def _archive_members(path, review):
    """base_library.zip 的成員名稱、長度與 CRC32 必須與審閱保存的清單完全相同（與檔案雜湊是否相同無關）。"""
    try:
        expected_rows = review['classification_input']['report']['python_archives']['base_library']['members']
    except (KeyError, TypeError):
        raise ValueError(E_ARCHIVE_NAMES) from None
    expected = {row['name']: (row['bytes'], row['crc32']) for row in expected_rows}
    actual = {row['name']: (row['bytes'], row['crc32']) for row in zip_members(path)}
    if len(expected) != len(expected_rows) or set(expected) != set(actual):
        raise ValueError(E_ARCHIVE_NAMES)
    if expected != actual:
        raise ValueError(E_ARCHIVE_CRC)
    return len(actual)


def compare_cpu_bundle(bundle, rebuilt, subset, review, *, source):
    """重建的 cpu bundle 與 X 保存子集逐項對照；通過時回傳報告，否則拋出 ValueError。

    參數：
    - bundle：runner 內重建的 cpu bundle 目錄（磁碟上的實際檔案）。
    - rebuilt：同次重建的 provenance 摘要，含 profile、source_commit、candidate_inventory、python_archives.pure_modules。
    - subset：X 保存的 cpu 子集（retained-cpu-subsets.json 解出後的 dict）。
    - review：X 的 cpu 來源審閱（cpu-source-review.json），提供雜湊與 base_library 成員清單。
    """
    bundle = Path(bundle)
    _bind(subset, review, CPU_PROFILE, source)
    inventory, pure = _rebuilt_inventory(bundle, rebuilt, CPU_PROFILE, source)
    if sha_json(pure) != review['pure_modules_sha256']:
        raise ValueError(E_PURE)
    current = _rows(inventory['files'])
    original = _rows(subset['candidate_inventory']['files'])
    _same_paths(original, current)
    if len(current) != review['inventory_summary']['files']:
        raise ValueError(E_COUNT)
    changed = sorted(path for path in original if original[path] != current[path])
    unexpected = [path for path in changed if path not in GENERATED_CPU]
    if unexpected:
        # 只列前幾個，避免錯誤訊息過長；完整清單由差異報告與人工審查處理。
        raise ValueError(E_UNEXPECTED + ', '.join(unexpected[:20]))
    archive_members = _archive_members(bundle/BASE_LIBRARY, review)
    return dict(check=CHECK_BUNDLE, schema_version=SCHEMA_VERSION, accepted=True, mode='full-inventory',
                profile=CPU_PROFILE, source_commit=source, full_path_set_verified=True,
                counts=dict(files=len(current), identical_files=len(current) - len(changed),
                            changed_generated=len(changed), archive_members=archive_members),
                pure_modules_sha256=review['pure_modules_sha256'],
                original_provenance_sha256=review['provenance_report_sha256'],
                rebuilt_inventory_sha256=sha_json(inventory),
                changed_generated_files=[dict(path=path, reason=GENERATED_CPU[path],
                                              original=dict(bytes=original[path][0], sha256=original[path][1]),
                                              rebuilt=dict(bytes=current[path][0], sha256=current[path][1]))
                                         for path in changed],
                scope='只對照 X 保存的完整 inventory；未建置、未簽署、未上傳任何產品')


def _safe_member(name):
    """ZIP 成員路徑與 make_cpu_test_build_records 的規則一致：相對、無反斜線與磁碟機字母、無 . 與 .. 區段。"""
    if (not isinstance(name, str) or not 0 < len(name) <= 512 or '\\' in name or ':' in name
            or name.startswith('/') or any(ord(char) < 32 for char in name)):
        raise ValueError(E_ZIP_PATH)
    if any(part in ('', '.', '..') for part in name.split('/')):
        raise ValueError(E_ZIP_PATH)


def _described(files):
    """描述檔的逐檔列 {path, size, sha256}；欄位不符即拒絕。"""
    if not isinstance(files, list) or not files or len(files) > MAX_MEMBERS:
        raise ValueError(E_ZIP_DESCRIPTOR)
    result = {}
    for item in files:
        if (not isinstance(item, dict) or set(item) != {'path', 'size', 'sha256'} or type(item['size']) is not int
                or item['size'] < 0 or not isinstance(item['sha256'], str)):
            raise ValueError(E_ZIP_DESCRIPTOR)
        if item['path'] in result:
            raise ValueError(E_ZIP_DESCRIPTOR)
        result[item['path']] = (item['size'], item['sha256'])
    return result


def compare_cpu_archive(zip_path, descriptor, bundle_files):
    """cpu ZIP 解開後的成員必須與描述檔一致；扣除 NOTICE.txt 後，必須與同次重建 bundle 的路徑、長度、sha256 完全相同。

    限制：只做內部一致性檢查，不與 X 的 ZIP 比對（X 的描述檔未保存，見模組限制）。
    """
    path = Path(zip_path)
    if path.is_symlink() or not path.is_file():
        raise ValueError(E_ZIP)
    # 描述檔是完整的 component.json，欄位比必要集合多很多；這裡只要求必要欄位存在，成員集合另行嚴格比對。
    if not isinstance(descriptor, dict) or not ZIP_DESCRIPTOR_KEYS <= set(descriptor):
        raise ValueError(E_ZIP_DESCRIPTOR_FIELDS)
    described = _described(descriptor['files'])
    bundle = _rows(bundle_files)
    try:
        members = zip_members(path)
        if not members or len(members) > MAX_MEMBERS:
            raise ValueError(E_ZIP)
        actual = {}
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    raise ValueError(E_ZIP)
                digest, size = hashlib.sha256(), 0
                with archive.open(info) as stream:
                    # 讀到結束時 zipfile 會核對 CRC；損毀成員在此拋出 BadZipFile。
                    while block := stream.read(CHUNK):
                        size += len(block)
                        digest.update(block)
                actual[info.filename] = (size, digest.hexdigest())
    except (OSError, RuntimeError, zipfile.BadZipFile, zlib.error):
        raise ValueError(E_ZIP) from None
    for name in actual:
        _safe_member(name)
    if set(actual) != set(described) or actual != described:
        # 成員集合或逐檔（長度與 sha256）不同都拒絕；訊息列出缺少、多出與不同的成員，不放寬比對。
        changed = {name for name in set(actual) & set(described) if actual[name] != described[name]}
        raise ValueError(E_ZIP_DESCRIPTOR + _diff_detail(set(described) - set(actual),
                                                         set(actual) - set(described), changed))
    if descriptor['package_sha256'] != file_sha256(path) or descriptor['download_bytes'] != path.stat().st_size:
        raise ValueError(E_ZIP_PACKAGE)
    if descriptor['unpacked_bytes'] != sum(size for size, _ in actual.values()):
        raise ValueError(E_ZIP_UNPACKED)
    if NOTICE not in actual:
        raise ValueError(E_ZIP_NOTICE)
    payload = {name: value for name, value in actual.items() if name != NOTICE}
    if set(payload) != set(bundle):
        raise ValueError(E_ZIP_BUNDLE_PATHS + _diff_detail(set(bundle) - set(payload), set(payload) - set(bundle)))
    if payload != bundle:
        changed = {name for name in payload if payload[name] != bundle[name]}
        raise ValueError(E_ZIP_BUNDLE_CONTENT + _diff_detail(changed=changed))
    return dict(check=CHECK_ARCHIVE, schema_version=SCHEMA_VERSION, accepted=True, members=len(actual),
                package_sha256=descriptor['package_sha256'], download_bytes=descriptor['download_bytes'],
                unpacked_bytes=descriptor['unpacked_bytes'], notice_sha256=actual[NOTICE][1],
                scope='ZIP 內部一致性；未與 X 的 ZIP 逐位元組比對（X 的描述檔未保存）')


def _ssh_key(path):
    """從原始碼以 AST 讀出 PUBLIC_KEY_OPENSSH 字面值；不匯入模組，避免載入簽署或應用程式依賴。"""
    tree = ast.parse(Path(path).read_text(encoding='utf-8'))
    for node in tree.body:
        if (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == KEY_NAME for t in node.targets)
                and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)):
            return node.value.value
    raise ValueError(E_KEY)


def _pure_index(rows):
    if not isinstance(rows, list):
        raise ValueError(E_TEST_DIFF)
    index = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('name'), str) or row['name'] in index:
            raise ValueError(E_TEST_DIFF)
        index[row['name']] = row
    return index


def _is_dist_info_record(path):
    """pip 安裝時重建的 RECORD：路徑必須恰好是 _internal/<名稱>.dist-info/RECORD；同目錄的其他 dist-info 檔仍逐檔比對。"""
    return DIST_INFO_RECORD.fullmatch(path) is not None


def _test_base_allowed(path):
    return path in BASE_GENERATED or path == TEST_MANIFEST or _is_dist_info_record(path)


def _test_base_reason(path):
    if path == TEST_MANIFEST:
        return '測試模組清單：內容已逐列核對，與同次重建的純模組清單相同（只多出 test_channel 一列）。'
    if _is_dist_info_record(path) and path not in BASE_GENERATED:
        return 'pip 安裝時重建的套件檔案清單（路徑符合 _internal/<名稱>.dist-info/RECORD；X 的同名檔案未在 K4 白名單內）。'
    return BASE_GENERATED[path]


def _check_test_manifest(bundle, pure):
    """測試通道的 python-modules.json 必須與同次重建的純模組清單逐列相同。

    理由：這個檔案與 provenance 的 pure_modules 來自同一份清單（check_bundle_provenance 以 load_manifest 讀回），
    因此兩者相等即代表 X 的列都保留、只多出 test_channel 一列。
    限制：X 的檔案內容未保存，頂層的 scope 文字無法與 X 比對，只核對鍵、schema 版本與模組清單。
    """
    try:
        report = json.loads((bundle/TEST_MANIFEST).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise ValueError(E_TEST_MANIFEST) from None
    if (not isinstance(report, dict) or set(report) != MANIFEST_KEYS or report['schema_version'] != MANIFEST_SCHEMA
            or report['modules'] != pure):
        raise ValueError(E_TEST_MANIFEST)


def compare_test_channel_base(bundle, rebuilt, subset, review, *, source,
                              test_source=TEST_SOURCE, signer_source=SIGNER_SOURCE):
    """cpu-test 基本包與 X 的正式 base 子集的結構對照；只允許測試模組、build-profile 與承載檔的差異。

    通過條件（全部成立才通過）：
    1. 路徑集合與 X 相同；
    2. pure modules 只多出 TEST_MODULE 一列，且其 source_sha256 等於 repo 的 test_channel.py；沒有刪除或改動任何既有列；
    3. 改變的檔案只能是 BASE_GENERATED 的確切路徑、python-modules.json（內容另行核對）或符合 RECORD 樣式的 dist-info 檔；
       build-profile.json 必須改變、test_channel 為 cpu-test；
    4. repo 的 test_channel.py 與 sign_cpu_test_catalog.py 的 PUBLIC_KEY_OPENSSH 字面值相同。
    """
    bundle = Path(bundle)
    _bind(subset, review, BASE_PROFILE, source)
    inventory, pure = _rebuilt_inventory(bundle, rebuilt, BASE_PROFILE, source)
    current = _rows(inventory['files'])
    original = _rows(subset['candidate_inventory']['files'])
    _same_paths(original, current)

    rebuilt_pure, original_pure = _pure_index(pure), _pure_index(subset['pure_modules'])
    added = sorted(set(rebuilt_pure) - set(original_pure))
    removed = sorted(set(original_pure) - set(rebuilt_pure))
    changed = sorted(name for name in set(original_pure) & set(rebuilt_pure)
                     if original_pure[name] != rebuilt_pure[name])
    if removed or changed or added != [TEST_MODULE]:
        raise ValueError(E_TEST_DIFF)
    module = rebuilt_pure[TEST_MODULE]
    if module.get('origin') != 'application' or module.get('source_sha256') != file_sha256(test_source):
        raise ValueError(E_TEST_MODULE)

    changed_files = sorted(path for path in original if original[path] != current[path])
    unexpected = [path for path in changed_files if not _test_base_allowed(path)]
    if unexpected:
        raise ValueError(E_TEST_FILES + ', '.join(unexpected[:20]))
    if BUILD_PROFILE not in changed_files:
        raise ValueError(E_TEST_PROFILE)
    try:
        profile = json.loads((bundle/BUILD_PROFILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise ValueError(E_TEST_PROFILE) from None
    if not isinstance(profile, dict) or profile.get('test_channel') != TEST_CHANNEL_VALUE:
        raise ValueError(E_TEST_PROFILE)
    # 測試模組清單只要在包內存在就必須與重建的純模組清單逐列相同（即 X 的清單加上 test_channel 一列）。
    if (bundle/TEST_MANIFEST).is_file():
        _check_test_manifest(bundle, pure)

    test_key = _ssh_key(test_source)
    if test_key != _ssh_key(signer_source) or not test_key.startswith('ssh-ed25519 '):
        raise ValueError(E_KEY)
    return dict(check=CHECK_TEST_BASE, schema_version=SCHEMA_VERSION, accepted=True, profile=BASE_PROFILE,
                source_commit=source, full_path_set_verified=True,
                added_pure_modules=added, changed_files=[dict(path=path, reason=_test_base_reason(path))
                                                         for path in changed_files],
                key_sha256=hashlib.sha256(test_key.encode('ascii')).hexdigest(),
                key_binding='indirect: PYZ source_sha256 == repo test_channel.py, and its key == signer key',
                limits=['PYZ bytecode not parsed', 'X build-profile test_channel value not retained'],
                scope='結構對照；未建置、未簽署、未上傳任何產品')
