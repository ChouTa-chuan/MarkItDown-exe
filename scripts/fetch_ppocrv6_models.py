"""取得並核對固定版官方 PP-OCRv6 small 識別模型（ONNX）與由 yml 推導的字表（B3-6a）。

責任與設計原因：
- 固定值只來自 packaging/ocr-models/ppocrv6-small-rec.json（revision、網址、大小、SHA-256、字表行數）。
  任何不符都明確失敗，不跳過、不沿用舊檔。
- 只在建置時執行（CI 或本機建置環境），不在 worker 執行期連網；執行期只讀取已驗證的受管資產。
- 只接受 https；重新導向後的最終網址也必須是 https。
- 串流讀取並同時計算大小與 SHA-256，超過上限（預設 32 MiB）即中止。不使用 models.py 的 digest()，
  因其上限為 16 MiB，而 v6 ONNX 約 21 MB。
- 先寫入同目錄的暫存檔，通過大小與雜湊才以 os.replace 放到輸出目錄，因此不會留下半成品。
- 字表以 yml 的 PostProcess.character_dict 推導，做法與 docs/.../b3b5.../official_check.py 相同；
  RapidOCR 讀入時會自行加上 blank 與空白，所以字表行數 + 2 應等於 ONNX 的 CTC 輸出類別數。

限制：
- 真實檔案取得：2026-12-04 的雲端環境曾無法連到 huggingface.co（回 CONNECT 403）；2026-12-12 同一類雲端環境已能連線，
  以本腳本實際下載並通過大小與 SHA-256 核對（證據見 docs/development-records/runs/b3-6d1-public-zh-hans-scan-2026-12-12）。
  仍須待 hosted Windows 實跑確認。
- 本模組不判斷授權是否足夠；授權揭露與待確認事項見 packaging/ocr-models/MODEL-NOTICE.md。
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PIN = ROOT / 'packaging/ocr-models/ppocrv6-small-rec.json'
ONNX_NAME = 'inference.onnx'
YML_NAME = 'inference.yml'
MAX_BYTES = 32 * 1024 * 1024
TIMEOUT_SECONDS = 60
ALLOWED_HOSTS = {'huggingface.co'}
BLOCK = 1024 * 1024


class ModelError(ValueError):
    """固定模型資產不符（網址、大小、雜湊、字表或 yml 結構）時丟出；呼叫端不得略過。"""


def require_https(url):
    parts = urlsplit(url)
    if parts.scheme != 'https' or not parts.hostname:
        raise ModelError('只接受 https 網址')


def _is_sha(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def load_pin(path=DEFAULT_PIN):
    """讀取固定值並檢查結構；網址必須是 https 且位於允許的主機，且網址內含固定 revision。"""
    value = json.loads(Path(path).read_text(encoding='utf-8'))
    if value.get('schema_version') != 1:
        raise ModelError('固定值版本不符')
    revision = value['source']['revision']
    if len(revision) != 40 or any(c not in '0123456789abcdef' for c in revision):
        raise ModelError('revision 必須為完整 40 位小寫十六進位')
    if set(value['files']) != {ONNX_NAME, YML_NAME}:
        raise ModelError('固定檔案清單不符')
    for name, row in value['files'].items():
        require_https(row['url'])
        if urlsplit(row['url']).hostname not in ALLOWED_HOSTS or revision not in row['url']:
            raise ModelError(f'網址主機或 revision 不符：{name}')
        if type(row['bytes']) is not int or row['bytes'] <= 0 or row['bytes'] > MAX_BYTES or not _is_sha(row['sha256']):
            raise ModelError(f'固定大小或雜湊格式錯誤：{name}')
    keys = value['keys']
    if type(keys['lines']) is not int or keys['lines'] <= 0 or not _is_sha(keys['sha256']):
        raise ModelError('字表固定值格式錯誤')
    if value['ctc_output_classes'] != keys['lines'] + 2:
        raise ModelError('CTC 輸出類別數須等於字表行數加 2（blank 與空白）')
    return value


def file_digest(path):
    """無上限的串流雜湊；回傳 (sha256 十六進位, 位元組數)。"""
    digest = hashlib.sha256()
    size = 0
    with Path(path).open('rb') as source:
        while block := source.read(BLOCK):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def check_file(path, size, sha256, label):
    """核對一般檔案（不接受符號連結）的大小與 SHA-256；不符即丟出錯誤。"""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ModelError(f'缺少或不是一般檔案：{label}')
    digest, actual = file_digest(path)
    if actual != size or digest != sha256:
        raise ModelError(f'大小或 SHA-256 與固定值不符：{label}')


def derive_keys(yml_bytes):
    """由 inference.yml 推導字表：每項一行、UTF-8、LF 結尾；回傳 (位元組, 項目數)。

    項目含換行或為空會使逐行格式失真，直接拒絕。
    """
    # 延後匯入：只有建置字表時才需要 PyYAML；基本包的 spec 只 import 本模組的其他函式，不應因此失敗。
    import yaml
    try:
        data = yaml.safe_load(yml_bytes.decode('utf-8'))
    except (UnicodeDecodeError, yaml.YAMLError) as exc:
        raise ModelError('inference.yml 無法解析') from exc
    try:
        entries = data['PostProcess']['character_dict']
    except (KeyError, TypeError) as exc:
        raise ModelError('inference.yml 缺少 PostProcess.character_dict') from exc
    if not isinstance(entries, list) or not entries:
        raise ModelError('字表必須是非空清單')
    items = [str(item) for item in entries]
    if any(not item or '\n' in item or '\r' in item for item in items):
        raise ModelError('字表項目為空或含換行')
    return ''.join(f'{item}\n' for item in items).encode('utf-8'), len(items)


def verify_model_files(directory, pin):
    """離線核對模型目錄：ONNX 與 yml 的大小和雜湊、字表檔的大小與雜湊，並由 yml 重推字表比對。"""
    directory = Path(directory)
    # 目錄只能含固定的三個檔案；多出的檔案（含未完成的暫存檔）一律拒絕，不靜默忽略。
    expected = {ONNX_NAME, YML_NAME, pin['keys']['file']}
    if directory.is_symlink() or not directory.is_dir() or {p.name for p in directory.iterdir()} != expected:
        raise ModelError('模型目錄內容與固定清單不符（缺檔或多出未登記檔案）')
    check_file(directory/ONNX_NAME, pin['files'][ONNX_NAME]['bytes'], pin['files'][ONNX_NAME]['sha256'], ONNX_NAME)
    check_file(directory/YML_NAME, pin['files'][YML_NAME]['bytes'], pin['files'][YML_NAME]['sha256'], YML_NAME)
    keys_name = pin['keys']['file']
    check_file(directory/keys_name, pin['keys']['bytes'], pin['keys']['sha256'], keys_name)
    derived, count = derive_keys((directory/YML_NAME).read_bytes())
    if count != pin['keys']['lines']:
        raise ModelError('字表行數與固定值不符')
    if (directory/keys_name).read_bytes() != derived:
        raise ModelError('字表檔與 inference.yml 推導結果不一致')


def _write_atomic(target, data):
    """先寫同目錄暫存檔並 fsync，再以 os.replace 取代；失敗時清除暫存檔。"""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.part-', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _download(url, target, spec, name, opener, progress, max_bytes):
    require_https(url)
    if spec['bytes'] > max_bytes:
        raise ModelError(f'固定大小超過上限：{name}')
    digest = hashlib.sha256()
    total = 0
    temporary = None
    try:
        with opener(url, timeout=TIMEOUT_SECONDS) as response:
            # 重新導向後的最終網址也必須是 https，避免被導到明文或非預期來源。
            require_https(response.geturl())
            with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.part-', delete=False) as stream:
                temporary = Path(stream.name)
                while block := response.read(BLOCK):
                    total += len(block)
                    if total > max_bytes:
                        raise ModelError(f'超過大小上限：{name}')
                    digest.update(block)
                    stream.write(block)
                    progress(f'下載 {name}：{total // 1024} KiB')
                stream.flush()
                os.fsync(stream.fileno())
        if total != spec['bytes'] or digest.hexdigest() != spec['sha256']:
            raise ModelError(f'大小或 SHA-256 與固定值不符：{name}')
        os.replace(temporary, target)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def fetch(pin, output, *, opener=urllib.request.urlopen, progress=lambda text: None, max_bytes=MAX_BYTES):
    """下載固定模型與 yml、推導字表，最後以離線規則重驗整個目錄。

    輸出目錄必須是新目錄，避免覆寫既有檔案。任何一步失敗都丟出錯誤，不留下已放到最終名稱的未驗證檔案。
    """
    output = Path(output)
    if output.exists():
        raise FileExistsError('輸出目錄已存在；請指定新目錄')
    output.mkdir(parents=True)
    for name in (ONNX_NAME, YML_NAME):
        _download(pin['files'][name]['url'], output/name, pin['files'][name], name, opener, progress, max_bytes)
    derived, count = derive_keys((output/YML_NAME).read_bytes())
    if count != pin['keys']['lines']:
        raise ModelError('字表行數與固定值不符')
    _write_atomic(output/pin['keys']['file'], derived)
    verify_model_files(output, pin)
    progress('模型、yml 與字表已全部驗證完成。')
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='新的輸出目錄（不得已存在）')
    parser.add_argument('--pin', type=Path, default=DEFAULT_PIN, help='固定值 JSON，預設為 packaging/ocr-models 內的版本')
    args = parser.parse_args()
    pin = load_pin(args.pin)
    fetch(pin, args.output, progress=lambda text: print(text, flush=True))
    print(json.dumps(dict(output=str(args.output), files=[ONNX_NAME, YML_NAME, pin['keys']['file']],
                          revision=pin['source']['revision']), ensure_ascii=False))


if __name__ == '__main__':
    main()
