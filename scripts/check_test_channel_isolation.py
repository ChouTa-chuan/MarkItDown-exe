"""凍結包的測試通道隔離檢查（B3-7b1-3）。

責任：確認成品只在應有的情況下含有測試政策模組與固定測試公鑰。
- 正式（none）包：不得含測試模組的任何記錄，也不得含公鑰的任何形式（原始 32 bytes、Base64 blob、OpenSSH 行）。
- 測試（cpu-test）包：必須含測試模組與公鑰，且 build profile 的 test_channel 宣告與建置輸入一致。

設計原因：
- 公鑰與模組名稱只從原始碼的文字解析，不匯入 test_channel，因此檢查本身不會把測試模組拉進任何程序。
- PYZ 內容用 PyInstaller 的 ZlibArchiveReader 解開（TOC 名稱與各模組的未壓縮資料），
  不靠猜 zlib 標頭；zip 成員也逐一讀出。解析失敗即拒絕（fail closed）。
- 報告只含相對路徑與布林，不含本機絕對路徑、私鑰或簽章內容。

用法：
  python scripts/check_test_channel_isolation.py --bundle dist/MarkItDownBase [--channel none|cpu-test] [--output report.json]
未給 --channel 時讀建置輸入 MARKITDOWN_BASE_CHANNEL（未設定即 none）。
"""
import argparse
import base64
import json
from pathlib import Path
import re
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import base_channel  # noqa: E402  標準庫模組，只用來解析建置輸入

SCHEMA_VERSION = 1
SOURCE = Path(__file__).resolve().parents[1] / base_channel.TEST_MODULE_PATH
KEY_PATTERN = re.compile(r"^PUBLIC_KEY_OPENSSH = '(ssh-ed25519 [A-Za-z0-9+/=]+)'", re.MULTILINE)
CHUNK = 4 * 1024 * 1024


def key_needles(source_text):
    """從測試政策原始碼解析固定公鑰，回傳要搜尋的三種形式（OpenSSH 行、Base64 blob、原始 32 bytes）。"""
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


def pyz_entries(path):
    """以 PyInstaller 的 reader 讀出 PYZ 的模組名稱與各模組未壓縮資料；無法解析即丟出 ValueError。"""
    try:
        from PyInstaller.archive.readers import ZlibArchiveReader
    except ImportError as exc:
        raise ValueError('檢查需要 PyInstaller（建置環境固定版本）才能解開 PYZ。') from exc
    try:
        reader = ZlibArchiveReader(str(path))
        return {name: reader.extract(name, raw=True) for name in reader.toc}
    except Exception as exc:  # PyInstaller 以自己的 ArchiveReadError 等型別回報；任何讀取失敗都封閉式拒絕。
        raise ValueError('PYZ 無法解析：' + path.name) from exc


def scan_bundle(bundle, needles):
    """掃描整個凍結目錄。回傳 (找到的 needle 名稱, 含 needle 的相對路徑, 模組名稱集合)。"""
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
            entries = pyz_entries(path)
            names.update(name for name in entries if name == base_channel.TEST_MODULE)
            for name, data in entries.items():
                found = _hits_in_stream([data], needles)
                if found:
                    hits |= found
                    evidence.setdefault('key_in', relative + '!' + name)
        elif path.suffix == '.zip' and zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                for info in archive.infolist():
                    with archive.open(info) as member:
                        found = _hits_in_stream(iter(lambda: member.read(CHUNK), b''), needles)
                    if found:
                        hits |= found
                        evidence.setdefault('key_in', relative + '!' + info.filename)
        found = _hits_in_stream(_file_chunks(path), needles)
        if found:
            hits |= found
            evidence.setdefault('key_in', relative)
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


def check_bundle(bundle, *, expected, source_text):
    """依建置輸入 expected 核對凍結包；回傳可公開的報告（不含絕對路徑、私鑰或簽章）。"""
    bundle = Path(bundle)
    reasons = []
    needles = key_needles(source_text)
    declared = declared_channel(bundle)
    if declared != expected:
        reasons.append(f'build profile 宣告 {declared}，與建置輸入 {expected} 不符。')
    hits, evidence, names = scan_bundle(bundle, needles)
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
    return dict(check='test-channel-isolation', schema_version=SCHEMA_VERSION, expected=expected, declared=declared,
                module_present=module_present, key_present=key_present,
                key_forms_found=sorted(hits), evidence=evidence, accepted=not reasons, reasons=reasons)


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
