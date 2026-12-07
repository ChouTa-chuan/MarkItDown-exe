"""B3-12b2 驗收：四語 Tesseract 傳遞目錄檢查（scripts/check_native_transfer.py）。

全部使用合成夾具：固定清單與契約放在暫存的 root 底下，內容由測試自行產生並算出雜湊，因此正例可以通過，
反例則逐一破壞一項規則。真實公開 tessdata 的雜湊只在最後一項測試中核對契約檔格式，不下載任何東西。
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts' / 'check_native_transfer.py'


def _load():
    spec = importlib.util.spec_from_file_location('check_native_transfer', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


transfer = _load()
LANGUAGES = transfer.LANGUAGES
MODEL_BYTES = {f'{language}.traineddata': f'model {language} bytes'.encode() for language in LANGUAGES}
MODEL_BYTES['LICENSE'] = b'tessdata license text'
EXE_BYTES = b'MZ synthetic tesseract candidate'
NOTICE_BYTES = {'alpha-LICENSE.txt': b'alpha notice text', 'beta-LICENSE.txt': b'beta notice text'}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _notice_records():
    return [dict(file=name, sha256=_sha(data), bytes=len(data)) for name, data in NOTICE_BYTES.items()]


class FixtureCase(unittest.TestCase):
    """建立合成的 root（契約與四語固定清單）與傳遞目錄；每項測試各自一份，互不影響。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.root = self.base / 'root'
        self.transfer = self.base / 'transfer'
        self.report = self.base / 'report' / 'native-transfer-report.json'
        self._write_root()
        self._write_transfer()

    def tearDown(self):
        self._tmp.cleanup()

    def _write_root(self):
        contract = dict(schema_version=1, source_archives=[dict(id='leptonica', sha256='a' * 64, bytes=1)],
                        toolchain_archive=dict(id='toolchain', sha256='b' * 64, bytes=2),
                        notices=_notice_records())
        contract_path = self.root / 'packaging' / 'native' / 'minimal-windows.json'
        contract_path.parent.mkdir(parents=True)
        contract_path.write_text(json.dumps(contract, indent=2), encoding='utf-8')
        self.contract = contract
        self.contract_sha = _sha(contract_path.read_bytes())
        fixed = dict(commit='c' * 40, files={name: _sha(data) for name, data in MODEL_BYTES.items()})
        four = self.root / 'src' / 'desktop_app' / 'data' / 'ocr-four-languages.json'
        four.parent.mkdir(parents=True)
        four.write_text(json.dumps(fixed, indent=2), encoding='utf-8')

    def _write_transfer(self):
        """寫出正確的傳遞目錄；反例測試再從這裡改動一項。"""
        exe_record = dict(file='tesseract.exe', sha256=_sha(EXE_BYTES), bytes=len(EXE_BYTES))
        self._put('candidate/tesseract.exe', EXE_BYTES)
        for name, data in NOTICE_BYTES.items():
            self._put('candidate/notices/' + name, data)
        provenance = dict(candidate=exe_record, source_contract_sha256=self.contract_sha)
        self._put('candidate/provenance.json', json.dumps(provenance).encode())
        for name, data in MODEL_BYTES.items():
            self._put('models/' + name, data)
        evidence = dict(cross_build_complete=True, source_contract_sha256=self.contract_sha,
                        source_archives=self.contract['source_archives'], toolchain_archive=self.contract['toolchain_archive'],
                        notices=self.contract['notices'], candidate=exe_record)
        self._put('build-evidence.json', json.dumps(evidence).encode())

    def _put(self, relative, data):
        target = self.transfer / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def check(self):
        return transfer.check_directory(self.transfer, root=self.root)

    def assertRejected(self, message_part=None):
        with self.assertRaises(transfer.TransferError) as caught:
            self.check()
        if message_part is not None:
            self.assertIn(message_part, str(caught.exception))


