"""B3-12b1：四語原生 OCR 與 cpu-test 測試通道組合的 Linux 單元層證明。

只用合成的原生資產（沿用 test_bundled_ocr 的 payload）與替身，不跑 PyInstaller 建置、不跑 Windows 驗收。
證明的鏈條：
1. prepare_base_assets.prepare 帶 native 資產與 MARKITDOWN_BASE_CHANNEL=cpu-test 時，profile 同時宣告
   test_channel=cpu-test 與 native_ocr_integrated=True。
2. packaging/base.spec 在此組合下選 MarkItDownBase、收錄測試政策模組、保留內含引擎；正式包（none）排除測試模組。
3. 通道與 profile 宣告不符、cpu-test 缺政策模組、四語缺一語時，spec 必須拒絕，不能悄悄建出包。
4. 以上述 cpu-test profile 組出的合成凍結目錄，隔離檢查對 MarkItDownBase 有效（含 cpu-test 通過、正式包混入測試模組拒絕）。
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import tomllib
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import base_channel  # noqa: E402
import prepare_base_assets as pba  # noqa: E402
from packaging_profiles import read_lock, verify_profiles  # noqa: E402
import check_test_channel_isolation as check  # noqa: E402

from PyInstaller.archive.writers import CArchiveWriter  # noqa: E402

import test_bundled_ocr as bundled_fixture  # noqa: E402  只取 payload 夾具類別，不讓 unittest 重複收集其測試
import test_test_channel_isolation as isolation  # noqa: E402  只取 PYZ 寫出函式與測試模組原始碼

SPEC = ROOT/'packaging/base.spec'
LOCAL = ('markitdown-desktop', 'markitdown')


class FakeDistribution:
    """替身套件：只提供 prepare 與 spec 會讀取的欄位；不冒充真實安裝的 METADATA。"""
    def __init__(self, name, version):
        self.metadata = {'Name': name}
        self.version = version
        self.files = None

    def read_text(self, filename):
        return f'Name: {self.metadata["Name"]}\nVersion: {self.version}\n'


class FakeMetadata:
    """替身 importlib.metadata：installed 集合即 build 鎖定 + 本地兩套件 + pip，與 prepare 的檢查相符。"""
    def __init__(self, build, runtime, local_version):
        self.installed = {name: FakeDistribution(name, rec['version']) for name, rec in build.items()}
        for name in LOCAL:
            self.installed[name] = FakeDistribution(name, local_version)
        self.installed['pip'] = FakeDistribution('pip', '24.0')
        self.lookup = dict(self.installed)
        for name, rec in runtime.items():
            self.lookup.setdefault(name, FakeDistribution(name, rec['version']))

    def distributions(self):
        return list(self.installed.values())

    def distribution(self, name):
        return self.lookup[name]


def copy_qt_notice(source, staged):
    """替換真實 Qt 來源檢查（它需要建置機的來源報告）；只放入同一份 Qt 說明檔。"""
    shutil.copyfile(source/'licenses'/pba.QT_NOTICE, staged/'licenses'/pba.QT_NOTICE)


class CombinedChannelNativeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name)
        # 四語原生 payload 沿用既有合成夾具（不是真實 Tesseract，也不是 OCR 品質證據）。
        self.fixture = bundled_fixture.BundledOCRTests('test_v2_profile_and_complete_payload_are_valid')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.native = self.fixture.native

    def prepare(self, environment_value, name=None):
        """以替身環境呼叫真正的 pba.prepare（含 native 資產），回傳 (資產目錄, profile)。

        通道值先經 base_channel.parse 正規化，與 CLI 入口（from_environment）相同；未正規化的值會被 profile 拒絕。
        """
        channel = base_channel.parse(environment_value)
        prefix = self.tmp/'python-prefix'
        prefix.mkdir(exist_ok=True)
        (prefix/'LICENSE.txt').write_text('合成 Python 原授權，只供測試', encoding='utf-8')
        profiles = verify_profiles(ROOT)['profiles']
        build = read_lock(ROOT/profiles['linux-build']['lock'])
        runtime = read_lock(ROOT/profiles['linux-runtime']['lock'])
        version = tomllib.loads((ROOT/'pyproject.toml').read_text(encoding='utf-8'))['project']['version']
        output = self.tmp/(name or f'assets-{channel}')
        fake_sys = SimpleNamespace(version_info=(3, 12, 3), base_prefix=str(prefix))
        # 自有 MIT 原文與授權綁定使用真實函式（讀本 repo 的 LICENSE）；其餘只替換需要建置機環境的部分。
        stubs = dict(stage_crypto_notice=mock.MagicMock(), bootloader_notices=mock.MagicMock(),
                     stage_qt_components=mock.MagicMock())
        with mock.patch.multiple(pba, metadata=FakeMetadata(build, runtime, version), sys=fake_sys,
                                 stage_qt_notice=copy_qt_notice, **stubs), \
                mock.patch('platform.system', return_value='Linux'):
            profile = pba.prepare(output, root=ROOT, native_assets=self.native, channel=channel)
        return output, profile

    def run_spec(self, assets, env_channel, root=ROOT):
        """以替身 PyInstaller 執行真正的 packaging/base.spec，回傳它傳給 Analysis／EXE／COLLECT 的關鍵參數。"""
        seen = {}

        class Analysis:
            def __init__(self, scripts, **kwargs):
                seen['analysis'] = kwargs
                self.scripts = scripts
                self.binaries = kwargs['binaries']
                self.datas = kwargs['datas']
                self.pure = []

        def EXE(*args, **kwargs):
            seen['exe'] = kwargs['name']
            return SimpleNamespace()

        def COLLECT(exe, binaries, datas, **kwargs):
            seen['collect'] = kwargs['name']
            return SimpleNamespace()

        specpath = root/'packaging'
        namespace = dict(SPECPATH=str(specpath), Analysis=Analysis, PYZ=lambda pure: SimpleNamespace(),
                         EXE=EXE, COLLECT=COLLECT, __name__='base_spec_under_test')
        environ = {'MARKITDOWN_BASE_ASSETS': str(assets), 'MARKITDOWN_BASE_CHANNEL': env_channel}
        with mock.patch.dict(os.environ, environ), \
                mock.patch('PyInstaller.utils.hooks.collect_all', return_value=([], [], [])), \
                mock.patch('PyInstaller.utils.hooks.collect_submodules', return_value=[]), \
                mock.patch('PyInstaller.utils.hooks.copy_metadata', return_value=[]), \
                mock.patch('prepare_worker_assets.native_notices', mock.MagicMock()), \
                mock.patch('python_archive_inventory.write_pure_manifest', return_value=[]):
            exec(compile(SPEC.read_text(encoding='utf-8'), str(SPEC), 'exec'), namespace)
        return seen

    def test_prepare_with_native_and_cpu_test_declares_both(self):
        # 第 1 點：組合在 prepare 層成立；正式對照（none）也必須仍是內含 OCR 的基本包。
        _, profile = self.prepare('cpu-test')
        self.assertEqual(profile['test_channel'], 'cpu-test')
        self.assertIs(profile['native_ocr_integrated'], True)
        self.assertEqual(profile['schema_version'], 2)
        self.assertIn('native/manifest.json', profile['assets'])
        self.assertIn('ocr-four-languages.json', profile['assets'])
        _, formal = self.prepare('')
        self.assertEqual(formal['test_channel'], 'none')
        self.assertIs(formal['native_ocr_integrated'], True)

    def test_spec_cpu_test_with_native_selects_base_and_ships_test_module(self):
        # 第 2 點：cpu-test + 內含 OCR 選 MarkItDownBase；測試模組收錄、引擎進入 binaries、排除清單不含測試模組。
        assets, _ = self.prepare('cpu-test')
        seen = self.run_spec(assets, 'cpu-test')
        self.assertEqual(seen['exe'], 'MarkItDownBase')
        self.assertEqual(seen['collect'], 'MarkItDownBase')
        self.assertIn(base_channel.TEST_MODULE, seen['analysis']['hiddenimports'])
        self.assertNotIn(base_channel.TEST_MODULE, seen['analysis']['excludes'])
        engine = str(assets/'native/bin/tesseract')
        self.assertIn((engine, 'desktop_app/data/native/bin'), seen['analysis']['binaries'])

    def test_spec_formal_with_native_selects_base_and_excludes_test_module(self):
        # 第 2 點的反面：正式包（none）仍選 MarkItDownBase，但測試政策模組被排除、不列入 hiddenimports 或資料。
        assets, _ = self.prepare('')
        seen = self.run_spec(assets, '')
        self.assertEqual(seen['exe'], 'MarkItDownBase')
        self.assertIn(base_channel.TEST_MODULE, seen['analysis']['excludes'])
        self.assertNotIn(base_channel.TEST_MODULE, seen['analysis']['hiddenimports'])
        self.assertFalse(any('test_channel' in str(item) for item in seen['analysis']['datas']))

    def test_spec_refuses_channel_mismatch_and_missing_policy_module(self):
        # 第 3 點：建置輸入與 profile 宣告不符，或 cpu-test 缺少政策模組，都必須拒絕。
        formal_assets, _ = self.prepare('')
        cpu_assets, _ = self.prepare('cpu-test')
        with self.assertRaisesRegex(RuntimeError, '測試通道與資產 profile 宣告不符'):
            self.run_spec(formal_assets, 'cpu-test')
        with self.assertRaisesRegex(RuntimeError, '測試通道與資產 profile 宣告不符'):
            self.run_spec(cpu_assets, '')
        empty_root = self.tmp/'source-without-policy'
        (empty_root/'packaging').mkdir(parents=True)
        with self.assertRaisesRegex(RuntimeError, '缺少測試政策模組'):
            self.run_spec(cpu_assets, 'cpu-test', root=empty_root)

    def test_native_payload_missing_a_language_is_refused(self):
        # 第 3 點：四語少一個語言（清單或檔案缺一）即使 profile 雜湊重新綁定，也必須被 spec 拒絕。
        cases = {
            'languages list drops kor': (lambda spec: spec.__setitem__('languages', ['chi_tra', 'eng', 'jpn']),
                                         '固定入口或語言清單不符'),
            'files drop tessdata/kor': (lambda spec: spec['files'].pop('tessdata/kor.traineddata'),
                                        '四語模型／原授權與固定來源不符'),
        }
        for index, (label, (mutate, reason)) in enumerate(cases.items()):
            with self.subTest(label):
                assets, _ = self.prepare('cpu-test', name=f'assets-missing-{index}')
                manifest = assets/'native/manifest.json'
                spec = json.loads(manifest.read_text(encoding='utf-8'))
                mutate(spec)
                manifest.write_text(json.dumps(spec), encoding='utf-8')
                pba.refresh_manifest(assets)  # 重新綁定雜湊，確保拒絕來自四語內容而非雜湊不符
                with self.assertRaisesRegex(ValueError, reason):
                    self.run_spec(assets, 'cpu-test')

    def test_prepared_cpu_test_bundle_passes_isolation_as_base(self):
        # 第 4 點：以 prepare 產出的 cpu-test profile 組出合成凍結目錄，隔離檢查對 MarkItDownBase 有效；
        # 同一組測試模組放進正式宣告的目錄則必須被拒絕。
        assets, _ = self.prepare('cpu-test')
        bundle = self.tmp/'bundle-cpu-test'
        self.write_bundle(bundle, assets, module=isolation.SOURCE_TEXT)
        report = check.check_bundle(bundle, expected='cpu-test', source_text=isolation.SOURCE_TEXT)
        self.assertTrue(report['accepted'], report.get('reasons'))
        self.assertTrue((bundle/'MarkItDownBase.exe').is_file())

        formal_assets, _ = self.prepare('')
        formal = self.tmp/'bundle-formal'
        self.write_bundle(formal, formal_assets, module=isolation.SOURCE_TEXT)
        report = check.check_bundle(formal, expected='none', source_text=isolation.SOURCE_TEXT)
        self.assertFalse(report['accepted'])
        self.assertTrue(any('正式包含測試政策模組' in reason for reason in report['reasons']), report['reasons'])

    def write_bundle(self, bundle, assets, *, module):
        """寫出與 PyInstaller 相同佈局的合成凍結目錄：主程式 PKG 內含 PYZ，資料目錄為 prepare 的輸出。"""
        internal = bundle/'_internal'
        shutil.copytree(assets, internal/'desktop_app/data')
        parts = self.tmp/f'parts-{bundle.name}'
        parts.mkdir()
        pyz = parts/'PYZ.pyz'
        isolation.write_pyz(pyz, {isolation.OTHER_MODULE: 'VALUE = 1\n', base_channel.TEST_MODULE: module})
        archive = parts/'pkg.bin'
        CArchiveWriter(str(archive), [('PYZ.pyz', str(pyz), 0, 'z')], pylib_name='python312.dll')
        (bundle/'MarkItDownBase.exe').write_bytes(b'MZ' + b'\x00' * 64 + archive.read_bytes())


if __name__ == '__main__':
    unittest.main()
