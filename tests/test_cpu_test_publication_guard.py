"""用合成輸入驗證單次公開、結案與未接線的工作流程。"""

import ast
import json
from pathlib import Path
import subprocess
import sys
import unittest

import yaml

from test_windows_cpu_test_catalog_workflow import load_workflow, upload_steps

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import cpu_test_publication_guard as guard

OPENING = 'a' * 40
OLDER = 'b' * 40
CANDIDATE = 'c' * 40
RUN_ID = 181
PREVIOUS = 170


def run_row(identifier=RUN_ID, commit=OPENING, **changes):
    return dict(id=identifier, run_attempt=1, event='workflow_dispatch', head_branch='main',
                head_sha=commit) | changes


def single_run():
    listing = dict(workflow_path=guard.WORKFLOW_PATH, complete=True, total_count=2,
                   workflow_runs=[run_row(), run_row(PREVIOUS, OLDER)], product_artifact_count=0)
    return dict(opening_commit=OPENING, live_main=OPENING, upload_enabled=True, previous_revision=PREVIOUS,
                live_previous_revision=PREVIOUS, run_id=RUN_ID, run_attempt=1, run_listing=listing)


def closeout(status='success'):
    publication, complete, artifact_id, next_revision, pending = {
        'success': ('published', True, 81, RUN_ID, False),
        'failed': ('not_published', True, None, PREVIOUS, False),
        'unknown': ('unknown', False, None, PREVIOUS, True),
    }[status]
    receipt = dict(
        candidate_source=CANDIDATE, control_source=OPENING, run_id=RUN_ID, run_attempt=1,
        catalog_revision=RUN_ID, previous_revision=PREVIOUS, next_revision=next_revision,
        artifact=dict(id=81, digest='sha256:' + 'a' * 64, size_in_bytes=1024,
                      expires_at='2026-11-30T12:34:56Z') if status == 'success' else None,
        setup_sha256='b' * 64 if status == 'success' else None,
        cpu_zip_sha256='c' * 64 if status == 'success' else None,
        api_check=dict(workflow_path=guard.WORKFLOW_PATH, head_sha=OPENING, run_id=RUN_ID, run_attempt=1,
                       complete=complete, publication=publication, artifact_id=artifact_id),
        status=status, close_switch=True, keep_pending=pending,
    )
    return dict(live_previous_revision=PREVIOUS, receipt=receipt)


