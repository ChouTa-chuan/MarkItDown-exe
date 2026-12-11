"""B3-12b2 驗收：windows-cpu-test-catalog.yml 的靜態結構檢查，加上 sign job 等待迴圈的模擬執行。

靜態檢查只做 YAML 解析與規則比對，不執行 workflow（hosted Windows 與 hosted Linux 的實際執行未在本機驗證，見階段回報）。
等待迴圈模擬會在本機執行 sign job 的等待步驟 bash，但以假的 gh 與 sleep 取代真實呼叫，只驗證分支邏輯。
沒有 bash 的環境會跳過模擬（未執行）。
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github' / 'workflows' / 'windows-cpu-test-catalog.yml'
SCRIPTS = ROOT / 'scripts'
NATIVE_JOB = 'native_inputs'
BUILD_JOB = 'build_and_verify'
SIGN_JOB = 'sign_catalog'
NATIVE_NAME = 'Fetch and cross-build four-language inputs (hosted Linux, no secret)'
BUILD_NAME = 'Build four-language test base and CPU ZIP (hosted, no secret)'
SECRET_NAME = 'CPU_TEST_ED25519_PRIVATE_KEY_B64'
SECRET_REF = 'secrets.' + SECRET_NAME
SIGN_STEP_NAME = 'Sign catalog with the test-channel key (only this step receives the secret)'
SIGN_CONDITION = "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'"
TRANSFER_DIR = 'out/native-transfer'
BASE_OUTPUT = 'out/base-ci'
BASE_CI_ARGS = '--inputs out/native-transfer --output out/base-ci --installer'
CONCURRENCY_GROUP = 'markitdown-cpu-test-catalog-ci-${{ github.ref }}'


def _load_records_module():
    spec = importlib.util.spec_from_file_location('make_cpu_test_build_records', SCRIPTS / 'make_cpu_test_build_records.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


records = _load_records_module()


def load_workflow(path=WORKFLOW):
    text = path.read_text(encoding='utf-8')
    document = yaml.safe_load(text)
    # PyYAML 1.1 會把未加引號的 on 解析成布林鍵 True；兩種鍵都接受。
    triggers = document.get('on', document.get(True))
    return text, document, triggers


def upload_paths(job):
    """回傳 job 中所有 upload-artifact 步驟的 path 清單（已去除空白）。"""
    found = []
    for step in job.get('steps', []):
        if str(step.get('uses', '')).startswith('actions/upload-artifact@'):
            raw = step['with']['path']
            found.append([line.strip() for line in raw.splitlines() if line.strip()])
    return found


def upload_steps(job):
    return [step for step in job.get('steps', []) if str(step.get('uses', '')).startswith('actions/upload-artifact@')]


def _all_values(node):
    """遞迴列出 YAML 結構中的所有純量值，用來檢查權限值是否出現 write。"""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _all_values(value)
    elif isinstance(node, list):
        for value in node:
            yield from _all_values(value)
    else:
        yield node


class WorkflowCase(unittest.TestCase):
    """共用的載入邏輯；本類別不含測試方法，避免被子類別重複執行。"""

    @classmethod
    def setUpClass(cls):
        cls.text, cls.doc, cls.triggers = load_workflow()
        cls.jobs = cls.doc['jobs']

    def run_text(self, job_name):
        return '\n'.join(str(step.get('run', '')) for step in self.jobs[job_name]['steps'])


class WorkflowStructureTest(WorkflowCase):

    def test_exact_job_names(self):
        self.assertEqual(set(self.jobs), {NATIVE_JOB, BUILD_JOB, SIGN_JOB})

    def test_build_needs_exactly_native_and_sign_and_native_have_no_needs(self):
        self.assertEqual(self.jobs[BUILD_JOB]['needs'], [NATIVE_JOB])
        self.assertNotIn('needs', self.jobs[NATIVE_JOB])
        self.assertNotIn('needs', self.jobs[SIGN_JOB])

    def test_job_names_match_the_wait_loop_and_the_text(self):
        self.assertEqual(self.jobs[NATIVE_JOB]['name'], NATIVE_NAME)
        self.assertEqual(self.jobs[BUILD_JOB]['name'], BUILD_NAME)

    def test_triggers_are_pull_request_to_main_and_manual_dispatch_only(self):
        self.assertEqual(set(self.triggers), {'pull_request', 'workflow_dispatch'})
        self.assertEqual(self.triggers['pull_request']['branches'], ['main'])
        self.assertNotIn('pull_request_target', self.triggers)
        self.assertNotIn('push', self.triggers)
        for path in ('.github/workflows/windows-cpu-test-catalog.yml', 'packaging/**', 'scripts/**', 'src/**'):
            self.assertIn(path, self.triggers['pull_request']['paths'])

    def test_top_level_permissions_are_read_only_and_only_utf8_env_is_global(self):
        self.assertEqual(self.doc['permissions'], {'contents': 'read'})
        self.assertEqual(self.doc['env'], {'PYTHONUTF8': '1'})

    def test_no_job_has_write_permission_or_release_actions(self):
        values = [str(value).lower() for value in _all_values(self.doc)]
        self.assertNotIn('write', values)
        self.assertNotIn('write-all', values)
        for forbidden in ('gh release', 'action-gh-release', 'softprops', 'create-release', 'git push', 'git tag',
                          'gh workflow run', 'workflow_call', 'windows-build.yml', 'MarkItDownBaseCore'):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.text)
        self.assertNotIn('GITHUB_RUN_NUMBER', self.text)

    def test_job_permissions_are_minimal(self):
        self.assertEqual(self.jobs[NATIVE_JOB]['permissions'], {'contents': 'read'})
        # B3-12f4：建置 job 多一個 actions: read，只供固定模式下載 X 的保存 provenance；沒有任何寫入權限。
        self.assertEqual(self.jobs[BUILD_JOB]['permissions'], {'contents': 'read', 'actions': 'read'})
        self.assertEqual(self.jobs[SIGN_JOB]['permissions'], {'contents': 'read', 'actions': 'read'})

    def test_timeouts_match_the_design(self):
        self.assertEqual(self.jobs[NATIVE_JOB]['timeout-minutes'], 25)
        self.assertEqual(self.jobs[BUILD_JOB]['timeout-minutes'], 90)
        self.assertEqual(self.jobs[SIGN_JOB]['timeout-minutes'], 90)
        wait_step = next(step for step in self.jobs[SIGN_JOB]['steps'] if 'Wait for build records' in step.get('name', ''))
        self.assertIn('deadline=$((SECONDS + 3600))', wait_step['run'])

    def test_every_action_is_pinned_to_a_major_version(self):
        for name, job in self.jobs.items():
            for step in job['steps']:
                if 'uses' in step:
                    with self.subTest(job=name, uses=step['uses']):
                        self.assertRegex(step['uses'], r'@v\d+$')

    def test_concurrency_group_is_per_ref_and_cancel_only_for_pull_requests(self):
        self.assertEqual(self.doc['concurrency']['group'], CONCURRENCY_GROUP)
        self.assertEqual(self.doc['concurrency']['cancel-in-progress'], "${{ github.event_name == 'pull_request' }}")

    def test_no_job_level_env_so_the_channel_setting_cannot_leak(self):
        for name, job in self.jobs.items():
            with self.subTest(job=name):
                self.assertNotIn('env', job)


class EnvironmentAndSecretTest(WorkflowCase):
    def test_environment_only_in_sign_job(self):
        self.assertEqual(self.jobs[SIGN_JOB]['environment'], 'cpu-test-signing')
        self.assertNotIn('environment', self.jobs[BUILD_JOB])
        self.assertNotIn('environment', self.jobs[NATIVE_JOB])
        self.assertNotIn('environment:', self.text.split('  sign_catalog:')[0])

    def test_sign_job_runs_only_for_main_workflow_dispatch(self):
        self.assertEqual(self.jobs[SIGN_JOB]['if'].strip(), '${{ ' + SIGN_CONDITION + ' }}')

    def test_secret_is_referenced_exactly_once_and_only_in_the_signing_step(self):
        self.assertEqual(self.text.count(SECRET_REF), 1)
        matching = []
        for name, job in self.jobs.items():
            for step in job['steps']:
                if SECRET_REF in yaml.safe_dump(step):
                    matching.append((name, step.get('name')))
        self.assertEqual(matching, [(SIGN_JOB, SIGN_STEP_NAME)])
        signing = next(step for step in self.jobs[SIGN_JOB]['steps'] if step.get('name') == SIGN_STEP_NAME)
        self.assertEqual(signing['env'], {SECRET_NAME: '${{ ' + SECRET_REF + ' }}'})

    def test_non_sign_jobs_have_no_environment_or_secret_reference(self):
        for name in (NATIVE_JOB, BUILD_JOB):
            with self.subTest(job=name):
                job_text = yaml.safe_dump(self.jobs[name])
                self.assertNotIn('secrets.', job_text)
                self.assertNotIn(SECRET_NAME, job_text)
                self.assertNotIn('cpu-test-signing', job_text)

    def test_signing_script_is_invoked_only_in_the_secret_step_with_isolated_python(self):
        invocations = []
        for name, job in self.jobs.items():
            for step in job['steps']:
                if 'sign_cpu_test_catalog.py' in str(step.get('run', '')):
                    invocations.append((name, step.get('name')))
        self.assertEqual(invocations, [(SIGN_JOB, SIGN_STEP_NAME)])
        signing = next(step for step in self.jobs[SIGN_JOB]['steps'] if step.get('name') == SIGN_STEP_NAME)
        self.assertIn('-I scripts/sign_cpu_test_catalog.py', signing['run'])

    def test_pull_request_rehearsal_is_gated_and_secret_free(self):
        step = next(s for s in self.jobs[BUILD_JOB]['steps'] if 'Rehearse signing' in s.get('name', ''))
        self.assertEqual(step['if'], "github.event_name == 'pull_request'")
        self.assertNotIn('secrets', yaml.safe_dump(step))

    def test_sign_job_has_no_build_steps_zip_handling_or_base_build(self):
        run_text = self.run_text(SIGN_JOB)
        for forbidden in ('PyInstaller', 'package_cpu_worker', 'prepare_base_assets', 'prepare_worker_assets', '.zip',
                          'run_windows_base_ci', 'out/native-transfer', 'check_native_transfer'):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, run_text)


class ArtifactAllowlistTest(WorkflowCase):
    def test_build_job_uploads_only_allowed_json_records(self):
        uploads = upload_paths(self.jobs[BUILD_JOB])
        self.assertEqual(len(uploads), 2)
        names = [path.split('/')[-1] for path in uploads[0]]
        self.assertEqual(set(names), records.BUILD_ARTIFACT_FILES)
        self.assertEqual(uploads[1], ['out/x-upload/fixed-candidate-report.txt'])
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(path.startswith('out/records/') for path in uploads[0]))
        self.assertTrue(all(path.endswith('.json') for path in uploads[0]))

    def test_build_upload_never_contains_the_base_ci_tree_or_the_transfer(self):
        for path in upload_paths(self.jobs[BUILD_JOB])[0]:
            with self.subTest(path=path):
                # out/records/native-transfer-report.json 是白名單 JSON（報告），不是傳遞目錄本身。
                self.assertNotIn('base-ci', path)
                self.assertFalse(path.startswith(TRANSFER_DIR + '/'))

    def test_sign_job_uploads_only_catalog_and_summary(self):
        uploads = upload_paths(self.jobs[SIGN_JOB])
        self.assertEqual(len(uploads), 1)
        names = [path.split('/')[-1] for path in uploads[0]]
        self.assertEqual(set(names), records.SIGN_ARTIFACT_FILES)

    def test_native_job_uploads_exactly_the_transfer_directory_for_one_day(self):
        steps = upload_steps(self.jobs[NATIVE_JOB])
        self.assertEqual(len(steps), 1)
        step = steps[0]
        self.assertEqual(step['with']['name'], 'cpu-test-native-inputs')
        self.assertEqual([line.strip() for line in step['with']['path'].splitlines() if line.strip()], [TRANSFER_DIR + '/'])
        self.assertEqual(step['with']['retention-days'], 1)
        self.assertEqual(step['with']['if-no-files-found'], 'error')

    def test_native_upload_comes_after_the_transfer_check(self):
        steps = self.jobs[NATIVE_JOB]['steps']
        check = next(i for i, step in enumerate(steps) if 'check_native_transfer.py' in str(step.get('run', '')))
        upload = next(i for i, step in enumerate(steps) if str(step.get('uses', '')).startswith('actions/upload-artifact'))
        self.assertLess(check, upload)

    def test_retention_mapping_is_exact(self):
        mapping = {}
        for name, job in self.jobs.items():
            for step in upload_steps(job):
                mapping[step['with']['name']] = step['with']['retention-days']
        self.assertEqual(mapping, {'cpu-test-native-inputs': 1, 'cpu-test-build-records': 7, 'cpu-test-catalog': 7,
                                   'x-cpu-report': 7})

    def test_no_zip_setup_worker_or_model_is_uploaded_except_the_declared_transfer(self):
        for name, job in self.jobs.items():
            for paths in upload_paths(job):
                for path in paths:
                    if name == NATIVE_JOB and path == TRANSFER_DIR + '/':
                        continue
                    with self.subTest(job=name, path=path):
                        self.assertFalse(re.search(r'\.(zip|exe|onnx|traineddata|msi)$', path, re.I))
                        self.assertNotIn('dist', path)
                        self.assertNotIn('package/', path)

    def test_artifact_checks_use_the_same_allowlists_as_the_script(self):
        # 每個 --allow 參數都要與腳本的白名單集合相同（順序不重要）；build 與 sign 各自的檢查都要出現。
        allow_lists = [set(token.split(',')) for token in re.findall(r'--allow (\S+)', self.text)]
        self.assertEqual(len(allow_lists), 3)
        for allowed in allow_lists:
            self.assertIn(allowed, (records.BUILD_ARTIFACT_FILES, records.SIGN_ARTIFACT_FILES))
        self.assertEqual(allow_lists.count(records.BUILD_ARTIFACT_FILES), 2)
        self.assertEqual(allow_lists.count(records.SIGN_ARTIFACT_FILES), 1)

    def test_sign_job_checks_downloaded_records_before_signing(self):
        steps = [step.get('name', '') for step in self.jobs[SIGN_JOB]['steps']]
        download = steps.index('Download build records of this run')
        check = next(i for i, step in enumerate(self.jobs[SIGN_JOB]['steps'])
                     if 'Check downloaded records' in step.get('name', ''))
        signing = steps.index(SIGN_STEP_NAME)
        self.assertLess(download, check)
        self.assertLess(check, signing)

    def test_build_job_checks_artifacts_before_upload(self):
        steps = self.jobs[BUILD_JOB]['steps']
        check = next(i for i, s in enumerate(steps) if 'check-artifact' in str(s.get('run', '')))
        upload = next(i for i, s in enumerate(steps) if str(s.get('uses', '')).startswith('actions/upload-artifact'))
        self.assertLess(check, upload)
        self.assertEqual(steps[upload].get('if'), 'success()')


class BuildJobContentTest(WorkflowCase):
    def test_test_channel_is_set_only_on_the_base_ci_step_and_only_to_cpu_test(self):
        steps = self.jobs[BUILD_JOB]['steps']
        channel = [s for s in steps if s.get('env', {}).get('MARKITDOWN_BASE_CHANNEL')]
        self.assertEqual(len(channel), 1)
        self.assertEqual(channel[0]['env']['MARKITDOWN_BASE_CHANNEL'], 'cpu-test')
        self.assertIn('run_windows_base_ci.py', channel[0]['run'])
        # 步驟名稱可以提到變數名，但實際的 env 設定只能出現一次。
        self.assertEqual(self.text.count('MARKITDOWN_BASE_CHANNEL: cpu-test'), 1)

    def test_base_ci_is_called_with_transfer_inputs_and_no_previous_or_recovery(self):
        run = next(str(s.get('run', '')) for s in self.jobs[BUILD_JOB]['steps'] if 'run_windows_base_ci.py' in str(s.get('run', '')))
        self.assertIn(BASE_CI_ARGS, run)
        self.assertNotIn('--previous-source', run)
        self.assertNotIn('--recovery', run)

    def test_base_is_built_only_by_the_base_ci_and_not_directly_from_spec(self):
        run_text = self.run_text(BUILD_JOB)
        self.assertNotIn('packaging/base.spec', run_text)
        self.assertNotIn('prepare_base_assets', run_text)
        self.assertNotIn('check_test_channel_isolation.py', run_text)
        self.assertNotIn('--native-assets', run_text)

    def test_transfer_is_downloaded_then_checked_before_the_base_ci(self):
        steps = self.jobs[BUILD_JOB]['steps']
        download = next(i for i, s in enumerate(steps) if str(s.get('uses', '')).startswith('actions/download-artifact'))
        self.assertEqual(steps[download]['with']['name'], 'cpu-test-native-inputs')
        self.assertEqual(steps[download]['with']['path'], TRANSFER_DIR)
        check = download + 1
        self.assertIn('python -I "$CONTROL_DIR/scripts/check_native_transfer.py"', steps[check]['run'])
        base = next(i for i, s in enumerate(steps) if 'run_windows_base_ci.py' in str(s.get('run', '')))
        self.assertLess(check, base)

    def test_cpu_zip_and_four_language_base_are_on_the_same_runner_in_the_same_job(self):
        self.assertEqual(self.jobs[BUILD_JOB]['runs-on'], 'windows-2022')
        run_text = self.run_text(BUILD_JOB)
        self.assertIn('run_windows_base_ci.py', run_text)
        self.assertIn('packaging/ocr-worker.spec', run_text)
        self.assertIn('package_cpu_worker.py', run_text)

    def test_isolation_report_is_copied_and_consistency_modes_are_present(self):
        run_text = self.run_text(BUILD_JOB)
        self.assertIn('cp out/base-ci/reports/test-channel-isolation.json out/records/isolation-report.json', run_text)
        for mode in ('worker-scan', 'compare', 'build', 'verify', 'base-report', 'check-artifact', 'scan-text'):
            with self.subTest(mode=mode):
                self.assertIn('--mode ' + mode, run_text)

    def test_base_report_is_written_from_the_base_ci_outputs_and_the_cpu_zip(self):
        step = next(s for s in self.jobs[BUILD_JOB]['steps'] if '--mode base-report' in str(s.get('run', '')))
        run = step['run']
        for fragment in ('--windows-build out/base-ci/reports/windows-build.json',
                         '--installer-report out/base-ci/reports/installer/installer-lifecycle.json',
                         '--isolation-report out/base-ci/reports/test-channel-isolation.json',
                         '--bundle-provenance out/base-ci/reports/bundle-provenance.json',
                         '--bundle out/base-ci/dist/MarkItDownBase',
                         '--setup-dir out/base-ci/installer-work/setup',
                         '--zip out/cpu-package/onnx-cpu-ocr-development.zip',
                         '--output out/records/base-package-report.json'):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, run)

    def test_ocr_model_fetch_runs_before_prepare_without_secret_or_cache(self):
        # B3-6a：v6 模型必須在 prepare 之前取得；取得步驟不引用 secret、不用快取，且使用 CPU venv 的 python。
        steps = self.jobs[BUILD_JOB]['steps']
        fetch = [i for i, s in enumerate(steps) if 'fetch_ppocrv6_models.py' in str(s.get('run', ''))]
        prepare = [i for i, s in enumerate(steps) if 'prepare_worker_assets.py' in str(s.get('run', ''))]
        self.assertEqual(len(fetch), 1)
        self.assertEqual(len(prepare), 1)
        self.assertLess(fetch[0], prepare[0])
        fetch_step = steps[fetch[0]]
        self.assertNotIn('env', fetch_step)
        self.assertNotIn('secrets', yaml.safe_dump(fetch_step))
        self.assertIn('out/cpu-venv/Scripts/python.exe scripts/fetch_ppocrv6_models.py --output out/ocr-models', fetch_step['run'])
        for job in self.jobs.values():
            for step in job['steps']:
                self.assertNotIn('actions/cache', str(step.get('uses', '')))

    def test_every_prepare_call_passes_models_from_the_fetch_output(self):
        prepare_lines = [line for line in self.text.splitlines() if 'prepare_worker_assets.py' in line]
        self.assertEqual(len(prepare_lines), 1)
        self.assertIn('--models out/ocr-models', prepare_lines[0])
        self.assertIn('--output out/worker-assets', prepare_lines[0])

    def test_fetched_model_and_worker_asset_directories_are_not_uploaded(self):
        for name, job in self.jobs.items():
            for paths in upload_paths(job):
                for path in paths:
                    with self.subTest(job=name, path=path):
                        self.assertNotIn('ocr-models', path)
                        self.assertNotIn('worker-assets', path)

    def test_native_job_fetches_only_public_inputs_without_ppocr_or_worker_steps(self):
        run_text = self.run_text(NATIVE_JOB)
        self.assertIn('scripts/fetch_windows_ci_inputs.py --output out/native-inputs', run_text)
        self.assertIn('scripts/build_minimal_native.py', run_text)
        for forbidden in ('fetch_ppocrv6_models', 'packaging/ocr-worker.spec', 'package_cpu_worker', 'base.spec',
                          'run_windows_base_ci'):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, run_text)
        self.assertNotIn('secrets', yaml.safe_dump(self.jobs[NATIVE_JOB]))

    def test_sign_job_pins_hash_locked_signing_requirements(self):
        install = next(s for s in self.jobs[SIGN_JOB]['steps'] if 'signing dependencies' in s.get('name', ''))
        self.assertIn('--require-hashes', install['run'])
        self.assertIn('--only-binary=:all:', install['run'])
        self.assertIn('packaging/cpu-test-channel/signing-requirements.txt', install['run'])

    def test_sign_job_does_not_write_back_to_the_repository(self):
        self.assertNotIn('--output packaging', self.text)
        self.assertNotRegex(self.text, r'>\s*packaging/')
        self.assertNotRegex(self.text, r'git\s+(commit|push)')


class WaitStepStaticTest(WorkflowCase):
    def wait_step(self):
        return next(s for s in self.jobs[SIGN_JOB]['steps'] if 'Wait for build records' in s.get('name', ''))

    def test_jq_job_names_equal_the_real_job_names(self):
        # 只取 jobs 查詢中 select(.name==...) 的 job 名稱；artifact 查詢的 .name 是 artifact 名稱，不在此列。
        names = set(re.findall(r'select\(\.name==\\?"([^"\\]+)\\?"\)', self.wait_step()['run']))
        self.assertEqual(names, {self.jobs[NATIVE_JOB]['name'], self.jobs[BUILD_JOB]['name']})

    def test_wait_step_has_no_secret_and_reads_only_run_metadata(self):
        self.assertNotIn('secrets', yaml.safe_dump(self.wait_step()))
        self.assertEqual(self.wait_step()['env'], {'GH_TOKEN': '${{ github.token }}'})


class InAppAcceptanceStepTest(WorkflowCase):
    """B3-12b2：應用程式內驗收與演練改用四語基本包的 build-venv 與 frozen 主程式（PR 與 workflow_dispatch 都執行、不讀 secret）。"""
    STEP_NAME = 'In-app acceptance'
    FROZEN_EXE = 'out/base-ci/dist/MarkItDownBase/MarkItDownBase.exe'
    WORK_DIR = 'out/cpu-test-acceptance'
    VENV = 'out/base-ci/build-venv/Scripts/python.exe'

    def step(self):
        return next(s for s in self.jobs[BUILD_JOB]['steps'] if self.STEP_NAME in s.get('name', ''))

    def test_runs_for_pull_request_and_dispatch_without_any_condition(self):
        self.assertNotIn('if', self.step())

    def test_step_references_no_secret_and_no_environment(self):
        self.assertNotIn('secrets', yaml.safe_dump(self.step()))
        self.assertNotIn('env', self.step())

    def test_harness_runs_with_build_venv_frozen_exe_and_new_paths(self):
        run = self.step()['run']
        self.assertIn(self.VENV + ' "$CONTROL_DIR/scripts/cpu_test_channel_acceptance.py"', run)
        self.assertIn('--frozen-exe ' + self.FROZEN_EXE, run)
        self.assertIn('--frozen-expect rejected', run)
        self.assertIn('--work ' + self.WORK_DIR, run)
        self.assertIn('--report out/records/cpu-test-acceptance-report.json', run)

    def test_frozen_program_is_the_four_language_base_under_the_base_ci_output(self):
        self.assertTrue(self.FROZEN_EXE.startswith(BASE_OUTPUT + '/dist/MarkItDownBase/'))
        base_ci = next(s for s in self.jobs[BUILD_JOB]['steps'] if 'run_windows_base_ci.py' in str(s.get('run', '')))
        self.assertIn('--output ' + BASE_OUTPUT, base_ci['run'])

    def test_rehearsal_also_uses_the_base_ci_build_venv(self):
        rehearsal = next(s for s in self.jobs[BUILD_JOB]['steps'] if 'Rehearse signing' in s.get('name', ''))
        self.assertIn(self.VENV + ' "$CONTROL_DIR/scripts/cpu_test_channel_rehearsal.py"', rehearsal['run'])

    def test_order_is_base_ci_then_rehearsal_then_acceptance_then_base_report_then_check(self):
        steps = self.jobs[BUILD_JOB]['steps']
        base_ci = next(i for i, s in enumerate(steps) if 'run_windows_base_ci.py' in str(s.get('run', '')))
        rehearsal = next(i for i, s in enumerate(steps) if 'Rehearse signing' in s.get('name', ''))
        acceptance = next(i for i, s in enumerate(steps) if self.STEP_NAME in s.get('name', ''))
        report = next(i for i, s in enumerate(steps) if '--mode base-report' in str(s.get('run', '')))
        check = next(i for i, s in enumerate(steps) if 'check-artifact' in str(s.get('run', '')))
        self.assertLess(base_ci, rehearsal)
        self.assertLess(rehearsal, acceptance)
        self.assertLess(acceptance, report)
        self.assertLess(report, check)

    def test_report_names_match_the_allowlist_and_are_the_only_uploaded_files(self):
        uploads = upload_paths(self.jobs[BUILD_JOB])
        # 第一個上傳是白名單紀錄；第二個只允許是固定模式的單一文字報告（見 FixedCandidateStepTest）。
        self.assertEqual(len(uploads), 2)
        self.assertEqual({path.split('/')[-1] for path in uploads[0]}, records.BUILD_ARTIFACT_FILES)
        self.assertIn('out/records/cpu-test-acceptance-report.json', uploads[0])

    def test_working_directory_and_frozen_program_are_never_uploaded(self):
        for path in upload_paths(self.jobs[BUILD_JOB])[0]:
            with self.subTest(path=path):
                self.assertFalse(path.startswith(self.WORK_DIR + '/'))
                self.assertNotIn('MarkItDownBase', path)
                self.assertFalse(path.endswith('.exe'))


class WaitLoopSimulationTest(WorkflowCase):
    """以假的 gh 與 sleep 執行 sign job 的等待步驟 bash，驗證分支邏輯（不呼叫 GitHub）。

    沒有 bash 或不是 POSIX 系統時跳過，並註明未執行。
    """

    FAKE_GH = '''#!{python}
import json, os, sys
state_path = os.environ["FAKE_GH_STATE"]
with open(state_path, encoding="utf-8") as source:
    state = json.load(source)
text = " ".join(sys.argv[1:])
def next_value(key):
    sequence = state[key]
    value = sequence.pop(0) if len(sequence) > 1 else sequence[0]
    with open(state_path, "w", encoding="utf-8") as target:
        json.dump(state, target)
    return value
if "/artifacts" in text:
    print(next_value("artifacts"))
elif "{native}" in text:
    print(next_value("native"))
elif "{build}" in text:
    print(next_value("build"))
else:
    print("unexpected gh call", file=sys.stderr)
    sys.exit(2)
'''
    FAKE_SLEEP = '#!{python}\nimport sys\nsys.exit(0)\n'

    def setUp(self):
        if os.name == 'nt' or shutil.which('bash') is None:
            self.skipTest('沒有可用的 bash，未執行等待迴圈模擬')
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.bin = self.base / 'bin'
        self.bin.mkdir()
        self.state = self.base / 'state.json'
        for name, body in (('gh', self.FAKE_GH), ('sleep', self.FAKE_SLEEP)):
            path = self.bin / name
            path.write_text(body.format(python=sys.executable, native=NATIVE_NAME, build=BUILD_NAME), encoding='utf-8')
            path.chmod(0o755)
        self.script = self.base / 'wait.sh'
        self.script.write_text(self.wait_run(), encoding='utf-8')

    def tearDown(self):
        self._tmp.cleanup()

    def wait_run(self):
        """取出 sign job 等待步驟的實際 bash 內容，不另外抄寫一份。"""
        step = next(s for s in self.jobs[SIGN_JOB]['steps'] if 'Wait for build records' in s.get('name', ''))
        return step['run']

    def simulate(self, artifacts, native, build):
        self.state.write_text(json.dumps(dict(artifacts=artifacts, native=native, build=build)), encoding='utf-8')
        env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ.get('PATH', ''),
                   FAKE_GH_STATE=str(self.state), GITHUB_REPOSITORY='owner/repo', GITHUB_RUN_ID='42', GH_TOKEN='x')
        completed = subprocess.run(['bash', '--noprofile', '--norc', '-eo', 'pipefail', str(self.script)],
                                   env=env, capture_output=True, text=True, timeout=120, cwd=str(self.base))
        return completed.returncode, completed.stdout + completed.stderr

    def test_missing_build_then_artifact_appears_succeeds(self):
        code, output = self.simulate(['0', '1'], ['completed:success'], ['missing', 'completed:success'])
        self.assertEqual(code, 0, output)
        self.assertIn('build records artifact found', output)

    def test_native_inputs_not_successful_fails_immediately(self):
        code, output = self.simulate(['0'], ['completed:failure'], ['missing'])
        self.assertNotEqual(code, 0)
        self.assertIn('native inputs job did not succeed', output)

    def test_build_skipped_fails(self):
        code, output = self.simulate(['0'], ['completed:success'], ['completed:skipped'])
        self.assertNotEqual(code, 0)
        self.assertIn('build job did not succeed', output)

    def test_build_success_without_artifact_fails(self):
        code, output = self.simulate(['0'], ['completed:success'], ['completed:success'])
        self.assertNotEqual(code, 0)
        self.assertIn('build job succeeded without an artifact', output)


if __name__ == '__main__':
    unittest.main()


class FixedCandidateStepTest(WorkflowCase):
    """B3-12f4：固定候選 X 模式。只在 main 的 workflow_dispatch 且輸入為 true 時啟用；其餘情況與改動前相同。"""
    X = '4807d0c8eb8e2b0fe65698f8d5489b12dafbda38'
    RETAINED_RUN = '48575942719'
    FIXED_PREFIX = 'fixed-candidate mode'

    def fixed_steps(self):
        return [s for s in self.jobs[BUILD_JOB]['steps'] if self.FIXED_PREFIX in s.get('name', '')]

    def build_steps(self):
        return self.jobs[BUILD_JOB]['steps']

    def test_input_is_boolean_and_defaults_to_false(self):
        inputs = self.doc[True]['workflow_dispatch']['inputs'] if True in self.doc else self.triggers['workflow_dispatch']['inputs']
        self.assertEqual(set(inputs), {'fixed_candidate_report'})
        self.assertEqual(inputs['fixed_candidate_report']['type'], 'boolean')
        self.assertIs(inputs['fixed_candidate_report']['default'], False)
        self.assertIs(inputs['fixed_candidate_report']['required'], False)

    def test_mode_decision_refuses_anything_but_main_dispatch(self):
        decide = next(s for s in self.build_steps() if s.get('name') == 'Decide fixed-candidate mode (no secret)')
        run = decide['run']
        self.assertIn('"$EVENT_NAME" = "workflow_dispatch"', run)
        self.assertIn('"$REF_NAME" = "refs/heads/main"', run)
        self.assertIn('"$FIXED_INPUT" = "true"', run)
        self.assertIn('exit 1', run)
        self.assertIn('FIXED_CANDIDATE=$fixed', run)
        self.assertIn('CONTROL_DIR=control', run)
        self.assertIn('CONTROL_DIR=.', run)
        self.assertEqual(decide['env']['FIXED_INPUT'], '${{ inputs.fixed_candidate_report }}')

    def test_decision_step_precedes_every_checkout_and_mode_is_not_a_job_env(self):
        steps = self.build_steps()
        decide = next(i for i, s in enumerate(steps) if s.get('name') == 'Decide fixed-candidate mode (no secret)')
        for i, step in enumerate(steps):
            if str(step.get('uses', '')).startswith('actions/checkout@'):
                self.assertGreater(i, decide)
        self.assertNotIn('env', self.jobs[BUILD_JOB])

    def test_application_checkout_is_x_only_in_fixed_mode(self):
        checkout = next(s for s in self.build_steps() if str(s.get('uses', '')).startswith('actions/checkout@')
                        and 'path' not in s.get('with', {}))
        self.assertEqual(checkout['with']['ref'], "${{ env.FIXED_CANDIDATE == 'true' && '%s' || github.sha }}" % self.X)

    def test_controller_is_main_in_control_dir_only_in_fixed_mode(self):
        control = next(s for s in self.build_steps() if s.get('name', '').startswith('Check out current controller'))
        self.assertEqual(control['if'], "${{ env.FIXED_CANDIDATE == 'true' }}")
        self.assertEqual(control['with']['path'], 'control')
        self.assertEqual(control['with']['ref'], '${{ github.sha }}')

    def test_fixed_candidate_literal_equals_the_base_and_driver_constants(self):
        # base_test_build 會以裸名匯入同目錄模組，因此要先把 scripts/ 放進搜尋路徑。
        sys.path.insert(0, str(SCRIPTS))
        try:
            base_spec = importlib.util.spec_from_file_location('base_test_build_probe', SCRIPTS / 'base_test_build.py')
            base = importlib.util.module_from_spec(base_spec)
            base_spec.loader.exec_module(base)
            driver_spec = importlib.util.spec_from_file_location('cpu_fixed_probe', SCRIPTS / 'cpu_fixed_candidate_report.py')
            driver = importlib.util.module_from_spec(driver_spec)
            driver_spec.loader.exec_module(driver)
        finally:
            sys.path.remove(str(SCRIPTS))
        self.assertEqual(base.SOURCE, self.X)
        self.assertEqual(driver.CANDIDATE, self.X)
        self.assertIn(self.X, self.text)

    def test_every_fixed_only_step_is_gated_by_the_fixed_flag(self):
        # 模式判斷步驟本身對所有執行都要跑（它負責寫入旗標），因此不在此列。
        steps = self.fixed_steps() + [s for s in self.build_steps() if s.get('name', '').startswith('Check out current controller')]
        steps = [s for s in steps if not s.get('name', '').startswith('Decide fixed-candidate mode')]
        self.assertGreaterEqual(len(steps), 6)
        for step in steps:
            with self.subTest(step=step.get('name')):
                self.assertIn('env.FIXED_CANDIDATE', str(step.get('if', '')))

    def test_retained_provenance_is_downloaded_by_its_pinned_run_and_name_only_in_fixed_mode(self):
        download = next(s for s in self.build_steps() if s.get('name', '').startswith('Download retained X provenance'))
        self.assertEqual(download['with']['name'], 'retained-candidate-provenance')
        self.assertEqual(download['with']['run-id'], self.RETAINED_RUN)
        self.assertEqual(download['with']['path'], 'out/x-retained')
        self.assertEqual(download['with']['github-token'], '${{ github.token }}')
        self.assertIn('env.FIXED_CANDIDATE', download['if'])

    def test_rebuilt_provenance_is_stamped_with_x_only_for_the_two_fixed_calls(self):
        write = next(s for s in self.build_steps() if s.get('name', '').startswith('Write provenance of the rebuilt'))
        lines = [line.strip() for line in write['run'].splitlines() if 'check_bundle_provenance.py' in line]
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertTrue(line.startswith('GITHUB_SHA=' + self.X + ' '), line)
        self.assertIn('--profile cpu', lines[0])
        self.assertIn('--profile base', lines[1])

    def test_report_step_runs_driver_from_the_controller_and_writes_only_to_upload_dir(self):
        step = next(s for s in self.build_steps() if s.get('name', '').startswith('Compare X provenance'))
        run = step['run']
        self.assertIn('"$CONTROL_DIR/scripts/cpu_fixed_candidate_report.py"', run)
        self.assertIn('--candidate ' + self.X, run)
        self.assertIn('--control "$GITHUB_SHA"', run)
        self.assertIn('--report out/x-upload/fixed-candidate-report.txt', run)
        # 比對步驟沒有 continue-on-error：失敗即停止後續紀錄上傳與簽署。
        self.assertNotIn('continue-on-error', step)

    def test_text_report_is_uploaded_alone_as_a_separate_artifact(self):
        uploads = upload_steps(self.jobs[BUILD_JOB])
        report = next(s for s in uploads if s['with']['name'] == 'x-cpu-report')
        self.assertEqual(report['if'], "${{ always() && env.FIXED_CANDIDATE == 'true' }}")
        self.assertEqual(report['with']['path'].strip(), 'out/x-upload/fixed-candidate-report.txt')
        self.assertEqual(report['with']['retention-days'], 7)
        self.assertEqual(report['with']['if-no-files-found'], 'error')

    def test_records_upload_still_needs_success_so_a_failed_comparison_never_reaches_signing(self):
        records_upload = next(s for s in upload_steps(self.jobs[BUILD_JOB]) if s['with']['name'] == 'cpu-test-build-records')
        self.assertEqual(records_upload['if'], 'success()')
        steps = self.build_steps()
        compare = next(i for i, s in enumerate(steps) if s.get('name', '').startswith('Compare X provenance'))
        check = next(i for i, s in enumerate(steps) if 'check-artifact' in str(s.get('run', '')))
        self.assertLess(compare, check)

    def test_fixed_steps_add_no_secret_environment_or_write_permission(self):
        self.assertNotIn('secrets', yaml.safe_dump(self.fixed_steps()))
        self.assertNotIn('environment', self.jobs[BUILD_JOB])
        self.assertEqual(self.jobs[BUILD_JOB]['permissions'], {'contents': 'read', 'actions': 'read'})

    def test_sign_job_is_unchanged_and_still_waits_for_the_same_records_artifact(self):
        sign = self.jobs[SIGN_JOB]
        self.assertEqual(sign['if'], '${{ %s }}' % SIGN_CONDITION)
        self.assertIn('.name=="cpu-test-build-records"', self.text)
        self.assertNotIn('needs', sign)
