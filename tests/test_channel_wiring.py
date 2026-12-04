"""B3-7b1-3：入口工廠、建置輸入、正式路徑的靜態隔離與 CI 接線。

測試以函式注入代替凍結環境（frozen、platform、profile），不跑 PyInstaller，也不觸發任何 workflow。
"""
import os
from pathlib import Path
import pickle
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import base_channel  # noqa: E402

from desktop_app.components import channel_source  # noqa: E402
from desktop_app.components import test_channel  # noqa: E402
from desktop_app.components.management import ComponentManagement, TrustedSource  # noqa: E402

CPU_PROFILE = {'id': 'base', 'test_channel': 'cpu-test'}
FORMAL_PROFILE = {'id': 'base', 'test_channel': 'none'}
LEGACY_PROFILE = {'id': 'base'}


def loader(profile):
    return lambda: profile


class BaseChannelInputTests(unittest.TestCase):
    def test_empty_and_unset_mean_formal_build(self):
        self.assertEqual(base_channel.parse(''), 'none')
        self.assertEqual(base_channel.parse(None), 'none')
        self.assertEqual(base_channel.from_environment({}), 'none')
        self.assertEqual(base_channel.from_environment({base_channel.ENV_NAME: ''}), 'none')

    def test_cpu_test_value_is_the_only_test_build(self):
        self.assertEqual(base_channel.parse('cpu-test'), 'cpu-test')
        self.assertEqual(base_channel.from_environment({base_channel.ENV_NAME: 'cpu-test'}), 'cpu-test')

    def test_invalid_values_fail_instead_of_falling_back_to_formal(self):
        for value in ('CPU-TEST', 'cpu_test', ' cpu-test', 'cpu-test ', 'dev', 'none', 'true', 'cpu-test\n'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                base_channel.parse(value)
        with self.assertRaises(ValueError):
            base_channel.parse(['cpu-test'])

    def test_excluded_modules_follow_the_build_input(self):
        self.assertEqual(base_channel.excluded_modules('none'), (base_channel.TEST_MODULE,))
        self.assertEqual(base_channel.excluded_modules('cpu-test'), ())


class ChannelSourceTests(unittest.TestCase):
    def test_declared_channel_defaults_and_rejects_unknown_values(self):
        self.assertEqual(channel_source.declared_channel(None), 'none')
        self.assertEqual(channel_source.declared_channel(LEGACY_PROFILE), 'none')
        self.assertEqual(channel_source.declared_channel(FORMAL_PROFILE), 'none')
        self.assertEqual(channel_source.declared_channel(CPU_PROFILE), 'cpu-test')
        with self.assertRaises(ValueError):
            channel_source.declared_channel({'test_channel': 'CPU-TEST'})

    def test_source_run_never_enables_the_test_channel(self):
        # 原始碼執行：沒有凍結旗標，即使 profile 宣告 cpu-test 也不啟用。
        self.assertIsNone(channel_source.default_source(frozen=False, platform='win32', load=loader(CPU_PROFILE)))

    def test_frozen_non_windows_never_enables_the_test_channel(self):
        self.assertIsNone(channel_source.default_source(frozen=True, platform='linux', load=loader(CPU_PROFILE)))

    def test_frozen_windows_without_declaration_creates_no_source(self):
        for profile in (None, LEGACY_PROFILE, FORMAL_PROFILE):
            with self.subTest(profile=profile):
                self.assertIsNone(channel_source.default_source(frozen=True, platform='win32', load=loader(profile)))

    def test_frozen_windows_with_declaration_uses_the_fixed_policy_only(self):
        source = channel_source.default_source(frozen=True, platform='win32', load=loader(CPU_PROFILE))
        self.assertIsInstance(source, TrustedSource)
        self.assertIsNone(source.catalog_url)
        self.assertEqual(source.policy.catalog_id, test_channel.CATALOG_ID)
        self.assertTrue(source.policy.offline_only)
        self.assertEqual(set(source.policy.keys), {test_channel.KEY_ID})
        self.assertEqual(source.policy.keys[test_channel.KEY_ID], test_channel.public_key_bytes())
        self.assertEqual(source.policy.revoked_keys, frozenset())

    def test_missing_module_in_a_declared_build_fails_explicitly(self):
        with patch('importlib.import_module', side_effect=ImportError('missing')):
            with self.assertRaises(RuntimeError):
                channel_source.default_source(frozen=True, platform='win32', load=loader(CPU_PROFILE))

    def test_invalid_profile_surfaces_as_value_error(self):
        with self.assertRaises(ValueError):
            channel_source.default_source(frozen=True, platform='win32', load=loader({'test_channel': 'bogus'}))

    def test_management_service_passes_the_default_source(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(channel_source, 'default_source', return_value=None) as default:
                service = channel_source.management_service(Path(directory))
            default.assert_called_once_with()
            self.assertIsNone(service.source)
            self.assertIsInstance(service, ComponentManagement)
            fixed = channel_source.default_source(frozen=True, platform='win32', load=loader(CPU_PROFILE))
            with patch.object(channel_source, 'default_source', return_value=fixed):
                service = channel_source.management_service(Path(directory))
            self.assertIs(service.source, fixed)
            self.assertTrue(service.catalog_path.name.endswith('-v1.json'))

    def test_policy_crosses_the_spawn_boundary_unchanged(self):
        source = channel_source.default_source(frozen=True, platform='win32', load=loader(CPU_PROFILE))
        restored = pickle.loads(pickle.dumps(source.policy))
        self.assertEqual(restored.catalog_id, source.policy.catalog_id)
        self.assertEqual(restored.keys, source.policy.keys)
        self.assertTrue(restored.offline_only)

    def test_environment_settings_and_catalog_cannot_add_keys_or_urls(self):
        # 環境變數與設定檔偽造的金鑰或 URL 都不會進入來源：來源只來自固定政策模組。
        spoofed = {'MARKITDOWN_TRUST_KEY': 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIInvalid',
                   'MARKITDOWN_CATALOG_URL': 'https://evil.invalid/catalog.json',
                   base_channel.ENV_NAME: 'cpu-test'}
        with patch.dict(os.environ, spoofed):
            self.assertIsNone(channel_source.default_source(frozen=False, platform='win32', load=loader(FORMAL_PROFILE)))
            source = channel_source.default_source(frozen=True, platform='win32', load=loader(CPU_PROFILE))
        self.assertIsNone(source.catalog_url)
        self.assertNotIn('evil.invalid', repr(source.policy))
        raw = source.policy.keys[test_channel.KEY_ID]
        self.assertEqual(raw, test_channel.public_key_bytes())
        self.assertEqual(len(source.policy.keys), 1)
        self.assertNotIn(spoofed['MARKITDOWN_TRUST_KEY'].split()[1], repr(source.policy))


class StaticIsolationTests(unittest.TestCase):
    def test_formal_sources_never_import_the_test_module_statically(self):
        # 正式路徑不得靜態 import 測試政策模組，否則 PyInstaller 會把它收進正式包。
        pattern = re.compile(r'^\s*(from\s+\S*test_channel\s+import|import\s+\S*test_channel\b|'
                             r'from\s+\S*components\s+import\s+[^\n]*\btest_channel\b)', re.MULTILINE)
        offenders = []
        for path in sorted((ROOT/'src').rglob('*.py')):
            if path.name == 'test_channel.py':
                continue
            if pattern.search(path.read_text(encoding='utf-8')):
                offenders.append(path.relative_to(ROOT).as_posix())
        self.assertEqual(offenders, [])

    def test_base_spec_routes_the_module_through_the_build_input(self):
        text = (ROOT/'packaging/base.spec').read_text(encoding='utf-8')
        self.assertIn('base_channel.excluded_modules(channel)', text)
        self.assertIn("hiddenimports += [base_channel.TEST_MODULE]", text)
        self.assertIn("profile.get('test_channel', 'none') != channel", text)

    def test_base_spec_does_not_hardcode_the_test_module_as_an_import(self):
        text = (ROOT/'packaging/base.spec').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^\s*(from|import)\s+desktop_app\.components\.test_channel', text, re.MULTILINE))


class CiWiringTests(unittest.TestCase):
    def test_windows_ci_checks_isolation_after_build_and_before_validation(self):
        text = (ROOT/'scripts/run_windows_base_ci.py').read_text(encoding='utf-8')
        self.assertIn("call('test-channel-isolation'", text)
        self.assertLess(text.index("call('test-channel-isolation'"), text.index("call('windows-validation'"))
        self.assertLess(text.index("'packaging/base.spec'"), text.index("call('test-channel-isolation'"))

    def test_desktop_and_cli_entry_points_use_the_channel_aware_factory(self):
        for name in ('desktop.py', 'cli.py'):
            with self.subTest(file=name):
                text = (ROOT/'src/desktop_app'/name).read_text(encoding='utf-8')
                self.assertIn('management_service', text)
                self.assertNotIn('import ComponentManagement', text)
                self.assertNotIn('or ComponentManagement', text)

    def test_public_test_build_checks_isolation_without_adding_public_reports(self):
        text = (ROOT/'scripts/base_test_build.py').read_text(encoding='utf-8')
        self.assertIn("isolation_check.check_bundle(bundle, expected='none'", text)
        self.assertIn('Test-channel isolation failed', text)
        # 公開報告的白名單不變；隔離檢查只檢查、不新增公開檔案。
        self.assertNotIn('test-channel-isolation', text)


if __name__ == '__main__':
    unittest.main()