class SingleRunTests(unittest.TestCase):
    def test_unique_first_manual_run_allows_older_opening(self):
        guard.validate_single_run(single_run())

    def test_main_moved_or_sha_is_invalid(self):
        for value, reason in ((OLDER, '主分支已離開'), ('A' * 40, '提交格式不符')):
            with self.subTest(value=value), self.assertRaisesRegex(guard.GuardError, reason):
                guard.validate_single_run(single_run() | {'live_main': value})

    def test_only_literal_true_opens_the_switch(self):
        for value in (False, 1, 'true', None):
            with self.subTest(value=value), self.assertRaisesRegex(guard.GuardError, '未明確啟用'):
                guard.validate_single_run(single_run() | {'upload_enabled': value})

    def test_stale_or_invalid_previous_revision(self):
        for value in (PREVIOUS + 1, -1, True, str(PREVIOUS)):
            with self.subTest(value=value), self.assertRaisesRegex(guard.GuardError, '目前前值不符'):
                guard.validate_single_run(single_run() | {'live_previous_revision': value})

    def test_run_must_be_newer_than_previous_revision(self):
        for value in (PREVIOUS, PREVIOUS - 1, 0, True, str(RUN_ID), 10**18):
            with self.subTest(value=value), self.assertRaisesRegex(guard.GuardError, '未嚴格高於前值'):
                guard.validate_single_run(single_run() | {'run_id': value})

    def test_retries_are_refused_in_request_and_in_api_snapshot(self):
        for value in (2, True, '1'):
            with self.subTest(value=value), self.assertRaisesRegex(guard.GuardError, '第一次執行'):
                guard.validate_single_run(single_run() | {'run_attempt': value})
        request = single_run()
        request['run_listing']['workflow_runs'][0]['run_attempt'] = 2
        with self.assertRaisesRegex(guard.GuardError, '唯一的首次手動執行'):
            guard.validate_single_run(request)

    def test_second_manual_run_at_the_same_opening_is_refused(self):
        request = single_run()
        request['run_listing']['workflow_runs'].append(run_row(RUN_ID + 1))
        request['run_listing']['total_count'] += 1
        with self.assertRaisesRegex(guard.GuardError, '唯一的首次手動執行'):
            guard.validate_single_run(request)

    def test_missing_current_run_or_mismatched_run_id(self):
        for rows in ([], [run_row(PREVIOUS, OLDER)], [run_row(RUN_ID + 1)]):
            with self.subTest(rows=rows), self.assertRaisesRegex(guard.GuardError, '唯一的首次手動執行'):
                request = single_run()
                request['run_listing'].update(workflow_runs=rows, total_count=len(rows))
                guard.validate_single_run(request)

    def test_incomplete_or_wrong_workflow_listing(self):
        for edits in (dict(complete=False), dict(complete=1), dict(total_count=3),
                      dict(workflow_path='.github/workflows/windows-build.yml'), dict(workflow_runs=None)):
            with self.subTest(edits=edits), self.assertRaisesRegex(guard.GuardError, '無法確認手動執行清單完整'):
                request = single_run()
                request['run_listing'].update(edits)
                guard.validate_single_run(request)

    def test_ambiguous_wrong_scope_or_duplicate_rows_fail(self):
        for edits, reason in ((dict(head_branch='feature'), '指定範圍不符'),
                              (dict(event='pull_request'), '指定範圍不符'),
                              (dict(head_sha='invalid'), '指定範圍不符'),
                              (dict(id=RUN_ID), '重複紀錄')):
            with self.subTest(edits=edits), self.assertRaisesRegex(guard.GuardError, reason):
                request = single_run()
                request['run_listing']['workflow_runs'][1].update(edits)
                guard.validate_single_run(request)

    def test_missing_or_extra_listing_fields_are_rejected(self):
        for field in ('total_count', 'workflow_path', 'complete', 'workflow_runs', 'product_artifact_count'):
            with self.subTest(field=field), self.assertRaisesRegex(guard.GuardError, '缺少完整的查核資料'):
                request = single_run()
                del request['run_listing'][field]
                guard.validate_single_run(request)
        request = single_run()
        request['run_listing']['extra'] = None
        with self.assertRaisesRegex(guard.GuardError, '缺少完整的查核資料'):
            guard.validate_single_run(request)
        request = single_run()
        del request['run_listing']['workflow_runs'][0]['head_sha']
        with self.assertRaisesRegex(guard.GuardError, '手動執行紀錄欄位不符'):
            guard.validate_single_run(request)

    def test_existing_product_or_unverified_product_status_fails(self):
        for value in (1, None, False):
            with self.subTest(value=value), self.assertRaisesRegex(guard.GuardError, '無法確認產品狀態'):
                request = single_run()
                request['run_listing']['product_artifact_count'] = value
                guard.validate_single_run(request)


