"""凍結包的測試通道隔離檢查（B3-7b1-3，B3-7b1-4 改為掃描內嵌封存）。

責任：確認成品只在應有的情況下含有測試政策模組與固定測試公鑰。
- 正式（none）包：不得含測試模組的任何記錄，也不得含公鑰的任何形式（原始 32 bytes、Base64 blob、OpenSSH 行）。
- 測試（cpu-test）包：必須含測試模組與公鑰，且 build profile 的 test_channel 宣告與建置輸入一致。

掃描範圍（必須能證明已看過全部內容，看不見即視為失敗）：
- 獨立的 *.pyz 檔（若建置另外輸出）。
- 可執行檔（*.exe，或任何帶 MZ／ELF 標頭且含 PyInstaller cookie 的檔案）內嵌的 CArchive（PKG）。
  真實的 PyInstaller 凍結包把 PYZ 放在 exe 的 PKG 裡，磁碟上不會有獨立的 .pyz；
  因此每個可執行檔都用 PyInstaller 的 CArchiveReader 打開，PKG 內的 PYZ（typecode 'z'）再用
  ZlibArchiveReader 逐一解出模組，其他 PKG 條目直接解出後掃描。
- zip 成員與 loose 檔案的原始位元組（串流搜尋）。
- python-modules.json 的模組清單。

失敗規則（fail closed）：
- 任何封存無法解析（含 *.exe 不是 CArchive、內嵌 PYZ 損毀）都拒絕，不得略過。
- 掃到 0 個 CArchive 或 0 個 PYZ 即拒絕；報告以 carchive_files_scanned、pyz_archives_scanned 等欄位標明範圍。

設計原因：
- 公鑰與模組名稱只從原始碼的文字解析，不匯入 test_channel，因此檢查本身不會把測試模組拉進任何程序。
- PyInstaller 版本以 packaging/requirements-*.txt 鎖定（6.22.3）；CI 的 linux-regression 與 Windows 建置都會安裝它，
  檢查腳本沿用同一套 reader，不新增依賴。PyInstaller 無法匯入時明確失敗。
- 報告只含相對路徑與計數，不含本機絕對路徑、私鑰或簽章內容。

用法：
  python scripts/check_test_channel_isolation.py --bundle dist/MarkItDownBase [--channel none|cpu-test] [--output report.json]
未給 --channel 時讀建置輸入 MARKITDOWN_BASE_CHANNEL（未設定即 none）。
"""
import argparse
import base64
import importlib
import json
from pathlib import Path
import re
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import base_channel  # noqa: E402  標準庫模組，只用來解析建置輸入

SCHEMA_VERSION = 2
SOURCE = Path(__file__).resolve().parents[1] / base_channel.TEST_MODULE_PATH
KEY_PATTERN = re.compile(r"^PUBLIC_KEY_OPENSSH = '(ssh-ed25519 [A-Za-z0-9+/=]+)'", re.MULTILINE)
CHUNK = 4 * 1024 * 1024
# PyInstaller CArchive 的 cookie 魔術值；測試會與 CArchiveReader 的常數核對，版本漂移時會失敗。
COOKIE_MAGIC = b'MEI\x0c\x0b\n\x0b\x0e'
EXECUTABLE_HEADERS = (b'MZ', b'\x7fELF')
PYZ_TYPECODE = 'z'
COUNTER_NAMES = ('pyz_archives_scanned', 'pyz_modules_scanned', 'carchive_files_scanned', 'carchive_entries_scanned',
                 'loose_files_scanned')


def key_needles(source_text):
    """從測試政策原始碼解析固定公鑰，回傳要搜尋的四種形式（OpenSSH 行、Base64 blob、原始 32 bytes、原始的 Base64）。"""
    match = KEY_PATTERN.search(source_text)
    if match is None:
        raise ValueError('找不到測試通道的固定公鑰常數。')
    line = match.group(1)
    blob = line.split()[1]
    raw = base64.b64decode(blob, validate=True)[-32:]
    if len(raw) != 32:
        raise ValueError('測試通道公鑰長度不是 Ed25519 的 32 bytes。')
    return {'openssh_line': line.encode('ascii'), 'blob_base64': blob.encode('ascii'),
            'raw_key': raw, 'raw_key_base64': base64.b64encode(raw).decode('ascii').encode('ascii')}


