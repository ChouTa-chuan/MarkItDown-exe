"""B3-7b1-3／B3-7b1-4：凍結包的測試通道隔離檢查。以合成的可執行檔驗證規則，不跑 PyInstaller 建置。

B3-7b1-4 修正：真實的 PyInstaller 凍結包把 PYZ 放在可執行檔的 CArchive（PKG）內，磁碟上沒有獨立 .pyz。
因此這裡的合成可執行檔用 PyInstaller 的 CArchiveWriter 與 ZlibArchiveWriter 寫出相同佈局：
MZ（或 ELF）標頭之後接 PKG，PKG 內含 typecode 'z' 的 PYZ 條目。獨立 .pyz 的支援另以測試保留。
"""
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PyInstaller.archive.readers import CArchiveReader
from PyInstaller.archive.writers import CArchiveWriter, ZlibArchiveWriter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import base_channel  # noqa: E402
import check_test_channel_isolation as check  # noqa: E402

SOURCE_TEXT = (ROOT/base_channel.TEST_MODULE_PATH).read_text(encoding='utf-8')
KEY_LINE = re.search(r"^PUBLIC_KEY_OPENSSH = '(ssh-ed25519 [A-Za-z0-9+/=]+)'", SOURCE_TEXT, re.MULTILINE).group(1)
BLOB = KEY_LINE.split()[1]
RAW = base64.b64decode(BLOB)[-32:]
OTHER_MODULE = 'desktop_app.other'
EXE_NAME = 'MarkItDownBase.exe'


def write_pyz(path, modules):
    """modules: {模組名稱: 原始碼字串}；用 PyInstaller 的 writer 寫出真正格式的 PYZ 檔。"""
    code = {name: compile(source, name, 'exec') for name, source in modules.items()}
    ZlibArchiveWriter(str(path), [(name, name.replace('.', '/')+'.py', 'PYMODULE') for name in modules], code_dict=code)


class BundleFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name)
        self.bundle = self.tmp/'MarkItDownBase'
        self.internal = self.bundle/'_internal'
        self.internal.mkdir(parents=True)
        self.parts = self.tmp/'parts'
        self.parts.mkdir()

    def profile(self, declared='none'):
        target = self.internal/'desktop_app/data/build-profile.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(dict(id='base', test_channel=declared)), encoding='utf-8')

    def embed(self, modules=None, *, extra=(), header=b'MZ', name=EXE_NAME, pyz_bytes=None):
        """寫出與 PyInstaller 相同佈局的可執行檔。

        modules：PYZ 內的模組（None 表示不放 PYZ 條目）；pyz_bytes：直接放入損毀的 PYZ 內容；
        extra：(條目名稱, bytes) 形式的其他 PKG 條目（typecode 'd'，未壓縮）。
        """
        entries = []
        if pyz_bytes is not None or modules is not None:
            pyz_file = self.parts/'PYZ.pyz'
            if pyz_bytes is not None:
                pyz_file.write_bytes(pyz_bytes)
            else:
                write_pyz(pyz_file, modules)
            entries.append(('PYZ.pyz', str(pyz_file), 0, 'z'))
        for entry_name, data in extra:
            source = self.parts/('data-'+str(len(entries)))
            source.write_bytes(data)
            # 'b' 為一般檔案資料（'d' 只是相依性標記，不含資料）。
            entries.append((entry_name, str(source), 1, 'b'))
        archive = self.parts/'pkg.bin'
        CArchiveWriter(str(archive), entries, pylib_name='python312.dll')
        target = self.bundle/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(header + b'\x00' * 64 + archive.read_bytes())
        return target

    def pyz(self, *, test_module=None, other=None):
        """預設佈局：PYZ 內嵌於 MarkItDownBase.exe 的 PKG 中（與真實凍結包相同）。"""
        modules = {OTHER_MODULE: other if other is not None else 'VALUE = 1\n'}
        if test_module is not None:
            modules[base_channel.TEST_MODULE] = test_module
        self.embed(modules)

    def check(self, expected):
        # 與 main() 相同：檢查失敗（缺 profile、PYZ 無法解析等）轉成拒絕報告，而不是讓例外穿過。
        try:
            return check.check_bundle(self.bundle, expected=expected, source_text=SOURCE_TEXT)
        except ValueError as exc:
            return dict(accepted=False, reasons=[str(exc)])

    def assertRejected(self, report, fragment=None):
        self.assertFalse(report['accepted'], report)
        if fragment is not None:
            self.assertTrue(any(fragment in reason for reason in report['reasons']), report['reasons'])