class CloseoutTests(unittest.TestCase):
    def test_success_can_record_a_confirmed_formerly_downloadable_artifact(self):
        guard.validate_closeout(closeout())

    def test_failure_can_close_at_the_old_revision_when_no_product_was_published(self):
        guard.validate_closeout(closeout('failed'))

    def test_unknown_can_close_switch_and_keep_pending_with_partial_evidence(self):
        request = closeout('unknown')
        guard.validate_closeout(request)
        request['receipt']['artifact'] = closeout()['receipt']['artifact']
        request['receipt']['api_check']['artifact_id'] = 81
        guard.validate_closeout(request)

    def test_every_receipt_field_is_required_and_extra_fields_are_refused(self):
        for key in closeout()['receipt']:
            with self.subTest(key=key), self.assertRaisesRegex(guard.GuardError, '結案收據欄位不符'):
                request = closeout()
                del request['receipt'][key]
                guard.validate_closeout(request)
        request = closeout()
        request['receipt']['extra'] = True
        with self.assertRaisesRegex(guard.GuardError, '結案收據欄位不符'):
            guard.validate_closeout(request)

    def test_commit_and_file_sha_formats_are_strict(self):
        for field, value in (('candidate_source', 'A' * 40), ('control_source', 5),
                             ('setup_sha256', 'a' * 63), ('cpu_zip_sha256', 'z' * 64)):
            with self.subTest(field=field), self.assertRaisesRegex(guard.GuardError, '格式不符'):
                request = closeout()
                request['receipt'][field] = value
                guard.validate_closeout(request)

    def test_receipt_attempt_and_revision_format_or_identity(self):
        for field, value, reason in (('run_attempt', 2, '第一次執行'), ('run_attempt', True, '第一次執行'),
                                     ('run_id', str(RUN_ID), '第一次執行'),
                                     ('catalog_revision', RUN_ID + 1, '與執行編號不符'),
                                     ('catalog_revision', PREVIOUS, '版次倒退'),
                                     ('next_revision', PREVIOUS - 1, '版次倒退'),
                                     ('next_revision', True, '版次倒退')):
            with self.subTest(field=field), self.assertRaisesRegex(guard.GuardError, reason):
                request = closeout()
                request['receipt'][field] = value
                guard.validate_closeout(request)

    def test_main_advanced_previous_value_for_any_status(self):
        for status in ('success', 'failed', 'unknown'):
            with self.subTest(status=status), self.assertRaisesRegex(guard.GuardError, '目前已公開版次不符'):
                guard.validate_closeout(closeout(status) | {'live_previous_revision': PREVIOUS + 1})

    def test_artifact_fingerprints_and_expiry_are_validated(self):
        for field, value in (('id', True), ('size_in_bytes', -1), ('digest', 'a' * 64),
                             ('expires_at', '2026-11-31T12:34:56Z'), ('expires_at', '2026-12-01')):
            with self.subTest(field=field), self.assertRaisesRegex(guard.GuardError, '產物收據的編號'):
                request = closeout()
                request['receipt']['artifact'][field] = value
                guard.validate_closeout(request)

    def test_api_receipt_binds_workflow_commit_attempt_and_artifact(self):
        for field, value in (('head_sha', OLDER), ('workflow_path', 'elsewhere'), ('run_id', RUN_ID + 1),
                             ('run_attempt', 2), ('artifact_id', 82), ('complete', 1), ('publication', 'yes')):
            with self.subTest(field=field), self.assertRaisesRegex(guard.GuardError, '對帳紀錄與本次執行或產物不符'):
                request = closeout()
                request['receipt']['api_check'][field] = value
                guard.validate_closeout(request)

    def test_success_requires_publication_artifact_both_files_and_revision_update(self):
        for edits in (dict(cpu_zip_sha256=None), dict(setup_sha256=None),
                      dict(next_revision=PREVIOUS), dict(keep_pending=True)):
            with self.subTest(edits=edits), self.assertRaisesRegex(guard.GuardError, '公開成功的收據'):
                request = closeout()
                request['receipt'].update(edits)
                guard.validate_closeout(request)
        for edits in (dict(complete=False), dict(publication='unknown'), dict(artifact_id=None)):
            with self.subTest(edits=edits), self.assertRaisesRegex(guard.GuardError, '公開成功的收據'):
                request = closeout()
                request['receipt']['api_check'].update(edits)
                guard.validate_closeout(request)

    def test_failed_requires_proven_nonpublication_and_cannot_raise_revision(self):
        for edits in (dict(next_revision=RUN_ID), dict(keep_pending=True),
                      dict(artifact=closeout()['receipt']['artifact'])):
            with self.subTest(edits=edits), self.assertRaisesRegex(guard.GuardError, '失敗收據'):
                request = closeout('failed')
                request['receipt'].update(edits)
                guard.validate_closeout(request)
        for edits in (dict(complete=False), dict(publication='published'), dict(publication='unknown')):
            with self.subTest(edits=edits), self.assertRaisesRegex(guard.GuardError, '失敗收據'):
                request = closeout('failed')
                request['receipt']['api_check'].update(edits)
                guard.validate_closeout(request)

    def test_unknown_cannot_clear_pending_raise_revision_or_claim_publication(self):
        for edits in (dict(keep_pending=False), dict(next_revision=RUN_ID)):
            with self.subTest(edits=edits), self.assertRaisesRegex(guard.GuardError, '保留未決紀錄'):
                request = closeout('unknown')
                request['receipt'].update(edits)
                guard.validate_closeout(request)
        request = closeout('unknown')
        request['receipt']['api_check']['publication'] = 'published'
        with self.assertRaisesRegex(guard.GuardError, '保留未決紀錄'):
            guard.validate_closeout(request)

    def test_switch_pending_and_status_have_fixed_meanings(self):
        for field, value, reason in (('close_switch', False, '開關或未決紀錄'),
                                     ('keep_pending', 0, '開關或未決紀錄'),
                                     ('status', 'cancelled', '結果狀態')):
            with self.subTest(field=field), self.assertRaisesRegex(guard.GuardError, reason):
                request = closeout()
                request['receipt'][field] = value
                guard.validate_closeout(request)

    def test_invalid_nested_object_shape_is_rejected(self):
        with self.assertRaisesRegex(guard.GuardError, '結案輸入欄位不符'):
            guard.validate_closeout({'receipt': closeout()['receipt']})
        for key, extra, reason in (('artifact', 'internal_path', '產物收據欄位'),
                                   ('api_check', 'other_run', '對帳紀錄欄位')):
            with self.subTest(key=key), self.assertRaisesRegex(guard.GuardError, reason):
                request = closeout()
                request['receipt'][key][extra] = 'sensitive-example'
                guard.validate_closeout(request)