class AcceptanceTest(FixtureCase):
    def test_correct_transfer_is_accepted_with_exact_file_list(self):
        report = self.check()
        self.assertTrue(report['accepted'])
        self.assertEqual(report['check'], transfer.CHECK)
        paths = [entry['path'] for entry in report['files']]
        self.assertEqual(paths, sorted(transfer.expected_files(self.contract['notices'])))
        self.assertEqual(report['file_count'], len(paths))
        self.assertEqual(report['source_contract_sha256'], self.contract_sha)
        self.assertEqual(report['tessdata_commit'], 'c' * 40)
        for entry in report['files']:
            self.assertEqual(set(entry), {'path', 'bytes', 'sha256'})

    def test_report_is_written_exclusively_and_refuses_overwrite(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(transfer.main(['--dir', str(self.transfer), '--report', str(self.report)], root=self.root), 0)
        written = json.loads(self.report.read_text(encoding='utf-8'))
        self.assertTrue(written['accepted'])
        self.assertNotIn(str(self.base), self.report.read_text(encoding='utf-8'))
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(transfer.main(['--dir', str(self.transfer), '--report', str(self.report)], root=self.root), 1)
        self.assertIn('拒絕覆寫', err.getvalue())

    def test_rejected_transfer_still_writes_a_failure_report(self):
        (self.transfer / 'candidate' / 'extra.zip').write_bytes(b'PK')
        with contextlib.redirect_stderr(io.StringIO()):
            code = transfer.main(['--dir', str(self.transfer), '--report', str(self.report)], root=self.root)
        self.assertEqual(code, 1)
        written = json.loads(self.report.read_text(encoding='utf-8'))
        self.assertFalse(written['accepted'])
        self.assertIn('ZIP', written['error'])


class RejectionTest(FixtureCase):
    def test_extra_setup_installer_is_rejected(self):
        self._put('MarkItDownBase-Setup-0.1.0-windows-x64.exe', b'MZ setup')
        self.assertRejected('MarkItDown')

    def test_setup_like_name_without_product_prefix_is_rejected(self):
        self._put('candidate/installer-setup.exe', b'MZ setup')
        self.assertRejected('Setup')

    def test_extra_onnx_is_rejected(self):
        self._put('models/rec.onnx', b'onnx bytes')
        self.assertRejected('ONNX')

    def test_extra_zip_is_rejected(self):
        self._put('candidate/onnx-cpu-ocr-development.zip', b'PK zip bytes')
        self.assertRejected('ZIP')

    def test_worker_directory_is_rejected(self):
        self._put('MarkItDownOCRWorker/MarkItDownOCRWorker.exe', b'MZ worker')
        self.assertRejected('MarkItDown')

    def test_executable_other_than_tesseract_is_rejected(self):
        self._put('candidate/helper.exe', b'MZ helper')
        self.assertRejected('tesseract.exe 以外的執行檔')

    def test_wrong_model_hash_is_rejected(self):
        self._put('models/eng.traineddata', b'tampered eng model')
        self.assertRejected('tessdata 模型雜湊')

    def test_wrong_license_hash_is_rejected(self):
        self._put('models/LICENSE', b'changed license')
        self.assertRejected('LICENSE')

    def test_missing_language_is_rejected(self):
        (self.transfer / 'models' / 'kor.traineddata').unlink()
        self.assertRejected('缺少或多出檔案')

    def test_extra_language_is_rejected(self):
        self._put('models/deu.traineddata', b'extra language')
        self.assertRejected('額外的 traineddata')

    def test_executable_not_matching_evidence_is_rejected(self):
        self._put('candidate/tesseract.exe', b'MZ different bytes')
        self.assertRejected('tesseract.exe 與實際檔案不符')

    def test_provenance_candidate_hash_must_match_the_same_executable(self):
        provenance = dict(candidate=dict(file='tesseract.exe', sha256='0' * 64, bytes=len(EXE_BYTES)),
                          source_contract_sha256=self.contract_sha)
        self._put('candidate/provenance.json', json.dumps(provenance).encode())
        self.assertRejected('provenance.json 的 tesseract.exe')

    def test_contract_hash_in_evidence_must_match_the_fixed_contract(self):
        evidence = json.loads((self.transfer / 'build-evidence.json').read_text())
        evidence['source_contract_sha256'] = '1' * 64
        self._put('build-evidence.json', json.dumps(evidence).encode())
        self.assertRejected('來源契約雜湊')

    def test_notice_content_mismatch_is_rejected(self):
        self._put('candidate/notices/alpha-LICENSE.txt', b'altered notice')
        self.assertRejected('授權或來源文字')

    def test_symbolic_link_is_rejected(self):
        target = self.transfer / 'models' / 'eng.traineddata'
        link = self.transfer / 'models' / 'linked.traineddata'
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError):
            self.skipTest('此平台不允許建立符號連結')
        self.assertRejected('符號連結')

    def test_total_size_limit_is_enforced(self):
        with patch.object(transfer, 'MAX_TOTAL_BYTES', 16):
            self.assertRejected('64 MiB')

    def test_size_constant_is_exactly_64_mib(self):
        self.assertEqual(transfer.MAX_TOTAL_BYTES, 64 * 1024 * 1024)

    def test_existing_report_is_never_overwritten(self):
        self.report.parent.mkdir(parents=True)
        self.report.write_text('keep me', encoding='utf-8')
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(transfer.main(['--dir', str(self.transfer), '--report', str(self.report)], root=self.root), 1)
        self.assertEqual(self.report.read_text(encoding='utf-8'), 'keep me')

    def test_fixed_list_is_exactly_the_reviewed_set(self):
        names = transfer.expected_files(self.contract['notices'])
        self.assertEqual(len(names), 4 + 1 + 3 + len(NOTICE_BYTES))
        self.assertIn('build-evidence.json', names)
        self.assertNotIn('models/vie.traineddata', names)


class RealContractTest(unittest.TestCase):
    """真實契約的格式核對（不讀傳遞目錄）：固定清單必須正好是四語加 LICENSE，且契約可被讀取。"""

    def test_real_four_language_list_matches_the_reviewed_names(self):
        fixed = transfer.load_fixed_sources(ROOT)
        self.assertEqual(set(fixed['tessdata_files']), {f'{language}.traineddata' for language in LANGUAGES} | {'LICENSE'})
        self.assertRegex(fixed['tessdata_commit'], r'^[0-9a-f]{40}$')
        self.assertRegex(fixed['contract_sha'], r'^[0-9a-f]{64}$')


if __name__ == '__main__':
    unittest.main()
