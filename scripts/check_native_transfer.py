"""四語 Tesseract 測試通道的跨 job 傳遞目錄檢查（B3-12b2）。

責任（由 windows-cpu-test-catalog.yml 呼叫）：
- native_inputs job 在 Linux 交叉建置後組出 out/native-transfer/，上傳前執行一次。
- build_and_verify job 下載同一個 run 的 artifact 後，在建置前再執行一次。
- 只接受一組固定檔案：四語 traineddata 與 LICENSE（雜湊等於公開 tessdata 的固定值）、唯一的 candidate/tesseract.exe、
  candidate/provenance.json、契約內的 notices，以及 build-evidence.json。多出或缺少任何檔案都拒絕。
- 一律拒絕 Setup、ZIP、ONNX、MSI、worker 與 MarkItDown 產品目錄、tesseract.exe 以外的執行檔、額外的 traineddata、
  符號連結、非一般檔案，以及總量超過 64 MiB 的目錄。
- 交叉核對：build-evidence.json 與 provenance 綁定同一份 tesseract.exe（SHA-256 與長度）與同一份固定來源契約的雜湊。

設計原因與限制：
- 只用標準函式庫，並以 `python -I` 執行；不 import desktop_app，也不讀工作樹中其他模組。固定值直接讀取
  packaging/native/minimal-windows.json 與 src/desktop_app/data/ocr-four-languages.json 兩份契約。
- 本檢查只證明「傳遞的位元組與固定來源一致」。它不證明 Windows 可執行、不構成授權或再散布核准；
  這些由後續的安裝、驗收與授權門檻負責。
- 報告只含相對路徑、大小、雜湊、固定的 tessdata commit 與契約雜湊，不含絕對路徑或檔案內容。
- 報告以獨占方式新建；既有檔案拒絕覆寫。被拒絕時仍會寫入 accepted=false 的報告，方便查看失敗原因。
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_RELATIVE = Path('packaging/native/minimal-windows.json')
FOUR_LANGUAGE_RELATIVE = Path('src/desktop_app/data/ocr-four-languages.json')
SCHEMA_VERSION = 1
CHECK = 'cpu-test-native-transfer'
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_JSON_BYTES = 4 * 1024 * 1024
CHUNK = 64 * 1024
LANGUAGES = ('chi_tra', 'eng', 'jpn', 'kor')
CANDIDATE_EXE = 'candidate/tesseract.exe'
PROVENANCE = 'candidate/provenance.json'
EVIDENCE = 'build-evidence.json'
LICENSE = 'models/LICENSE'
ALLOWED_DIRECTORIES = frozenset({'candidate', 'candidate/notices', 'models'})
FORBIDDEN_SUFFIXES = ('.zip', '.onnx', '.msi')


class TransferError(Exception):
    """傳遞目錄被拒絕。訊息只能是固定的中文說明，不含路徑、檔案內容或雜湊以外的輸入。"""


def _digest(path):
    """串流計算一般檔案的 SHA-256 與位元組長度；符號連結與非一般檔案在走訪時已被拒絕。"""
    digest = hashlib.sha256()
    size = 0
    with path.open('rb') as source:
        while block := source.read(CHUNK):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def _json(path, label):
    """讀取不超過上限的 JSON 物件；編碼、語法或型別錯誤只回報固定訊息。"""
    if path.is_symlink() or not path.is_file():
        raise TransferError(f'{label}不存在或不是一般檔案。')
    if not 0 < path.stat().st_size <= MAX_JSON_BYTES:
        raise TransferError(f'{label}大小超出限制。')
    try:
        value = json.loads(path.read_bytes().decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        raise TransferError(f'{label}不是有效的 UTF-8 JSON。') from None
    if not isinstance(value, dict):
        raise TransferError(f'{label}格式無效。')
    return value


def load_fixed_sources(root):
    """讀取固定來源：來源契約（含雜湊）與四語公開 tessdata 的 commit 與各檔 SHA-256。"""
    contract_path = root / CONTRACT_RELATIVE
    if contract_path.is_symlink() or not contract_path.is_file():
        raise TransferError('固定來源契約不存在。')
    contract_sha = _digest(contract_path)[0]
    contract = _json(contract_path, '固定來源契約')
    try:
        sources = contract['source_archives']
        toolchain = contract['toolchain_archive']
        notices = contract['notices']
    except KeyError:
        raise TransferError('固定來源契約缺少必要欄位。') from None
    if not isinstance(notices, list) or not notices:
        raise TransferError('固定來源契約的授權清單無效。')
    for notice in notices:
        if not isinstance(notice, dict) or not isinstance(notice.get('file'), str) or '/' in notice['file'] or notice['file'] in ('', '.', '..'):
            raise TransferError('固定來源契約的授權檔名無效。')
    fixed = _json(root / FOUR_LANGUAGE_RELATIVE, '四語固定清單')
    files = fixed.get('files')
    expected_names = {f'{language}.traineddata' for language in LANGUAGES} | {'LICENSE'}
    if not isinstance(files, dict) or set(files) != expected_names:
        raise TransferError('四語固定清單與預期不符。')
    if not isinstance(fixed.get('commit'), str):
        raise TransferError('四語固定清單缺少 tessdata commit。')
    return dict(contract_sha=contract_sha, source_archives=sources, toolchain=toolchain, notices=notices,
                tessdata_commit=fixed['commit'], tessdata_files=files)


def expected_files(notices):
    """傳遞目錄唯一允許的檔案集合；任何增減都不在此清單內。"""
    names = {CANDIDATE_EXE, PROVENANCE, EVIDENCE, LICENSE}
    names |= {f'models/{language}.traineddata' for language in LANGUAGES}
    names |= {f"candidate/notices/{notice['file']}" for notice in notices}
    return frozenset(names)


def _inventory(directory):
    """走訪傳遞目錄，拒絕符號連結與非一般檔案；回傳 (目錄相對路徑集合, {相對路徑: 絕對路徑})。"""
    if directory.is_symlink() or not directory.is_dir():
        raise TransferError('傳遞目錄不存在或不是一般目錄。')
    dirs, files = set(), {}
    for current, dirnames, filenames in os.walk(directory, followlinks=False):
        here = Path(current)
        for name in dirnames:
            path = here / name
            if path.is_symlink():
                raise TransferError('傳遞目錄含符號連結。')
            dirs.add(path.relative_to(directory).as_posix())
        for name in filenames:
            path = here / name
            if path.is_symlink() or not path.is_file():
                raise TransferError('傳遞目錄含符號連結或非一般檔案。')
            files[path.relative_to(directory).as_posix()] = path
    return dirs, files


def _reject_forbidden(dirs, files, expected):
    """先以名稱拒絕明顯不該出現的內容，讓錯誤訊息指出類別而不是只說檔案集合不符。"""
    for rel in sorted([*dirs, *files]):
        lowered = rel.casefold()
        name = lowered.rsplit('/', 1)[-1]
        if 'markitdown' in lowered:
            raise TransferError('傳遞目錄含 MarkItDown 產品檔案或目錄（Setup、worker 或主程式）。')
        if name.endswith(FORBIDDEN_SUFFIXES):
            raise TransferError('傳遞目錄含禁止的封裝格式（ZIP、ONNX 或 MSI）。')
        if 'setup' in name and name.endswith('.exe'):
            raise TransferError('傳遞目錄含 Setup 安裝檔。')
        if name.endswith('.exe') and rel != CANDIDATE_EXE:
            raise TransferError('傳遞目錄含 tesseract.exe 以外的執行檔。')
        if name.endswith('.traineddata') and rel not in expected:
            raise TransferError('傳遞目錄含額外的 traineddata。')


def _check_evidence(evidence, provenance, fixed, exe):
    """build-evidence.json 與 provenance 必須綁定同一份固定來源與同一個 tesseract.exe。"""
    exe_sha, exe_bytes = exe
    if evidence.get('cross_build_complete') is not True:
        raise TransferError('build-evidence.json 未宣告交叉建置完成。')
    if evidence.get('source_contract_sha256') != fixed['contract_sha']:
        raise TransferError('build-evidence.json 的來源契約雜湊與固定契約不符。')
    if provenance.get('source_contract_sha256') != fixed['contract_sha']:
        raise TransferError('candidate/provenance.json 的來源契約雜湊與固定契約不符。')
    for key, expected in (('source_archives', fixed['source_archives']), ('toolchain_archive', fixed['toolchain']),
                          ('notices', fixed['notices'])):
        if evidence.get(key) != expected:
            raise TransferError('build-evidence.json 的固定輸入與契約不符。')
    candidate = evidence.get('candidate')
    if not isinstance(candidate, dict) or candidate.get('file') != 'tesseract.exe':
        raise TransferError('build-evidence.json 缺少 tesseract.exe 紀錄。')
    if candidate.get('sha256') != exe_sha or candidate.get('bytes') != exe_bytes:
        raise TransferError('build-evidence.json 的 tesseract.exe 與實際檔案不符。')
    recorded = provenance.get('candidate')
    if not isinstance(recorded, dict) or recorded.get('sha256') != exe_sha or recorded.get('bytes') != exe_bytes:
        raise TransferError('candidate/provenance.json 的 tesseract.exe 與實際檔案不符。')


def check_directory(directory, *, root=ROOT):
    """檢查傳遞目錄並回傳可公開的報告；任何規則不符即拋出 TransferError。"""
    directory = Path(directory)
    fixed = load_fixed_sources(root)
    dirs, files = _inventory(directory)
    expected = expected_files(fixed['notices'])
    _reject_forbidden(dirs, files, expected)
    total = sum(path.stat().st_size for path in files.values())
    if total > MAX_TOTAL_BYTES:
        raise TransferError('傳遞目錄總量超過 64 MiB。')
    if dirs != ALLOWED_DIRECTORIES:
        raise TransferError('傳遞目錄的子目錄與固定清單不符。')
    if set(files) != expected:
        raise TransferError('傳遞目錄的檔案集合與固定清單不符（缺少或多出檔案）。')
    hashes = {rel: _digest(path) for rel, path in files.items()}
    _check_evidence(_json(files[EVIDENCE], 'build-evidence.json'), _json(files[PROVENANCE], 'candidate/provenance.json'),
                    fixed, hashes[CANDIDATE_EXE])
    for language in LANGUAGES:
        if hashes[f'models/{language}.traineddata'][0] != fixed['tessdata_files'][f'{language}.traineddata']:
            raise TransferError('tessdata 模型雜湊與固定值不符。')
    if hashes[LICENSE][0] != fixed['tessdata_files']['LICENSE']:
        raise TransferError('tessdata LICENSE 雜湊與固定值不符。')
    for notice in fixed['notices']:
        rel = f"candidate/notices/{notice['file']}"
        if hashes[rel] != (notice.get('sha256'), notice.get('bytes')):
            raise TransferError('授權或來源文字的雜湊或長度與固定契約不符。')
    entries = [dict(path=rel, bytes=hashes[rel][1], sha256=hashes[rel][0]) for rel in sorted(hashes)]
    return dict(check=CHECK, schema_version=SCHEMA_VERSION, accepted=True, tessdata_commit=fixed['tessdata_commit'],
                source_contract_sha256=fixed['contract_sha'], file_count=len(entries),
                total_bytes=sum(entry['bytes'] for entry in entries), files=entries)


def write_report(path, report):
    """報告以獨占方式新建；既有檔案拒絕覆寫。"""
    if path.exists() or path.is_symlink():
        raise TransferError('報告檔已存在，拒絕覆寫。')
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + '\n'
    with path.open('x', encoding='utf-8', newline='\n') as target:
        target.write(text)


def main(argv=None, *, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dir', type=Path, required=True, help='要檢查的傳遞目錄（out/native-transfer）')
    parser.add_argument('--report', type=Path, required=True, help='新的報告檔；既有檔案拒絕覆寫')
    args = parser.parse_args(argv)
    if args.report.exists() or args.report.is_symlink():
        print('傳遞檢查被拒絕：報告檔已存在，拒絕覆寫。', file=sys.stderr)
        return 1
    try:
        report = check_directory(args.dir, root=root)
        code = 0
    except TransferError as exc:
        report = dict(check=CHECK, schema_version=SCHEMA_VERSION, accepted=False, error=str(exc))
        code = 1
        print('傳遞檢查被拒絕：' + str(exc), file=sys.stderr)
    except OSError:
        report = dict(check=CHECK, schema_version=SCHEMA_VERSION, accepted=False, error='讀取傳遞目錄或固定契約失敗。')
        code = 1
        print('傳遞檢查被拒絕：讀取傳遞目錄或固定契約失敗。', file=sys.stderr)
    try:
        write_report(args.report, report)
    except (TransferError, OSError):
        print('傳遞檢查報告無法寫入。', file=sys.stderr)
        return 1
    if code == 0:
        print(json.dumps(dict(accepted=True, file_count=report['file_count'], total_bytes=report['total_bytes']),
                         sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
