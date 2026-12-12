"""B3-12f3：CPU 內容對照、CPU ZIP 內部一致性與測試通道基本包結構對照。只用合成 fixture。

合成資料只驗證比對規則的正反例，不代表真實 X 的 740 檔或 ZIP 已經通過；真實 hosted artifact 在本環境無法下載。
測試通道的正例使用 repo 內真實的 test_channel.py 與 sign_cpu_test_catalog.py，因為那兩個檔案的公鑰必須一致。
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import cpu_content_equivalence as eq  # noqa: E402
from candidate_inventory import snapshot  # noqa: E402
from python_archive_inventory import zip_members  # noqa: E402

SOURCE = 'a'*40
PROVENANCE = 'b'*64
DATA = eq.DATA
RECORD = '_internal/numpy-2.5.4.dist-info/RECORD'


def write_zip(path, members, compression=zipfile.ZIP_DEFLATED):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, 'w', compression=compression) as archive:
        for name, data in members.items():
            archive.writestr(name, data)


def write_tree(root, files):
    for name, data in files.items():
        path = root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def base_files():
    members = {'a.pyc': b'x'*100, 'b.pyc': b'y'*50}
    return {
        'app.dll': b'app',
        'MarkItDownBase.exe': b'exe',
        'MarkItDownOCRWorker.exe': b'worker exe',
        'app_helper.exe': b'helper exe',
        '_internal/MarkItDownOCRWorker.exe': b'nested worker exe',
        DATA+'native/source.json': b'receipt',
        DATA+'native/manifest.json': b'manifest',
        RECORD: b'record',
        '_internal/pyside6_essentials-6.12.0.dist-info/RECORD': b'pyside record',
        '_internal/worker-assets/native/manifest.json': b'worker manifest',
        '_internal/worker-assets/engine.bin': b'engine',
    }, members


class CpuBundleFixture(unittest.TestCase):
    """建立 X 的保存子集與審閱（合成），再對各種重建結果做比對。"""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.original = self.root/'original'
        files, members = base_files()
        write_tree(self.original, files)
        write_zip(self.original/eq.BASE_LIBRARY, members)
        self.pure = [dict(name='markitdown', kind='', origin='distribution', source_sha256='c'*64, source_bytes=9)]
        rows = snapshot(self.original)
        inventory = dict(files=rows)
        self.subset = dict(check=eq.RETAINED_CHECK, schema_version=1, profile='cpu', source_commit=SOURCE,
                           provenance_report_sha256=PROVENANCE,
                           inventory_sha256=eq.sha_json(inventory), pure_modules_sha256=eq.sha_json(self.pure),
                           candidate_inventory=inventory, pure_modules=self.pure)
        self.review = dict(profile='cpu', accepted=True, selection=dict(source_commit=SOURCE),
                           provenance_report_sha256=PROVENANCE,
                           inventory_sha256=self.subset['inventory_sha256'],
                           pure_modules_sha256=self.subset['pure_modules_sha256'],
                           inventory_summary=dict(files=len(rows)),
                           classification_input=dict(report=dict(python_archives=dict(base_library=dict(
                               members=zip_members(self.original/eq.BASE_LIBRARY))))))
        self.bundle = self.root/'bundle'
        self.reset()

    def reset(self):
        """把重建目錄還原成與 X 位元組相同的內容。"""
        if self.bundle.exists():
            shutil.rmtree(self.bundle)
        shutil.copytree(self.original, self.bundle)

    def rebuilt(self, **overrides):
        value = dict(profile='cpu', source_commit=SOURCE, candidate_inventory=dict(files=snapshot(self.bundle)),
                     python_archives=dict(pure_modules=self.pure))
        value.update(overrides)
        return value

    def compare(self, rebuilt=None, subset=None, review=None):
        return eq.compare_cpu_bundle(self.bundle, rebuilt or self.rebuilt(), subset or self.subset,
                                     review or self.review, source=SOURCE)


class CpuBundleAcceptanceTests(CpuBundleFixture):
    def test_identical_rebuild_is_accepted_with_full_path_set(self):
        report = self.compare()
        self.assertTrue(report['accepted'])
        self.assertTrue(report['full_path_set_verified'])
        self.assertEqual(report['changed_generated_files'], [])
        self.assertEqual(report['counts']['files'], len(self.subset['candidate_inventory']['files']))

    def test_listed_generated_record_change_is_accepted_and_reported(self):
        write_tree(self.bundle, {RECORD: b'record rebuilt'})
        report = self.compare()
        self.assertEqual([row['path'] for row in report['changed_generated_files']], [RECORD])
        self.assertTrue(report['changed_generated_files'][0]['reason'])
        self.assertEqual(report['counts']['changed_generated'], 1)

    def test_archive_recompressed_with_same_members_is_accepted(self):
        # 同樣的成員、長度與 CRC32，只是壓縮方式不同：位元組雜湊會變，但 K4 允許的生成檔規則只看成員。
        _, members = base_files()
        write_zip(self.bundle/eq.BASE_LIBRARY, members, compression=zipfile.ZIP_STORED)
        report = self.compare()
        self.assertEqual([row['path'] for row in report['changed_generated_files']], [eq.BASE_LIBRARY])
        self.assertEqual(report['counts']['archive_members'], 2)

    def test_archive_member_content_change_is_rejected_by_crc(self):
        write_zip(self.bundle/eq.BASE_LIBRARY, {'a.pyc': b'x'*100, 'b.pyc': b'z'*50})
        with self.assertRaisesRegex(ValueError, 'CRC32'):
            self.compare()

    def test_archive_member_name_change_is_rejected(self):
        write_zip(self.bundle/eq.BASE_LIBRARY, {'a.pyc': b'x'*100, 'c.pyc': b'y'*50})
        with self.assertRaisesRegex(ValueError, 'member names'):
            self.compare()

    def test_listed_worker_exe_change_is_accepted_and_reported_with_sizes(self):
        # 12f4b：PyInstaller 入口的確切路徑已列入白名單；大小與雜湊改變時報告列出原大小與重建大小。
        write_tree(self.bundle, {eq.CARRIER_CPU: b'worker rebuilt, longer'})
        report = self.compare()
        rows = {row['path']: row for row in report['changed_generated_files']}
        self.assertEqual(list(rows), [eq.CARRIER_CPU])
        self.assertEqual(rows[eq.CARRIER_CPU]['original']['bytes'], len(b'worker exe'))
        self.assertEqual(rows[eq.CARRIER_CPU]['rebuilt']['bytes'], len(b'worker rebuilt, longer'))
        self.assertIn('PyInstaller', rows[eq.CARRIER_CPU]['reason'])


class CpuBundleRejectionTests(CpuBundleFixture):
    def test_extra_file_is_rejected(self):
        write_tree(self.bundle, {'extra.dll': b'new'})
        with self.assertRaisesRegex(ValueError, 'Bundle paths differ'):
            self.compare()

    def test_path_difference_message_lists_names(self):
        # 12f4b：路徑差異的訊息要能看出是哪個檔案，而不是只有數量。
        write_tree(self.bundle, {'extra.dll': b'new'})
        (self.bundle/'app.dll').unlink()
        with self.assertRaises(ValueError) as caught:
            self.compare()
        message = str(caught.exception)
        self.assertIn('多出 1 個：extra.dll', message)
        self.assertIn('缺少 1 個：app.dll', message)

    def test_unlisted_exe_change_is_rejected(self):
        # 不在確切白名單內的 exe（包括其他名稱，或同名但位於 _internal 底下）即使只改一個位元組也要拒絕。
        write_tree(self.bundle, {'app_helper.exe': b'changed'})
        with self.assertRaisesRegex(ValueError, 'Unexpected changed files.*app_helper.exe'):
            self.compare()
        self.reset()
        write_tree(self.bundle, {'_internal/MarkItDownOCRWorker.exe': b'changed'})
        with self.assertRaisesRegex(ValueError, 'Unexpected changed files.*_internal/MarkItDownOCRWorker.exe'):
            self.compare()

    def test_listed_worker_exe_with_other_change_is_still_rejected(self):
        # 允許 exe 改變，不代表同次其他非生成檔可以一起改變。
        write_tree(self.bundle, {eq.CARRIER_CPU: b'rebuilt', 'app.dll': b'changed'})
        with self.assertRaisesRegex(ValueError, 'Unexpected changed files.*app.dll'):
            self.compare()

    def test_missing_file_is_rejected(self):
        (self.bundle/'app.dll').unlink()
        with self.assertRaisesRegex(ValueError, 'Bundle paths differ'):
            self.compare()

    def test_renamed_file_with_equal_count_is_rejected(self):
        (self.bundle/'app.dll').rename(self.bundle/'app2.dll')
        with self.assertRaisesRegex(ValueError, 'Bundle paths differ'):
            self.compare()

    def test_non_generated_sha_change_is_rejected(self):
        write_tree(self.bundle, {'app.dll': b'APP'})
        with self.assertRaisesRegex(ValueError, 'Unexpected changed files'):
            self.compare()

    def test_unlisted_generated_looking_file_is_rejected(self):
        # 同目錄、同類型的檔案不能因為「看起來是生成檔」而放行。
        write_tree(self.bundle, {DATA+'native/source.json': b'other receipt'})
        with self.assertRaisesRegex(ValueError, 'source.json'):
            self.compare()

    def test_changed_other_record_is_rejected(self):
        # 同樣是 dist-info RECORD，但不在 K4 確切清單內的檔案被改動時必須拒絕。
        write_tree(self.bundle, {'_internal/pyside6_essentials-6.12.0.dist-info/RECORD': b'changed'})
        with self.assertRaisesRegex(ValueError, 'Unexpected changed files'):
            self.compare()

    def test_wrong_profile_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Profile or source'):
            self.compare(rebuilt=self.rebuilt(profile='base'))

    def test_wrong_source_commit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Profile or source'):
            self.compare(rebuilt=self.rebuilt(source_commit='c'*40))

    def test_subset_for_wrong_source_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Profile or source'):
            self.compare(subset=dict(self.subset, source_commit='c'*40))

    def test_subset_for_wrong_profile_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Profile or source'):
            self.compare(subset=dict(self.subset, profile='base'))

    def test_pure_modules_mismatch_is_rejected(self):
        changed = [dict(self.pure[0], source_sha256='e'*64)]
        with self.assertRaisesRegex(ValueError, 'Pure modules'):
            self.compare(rebuilt=self.rebuilt(python_archives=dict(pure_modules=changed)))

    def test_subset_not_bound_to_review_hashes_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'not bound'):
            self.compare(review=dict(self.review, inventory_sha256='f'*64))

    def test_review_not_accepted_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Profile or source'):
            self.compare(review=dict(self.review, accepted=False))

    def test_path_count_must_match_reviewed_summary(self):
        with self.assertRaisesRegex(ValueError, 'path count'):
            self.compare(review=dict(self.review, inventory_summary=dict(files=999)))

    def test_inventory_must_match_disk_bytes(self):
        rebuilt = self.rebuilt()
        write_tree(self.bundle, {'app.dll': b'changed after snapshot'})
        with self.assertRaises(ValueError):
            self.compare(rebuilt=rebuilt)


class CpuArchiveTests(unittest.TestCase):
    """cpu ZIP：成員、描述檔與同次重建 bundle 的一致性。"""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bundle = self.root/'bundle'
        files, members = base_files()
        write_tree(self.bundle, files)
        write_zip(self.bundle/eq.BASE_LIBRARY, members)
        self.zip = self.root/'onnx-cpu-ocr-development.zip'
        self.notice = b'NOTICE text'
        self.build()

    def build(self, extra=None, omit=(), notice=True):
        """依 bundle 目前內容打包成 ZIP，並產生與實際 ZIP 相符的描述檔；extra 可加入額外成員。"""
        entries = {}
        for path in sorted(p for p in self.bundle.rglob('*') if p.is_file()):
            entries[path.relative_to(self.bundle).as_posix()] = path.read_bytes()
        if notice:
            entries[eq.NOTICE] = self.notice
        for name in omit:
            entries.pop(name, None)
        entries.update(extra or {})
        write_zip(self.zip, entries)
        listed = [dict(path=n, size=len(d), sha256=hashlib.sha256(d).hexdigest()) for n, d in entries.items()]
        self.descriptor = dict(package_sha256=eq.file_sha256(self.zip), download_bytes=self.zip.stat().st_size,
                               unpacked_bytes=sum(item['size'] for item in listed), files=listed)
        self.bundle_rows = [dict(path=row['path'], bytes=row['bytes'], sha256=row['sha256'])
                            for row in snapshot(self.bundle)]

    def check(self):
        return eq.compare_cpu_archive(self.zip, self.descriptor, self.bundle_rows)

    def test_consistent_zip_is_accepted(self):
        report = self.check()
        self.assertTrue(report['accepted'])
        self.assertEqual(report['members'], len(self.bundle_rows) + 1)
        self.assertIn('內部一致性', report['scope'])

    def test_missing_notice_is_rejected(self):
        self.build(notice=False)
        with self.assertRaisesRegex(ValueError, 'NOTICE'):
            self.check()

    def test_extra_member_not_in_bundle_is_rejected(self):
        self.build(extra={'extra.txt': b'x'})
        with self.assertRaisesRegex(ValueError, 'payload paths'):
            self.check()

    def test_bundle_file_missing_from_zip_is_rejected(self):
        self.build(omit=('app.dll',))
        with self.assertRaisesRegex(ValueError, 'payload paths'):
            self.check()

    def test_bundle_content_changed_after_packaging_is_rejected(self):
        self.build()
        write_tree(self.bundle, {'app.dll': b'changed'})
        self.bundle_rows = [dict(path=row['path'], bytes=row['bytes'], sha256=row['sha256'])
                            for row in snapshot(self.bundle)]
        with self.assertRaisesRegex(ValueError, 'size or sha256'):
            self.check()

    def test_descriptor_package_hash_mismatch_is_rejected(self):
        self.descriptor['package_sha256'] = 'f'*64
        with self.assertRaisesRegex(ValueError, 'sha256 or length'):
            self.check()

    def test_descriptor_file_list_mismatch_is_rejected(self):
        self.descriptor['files'][0] = dict(self.descriptor['files'][0], size=self.descriptor['files'][0]['size'] + 1)
        with self.assertRaisesRegex(ValueError, 'member'):
            self.check()

    def test_descriptor_unpacked_size_mismatch_is_rejected(self):
        self.descriptor['unpacked_bytes'] += 1
        with self.assertRaisesRegex(ValueError, 'unpacked'):
            self.check()

    def test_full_component_descriptor_with_extra_fields_is_accepted(self):
        # 12f4b 修正：真實的 component.json 另含 schema_version、component_id 等欄位（ComponentSpec.to_dict 共 22 個），
        # 它們不影響成員比對；先前「欄位必須恰好四個」的規則會拒絕所有真實描述檔。
        self.descriptor.update(schema_version=1, component_id='onnx-cpu', version='0.1.0', kind='engine',
                               display_name='x', required=False, signature=None)
        self.assertTrue(self.check()['accepted'])

    def test_descriptor_missing_required_field_is_rejected(self):
        del self.descriptor['files']
        with self.assertRaisesRegex(ValueError, 'required field'):
            self.check()

    def test_descriptor_entry_missing_from_zip_is_reported_by_name_and_count(self):
        self.descriptor['files'].append(dict(path='ghost.dll', size=1, sha256='0'*64))
        with self.assertRaises(ValueError) as caught:
            self.check()
        message = str(caught.exception)
        self.assertIn('缺少 1 個：ghost.dll', message)
        self.assertIn('多出 0 個', message)

    def test_zip_member_missing_from_descriptor_is_reported_by_name_and_count(self):
        self.descriptor['files'] = [row for row in self.descriptor['files'] if row['path'] != 'app.dll']
        with self.assertRaises(ValueError) as caught:
            self.check()
        message = str(caught.exception)
        self.assertIn('多出 1 個：app.dll', message)
        self.assertIn('缺少 0 個', message)

    def test_size_difference_is_reported_as_changed_member(self):
        row = next(item for item in self.descriptor['files'] if item['path'] == 'app.dll')
        row['size'] += 1
        with self.assertRaises(ValueError) as caught:
            self.check()
        self.assertIn('大小或雜湊不同 1 個：app.dll', str(caught.exception))

    def test_detail_lists_at_most_twenty_names_but_the_full_count(self):
        self.descriptor['files'].extend(dict(path='g%02d.dll' % i, size=1, sha256='0'*64) for i in range(25))
        with self.assertRaises(ValueError) as caught:
            self.check()
        message = str(caught.exception)
        self.assertIn('缺少 25 個', message)
        self.assertIn('g19.dll', message)
        self.assertNotIn('g20.dll', message)

    def test_unsafe_member_path_is_rejected(self):
        self.build(extra={'../evil.txt': b'x'})
        with self.assertRaises(ValueError):
            self.check()

    def test_symlink_or_missing_zip_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'missing, linked'):
            eq.compare_cpu_archive(self.root/'absent.zip', self.descriptor, self.bundle_rows)


class TestChannelBaseTests(unittest.TestCase):
    """測試通道基本包對 X 的正式 base 子集：只允許 test_channel 模組、build-profile 與承載檔的差異。"""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.original = self.root/'official'
        self.bundle = self.root/'test'
        profile = b'{"schema_version": 2, "id": "base", "test_channel": "none"}'
        self.pure = [dict(name='markitdown', kind='', origin='distribution', source_sha256='c'*64, source_bytes=9)]
        write_tree(self.original, {
            'MarkItDownBase.exe': b'official exe',
            'app.dll': b'app',
            DATA+'build-profile.json': profile,
            DATA+'native/source.json': b'receipt',
            eq.TEST_MANIFEST: manifest_bytes(self.pure),
            '_internal/xlsxwriter-3.3.1.dist-info/RECORD': b'official xlsx record',
            '_internal/xlsxwriter-3.3.1.dist-info/METADATA': b'official xlsx metadata',
        })
        self.test_source = eq.TEST_SOURCE
        inventory = dict(files=snapshot(self.original))
        self.subset = dict(check=eq.RETAINED_CHECK, schema_version=1, profile='base', source_commit=SOURCE,
                           provenance_report_sha256=PROVENANCE, inventory_sha256=eq.sha_json(inventory),
                           pure_modules_sha256=eq.sha_json(self.pure), candidate_inventory=inventory,
                           pure_modules=self.pure)
        self.review = dict(profile='base', accepted=True, selection=dict(source_commit=SOURCE),
                           provenance_report_sha256=PROVENANCE, inventory_sha256=self.subset['inventory_sha256'],
                           pure_modules_sha256=self.subset['pure_modules_sha256'])
        self.reset()

    def reset(self):
        if self.bundle.exists():
            shutil.rmtree(self.bundle)
        shutil.copytree(self.original, self.bundle)
        write_tree(self.bundle, {DATA+'build-profile.json': b'{"schema_version": 2, "id": "base", "test_channel": "cpu-test"}',
                                 'MarkItDownBase.exe': b'test exe',
                                 eq.TEST_MANIFEST: manifest_bytes(self.pure + [self.module_row()])})

    def module_row(self, source=None):
        return dict(name=eq.TEST_MODULE, kind='', origin='application',
                    source_sha256=eq.file_sha256(source or self.test_source), source_bytes=1)

    def rebuilt(self, pure=None, **overrides):
        value = dict(profile='base', source_commit=SOURCE, candidate_inventory=dict(files=snapshot(self.bundle)),
                     python_archives=dict(pure_modules=pure if pure is not None else self.pure + [self.module_row()]))
        value.update(overrides)
        return value

    def compare(self, rebuilt=None, **kwargs):
        options = dict(source=SOURCE, test_source=self.test_source)
        options.update(kwargs)
        return eq.compare_test_channel_base(self.bundle, rebuilt or self.rebuilt(), self.subset, self.review, **options)

    def test_expected_test_channel_difference_is_accepted(self):
        report = self.compare()
        self.assertTrue(report['accepted'])
        self.assertEqual(report['added_pure_modules'], [eq.TEST_MODULE])
        changed = {row['path'] for row in report['changed_files']}
        self.assertIn(DATA+'build-profile.json', changed)
        self.assertIn('MarkItDownBase.exe', changed)
        self.assertIn('indirect', report['key_binding'])

    def test_extra_pure_module_beyond_test_module_is_rejected(self):
        extra = dict(name='other.module', kind='', origin='application', source_sha256='d'*64, source_bytes=1)
        with self.assertRaisesRegex(ValueError, 'outside the allowed'):
            self.compare(self.rebuilt(pure=self.pure + [self.module_row(), extra]))

    def test_removed_pure_module_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'outside the allowed'):
            self.compare(self.rebuilt(pure=[]))

    def test_changed_existing_pure_module_is_rejected(self):
        changed = [dict(self.pure[0], source_sha256='e'*64), self.module_row()]
        with self.assertRaisesRegex(ValueError, 'outside the allowed'):
            self.compare(self.rebuilt(pure=changed))

    def test_test_module_row_must_match_repository_source(self):
        bad = self.module_row()
        bad['source_sha256'] = 'e'*64
        with self.assertRaisesRegex(ValueError, 'source fingerprint'):
            self.compare(self.rebuilt(pure=self.pure + [bad]))

    def test_changed_file_outside_allowed_list_is_rejected(self):
        write_tree(self.bundle, {'app.dll': b'changed'})
        with self.assertRaisesRegex(ValueError, 'changed files outside'):
            self.compare()

    def test_build_profile_must_declare_cpu_test(self):
        write_tree(self.bundle, {DATA+'build-profile.json': b'{"test_channel": "none", "id": "base"}'})
        with self.assertRaisesRegex(ValueError, 'test_channel'):
            self.compare()

    def test_unchanged_build_profile_is_rejected(self):
        write_tree(self.bundle, {DATA+'build-profile.json': (self.original/(DATA+'build-profile.json')).read_bytes()})
        with self.assertRaisesRegex(ValueError, 'test_channel'):
            self.compare()

    def test_wrong_profile_or_source_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Profile or source'):
            self.compare(self.rebuilt(profile='cpu'))
        with self.assertRaisesRegex(ValueError, 'Profile or source'):
            self.compare(self.rebuilt(source_commit='c'*40))

    def test_path_set_difference_is_rejected(self):
        write_tree(self.bundle, {'extra.dll': b'x'})
        with self.assertRaisesRegex(ValueError, 'Bundle paths differ'):
            self.compare()

    def test_embedded_key_differing_from_signer_is_rejected(self):
        fake = self.root/'test_channel.py'
        fake.write_text("PUBLIC_KEY_OPENSSH = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFAKEKEYFAKEKEYFAKEKEYFAKEKEYFAKEKEYFAKEKEYFAKE'\n",
                        encoding='utf-8')
        self.test_source = fake
        # 假模組的指紋會改變，包內清單也必須同步，才能走到金鑰比對（否則會先被清單核對拒絕）。
        write_tree(self.bundle, {eq.TEST_MANIFEST: manifest_bytes(self.pure + [self.module_row(fake)])})
        with self.assertRaisesRegex(ValueError, 'public key'):
            self.compare(self.rebuilt(pure=self.pure + [self.module_row(fake)]))

    def test_key_constant_missing_is_rejected(self):
        fake = self.root/'test_channel.py'
        fake.write_text("X = 1\n", encoding='utf-8')
        self.test_source = fake
        write_tree(self.bundle, {eq.TEST_MANIFEST: manifest_bytes(self.pure + [self.module_row(fake)])})
        with self.assertRaisesRegex(ValueError, 'public key'):
            self.compare(self.rebuilt(pure=self.pure + [self.module_row(fake)]))

    def test_dist_info_record_change_is_accepted_and_reported(self):
        # 12f4b：xlsxwriter 等套件的 RECORD 在 pip 安裝時重建，路徑符合 _internal/<名稱>.dist-info/RECORD 即允許。
        write_tree(self.bundle, {'_internal/xlsxwriter-3.3.1.dist-info/RECORD': b'rebuilt xlsx record'})
        report = self.compare()
        rows = {row['path']: row['reason'] for row in report['changed_files']}
        self.assertIn('_internal/xlsxwriter-3.3.1.dist-info/RECORD', rows)
        self.assertIn('RECORD', rows['_internal/xlsxwriter-3.3.1.dist-info/RECORD'])

    def test_other_dist_info_file_change_is_rejected(self):
        # 同一個 dist-info 目錄內的 METADATA 不在允許樣式內，改動時必須拒絕。
        write_tree(self.bundle, {'_internal/xlsxwriter-3.3.1.dist-info/METADATA': b'changed metadata'})
        with self.assertRaisesRegex(ValueError, 'changed files outside.*METADATA'):
            self.compare()

    def test_dist_info_record_pattern_is_exact(self):
        ok = '_internal/pdfminer_six-20251230.dist-info/RECORD'
        self.assertTrue(eq._is_dist_info_record(ok))
        for bad in ('_internal/a/b.dist-info/RECORD', '_internal/x.dist-info/RECORD.bak', '_internal/x y.dist-info/RECORD',
                    '_internal/x.dist-info/RECORD/extra', 'other/x.dist-info/RECORD', '_internal/x.dist-info/METADATA'):
            with self.subTest(path=bad):
                self.assertFalse(eq._is_dist_info_record(bad))

    def test_manifest_with_an_extra_row_is_rejected(self):
        # python-modules.json 必須與重建的純模組清單逐列相同；多出一列（即使只是測試模組以外的列）就拒絕。
        extra = dict(name='other.module', kind='', origin='application', source_sha256='d'*64, source_bytes=1)
        write_tree(self.bundle, {eq.TEST_MANIFEST: manifest_bytes(self.pure + [self.module_row(), extra])})
        with self.assertRaisesRegex(ValueError, 'python-modules.json'):
            self.compare()

    def test_manifest_missing_the_test_row_is_rejected(self):
        write_tree(self.bundle, {eq.TEST_MANIFEST: manifest_bytes(self.pure)})
        with self.assertRaisesRegex(ValueError, 'python-modules.json'):
            self.compare()

    def test_manifest_with_wrong_schema_or_keys_is_rejected(self):
        modules = self.pure + [self.module_row()]
        for label, value in (('schema', dict(schema_version=2, scope='x', modules=modules)),
                             ('keys', dict(schema_version=1, scope='x', modules=modules, extra=1))):
            with self.subTest(case=label):
                write_tree(self.bundle, {eq.TEST_MANIFEST: json.dumps(value).encode('utf-8')})
                with self.assertRaisesRegex(ValueError, 'python-modules.json'):
                    self.compare()

    def test_manifest_matching_rebuilt_list_is_accepted_and_reported(self):
        report = self.compare()
        self.assertIn(eq.TEST_MANIFEST, {row['path'] for row in report['changed_files']})


def manifest_bytes(modules):
    """與 python_archive_inventory.write_pure_manifest 相同的頂層形狀（scope 文字只是佔位，不代表真實內容）。"""
    return json.dumps(dict(schema_version=1, scope='test fixture', modules=modules)).encode('utf-8')


if __name__ == '__main__':
    unittest.main()