class FormalBundleTests(BundleFixture):
    def test_clean_formal_bundle_is_accepted_and_reports_scan_scope(self):
        self.profile('none')
        self.pyz()
        report = self.check('none')
        self.assertTrue(report['accepted'], report['reasons'])
        self.assertFalse(report['module_present'])
        self.assertFalse(report['key_present'])
        self.assertEqual(report['pyz_archives_scanned'], 1)
        self.assertEqual(report['carchive_files_scanned'], 1)
        self.assertGreaterEqual(report['pyz_modules_scanned'], 1)

    def test_formal_bundle_with_test_module_is_rejected(self):
        self.profile('none')
        self.pyz(test_module='POLICY = 1\n')
        self.assertRejected(self.check('none'), '測試政策模組')

    def test_formal_bundle_with_key_base64_inside_embedded_pyz_is_rejected(self):
        # 模組名稱不同，但公鑰的 Base64 blob 藏在內嵌 PYZ 的模組內容中；必須解開 PKG 後才找得到。
        self.profile('none')
        self.pyz(other=f'B = "{BLOB}"\n')
        self.assertRejected(self.check('none'), '測試公鑰')

    def test_formal_bundle_with_openssh_line_in_embedded_pyz_is_rejected(self):
        self.profile('none')
        self.pyz(other=f'K = {KEY_LINE!r}\n')
        self.assertRejected(self.check('none'), '測試公鑰')

    def test_formal_bundle_with_raw_key_bytes_in_embedded_pyz_is_rejected(self):
        self.profile('none')
        self.pyz(other=f'K = {RAW!r}\n')
        self.assertRejected(self.check('none'), '測試公鑰')

    def test_formal_bundle_with_key_in_plain_carchive_entry_is_rejected(self):
        # PKG 內非 PYZ 的條目（資料檔）也必須解出後掃描。
        self.profile('none')
        self.embed({OTHER_MODULE: 'VALUE = 1\n'}, extra=[('desktop_app/key.txt', KEY_LINE.encode('ascii'))])
        self.assertRejected(self.check('none'), '測試公鑰')

    def test_formal_bundle_with_raw_key_in_plain_carchive_entry_is_rejected(self):
        self.profile('none')
        self.embed({OTHER_MODULE: 'VALUE = 1\n'}, extra=[('desktop_app/key.bin', b'\x00' + RAW + b'\x01')])
        self.assertRejected(self.check('none'), '測試公鑰')

    def test_elf_executable_without_suffix_is_scanned(self):
        # Linux 形式的可執行檔沒有 .exe 副檔名；有 ELF 標頭與 cookie 時仍須掃描其內嵌 PYZ。
        self.profile('none')
        self.embed({OTHER_MODULE: f'K = {KEY_LINE!r}\n'}, header=b'\x7fELF', name='MarkItDownBase')
        self.assertRejected(self.check('none'), '測試公鑰')

    def test_formal_bundle_with_key_in_loose_file_is_rejected(self):
        self.profile('none')
        self.pyz()
        (self.internal/'notes.txt').write_text(KEY_LINE, encoding='utf-8')
        self.assertRejected(self.check('none'), '測試公鑰')

    def test_formal_bundle_with_raw_key_bytes_in_loose_file_is_rejected(self):
        self.profile('none')
        self.pyz()
        (self.internal/'key.bin').write_bytes(b'\x00' + RAW + b'\x01')
        self.assertRejected(self.check('none'), '測試公鑰')

    def test_formal_bundle_with_key_in_zip_member_is_rejected(self):
        self.profile('none')
        self.pyz()
        with zipfile.ZipFile(self.internal/'base_library.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('desktop_app/x.txt', KEY_LINE)
        self.assertRejected(self.check('none'), '測試公鑰')

    def test_formal_bundle_with_module_listed_only_in_manifest_is_rejected(self):
        self.profile('none')
        self.pyz()
        manifest = self.internal/'desktop_app/data/licenses/native/python-modules.json'
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps(dict(schema_version=1, modules=[dict(name=base_channel.TEST_MODULE)])), encoding='utf-8')
        self.assertRejected(self.check('none'), '測試政策模組')

    def test_formal_bundle_with_test_module_file_path_is_rejected(self):
        self.profile('none')
        self.pyz()
        path = self.internal/'desktop_app/components/test_channel.pyc'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'x')
        self.assertRejected(self.check('none'), '測試政策模組')