def _hits_in_stream(chunks, needles):
    """串流搜尋：跨區塊的邊界以重疊保留，避免漏掉被切開的字串。"""
    found = set()
    width = max(len(value) for value in needles.values())
    tail = b''
    for chunk in chunks:
        window = tail + chunk
        for name, value in needles.items():
            if value in window:
                found.add(name)
        tail = window[-(width - 1):] if width > 1 else b''
    return found


def _file_chunks(path):
    with open(path, 'rb') as stream:
        while True:
            block = stream.read(CHUNK)
            if not block:
                return
            yield block


def _readers():
    """取得 PyInstaller 的 CArchive 與 PYZ reader；PyInstaller 無法匯入時明確失敗（不略過）。"""
    try:
        readers = importlib.import_module('PyInstaller.archive.readers')
    except ImportError as exc:
        raise ValueError('檢查需要 PyInstaller（建置環境固定版本）才能解開封存。') from exc
    return readers.CArchiveReader, readers.ZlibArchiveReader


def _pyz_modules(pyz, label):
    """解出一個 PYZ 的全部模組（未壓縮資料）；任何讀取失敗都丟出 ValueError。"""
    try:
        return {name: pyz.extract(name, raw=True) for name in pyz.toc}
    except Exception as exc:  # PyInstaller 以自己的 ArchiveReadError 等型別回報；任何讀取失敗都封閉式拒絕。
        raise ValueError('PYZ 無法解析：' + label) from exc


def pyz_entries(path):
    """解開獨立的 PYZ 檔；無法解析即丟出 ValueError。"""
    _, zlib_reader = _readers()
    try:
        reader = zlib_reader(str(path))
    except Exception as exc:
        raise ValueError('PYZ 無法解析：' + path.name) from exc
    return _pyz_modules(reader, path.name)


def is_carchive_candidate(path):
    """判斷檔案是否應視為可執行封存：.exe 一律要求；其他 PE／ELF 只有在含 cookie 時才要求。"""
    if path.suffix.lower() == '.exe':
        return True
    with open(path, 'rb') as stream:
        head = stream.read(4)
    if not head.startswith(EXECUTABLE_HEADERS):
        return False
    return bool(_hits_in_stream(_file_chunks(path), {'cookie': COOKIE_MAGIC}))


def open_carchive(path):
    """打開可執行檔內嵌的 CArchive；無法解析（含 .exe 不是封存）即丟出 ValueError。"""
    carchive_reader, _ = _readers()
    try:
        return carchive_reader(str(path))
    except Exception as exc:
        raise ValueError('可執行封存無法解析：' + path.name) from exc


def _record(found, where, hits, evidence):
    if found:
        hits.update(found)
        evidence.setdefault('key_in', where)


def _scan_pyz(modules, label, needles, names, hits, evidence, counts):
    counts['pyz_archives_scanned'] += 1
    for name, data in modules.items():
        counts['pyz_modules_scanned'] += 1
        if name == base_channel.TEST_MODULE:
            names.add(name)
            evidence.setdefault('module_in', label + '!' + name)
        _record(_hits_in_stream([data], needles), label + '!' + name, hits, evidence)


def _scan_carchive(path, relative, needles, names, hits, evidence, counts):
    """逐一掃描 CArchive 條目：內嵌 PYZ（typecode 'z'）解開模組掃描，其餘條目解出後直接掃描。"""
    archive = open_carchive(path)
    counts['carchive_files_scanned'] += 1
    for name, info in archive.toc.items():
        counts['carchive_entries_scanned'] += 1
        where = relative + '!' + name
        if info[-1] == PYZ_TYPECODE:
            try:
                embedded = archive.open_embedded_archive(name)
            except Exception as exc:
                raise ValueError('內嵌 PYZ 無法解析：' + where) from exc
            _scan_pyz(_pyz_modules(embedded, where), where, needles, names, hits, evidence, counts)
            continue
        try:
            data = archive.extract(name)
        except Exception as exc:
            raise ValueError('內嵌封存條目無法解出：' + where) from exc
        _record(_hits_in_stream([data], needles), where, hits, evidence)


def _empty_counts():
    return {name: 0 for name in COUNTER_NAMES}


