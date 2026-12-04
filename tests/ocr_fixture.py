"""B3-6a 單元測試共用的假模型資產。

只用於驗證流程（大小、雜湊、字表推導、https、上限），不代表官方檔案；真實檔案取得待 hosted Windows 驗證。
授權附件與模型說明沿用 repo 內的真實檔案，因此 pin 的 license／note 欄位取自真實固定值。
"""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
REAL_PIN = ROOT/'packaging/ocr-models/ppocrv6-small-rec.json'
REVISION = 'b8f84f0b80c529de40b4fbb3544b84fa7233a513'
FAKE_ONNX = b'fake onnx bytes for unit tests only'
FAKE_YML = 'PostProcess:\n  character_dict:\n  - 一\n  - 二\n  - 三\n'.encode('utf-8')
FAKE_KEYS = '一\n二\n三\n'.encode('utf-8')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fake_pin():
    """與真實 pin 同結構的假固定值；字表三行，CTC 類別為 5。"""
    real = json.loads(REAL_PIN.read_text(encoding='utf-8'))
    base = f'https://huggingface.co/fake/repo'
    return {
        'schema_version': 1, 'model': 'fake', 'source': {'repo': 'fake/repo', 'revision': REVISION, 'evidence': 'fake'},
        'files': {
            'inference.onnx': {'url': f'{base}/resolve/{REVISION}/inference.onnx',
                               'bytes': len(FAKE_ONNX), 'sha256': sha(FAKE_ONNX)},
            'inference.yml': {'url': f'{base}/raw/{REVISION}/inference.yml',
                              'bytes': len(FAKE_YML), 'sha256': sha(FAKE_YML)},
        },
        'keys': {'file': 'ppocrv6-small-rec-keys.txt', 'derived_from': 'fake', 'lines': 3,
                 'bytes': len(FAKE_KEYS), 'sha256': sha(FAKE_KEYS)},
        'ctc_output_classes': 5,
        'license': real['license'],
        'note': real['note'],
    }


def write_models(directory):
    """在 directory 寫入假模型目錄（ONNX、yml、字表）。"""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    (directory/'inference.onnx').write_bytes(FAKE_ONNX)
    (directory/'inference.yml').write_bytes(FAKE_YML)
    (directory/'ppocrv6-small-rec-keys.txt').write_bytes(FAKE_KEYS)
    return directory


class FakeResponse:
    """模擬 urllib 回應：支援 read(n)、geturl() 與 with 語法。"""

    def __init__(self, data, final_url):
        self.data = data
        self.position = 0
        self.final_url = final_url

    def read(self, size=-1):
        end = len(self.data) if size is None or size < 0 else self.position + size
        chunk = self.data[self.position:end]
        self.position += len(chunk)
        return chunk

    def geturl(self):
        return self.final_url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_opener(payloads, redirects=None):
    """依網址回傳 payloads 中的位元組；redirects 可指定重新導向後的最終網址。"""
    redirects = redirects or {}
    calls = []

    def opener(url, timeout):
        calls.append(url)
        if url not in payloads:
            raise OSError('unexpected url in test: ' + url)
        return FakeResponse(payloads[url], redirects.get(url, url))
    opener.calls = calls
    return opener


def fake_payloads(pin=None):
    """與 fake_pin() 對應的網址與位元組。"""
    pin = pin or fake_pin()
    return {pin['files']['inference.onnx']['url']: FAKE_ONNX,
            pin['files']['inference.yml']['url']: FAKE_YML}
