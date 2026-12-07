"""固定候選、來源重分類、完整性與 metadata 保存；全部為合成檔案，不當 Windows 實證。"""
import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import candidate_review as subject
from candidate_inventory import snapshot

ROOT = Path(__file__).resolve().parents[1]
DISCLOSURE = '_internal/desktop_app/data/licenses/known-gaps.json'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root/'repo'
        (self.repo/'src/desktop_app/data').mkdir(parents=True)
        (self.repo/'notice.txt').write_bytes(b'original notice\r\n')
        (self.repo/'pyproject.toml').write_text('[project]\nversion="0.0.0"\n')
        (self.repo/subject.classifier.MODEL_MANIFEST).write_text(json.dumps({'files':{'eng':digest(b'model')}}))
        self.git('init', '-q')
        self.git('-c', 'core.autocrlf=false', 'add', '-A')
        self.git('-c', 'user.name=test', '-c', 'user.email=test@example.invalid', '-c', 'commit.gpgsign=false',
                 'commit', '-q', '-m', 'fixture')
        self.commit = self.git('rev-parse', 'HEAD').strip()
        self.bundle = self.root/'bundle'
        contents = {'_internal/notice.txt':b'original notice\r\n', '_internal/model':b'model',
            '_internal/desktop_app/data/licenses/native/cpython-components.json':b'{}',
            '_internal/meta/METADATA':b'Name: demo\nVersion: 1\nProject-URL: Repository, https://example.invalid/repo\n'}
        for name, raw in contents.items():
            p = self.bundle/name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
        files = snapshot(self.bundle)
        for row in files:
            known = row['path'].endswith('METADATA')
            row.update(role='data-or-generated', owners=[{'name':'demo','version':'1'}] if known else [],
                       review_reasons=[] if known else ['source-owner-unresolved'])
        summary = dict(files=len(files), bytes=sum(r['bytes'] for r in files), unresolved_files=3,
                       runtime_sbom_complete=False, redistribution_approved=False, release_ready=False)
        self.report = dict(profile='base', source_commit=self.commit, source_version='0.0.0',
            accepted=True, host_platform='win32', inventory_reverified=True,
            redistribution_approved=False, release_ready=False, native_files=[],
            packages=[dict(name='demo', version='1', metadata_path='_internal/meta/METADATA',
                metadata_sha256=digest(contents['_internal/meta/METADATA']), notices=[])],
            candidate_inventory=dict(files=files, summary=summary),
            python_archives=dict(base_library=dict(path='_internal/base_library.zip', members=[{'name':'os.pyc'}]),
                pure_modules=[dict(name='json', origin='stdlib')], summary=dict(unknown_modules=0)))
        self.reports = self.root/'reports'
        (self.reports/'installer').mkdir(parents=True)
        self.package = self.root/'setup'
        self.package.mkdir()
        self.installer = self.package/'MarkItDownBase-Setup-0.0.0-windows-x64.exe'
        self.installer.write_bytes(b'fixture installer')
        self.save(self.reports/'bundle-provenance.json', self.report)
        self.save(self.reports/'installer/installer-lifecycle.json',
                  dict(accepted=True, installer_sha256=digest(b'fixture installer')))
        self.env = patch.dict(os.environ, {'MARKITDOWN_CANDIDATE_SOURCE':''})
        self.env.start()
        self.addCleanup(self.env.stop)

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.repo), *args], text=True)

    def save(self, path, value):
        path.write_text(json.dumps(value))

    def review(self):
        return subject.make_review('base', self.bundle, self.reports, self.package, self.commit, self.repo)

    def test_fixed_source_requires_exact_clean_head_and_manual_event(self):
        with patch.dict(os.environ, {'MARKITDOWN_CANDIDATE_SOURCE':self.commit,
                                    'GITHUB_EVENT_NAME':'workflow_dispatch'}):
            self.assertTrue(subject.check_source(self.repo, self.commit)['explicitly_pinned'])
            with patch.dict(os.environ, {'GITHUB_EVENT_NAME':'pull_request'}):
                with self.assertRaisesRegex(ValueError, 'workflow_dispatch'):
                    subject.check_source(self.repo, self.commit)
        for source in (self.commit[:7], '0'*40):
            with self.assertRaises(ValueError):
                subject.check_source(self.repo, source)
        (self.repo/'notice.txt').write_bytes(b'changed source')
        with self.assertRaisesRegex(ValueError, 'clean'):
            subject.check_source(self.repo, self.commit)

    def test_review_covers_unresolved_and_is_replayable_without_raw_artifact(self):
        result = self.review()
        self.assertEqual(result['classification']['classified'], 3)
        self.assertEqual(result['classification']['by_category'],
                         {'pinned-model':1, 'project-generated':1, 'repo-blob':1})
        self.assertTrue(subject.replay(result, self.repo))
        self.assertFalse(result['complete_candidate_inventory_embedded'])
        self.assertEqual(result['candidate']['sha256'], digest(b'fixture installer'))
        self.assertEqual(result['packages'][0]['project_urls'], ['Repository, https://example.invalid/repo'])
        for flag in ('runtime_sbom_complete', 'redistribution_approved', 'release_ready'):
            self.assertIs(result[flag], False)

    def add_packaged_disclosure(self, path, raw=b'{"schema_version": 1, "accepted_gaps": {}}\n'):
        """合成候選加入一個隨包揭露檔（無 review_reason），同步更新 bundle 快照與 bundle-provenance。"""
        target = self.bundle/path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        previous = {r['path']: r for r in self.report['candidate_inventory']['files']}
        files = snapshot(self.bundle)
        for row in files:
            old = previous.get(row['path'])
            row.update(role=old['role'] if old else 'data-or-generated',
                       owners=old['owners'] if old else [],
                       review_reasons=old['review_reasons'] if old else [])
        summary = dict(self.report['candidate_inventory']['summary'], files=len(files),
                       bytes=sum(r['bytes'] for r in files))
        self.report['candidate_inventory'] = dict(files=files, summary=summary)
        self.save(self.reports/'bundle-provenance.json', self.report)

    def test_packaged_disclosure_rows_are_kept_without_reason_and_leave_counts_unchanged(self):
        baseline = self.review()
        self.add_packaged_disclosure(DISCLOSURE)
        result = self.review()
        rows = {r['path']: r for r in result['classification_input']['report']['candidate_inventory']['files']}
        self.assertIn(DISCLOSURE, rows)
        self.assertEqual(rows[DISCLOSURE]['review_reasons'], [])
        self.assertEqual(rows[DISCLOSURE]['sha256'], digest(b'{"schema_version": 1, "accepted_gaps": {}}\n'))
        self.assertEqual(result['review_reasons'], baseline['review_reasons'])
        self.assertEqual(result['classification']['classified'], baseline['classification']['classified'])
        self.assertEqual(result['classification']['by_category'], baseline['classification']['by_category'])
        self.assertEqual(result['inventory_summary']['unresolved_files'], 3)
        self.assertTrue(subject.replay(result, self.repo))

    def test_missing_disclosure_is_not_fabricated(self):
        result = self.review()
        paths = {r['path'] for r in result['classification_input']['report']['candidate_inventory']['files']}
        self.assertFalse(paths & subject.DISCLOSURE_PATHS['base'])
        self.assertTrue(subject.replay(result, self.repo))

    def test_wrong_source_or_unaccepted_report_is_rejected(self):
        for field, value in [('source_commit','0'*40), ('accepted',False), ('host_platform','linux'),
                             ('source_version','9'), ('redistribution_approved',True)]:
            with self.subTest(field=field):
                self.save(self.reports/'bundle-provenance.json', dict(self.report, **{field:value}))
                with self.assertRaises(ValueError):
                    self.review()

    def test_changed_candidate_package_and_inventory_are_rejected(self):
        self.installer.write_bytes(b'modified installer')
        with self.assertRaisesRegex(ValueError, 'installer'):
            self.review()
        self.installer.write_bytes(b'fixture installer')
        (self.bundle/'_internal/model').write_bytes(b'changed model')
        with self.assertRaisesRegex(ValueError, 'inventory differs'):
            self.review()

    def test_count_mismatch_and_external_metadata_reference_are_rejected(self):
        self.report['candidate_inventory']['summary']['unresolved_files'] = 4
        self.save(self.reports/'bundle-provenance.json', self.report)
        with self.assertRaisesRegex(ValueError, 'declared unresolved'):
            self.review()
        self.report['candidate_inventory']['summary']['unresolved_files'] = 3
        self.report['packages'][0]['metadata_path'] = '../secret'
        self.save(self.reports/'bundle-provenance.json', self.report)
        with self.assertRaisesRegex(ValueError, 'outside'):
            self.review()

    def test_metadata_transport_is_complete_hash_checked_and_bounded(self):
        result = self.review()
        # 確保真的有多片，少一片的反例不能只退化成既有的空清單測試。
        result['fixture_metadata'] = ''.join(hashlib.sha256(str(i).encode()).hexdigest() for i in range(96))
        parts = subject.encoded_parts(result)
        self.assertGreater(len(parts), 1)
        self.assertEqual(subject.decode_parts(parts[::-1]), result)
        with patch.dict(os.environ, {'GITHUB_ACTIONS':'true'}), contextlib.redirect_stdout(io.StringIO()) as stdout:
            subject.publish(result)
        self.assertTrue(all(len(line.encode())<3900 for line in stdout.getvalue().splitlines()))
        self.assertIn('candidate-review-part', stdout.getvalue())
        for broken in ([], parts[:-1], parts+[parts[0]],
                       [dict(parts[0], part=len(parts)+1), *parts[1:]],
                       [*parts[:-1], dict(parts[-1], part=len(parts)+1)],
                       [dict(parts[0], sha256='0'*64), *parts[1:]],
                       [dict(parts[0], source_commit='f'*40), *parts[1:]]):
            with self.assertRaises((ValueError, OSError)):
                subject.decode_parts(broken)

    def test_large_metadata_is_paginated_without_dropping_any_part(self):
        result = self.review()
        result['fixture_metadata'] = ''.join(hashlib.sha256(str(i).encode()).hexdigest() for i in range(900))
        parts = subject.encoded_parts(result)
        self.assertGreater(len(parts), 8)
        collected = []
        for page in range(5):
            with patch.dict(os.environ, {'GITHUB_ACTIONS':'true'}), contextlib.redirect_stdout(io.StringIO()) as out:
                subject.publish(result, page)
            lines = out.getvalue().splitlines()
            self.assertLessEqual(len(lines), 8)
            collected.extend(json.loads(line.split('::', 2)[2]) for line in lines)
        self.assertEqual(subject.decode_parts(collected), result)
        with self.assertRaisesRegex(ValueError, 'bounded'):
            subject.publish(result, 5)

    def test_large_full_provenance_has_a_separate_bounded_input_budget(self):
        # CPU 原報告含 ZIP 逐檔資料及冗長授權宣告，不能套用精簡 metadata 的上限。
        self.report['fixture_padding'] = 'a'*9000
        self.save(self.reports/'bundle-provenance.json', self.report)
        with patch.object(subject, 'MAX_JSON', 8192), patch.object(subject, 'MAX_SOURCE_REPORT', 16384):
            result = self.review()
            self.assertEqual(subject.decode_parts(subject.encoded_parts(result)), result)
            self.report['fixture_padding'] = 'a'*20000
            self.save(self.reports/'bundle-provenance.json', self.report)
            with self.assertRaisesRegex(ValueError, 'oversized'):
                self.review()

    def test_replay_detects_relabelled_rows_or_changed_source(self):
        result = self.review()
        result['classification']['files'][0]['status'] = 'gap'
        with self.assertRaisesRegex(ValueError, 'Replayed'):
            subject.replay(result, self.repo)
        result = self.review()
        result['classification_input']['report']['source_commit'] = 'f'*40
        with self.assertRaisesRegex(ValueError, 'source differs'):
            subject.replay(result, self.repo)

    def test_transport_refuses_approval_flags_or_excessive_payload(self):
        result = self.review()
        result['release_ready'] = True
        with self.assertRaisesRegex(ValueError, 'unapproved'):
            subject.encoded_parts(result)
        result['release_ready'] = False
        with patch.object(subject, 'MAX_JSON', 10):
            with self.assertRaisesRegex(ValueError, 'limit'):
                subject.encoded_parts(result)

    def test_cli_refuses_overwrite_and_can_replay_preserved_input(self):
        script = str(Path(subject.__file__))
        command = [sys.executable, script, '--repo', str(self.repo), '--profile','base',
                   '--bundle', str(self.bundle), '--reports', str(self.reports),
                   '--package-directory', str(self.package), '--expected-source', self.commit]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        before = (self.reports/'source-review.json').read_bytes()
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.assertEqual((self.reports/'source-review.json').read_bytes(), before)
        replay = subprocess.run([sys.executable, script, '--repo', str(self.repo), '--replay',
                                str(self.reports/'source-review.json')], capture_output=True, text=True)
        self.assertEqual(replay.returncode, 0, replay.stderr)


    # 測試使用現有組包器產生的合成 ZIP，只略過組包器的正式 OCR pin 檢查，
    # 讓這裡能獨立測到審閱入口對完整 ZIP 的判定。
    def prepare_cpu_review(self):
        pin_path = 'packaging/ocr-models/ppocrv6-small-rec.json'
        model_paths = {
            'onnx': '_internal/worker-assets/models/ppocrv6-small-rec.onnx',
            'keys': '_internal/worker-assets/models/ppocrv6-small-rec-keys.txt',
            'note': '_internal/worker-assets/models/MODEL-NOTICE.md',
            'license': '_internal/worker-assets/models/PaddleOCR-LICENSE.txt',
            'v4': '_internal/rapidocr_onnxruntime/models/ch_PP-OCRv4_rec_infer.onnx',
        }
        content = dict(onnx=b'synthetic v6', keys=b'A\nB\n', note=b'synthetic model notice',
                       license=b'synthetic PaddleOCR license', v4=b'synthetic v4')
        for name, raw in content.items():
            path = self.bundle/model_paths[name]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        pin = json.loads((ROOT/pin_path).read_text())
        pin['files']['inference.onnx'].update(bytes=len(content['onnx']), sha256=digest(content['onnx']))
        for name in ('keys', 'note', 'license'):
            pin[name].update(bytes=len(content[name]), sha256=digest(content[name]))
        pin['keys']['lines'] = 2
        pin['ctc_output_classes'] = 4
        pin_file = self.repo/pin_path
        pin_file.parent.mkdir(parents=True)
        self.save(pin_file, pin)
        for name in ('note', 'license'):
            (pin_file.parent/pin[name]['file']).write_bytes(content[name])
        v4_path = ('docs/development-records/runs/b3b-ppocr-model-review-2026-11-20/current-models.json')
        v4_file = self.repo/v4_path
        v4_file.parent.mkdir(parents=True)
        self.save(v4_file, {'members': [
            {'candidate_path': model_paths['v4'], 'sha256': digest(content['v4']), 'bytes': len(content['v4'])},
        ]})
        for attr, path in (('CPU_OCR_PIN_SHA256', pin_file), ('LEGACY_OCR_EVIDENCE_SHA256', v4_file)):
            patcher = patch.object(subject.classifier, attr, digest(path.read_bytes()), create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.commit_cpu_source()
        # 故意保留 v4 的 wheel owner，測證據能保存來源且不灌入舊待審計數。
        self.report['profile'] = 'cpu'
        self.cpu_v4_path = model_paths['v4']
        return model_paths, pin_file

    def commit_cpu_source(self):
        self.git('-c', 'core.autocrlf=false', 'add', '-A')
        self.git('-c', 'user.name=test', '-c', 'user.email=test@example.invalid',
                 '-c', 'commit.gpgsign=false', 'commit', '-qm', 'CPU fixture')
        self.commit = self.git('rev-parse', 'HEAD').strip()
        self.report['source_commit'] = self.commit

    def review_cpu(self):
        import package_cpu_worker

        rows = snapshot(self.bundle)
        for row in rows:
            owner = None
            if row['path'] == self.cpu_v4_path:
                owner = {'name':'rapidocr-onnxruntime', 'version':'1.4.4'}
            elif row['path'] == '_internal/meta/METADATA':
                owner = {'name':'demo', 'version':'1'}
            row.update(role='data-or-generated', owners=[owner] if owner else [],
                       review_reasons=[] if owner else ['source-owner-unresolved'])
        self.report['candidate_inventory'].update(files=rows)
        self.report['candidate_inventory']['summary'].update(
            files=len(rows), bytes=sum(r['bytes'] for r in rows),
            unresolved_files=sum(not r['owners'] for r in rows))
        package = Path(tempfile.mkdtemp(dir=self.root))
        package.rmdir()
        with patch.object(package_cpu_worker, 'verify_ocr_bundle', return_value={}), \
                contextlib.redirect_stdout(io.StringIO()):
            package_cpu_worker.package(self.bundle, package)
        self.report['package_inventory'] = {
            'archive_sha256': digest((package/'onnx-cpu-ocr-development.zip').read_bytes())}
        self.save(self.reports/'bundle-provenance.json', self.report)
        return subject.make_review('cpu', self.bundle, self.reports, package, self.commit, self.repo)

    def test_cpu_classifies_v6_and_persistently_distinguishes_wheel_v4(self):
        paths, _ = self.prepare_cpu_review()
        review = self.review_cpu()
        classified = {row['path']: row for row in review['classification']['files']}
        self.assertEqual(classified[paths['onnx']]['category'], 'pinned-model')
        self.assertEqual(classified[paths['keys']]['category'], 'pinned-model-derived-keys')
        for name in ('onnx', 'keys'):
            row = classified[paths[name]]
            self.assertEqual(row['status'], 'confirmed')
            self.assertTrue(any(ref.endswith('/MODEL-NOTICE.md') for ref in row['evidence']))
            self.assertTrue(any(ref.endswith('/PaddleOCR-LICENSE.txt') for ref in row['evidence']))
        self.assertEqual(classified[paths['note']]['category'], 'repo-blob')
        self.assertNotIn(paths['v4'], classified)
        models = {row['path']:row for row in review['cpu_ocr']['files']}
        self.assertEqual(models[paths['v4']]['category'], 'rapidocr-wheel-model')
        self.assertEqual(review['classification']['unresolved_declared'], len(classified))
        self.assertEqual(review['cpu_ocr']['build_input']['name'], 'inference.yml')
        self.assertNotIn('inference.yml', {Path(row['path']).name for row in models.values()})
        self.assertTrue(subject.replay(review, self.repo))
        for flag in ('runtime_sbom_complete', 'redistribution_approved', 'release_ready'):
            self.assertIs(review[flag], False)

    def test_cpu_review_rejects_wrong_v6_hash_even_when_inventory_and_zip_agree(self):
        paths, _ = self.prepare_cpu_review()
        (self.bundle/paths['onnx']).write_bytes(b'Synthetic v6')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.review_cpu()

    def test_cpu_review_rejects_missing_or_changed_keys(self):
        paths, _ = self.prepare_cpu_review()
        keys = self.bundle/paths['keys']
        keys.write_bytes(b'A\nC\n')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.review_cpu()
        keys.unlink()
        with self.assertRaisesRegex(ValueError, 'Missing.*keys'):
            self.review_cpu()

    def test_cpu_unknown_onnx_stays_gap_even_if_present_as_a_repo_blob(self):
        self.prepare_cpu_review()
        raw = b'not a registered model'
        (self.repo/'other.onnx').write_bytes(raw)
        self.commit_cpu_source()
        extra = '_internal/worker-assets/models/other.onnx'
        (self.bundle/extra).write_bytes(raw)
        review = self.review_cpu()
        row = next(row for row in review['classification']['files'] if row['path'] == extra)
        self.assertEqual((row['category'], row['status']), ('unknown', 'gap'))

    def test_cpu_review_rejects_unexpected_yml_or_model_at_wrong_path(self):
        paths, _ = self.prepare_cpu_review()
        models = (self.bundle/paths['onnx']).parent
        extra = models/'inference.yml'
        extra.write_bytes(b'Unexpected build input')
        with self.assertRaisesRegex(ValueError, 'inference.yml'):
            self.review_cpu()
        extra.unlink()
        (models/'copy.onnx').write_bytes((self.bundle/paths['onnx']).read_bytes())
        with self.assertRaisesRegex(ValueError, 'Unexpected.*ONNX'):
            self.review_cpu()

    def test_cpu_review_rejects_missing_tampered_or_incomplete_pin(self):
        _, pin_file = self.prepare_cpu_review()
        original = json.loads(pin_file.read_text())
        pin_file.unlink()
        self.commit_cpu_source()
        with self.assertRaisesRegex(ValueError, 'Missing.*pin'):
            self.review_cpu()
        incomplete = copy.deepcopy(original)
        del incomplete['keys']
        self.save(pin_file, incomplete)
        self.commit_cpu_source()
        with self.assertRaisesRegex(ValueError, 'pin.*SHA-256'):
            self.review_cpu()
        original['files']['inference.yml']['sha256'] = '0'*64
        self.save(pin_file, original)
        self.commit_cpu_source()
        with self.assertRaisesRegex(ValueError, 'pin.*SHA-256'):
            self.review_cpu()

    def test_cpu_review_rejects_missing_or_replaced_notices(self):
        paths, _ = self.prepare_cpu_review()
        license_file = self.bundle/paths['license']
        raw = license_file.read_bytes()
        license_file.unlink()
        with self.assertRaisesRegex(ValueError, 'Missing.*LICENSE'):
            self.review_cpu()
        license_file.write_bytes(raw)
        (self.bundle/paths['note']).write_bytes(b'Forged model notice')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.review_cpu()

    def test_cpu_review_rejects_missing_v4_during_coexistence(self):
        paths, _ = self.prepare_cpu_review()
        (self.bundle/paths['v4']).unlink()
        with self.assertRaisesRegex(ValueError, 'Missing.*v4_rec'):
            self.review_cpu()

    def test_cpu_review_replay_rejects_tampered_bindings_and_categories(self):
        self.prepare_cpu_review()
        review = self.review_cpu()
        for edit in (
            lambda report: report['cpu_ocr']['build_input'].update(sha256='0'*64),
            lambda report: report['cpu_ocr']['files'].pop(),
            lambda report: report.pop('classification_version'),
            lambda report: report['classification']['by_category'].update({'pinned-model': 3}),
            lambda report: report['classification_input']['report'].update(profile='base'),
        ):
            changed = copy.deepcopy(review)
            edit(changed)
            with self.assertRaises(ValueError):
                subject.replay(changed, self.repo)
        parts = subject.encoded_parts(review)
        self.assertEqual(subject.decode_parts(parts), review)

    def test_cpu_artifact_classifier_uses_same_v6_classification(self):
        import zipfile

        paths, _ = self.prepare_cpu_review()
        review = self.review_cpu()
        artifact = self.root/'reports.zip'
        with zipfile.ZipFile(artifact, 'w') as archive:
            archive.write(self.reports/'bundle-provenance.json', 'bundle-provenance.json')
        with patch.object(sys, 'argv', ['classifier', '--profile', 'cpu', '--repo', str(self.repo),
                                       '--archive', str(artifact), '--output', str(self.root/'classified.json')]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(subject.classifier.main(), 0)
        result = json.loads((self.root/'classified.json').read_text())
        self.assertEqual(result['by_category'], review['classification']['by_category'])
        models = {row['path']:row for row in result['cpu_ocr']['files']}
        self.assertEqual(models[paths['keys']]['category'], 'pinned-model-derived-keys')


class PreservedReplayTests(unittest.TestCase):
    """已保存的 A6／A12 審閱不含揭露檔列是正常的；只要求其離線 replay 仍與保存的分類一致。"""

    def test_preserved_a6_and_a12_reviews_still_replay(self):
        runs = ROOT/'docs/development-records/runs'
        for name in ('a6-fixed-review-2026-11-17/base-source-review.json',
                     'a12-fixed-review-2026-11-18/base-source-review.json',
                     'a12-fixed-review-2026-11-18/cpu-source-review.json',
                     'a13b-fixed-review-2026-11-18/base-source-review.json',
                     'a13b-fixed-review-2026-11-18/cpu-source-review.json'):
            with self.subTest(review=name):
                self.assertTrue(subject.replay(subject.read_json(runs/name), ROOT))


if __name__ == '__main__':
    unittest.main()