def scan_bundle(bundle, needles, counts):
    """掃描整個凍結目錄，計數寫入 counts。回傳 (找到的 needle 名稱, 證據, 模組名稱集合)。"""
    names = set()
    evidence = {}
    hits = set()
    for path in sorted(p for p in bundle.rglob('*') if p.is_file()):
        relative = path.relative_to(bundle).as_posix()
        if 'components/test_channel' in relative:
            names.add(base_channel.TEST_MODULE)
            evidence.setdefault('module_file', relative)
        if path.name == 'python-modules.json':
            try:
                rows = json.loads(path.read_text(encoding='utf-8')).get('modules', [])
            except (OSError, ValueError, AttributeError) as exc:
                raise ValueError('python-modules.json 無法解析。') from exc
            if any(isinstance(row, dict) and row.get('name') == base_channel.TEST_MODULE for row in rows):
                names.add(base_channel.TEST_MODULE)
        if path.suffix == '.pyz':
            _scan_pyz(pyz_entries(path), relative, needles, names, hits, evidence, counts)
        elif path.suffix == '.zip' and zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                for info in archive.infolist():
                    with archive.open(info) as member:
                        found = _hits_in_stream(iter(lambda: member.read(CHUNK), b''), needles)
                    _record(found, relative + '!' + info.filename, hits, evidence)
        if is_carchive_candidate(path):
            _scan_carchive(path, relative, needles, names, hits, evidence, counts)
        counts['loose_files_scanned'] += 1
        _record(_hits_in_stream(_file_chunks(path), needles), relative, hits, evidence)
    return hits, evidence, names


def declared_channel(bundle):
    """讀取凍結包內的 build-profile.json；沒有欄位視為 none，找不到 profile 即丟出 ValueError。"""
    profiles = [p for p in bundle.rglob('build-profile.json') if p.is_file()]
    if len(profiles) != 1:
        raise ValueError('凍結包應恰有一份 build-profile.json。')
    profile = json.loads(profiles[0].read_text(encoding='utf-8'))
    value = profile.get('test_channel', 'none')
    if value not in ('none', 'cpu-test'):
        raise ValueError('build-profile.json 的 test_channel 不合法。')
    return value


def _report(expected, declared, module_present, key_present, key_forms, evidence, counts, reasons):
    return dict(check='test-channel-isolation', schema_version=SCHEMA_VERSION, expected=expected, declared=declared,
                module_present=module_present, key_present=key_present, key_forms_found=sorted(key_forms),
                evidence=evidence, **counts, accepted=not reasons, reasons=reasons)


def check_bundle(bundle, *, expected, source_text):
    """依建置輸入 expected 核對凍結包；回傳可公開的報告（不含絕對路徑、私鑰或簽章）。"""
    bundle = Path(bundle)
    reasons = []
    needles = key_needles(source_text)
    declared = declared_channel(bundle)
    if declared != expected:
        reasons.append(f'build profile 宣告 {declared}，與建置輸入 {expected} 不符。')
    counts = _empty_counts()
    try:
        hits, evidence, names = scan_bundle(bundle, needles, counts)
    except ValueError as exc:
        # 解析失敗時仍回傳報告（已掃描的計數保留），不讓例外穿過 CLI 與建置流程。
        return _report(expected, declared, False, False, (), {}, counts, reasons + [str(exc)])
    if counts['carchive_files_scanned'] == 0:
        reasons.append('沒有找到可解析的可執行封存（CArchive），無法確認內嵌的 PYZ，掃描範圍為零。')
    if counts['pyz_archives_scanned'] == 0:
        reasons.append('沒有掃到任何 PYZ，掃描範圍為零，不視為通過。')
    module_present = base_channel.TEST_MODULE in names
    key_present = bool(hits)
    if expected == 'none':
        if module_present:
            reasons.append('正式包含測試政策模組。')
        if key_present:
            reasons.append('正式包含測試公鑰的位元組、Base64 或 OpenSSH 形式。')
    else:
        if not module_present:
            reasons.append('測試包缺少測試政策模組。')
        if not key_present:
            reasons.append('測試包缺少測試公鑰。')
    return _report(expected, declared, module_present, key_present, hits, evidence, counts, reasons)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--channel', choices=('none', 'cpu-test'),
                        help='預期的建置輸入；未給時讀 MARKITDOWN_BASE_CHANNEL')
    parser.add_argument('--output', type=Path, help='寫入 JSON 報告（新檔）')
    args = parser.parse_args(argv)
    expected = args.channel or base_channel.from_environment()
    try:
        report = check_bundle(args.bundle, expected=expected, source_text=SOURCE.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        report = dict(check='test-channel-isolation', schema_version=SCHEMA_VERSION, expected=expected,
                      accepted=False, reasons=[f'{type(exc).__name__}: {exc}'])
    text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.output is not None:
        if args.output.exists():
            parser.error('報告檔已存在；請選新路徑')
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding='utf-8')
    print(text, end='')
    return 0 if report['accepted'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
