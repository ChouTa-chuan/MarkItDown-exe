"""B3-7b2-2 驗收：PR 上的臨時金鑰演練（scripts/cpu_test_channel_rehearsal.py）。

測試用 cryptography 產生與 ssh-keygen 相同格式的一次性 Ed25519 金鑰，因為 Linux 開發環境不一定有 ssh-keygen。
`generate_ephemeral_key` 的真實 ssh-keygen 路徑只在工具存在時執行；不存在時該案例會明確失敗或跳過，
不會被當成通過（跳過的案例會在證據中標明）。
"""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from desktop_app.components.catalog import CatalogError, CatalogVerifier

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
TEMPLATE = ROOT / 'packaging' / 'cpu-test-channel' / 'component-template.json'
PUBLISHED = ROOT / 'packaging' / 'cpu-test-channel' / 'published-revisions.json'
COMMIT = 'a' * 40
RUN_ID = '77'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rehearsal = load('cpu_test_channel_rehearsal', SCRIPTS / 'cpu_test_channel_rehearsal.py')
records = load('make_cpu_test_build_records', SCRIPTS / 'make_cpu_test_build_records.py')
packager = load('package_cpu_worker', SCRIPTS / 'package_cpu_worker.py')


def quiet(function, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return function(*args, **kwargs)


class RehearsalCase(unittest.TestCase):
    """每個案例都產生獨立的 ZIP、紀錄與金鑰，避免狀態互相影響。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        bundle = self.dir / 'bundle'
        (bundle / 'worker').mkdir(parents=True)
        (bundle / 'worker' / 'onnx_worker.exe').write_bytes(b'MZ fake worker')
        (bundle / 'rec.onnx').write_bytes(bytes(range(200)))
        package_dir = self.dir / 'package'
        # 合成 bundle 不含官方 v6 模型；OCR 資產核對由 test_ocr_model_prepare.PackagedOcrBundleTests 覆蓋。
        with patch.object(packager, 'verify_ocr_bundle', return_value={}):
            quiet(packager.package, bundle.resolve(), package_dir.resolve())
        descriptor_path = package_dir / 'component.json'
        descriptor = json.loads(descriptor_path.read_text(encoding='utf-8'))
        descriptor['platforms'] = ['windows']
        descriptor_path.write_text(json.dumps(descriptor, ensure_ascii=False), encoding='utf-8')
        self.zip_path = package_dir / records.PACKAGE_FILE_NAME
        template = records.load_template(TEMPLATE)
        run = records.check_run(RUN_ID, '1', COMMIT)
        self.build_record = self.dir / 'build-record.json'
        self.verify_record = self.dir / 'verify-record.json'
        quiet(records.build_mode, template, descriptor_path, self.zip_path, run, self.build_record)
        quiet(records.verify_mode, template, self.zip_path, run, self.verify_record)
        self.key = Ed25519PrivateKey.generate()
        self.private = self.key.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption())
        self.public_line = self.key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode('ascii')
        self.signer = rehearsal.load_signer()
        self.work = self.dir / 'work'
        self.work.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def run_with(self, *, zip_path=None, commit=COMMIT, public_line=None, private=None):
        return quiet(rehearsal.run_rehearsal, signer=self.signer, private=private or self.private,
                     public_line=public_line or self.public_line, zip_path=zip_path or self.zip_path,
                     template=TEMPLATE, build_record=self.build_record, verify_record=self.verify_record,
                     published=PUBLISHED, work=self.work, run_id=RUN_ID, run_attempt='1', commit=commit)


class RehearsalAcceptanceTest(RehearsalCase):
    def test_full_rehearsal_is_accepted_with_each_check_true(self):
        report = self.run_with()
        self.assertTrue(report['accepted'], report['reasons'])
        self.assertEqual(report['signing_exit_code'], 0)
        self.assertTrue(report['temporary_policy_accepted'])
        self.assertTrue(report['pairing_matches'])
        self.assertTrue(report['unpaired_rejected'])
        self.assertTrue(report['builtin_policy_rejected'])
        self.assertTrue(report['synthetic_github_metadata'])
        self.assertEqual(report['key_source'], 'ssh-keygen-ephemeral')
        self.assertEqual(report['reasons'], [])

    def test_report_contains_only_public_material(self):
        report = self.run_with()
        text = json.dumps(report, ensure_ascii=False)
        self.assertNotIn('PRIVATE KEY', text)
        self.assertNotIn(self.private.decode('ascii').split('\n')[1], text)
        self.assertTrue(report['key_fingerprint'].startswith('SHA256:'))

    def test_builtin_policy_rejection_is_recorded_with_class_name_only(self):
        report = self.run_with()
        self.assertIn(report['builtin_rejection'], ('CatalogError', 'CatalogRevokedError', 'CatalogValidityError'))


class RehearsalNegativeTest(RehearsalCase):
    def test_signing_with_mismatched_commit_is_refused(self):
        report = self.run_with(commit='b' * 40)
        self.assertFalse(report['accepted'])
        self.assertNotEqual(report['signing_exit_code'], 0)
        self.assertIn('臨時金鑰簽署被拒絕。', report['reasons'])

    def test_zip_that_differs_from_the_signed_catalog_is_reported_unpaired(self):
        # 目錄是用原本的 ZIP 紀錄簽出的；這裡換成內容不同的另一份 ZIP，模擬「目錄與 ZIP 不是同一次建置」。
        other = self.dir / 'other' / records.PACKAGE_FILE_NAME
        other.parent.mkdir()
        changed = bytearray(self.zip_path.read_bytes())
        changed[-1] ^= 0x01
        other.write_bytes(bytes(changed))
        report = self.run_with(zip_path=other)
        self.assertFalse(report['pairing_matches'])
        self.assertFalse(report['accepted'])
        self.assertIn('目錄宣告的 ZIP 雜湊或長度與本次建置的 ZIP 不符。', report['reasons'])

    def test_wrong_public_key_for_the_private_key_is_refused_by_signer(self):
        other = Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH)
        report = self.run_with(public_line=other.decode('ascii'))
        self.assertFalse(report['accepted'])
        self.assertIn('臨時金鑰簽署被拒絕。', report['reasons'])

    def test_temporary_policy_only_accepts_catalogs_signed_by_its_key(self):
        envelope_path = self.work / 'cpu-test-catalog.json'
        self.run_with()
        self.assertTrue(envelope_path.is_file())
        other_key = Ed25519PrivateKey.generate()
        other_line = other_key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode('ascii')
        with self.assertRaises(CatalogError):
            CatalogVerifier(rehearsal.temporary_policy(other_line)).load(envelope_path.read_bytes())


class RehearsalKeyTest(unittest.TestCase):
    def test_missing_ssh_keygen_is_an_explicit_failure_not_a_pass(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(rehearsal.shutil, 'which', return_value=None):
            with self.assertRaises(rehearsal.RehearsalError) as caught:
                rehearsal.generate_ephemeral_key(Path(tmp))
        self.assertIn('找不到 ssh-keygen', str(caught.exception))

    def test_generate_reads_ssh_keygen_output_and_drops_the_comment(self):
        """不依賴本機工具：以假的 ssh-keygen 寫出 OpenSSH 格式檔案，驗證公鑰只留演算法與 Base64 兩段。

        真實 ssh-keygen 的執行只在 PR 的 windows-2022 演練中發生（本機沒有該工具時不跳過、也不假裝通過）。
        """
        key = Ed25519PrivateKey.generate()
        private = key.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption())
        public = key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode('ascii')

        def fake_run(argv, **_kwargs):
            target = Path(argv[argv.index('-f') + 1])
            target.write_bytes(private)
            target.with_name(target.name + '.pub').write_text(public + ' someone@host\n', encoding='ascii')

            class Done:
                returncode = 0
            return Done()

        with tempfile.TemporaryDirectory() as tmp, patch.object(rehearsal.shutil, 'which', return_value='/x/ssh-keygen'), \
                patch.object(rehearsal.subprocess, 'run', side_effect=fake_run):
            got_private, got_public = rehearsal.generate_ephemeral_key(Path(tmp))
        self.assertEqual(got_private, private)
        self.assertEqual(got_public, public)
        self.assertEqual(len(got_public.split()), 2)

    def test_generate_fails_explicitly_when_ssh_keygen_fails(self):
        class Failed:
            returncode = 1

        with tempfile.TemporaryDirectory() as tmp, patch.object(rehearsal.shutil, 'which', return_value='/x/ssh-keygen'), \
                patch.object(rehearsal.subprocess, 'run', return_value=Failed()):
            with self.assertRaises(rehearsal.RehearsalError):
                rehearsal.generate_ephemeral_key(Path(tmp))

    def test_raw_public_bytes_are_32_bytes(self):
        key = Ed25519PrivateKey.generate()
        line = key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode('ascii')
        self.assertEqual(len(rehearsal.raw_public_bytes(line)), 32)


class RehearsalMainTest(RehearsalCase):
    def test_refuses_existing_work_directory_and_report_path(self):
        argv = ['--template', str(TEMPLATE), '--build-record', str(self.build_record),
                '--verify-record', str(self.verify_record), '--published-revisions', str(PUBLISHED),
                '--zip', str(self.zip_path), '--run-id', RUN_ID, '--run-attempt', '1', '--commit', COMMIT,
                '--work', str(self.work), '--report', str(self.dir / 'report.json')]
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(rehearsal.main(argv), 1)

    def test_main_runs_with_mocked_key_and_deletes_key_files(self):
        def fake_generate(work):
            (work / rehearsal.KEY_NAME).write_bytes(self.private)
            (work / (rehearsal.KEY_NAME + '.pub')).write_text(self.public_line + ' comment\n', encoding='ascii')
            return self.private, self.public_line

        report_path = self.dir / 'report.json'
        work = self.dir / 'fresh-work'
        argv = ['--template', str(TEMPLATE), '--build-record', str(self.build_record),
                '--verify-record', str(self.verify_record), '--published-revisions', str(PUBLISHED),
                '--zip', str(self.zip_path), '--run-id', RUN_ID, '--run-attempt', '1', '--commit', COMMIT,
                '--work', str(work), '--report', str(report_path)]
        with patch.object(rehearsal, 'generate_ephemeral_key', side_effect=fake_generate), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = rehearsal.main(argv)
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(report_path.read_text(encoding='utf-8'))['accepted'])
        self.assertFalse((work / rehearsal.KEY_NAME).exists())
        self.assertFalse((work / (rehearsal.KEY_NAME + '.pub')).exists())


if __name__ == '__main__':
    unittest.main()