class TestBundleTests(BundleFixture):
    def test_cpu_test_bundle_with_module_and_key_is_accepted(self):
        self.profile('cpu-test')
        self.pyz(test_module=f'KEY = {KEY_LINE!r}\n')
        report = self.check('cpu-test')
        self.assertTrue(report['accepted'], report['reasons'])
        self.assertTrue(report['module_present'])
        self.assertTrue(report['key_present'])
        self.assertIn('openssh_line', report['key_forms_found'])

    def test_cpu_test_bundle_missing_module_is_rejected(self):
        self.profile('cpu-test')
        self.pyz(other=f'KEY = {KEY_LINE!r}\n')
        self.assertRejected(self.check('cpu-test'), '缺少測試政策模組')

    def test_cpu_test_bundle_missing_key_is_rejected(self):
        self.profile('cpu-test')
        self.pyz(test_module='POLICY = 1\n')
        self.assertRejected(self.check('cpu-test'), '缺少測試公鑰')


class ProfileAgreementTests(BundleFixture):
    def test_profile_declaring_cpu_test_with_none_input_is_rejected(self):
        self.profile('cpu-test')
        self.pyz(test_module=f'KEY = {KEY_LINE!r}\n')
        self.assertRejected(self.check('none'), '宣告 cpu-test')

    def test_profile_declaring_none_with_cpu_test_input_is_rejected(self):
        self.profile('none')
        self.pyz(test_module=f'KEY = {KEY_LINE!r}\n')
        self.assertRejected(self.check('cpu-test'), '宣告 none')

    def test_profile_without_field_counts_as_none(self):
        target = self.internal/'desktop_app/data/build-profile.json'
        target.parent.mkdir(parents=True)
        target.write_text(json.dumps(dict(id='base')), encoding='utf-8')
        self.pyz()
        self.assertTrue(self.check('none')['accepted'])

    def test_missing_profile_fails_closed(self):
        self.pyz()
        self.assertRejected(self.check('none'), 'build-profile.json')

    def test_invalid_declared_value_is_rejected(self):
        self.profile('cpu_test')
        self.pyz()
        self.assertRejected(self.check('none'), 'test_channel')


