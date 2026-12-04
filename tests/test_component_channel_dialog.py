"""B3-7b1-3：元件對話框的測試通道模式（Linux Qt offscreen）。

按鈕狀態依 catalog_status 決定；重設必須經過確認，取消時完全不動檔案。
"""
from dataclasses import replace
import os
import time
import unittest
from unittest.mock import patch

from desktop_app.components.management import ComponentManagement, TrustedSource
from test_component_channel_service import KEY_ID, NOW, VALID, EXPIRED, ChannelServiceFixture, catalog_bytes
from test_component_lifecycle import HOST, health

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')


class ChannelDialogTests(ChannelServiceFixture):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        from qt_support import release_test_widgets
        cls.addClassCleanup(release_test_widgets, cls.app)

    def setUp(self):
        super().setUp()
        self.dialogs = []
        self.addCleanup(self.close_dialogs)

    def close_dialogs(self):
        for dialog in self.dialogs:
            if dialog.busy():
                dialog.cancel()
                dialog.job.wait(15000)
            self.app.processEvents()
            dialog.close()

    def wait(self, dialog):
        deadline = time.monotonic() + 20
        while dialog.busy() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        for _ in range(3):
            self.app.processEvents()
        self.assertFalse(dialog.busy(), 'dialog operation did not finish in time')

    def open_dialog(self, service):
        from desktop_app.component_dialog import ComponentDialog
        dialog = ComponentDialog(service)
        self.dialogs.append(dialog)
        self.wait(dialog)
        return dialog

    def channel_service(self, directory=None, policy=None):
        policy = self.policy if policy is None else policy
        service = ComponentManagement(directory or self.directory,
                                      source=TrustedSource(policy, 'https://example.invalid/catalog'),
                                      host=HOST, health_checks={'fixture.health': health})
        service.verifier.clock = lambda: NOW
        return service

    def write_state(self, state, directory):
        """依測試需要的目錄狀態寫入保存檔，回傳對應的服務實例。"""
        service = self.channel_service(directory)
        if state == 'valid':
            self.assertEqual(self.import_(service, catalog_bytes(self.key, [self.spec], revision=2)).state, 'completed')
        elif state == 'expired':
            service.catalog_path.parent.mkdir(parents=True, exist_ok=True)
            service.catalog_path.write_bytes(catalog_bytes(self.key, [self.spec], revision=2, window=EXPIRED))
        elif state == 'unusable':
            service.catalog_path.parent.mkdir(parents=True, exist_ok=True)
            service.catalog_path.write_bytes(catalog_bytes(self.key, [self.spec], revision=2, window=VALID))
            revoked = replace(self.policy, revoked_keys=frozenset({KEY_ID}))
            return self.channel_service(directory, policy=revoked)
        elif state == 'corrupt':
            service.catalog_path.parent.mkdir(parents=True, exist_ok=True)
            service.catalog_path.write_bytes(b'damaged')
        return self.channel_service(directory)

    def test_channel_dialog_shows_status_and_disables_network_actions(self):
        self.write_state('valid', self.directory)
        dialog = self.open_dialog(self.channel_service())
        self.assertTrue(dialog.channel_mode)
        self.assertFalse(dialog.channel_label.isHidden())
        self.assertIn('CPU 元件測試通道', dialog.channel_label.text())
        self.assertIn('版次：2', dialog.channel_label.text())
        self.assertIn('到期：', dialog.channel_label.text())
        self.assertFalse(dialog.buttons['install'].isEnabled())
        self.assertFalse(dialog.buttons['repair'].isEnabled())
        self.assertFalse(dialog.online_button.isEnabled())
        self.assertTrue(dialog.catalog_button.isEnabled())
        self.assertFalse(dialog.reset_button.isEnabled())

    def test_formal_dialog_has_no_channel_controls(self):
        dialog = self.open_dialog(ComponentManagement(self.root/'formal', host=HOST))
        self.assertFalse(dialog.channel_mode)
        self.assertTrue(dialog.channel_label.isHidden())
        self.assertTrue(dialog.reset_button.isHidden())
        self.assertFalse(dialog.reset_button.isEnabled())

    def test_reset_is_enabled_only_for_a_corrupt_saved_catalog(self):
        expected = {'absent': False, 'valid': False, 'expired': False, 'unusable': False, 'corrupt': True}
        for state, enabled in expected.items():
            with self.subTest(state=state):
                directory = self.root/state
                service = self.write_state(state, directory)
                dialog = self.open_dialog(service)
                self.assertEqual(dialog.channel_status.state, state)
                self.assertIs(dialog.reset_button.isEnabled(), enabled)

    def test_reset_cancelled_at_confirmation_leaves_the_file_untouched(self):
        self.write_state('corrupt', self.directory)
        from PySide6.QtWidgets import QMessageBox
        dialog = self.open_dialog(self.channel_service())
        refresh_job = dialog.job  # 開啟時的讀取工作；取消確認後不得新增任何維護工作
        before = self.channel_service().catalog_path.read_bytes()
        with patch('desktop_app.component_dialog.QMessageBox.warning',
                   return_value=QMessageBox.StandardButton.No) as warning:
            dialog.reset_button.click()
        self.assertEqual(warning.call_count, 1)
        self.assertIs(dialog.job, refresh_job)  # 取消時不啟動任何維護操作
        self.assertEqual(self.channel_service().catalog_path.read_bytes(), before)
        self.assertEqual(dialog.channel_status.state, 'corrupt')

    def test_reset_confirmed_quarantines_damaged_file_and_reenables_import(self):
        self.write_state('corrupt', self.directory)
        from PySide6.QtWidgets import QMessageBox
        dialog = self.open_dialog(self.channel_service())
        with patch('desktop_app.component_dialog.QMessageBox.warning',
                   return_value=QMessageBox.StandardButton.Yes) as warning:
            dialog.reset_button.click()
        self.assertEqual(warning.call_count, 1)
        self.wait(dialog)
        self.assertEqual(dialog.last_result.state, 'completed', dialog.last_result.message)
        self.assertFalse(self.channel_service().catalog_path.exists())
        self.assertEqual(dialog.channel_status.state, 'absent')
        self.assertFalse(dialog.reset_button.isEnabled())
        quarantined = [item for item in self.channel_service().catalog_path.parent.iterdir() if '.damaged-' in item.name]
        self.assertEqual(len(quarantined), 1)
        self.assertEqual(quarantined[0].read_bytes(), b'damaged')

    def test_failed_background_status_read_shows_message_and_keeps_dialog_usable(self):
        # 背景讀取目錄狀態丟出例外：對話框要顯示無法讀取的訊息、不啟用重設，且背景作業仍會結束（busy 為假）。
        self.write_state('corrupt', self.directory)
        service = self.channel_service()
        with patch.object(service, 'catalog_status', side_effect=RuntimeError('boom')):
            dialog = self.open_dialog(service)
        self.assertIn('無法讀取', dialog.channel_label.text())
        self.assertFalse(dialog.reset_button.isEnabled())
        self.assertFalse(dialog.busy())
        self.assertIsNone(dialog.channel_status)

    def test_expired_channel_keeps_license_and_remove_but_blocks_install(self):
        self.write_state('expired', self.directory)
        dialog = self.open_dialog(self.channel_service())
        self.assertEqual(dialog.channel_status.state, 'expired')
        self.assertIn('已過期', dialog.channel_status.message)
        self.assertFalse(dialog.buttons['install'].isEnabled())
        self.assertFalse(dialog.reset_button.isEnabled())


if __name__ == '__main__':
    unittest.main()