class GuardCliTests(unittest.TestCase):
    def cli(self, mode, raw):
        return subprocess.run([sys.executable, '-I', str(SCRIPTS / 'cpu_test_publication_guard.py'), mode],
                              input=raw, capture_output=True, timeout=15)

    def test_isolated_cli_accepts_both_json_inputs(self):
        for mode, request in (('single-run', single_run()), ('closeout', closeout())):
            with self.subTest(mode=mode):
                result = self.cli(mode, json.dumps(request).encode('utf-8'))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.decode().strip(), '驗證樁檢查通過。')
                self.assertEqual(result.stderr, b'')

    def test_cli_refuses_ambiguous_json_and_never_echoes_input(self):
        cases = ((b'{"do-not-echo":1,"do-not-echo":2}', 'JSON 含重複欄位。'),
                 (b'{"do-not-echo":NaN}', 'JSON 含非標準數值。'),
                 (b'{"do-not-echo":', '驗證輸入不是有效的 UTF-8 JSON。'),
                 (b'\xffdo-not-echo', '驗證輸入不是有效的 UTF-8 JSON。'),
                 (b' ' * (guard.MAX_INPUT_BYTES + 1), '驗證輸入超過大小上限。'),
                 (b'{"do-not-echo": "hidden"}', '單次執行輸入欄位不符。'))
        for raw, message in cases:
            with self.subTest(message=message):
                result = self.cli('single-run', raw)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b'')
                self.assertEqual(result.stderr.decode().strip(), '驗證被拒：' + message)
        result = self.cli('do-not-echo', b'')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr.decode().strip(), '驗證被拒：請指定單次執行或結案驗證模式。')


def literal_assignment(path, variable):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and any(isinstance(target, ast.Name) and target.id == variable for target in node.targets)]
    if len(values) != 1:
        raise AssertionError(f'{variable} 必須有唯一的字面設定。')
    return ast.literal_eval(values[0])


class PublicationWorkflowTests(unittest.TestCase):
    def test_report_group_and_unused_publication_group_have_fixed_settings(self):
        text, workflow, _ = load_workflow()
        self.assertEqual(workflow['concurrency'], {
            'group': 'markitdown-cpu-test-catalog-ci-${{ github.ref }}',
            'cancel-in-progress': "${{ github.event_name == 'pull_request' }}",
        })
        self.assertIn('# group: markitdown-cpu-test-publication\n# cancel-in-progress: false\n', text)
        self.assertNotIn('markitdown-cpu-test-publication', yaml.safe_dump(workflow))
        for job in workflow['jobs'].values():
            self.assertNotIn('concurrency', job)

    def test_workflow_has_only_the_existing_uploads_and_no_guard_invocation(self):
        _, workflow, _ = load_workflow()
        uploads = {name: [step['with']['name'] for step in upload_steps(job)]
                   for name, job in workflow['jobs'].items()}
        self.assertEqual(uploads, {
            'native_inputs': ['cpu-test-native-inputs'],
            # B3-12f4：固定候選模式多一個只含單一 .txt 報告的 artifact（見 windows-cpu-test-catalog 的註解與測試）。
            'build_and_verify': ['cpu-test-build-records', 'x-cpu-report'],
            'sign_catalog': ['cpu-test-catalog'],
        })
        report = next(step for step in upload_steps(workflow['jobs']['build_and_verify'])
                      if step['with']['name'] == 'x-cpu-report')
        self.assertEqual(report['with']['path'].strip(), 'out/x-upload/fixed-candidate-report.txt')
        self.assertNotIn('cpu_test_publication_guard', yaml.safe_dump(workflow))

    def test_default_is_closed_and_minimum_matches_the_signer(self):
        self.assertIs(literal_assignment(SCRIPTS / 'cpu_test_build.py', 'CPU_PUBLIC_UPLOAD_ENABLED'), False)
        self.assertEqual(literal_assignment(SCRIPTS / 'sign_cpu_test_catalog.py', 'MINIMUM_REVISION'),
                         guard.MINIMUM_REVISION)
