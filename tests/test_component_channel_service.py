"""B3-7b1-2 驗收：離線測試通道的服務層限制、保存目錄的高水位、損毀阻擋與明確重設。

真實 Ed25519 簽署與 ZIP 安裝，所有私鑰於測試內產生。時鐘固定為 NOW，目錄時間相對於它設定。
「重啟」以新的 ComponentManagement 實例模擬；「跨程序」以另一個實例加上同一份保存檔模擬。
"""
from dataclasses import replace
from datetime import datetime, timezone
import base64
from pathlib import Path
import json
import os
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from desktop_app.components import test_channel
from desktop_app.components.catalog import CatalogError, CatalogVerifier, canonical_json
from desktop_app.components.downloads import DownloadService
from desktop_app.components.lifecycle_store import LifecycleError, LifecycleStore
from desktop_app.components.locks import file_lock
from desktop_app.components.management import ComponentManagement, TrustedSource, catalog_file_name
from desktop_app.components.network import OfflineOnlyError, fetch_catalog, opener_for
from desktop_app.component_workers.managed import ManagedContext, ManagedOCRSession
from test_component_lifecycle import HOST, bundle, health

NOW = datetime(2026, 11, 6, tzinfo=timezone.utc)
KEY_ID = test_channel.KEY_ID
CATALOG_ID = test_channel.CATALOG_ID
VALID = ('2026-11-05T00:00:00Z', '2026-12-05T00:00:00Z')    # 30 天，目前有效
EXPIRED = ('2026-09-01T00:00:00Z', '2026-09-30T00:00:00Z')  # 目前已過期


def catalog_bytes(key, specs, *, revision=1, window=VALID, pretty=False, catalog_id=CATALOG_ID, policy_version=1):
    issued, expires = window
    payload = dict(schema_version=1, catalog_id=catalog_id, revision=revision, trust_policy_version=policy_version,
                   issued_at=issued, expires_at=expires, components=[item.to_dict() for item in specs])
    signature = dict(key_id=KEY_ID, algorithm='ed25519', value=base64.b64encode(key.sign(canonical_json(payload))).decode())
    raw = canonical_json(dict(payload=payload, signature=signature))
    if pretty:
        return json.dumps(json.loads(raw), indent=2, ensure_ascii=False).encode('utf-8')
    return raw


class ChannelServiceFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.directory = self.root / '中文設定'
        self.spec, self.archive = bundle(self.root / 'external')
        self.new, self.new_archive = bundle(self.root / 'external', version='2.0.0')
        self.key = Ed25519PrivateKey.generate()
        self.policy = replace(test_channel.policy(), keys={KEY_ID: self.key.public_key().public_bytes_raw()})
        self.calls = []

    def recorder(self, request, timeout=None):
        self.calls.append(getattr(request, 'full_url', request))
        raise AssertionError('測試通道不得發出網路請求')

    def service(self, *, opener=None):
        service = ComponentManagement(self.directory, source=TrustedSource(self.policy, 'https://example.invalid/catalog'),
                                      host=HOST, health_checks={'fixture.health': health}, opener=opener)
        service.verifier.clock = lambda: NOW
        return service

    def catalog(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path

    def import_(self, service, data, name='catalog.json'):
        return service.run('catalog_file', path=self.catalog(name, data))

    def saved(self):
        return self.service().catalog_path.read_bytes()


class ChannelServiceTests(ChannelServiceFixture):
    def test_test_channel_catalog_file_name_is_derived_and_dev_name_unchanged(self):
        self.assertEqual(catalog_file_name(self.policy), 'component-catalog-markitdown-cpu-test-v1.json')
        self.assertEqual(self.service().catalog_path.name, 'component-catalog-markitdown-cpu-test-v1.json')
        dev = replace(self.policy, offline_only=False, max_validity_seconds=None)
        self.assertEqual(catalog_file_name(dev), 'component-catalog.json')
        self.assertEqual(ComponentManagement(self.directory, source=TrustedSource(dev), host=HOST).catalog_path.name,
                         'component-catalog.json')

    def test_restart_rejects_lower_revision_and_keeps_saved_file(self):
        self.assertEqual(self.import_(self.service(), catalog_bytes(self.key, [self.spec], revision=2)).state, 'completed')
        before = self.saved()
        restarted = self.service()  # 新實例：記憶體高水位是空的，必須由保存檔決定
        result = self.import_(restarted, catalog_bytes(self.key, [self.spec], revision=1))
        self.assertEqual(result.state, 'failed')
        self.assertIn('版本', result.message)
        self.assertEqual(self.saved(), before)

    def test_expired_saved_catalog_sets_threshold_and_blocks_grant_but_keeps_license_and_remove(self):
        path = self.service().catalog_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(catalog_bytes(self.key, [self.spec], revision=3, window=EXPIRED))
        service = self.service()
        self.assertEqual(service._saved_status()[0], 'expired')
        result = self.import_(service, catalog_bytes(self.key, [self.spec], revision=2))
        self.assertEqual(result.state, 'failed')  # 過期目錄已設門檻，較低版次仍被拒絕
        result = self.import_(service, catalog_bytes(self.key, [self.spec], revision=3, window=EXPIRED), 'expired.json')
        self.assertEqual(result.state, 'failed')
        self.assertIn('過期', result.message)
        result = service.run('offline', self.spec.key, self.archive)
        self.assertEqual(result.state, 'failed')
        self.assertIn('過期', result.message)
        self.assertEqual(self.import_(service, catalog_bytes(self.key, [self.spec], revision=4)).state, 'completed')

    def test_cross_process_same_revision_different_content_is_rejected_same_content_accepted(self):
        self.assertEqual(self.import_(self.service(), catalog_bytes(self.key, [self.spec], revision=2)).state, 'completed')
        other = self.service()
        changed = catalog_bytes(self.key, [self.spec], revision=2, window=('2026-11-04T00:00:00Z', '2026-12-04T00:00:00Z'))
        before = self.saved()
        self.assertEqual(self.import_(other, changed, 'changed.json').state, 'failed')
        self.assertEqual(self.saved(), before)
        same_other_spacing = catalog_bytes(self.key, [self.spec], revision=2, pretty=True)
        self.assertEqual(self.import_(self.service(), same_other_spacing, 'pretty.json').state, 'completed')

    def test_corrupt_saved_catalog_blocks_import_and_ocr_until_reset(self):
        self.assertEqual(self.import_(self.service(), catalog_bytes(self.key, [self.spec], revision=2)).state, 'completed')
        self.service().catalog_path.write_bytes(b'not a catalog')
        service = self.service()
        result = self.import_(service, catalog_bytes(self.key, [self.spec], revision=2))
        self.assertEqual(result.state, 'failed')
        self.assertIn('損毀', result.message)
        with self.assertRaises(CatalogError) as caught:service._catalog()
        self.assertIn('重設測試目錄', str(caught.exception))
        session = ManagedOCRSession(ManagedContext(str(self.directory), self.policy),
                                    SimpleNamespace(component_id=None, component_version=None, cpu_threads=1),
                                    checkpoint=lambda: None, progress=lambda message: None)
        with self.assertRaises(CatalogError) as ocr:session._start()
        self.assertIn('損毀', str(ocr.exception))
        self.assertEqual(self.service().catalog_path.read_bytes(), b'not a catalog')  # 未被偷偷覆寫或刪除

    def test_reset_restores_minimum_revision_floor(self):
        self.assertEqual(self.import_(self.service(), catalog_bytes(self.key, [self.spec], revision=5)).state, 'completed')
        self.service().catalog_path.write_bytes(b'damaged')
        service = self.service()
        result = service.run('reset_catalog')
        self.assertEqual(result.state, 'completed', result.message)
        quarantined = [item for item in self.service().catalog_path.parent.iterdir() if '.damaged-' in item.name]
        self.assertEqual(len(quarantined), 1)
        self.assertEqual(quarantined[0].read_bytes(), b'damaged')  # 隔離而非刪除
        self.assertFalse(self.service().catalog_path.exists())
        self.assertEqual(self.import_(self.service(), catalog_bytes(self.key, [self.spec], revision=1)).state, 'completed')

    def test_reset_refused_when_not_corrupt(self):
        self.assertEqual(self.import_(self.service(), catalog_bytes(self.key, [self.spec], revision=2)).state, 'completed')
        before = self.saved()
        result = self.service().run('reset_catalog')
        self.assertEqual(result.state, 'failed')
        self.assertIn('未損毀', result.message)
        self.assertEqual(self.saved(), before)

    def test_reset_refused_with_worker_lease_maintenance_or_journal(self):
        self.assertEqual(self.import_(self.service(), catalog_bytes(self.key, [self.spec], revision=2)).state, 'completed')
        self.service().catalog_path.write_bytes(b'damaged')
        service = self.service()
        registry = service.registry_path / '.locks'
        registry.mkdir(parents=True, exist_ok=True)
        with file_lock(registry / 'worker-use.lock', exclusive=False):
            result = self.service().run('reset_catalog')
            self.assertEqual(result.state, 'failed')
        with file_lock(registry / 'lifecycle.lock', exclusive=False):
            result = self.service().run('reset_catalog')
            self.assertEqual(result.state, 'failed')
        with patch.object(LifecycleStore, 'journals', return_value=[object()]):
            result = self.service().run('reset_catalog')
            self.assertEqual(result.state, 'failed')
            self.assertIn('未完成維護', result.message)
        self.assertEqual(self.service().catalog_path.read_bytes(), b'damaged')  # 三次拒絕都未動檔
        self.assertEqual(self.service().run('reset_catalog').state, 'completed')

    def test_cancel_and_failed_replace_keep_saved_catalog(self):
        self.assertEqual(self.import_(self.service(), catalog_bytes(self.key, [self.spec], revision=2)).state, 'completed')
        before = self.saved()
        service = self.service()
        cancelled = Event()
        cancelled.set()
        result = service.run('catalog_file', path=self.catalog('c.json', catalog_bytes(self.key, [self.spec], revision=3)),
                             cancel=cancelled)
        self.assertEqual(result.state, 'cancelled')
        self.assertEqual(self.saved(), before)
        real_replace = os.replace
        target = service.catalog_path

        def fail_for_catalog(source, destination, *args, **kwargs):
            if Path(destination) == target:
                raise OSError('模擬寫入失敗')
            return real_replace(source, destination, *args, **kwargs)

        with patch('desktop_app.components.management.os.replace', side_effect=fail_for_catalog):
            result = service.run('catalog_file', path=self.catalog('d.json', catalog_bytes(self.key, [self.spec], revision=3)))
        self.assertEqual(result.state, 'failed')
        self.assertEqual(self.saved(), before)
        # 同一實例重試同一份較新目錄，不應被失敗那次殘留的高水位擋住。
        retry = service.run('catalog_file', path=self.catalog('e.json', catalog_bytes(self.key, [self.spec], revision=3)))
        self.assertEqual(retry.state, 'completed', retry.message)

    def test_offline_channel_refuses_online_install_repair_without_any_request(self):
        self.assertEqual(self.import_(self.service(opener=self.recorder), catalog_bytes(self.key, [self.spec], revision=2)).state,
                         'completed')
        service = self.service(opener=self.recorder)
        for result in (service.run('catalog_online'), service.run('install', self.spec.key), service.run('repair', self.spec.key)):
            self.assertEqual(result.state, 'failed')
            self.assertIn('離線', result.message)
        self.assertEqual(self.calls, [])

    def test_injected_opener_is_never_called_by_download_fetch_or_opener_paths(self):
        verifier = CatalogVerifier(self.policy, lambda: NOW)
        raw = catalog_bytes(self.key, [self.spec], revision=2)
        with self.assertRaises(OfflineOnlyError):
            DownloadService(self.root / 'cache', verifier, opener=self.recorder).download(raw, *self.spec.key)
        with self.assertRaises(OfflineOnlyError):
            fetch_catalog('https://example.invalid/catalog', verifier, opener=self.recorder)
        with self.assertRaises(OfflineOnlyError):
            opener_for(self.policy)(SimpleNamespace(full_url='https://example.invalid/x'), timeout=1)
        self.assertEqual(self.calls, [])
        self.assertFalse((self.root / 'cache').exists() and any((self.root / 'cache').iterdir()))

    def test_managed_session_on_offline_channel_issues_no_request(self):
        self.assertEqual(self.import_(self.service(), catalog_bytes(self.key, [self.spec], revision=2)).state, 'completed')
        session = ManagedOCRSession(ManagedContext(str(self.directory), self.policy),
                                    SimpleNamespace(component_id=None, component_version=None, cpu_threads=1),
                                    checkpoint=lambda: None, progress=lambda message: None)
        with patch('urllib.request.OpenerDirector.open', side_effect=AssertionError('no request')) as opened:
            with self.assertRaises(LifecycleError):session._start()  # 目錄有效但沒有已啟用版本，停在租約前
        self.assertEqual(opened.call_count, 0)

    def test_offline_import_install_license_remove_work(self):
        self.assertEqual(self.import_(self.service(), catalog_bytes(self.key, [self.spec], revision=2)).state, 'completed')
        service = self.service()
        self.assertEqual(service.run('offline', self.spec.key, self.archive).state, 'completed')
        license_result = service.run('license', self.spec.key)
        self.assertEqual(license_result.state, 'completed', license_result.message)
        self.assertTrue(license_result.document)
        # 目錄過期後：授權查看與移除仍可用，但新的安裝被拒。
        self.service().catalog_path.write_bytes(catalog_bytes(self.key, [self.spec], revision=3, window=EXPIRED))
        self.assertEqual(self.service().run('license', self.spec.key).state, 'completed')
        self.assertEqual(self.service().run('offline', self.new.key, self.new_archive).state, 'failed')
        self.assertEqual(self.service().run('remove', self.spec.key).state, 'completed')

    def test_development_fixture_expired_catalog_keeps_previous_behavior(self):
        dev_policy = replace(self.policy, catalog_id='test-catalog', offline_only=False, max_validity_seconds=None)
        dev = ComponentManagement(self.directory, source=TrustedSource(dev_policy), host=HOST,
                                  health_checks={'fixture.health': health})
        dev.verifier.clock = lambda: NOW
        dev.catalog_path.parent.mkdir(parents=True, exist_ok=True)
        dev.catalog_path.write_bytes(catalog_bytes(self.key, [self.spec], revision=3, window=EXPIRED, catalog_id='test-catalog'))
        # 開發 fixture 的既有行為：過期目錄不設門檻，較低版次仍可匯入。
        lower = catalog_bytes(self.key, [self.spec], revision=1, catalog_id='test-catalog')
        result = dev.run('catalog_file', path=self.catalog('dev.json', lower))
        self.assertEqual(result.state, 'completed', result.message)


if __name__ == '__main__':
    unittest.main()