class ScanFailureTests(BundleFixture):
    """解析失敗與掃描範圍為零都必須拒絕，不可看不見卻通過。"""

    def test_corrupt_embedded_pyz_is_rejected(self):
        self.profile('none')
        self.embed(pyz_bytes=b'not a pyz archive at all')
        self.assertRejected(self.check('none'), '內嵌 PYZ')

    def test_exe_without_carchive_is_rejected(self):
        self.profile('none')
        target = self.bundle/EXE_NAME
        target.write_bytes(b'MZ' + b'\x00' * 256)
        self.assertRejected(self.check('none'), '可執行封存')

    def test_exe_with_damaged_carchive_is_rejected(self):
        self.profile('none')
        target = self.embed({OTHER_MODULE: 'VALUE = 1\n'})
        data = target.read_bytes()
        # 抹掉 cookie 的魔術值：PyInstaller 找不到封存，視為無法解析（不可略過）。
        self.assertIn(check.COOKIE_MAGIC, data)
        target.write_bytes(data.replace(check.COOKIE_MAGIC, b'\x00' * len(check.COOKIE_MAGIC)))
        self.assertRejected(self.check('none'), '可執行封存')

    def test_bundle_without_any_executable_is_rejected_as_zero_coverage(self):
        self.profile('none')
        write_pyz(self.internal/'PYZ-00.pyz', {OTHER_MODULE: 'VALUE = 1\n'})
        self.assertRejected(self.check('none'), '可執行封存')

    def test_executable_without_pyz_entry_is_rejected_as_zero_pyz(self):
        self.profile('none')
        self.embed(None, extra=[('desktop_app/data.bin', b'plain data')])
        self.assertRejected(self.check('none'), '沒有掃到任何 PYZ')

    def test_standalone_pyz_is_still_scanned(self):
        self.profile('none')
        self.embed({OTHER_MODULE: 'VALUE = 1\n'})
        write_pyz(self.internal/'PYZ-00.pyz', {OTHER_MODULE: f'K = {KEY_LINE!r}\n'})
        self.assertRejected(self.check('none'), '測試公鑰')

    def test_unreadable_standalone_pyz_is_rejected_without_crashing(self):
        self.profile('none')
        self.embed({OTHER_MODULE: 'VALUE = 1\n'})
        (self.internal/'PYZ-00.pyz').write_bytes(b'not a pyz archive')
        self.assertRejected(self.check('none'), 'PYZ')

    def test_carchive_cookie_constant_matches_pyinstaller(self):
        self.assertEqual(check.COOKIE_MAGIC, CArchiveReader._COOKIE_MAGIC_PATTERN)

    def test_missing_pyinstaller_reader_fails_closed(self):
        self.profile('none')
        self.pyz()
        with patch.object(check, '_readers', side_effect=ValueError('檢查需要 PyInstaller（建置環境固定版本）才能解開封存。')):
            self.assertRejected(self.check('none'), 'PyInstaller')


class ReportAndInputTests(BundleFixture):
    def test_key_needles_come_from_the_source_text_and_reject_bad_source(self):
        needles = check.key_needles(SOURCE_TEXT)
        self.assertEqual(set(needles), {'openssh_line', 'blob_base64', 'raw_key', 'raw_key_base64'})
        self.assertEqual(needles['raw_key'], RAW)
        self.assertEqual(len(needles['raw_key']), 32)
        with self.assertRaises(ValueError):
            check.key_needles('PUBLIC_KEY_OPENSSH = "missing"\n')

    def test_cli_writes_public_report_without_absolute_paths(self):
        self.profile('none')
        self.pyz(test_module='POLICY = 1\n')
        output = self.tmp/'report.json'
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check.main(['--bundle', str(self.bundle), '--channel', 'none', '--output', str(output)]), 1)
        text = output.read_text(encoding='utf-8')
        self.assertNotIn(str(self.tmp), text)
        self.assertNotIn(KEY_LINE, text)
        self.assertNotIn(BLOB, text)
        report = json.loads(text)
        self.assertFalse(report['accepted'])
        self.assertEqual(report['expected'], 'none')
        self.assertEqual(report['schema_version'], check.SCHEMA_VERSION)

    def test_cli_refuses_existing_report_path(self):
        self.profile('none')
        self.pyz()
        output = self.tmp/'report.json'
        output.write_text('keep', encoding='utf-8')
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            check.main(['--bundle', str(self.bundle), '--channel', 'none', '--output', str(output)])
        self.assertEqual(output.read_text(encoding='utf-8'), 'keep')

    def test_cli_defaults_to_build_input_environment(self):
        self.profile('none')
        self.pyz()
        with patch.dict(os.environ, {base_channel.ENV_NAME: ''}):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(check.main(['--bundle', str(self.bundle)]), 0)
        with patch.dict(os.environ, {base_channel.ENV_NAME: 'cpu-test'}):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(check.main(['--bundle', str(self.bundle)]), 1)


if __name__ == '__main__':
    unittest.main()
