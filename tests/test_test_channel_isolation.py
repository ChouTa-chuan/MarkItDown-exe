"""B3-7b1-3：凍結包的測試通道隔離檢查。以合成的 PYZ、zip 與檔案驗證規則，不跑 PyInstaller 建置。

PYZ 以 PyInstaller 的 ZlibArchiveWriter 寫出，與真正的封存格式相同；公鑰行取自真正的原始碼文字。
"""
import base64
import contextlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
import zipfile

from PyInstaller.archive.writers import ZlibArchiveWriter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import base_channel  # noqa: E402
import check_test_channel_isolation as check  # noqa: E402

SOURCE_TEXT = (ROOT/base_channel.TEST_MODULE_PATH).read_text(encoding='utf-8')
KEY_LINE = re.search(r"^PUBLIC_KEY_OPENSSH = '(ssh-ed25519 [A-Za-z0-9+/=]+)'", SOURCE_TEXT, re.MULTILINE).group(1)
BLOB = KEY_LINE.split()[1]
RAW = base64.b64decode(BLOB)[-32:]
OTHER_MODULE = 'desktop_app.other'


def write_pyz(path, modules):
    """modules: {模組名稱: 原始碼字串}；用 PyInstaller 的 writer 寫出真正格式的 PYZ。"""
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

    def profile(self, declared='none'):
        target = self.internal/'desktop_app/data/build-profile.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(dict(id='base', test_channel=declared)), encoding='utf-8')

    def pyz(self, *, test_module=None, other=None, name='PYZ-00.pyz'):
        modules = {OTHER_MODULE: other if other is not None else 'VALUE = 1\n'}
        if test_module is not None:
            modules[base_channel.TEST_MODULE] = test_module
        write_pyz(self.internal/name, modules)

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
    def test_clean_formal_bundle_is_accepted(self):
        self.profile('none')
        self.pyz()
        report = self.check('none')
        self.assertTrue(report['accepted'], report['reasons'])
        self.assertFalse(report['module_present'])
        self.assertFalse(report['key_present'])

    def test_formal_bundle_with_test_module_is_rejected(self):
        self.profile('none')
        self.pyz(test_module='POLICY = 1\n')
        self.assertRejected(self.check('none'), '測試政策模組')

    def test_formal_bundle_with_key_base64_inside_pyz_is_rejected(self):
        # 模組名稱不同，但公鑰的 Base64 blob 藏在壓縮的模組內容中；仍須被解開後找到。
        self.profile('none')
        self.pyz(other=f'B = "{BLOB}"\n')
        self.assertRejected(self.check('none'), '測試公鑰')

    def test_formal_bundle_with_openssh_line_in_loose_file_is_rejected(self):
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


class ReportAndInputTests(BundleFixture):
    def test_unreadable_pyz_is_rejected_without_crashing(self):
        self.profile('none')
        (self.internal/'PYZ-00.pyz').write_bytes(b'not a pyz archive')
        self.assertRejected(self.check('none'), 'PYZ')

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
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {base_channel.ENV_NAME: ''}):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(check.main(['--bundle', str(self.bundle)]), 0)
        with patch.dict(os.environ, {base_channel.ENV_NAME: 'cpu-test'}):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(check.main(['--bundle', str(self.bundle)]), 1)


if __name__ == '__main__':
    unittest.main()
