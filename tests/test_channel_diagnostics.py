"""B3-7b1-3：診斷報告的測試通道欄位只列可公開資料。"""
import json
from pathlib import Path
import tempfile
import unittest

from desktop_app.components import test_channel
from desktop_app.components.management import ComponentManagement, TrustedSource
from desktop_app.diagnostics import channel_report_section
from test_channel_wiring import CPU_PROFILE, FORMAL_PROFILE, LEGACY_PROFILE

ALLOWED_KEYS = {'declared', 'catalog_id', 'key_id', 'policy_version', 'minimum_revision', 'fingerprint',
                'state', 'revision', 'expires_at'}
FINGERPRINT = 'SHA256:WvmpCMIoCohrXB4McVTQaZfh2ePsAGEa64cbXqH761E'


class ChannelDiagnosticsTests(unittest.TestCase):
    def test_formal_and_legacy_profiles_report_only_the_declaration(self):
        for profile in (None, LEGACY_PROFILE, FORMAL_PROFILE):
            with self.subTest(profile=profile):
                self.assertEqual(channel_report_section(profile), {'declared': 'none'})

    def test_declared_channel_without_saved_state_lists_public_identity_only(self):
        section = channel_report_section(CPU_PROFILE)
        self.assertEqual(set(section), ALLOWED_KEYS)
        self.assertEqual(section['declared'], 'cpu-test')
        self.assertEqual(section['catalog_id'], test_channel.CATALOG_ID)
        self.assertEqual(section['key_id'], test_channel.KEY_ID)
        self.assertEqual(section['policy_version'], test_channel.POLICY_VERSION)
        self.assertEqual(section['minimum_revision'], test_channel.MINIMUM_REVISION)
        self.assertEqual(section['fingerprint'], FINGERPRINT)
        self.assertEqual(section['state'], 'not_checked')

    def test_fingerprint_matches_the_published_fixed_key(self):
        self.assertEqual(test_channel.public_fingerprint(), FINGERPRINT)
        self.assertEqual(channel_report_section(CPU_PROFILE)['fingerprint'], FINGERPRINT)

    def test_status_fields_come_from_the_public_status_object_only(self):
        with tempfile.TemporaryDirectory() as directory:
            service = ComponentManagement(Path(directory), source=TrustedSource(test_channel.policy()))
            section = channel_report_section(CPU_PROFILE, service)
        self.assertEqual(section['state'], 'absent')
        self.assertIsNone(section['revision'])
        self.assertIsNone(section['expires_at'])
        self.assertEqual(set(section), ALLOWED_KEYS)

    def test_report_text_never_contains_paths_keys_or_signatures(self):
        with tempfile.TemporaryDirectory() as directory:
            service = ComponentManagement(Path(directory), source=TrustedSource(test_channel.policy()))
            text = json.dumps(channel_report_section(CPU_PROFILE, service), ensure_ascii=False)
            self.assertNotIn(directory, text)
        self.assertNotIn('payload', text)
        self.assertNotIn('signature', text)
        self.assertNotIn('"message"', text)
        self.assertNotIn('BEGIN', text)

    def test_unknown_declaration_is_rejected(self):
        with self.assertRaises(ValueError):
            channel_report_section({'test_channel': 'CPU-TEST'})


if __name__ == '__main__':
    unittest.main()
