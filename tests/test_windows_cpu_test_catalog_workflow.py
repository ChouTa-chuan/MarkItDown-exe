"""B3-7b2-2 驗收：windows-cpu-test-catalog.yml 的靜態結構檢查。

只做 YAML 解析與靜態規則檢查，不執行 workflow（hosted Windows 驗證未執行，見證據 README）。
檢查項目：job 權限、environment 只出現在簽署 job、secret 只出現在簽署步驟、簽署 job 的 main 與 workflow_dispatch 條件、
PR 觸發的 job 不引用 environment 與 secret、artifact 白名單、沒有 needs、沒有寫入權限或發行動作、所有 action 固定到主版本。
"""
import importlib.util
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github' / 'workflows' / 'windows-cpu-test-catalog.yml'
SCRIPTS = ROOT / 'scripts'
BUILD_JOB = 'build_and_verify'
SIGN_JOB = 'sign_catalog'
SECRET_NAME = 'CPU_TEST_ED25519_PRIVATE_KEY_B64'
SECRET_REF = 'secrets.' + SECRET_NAME
SIGN_STEP_NAME = 'Sign catalog with the test-channel key (only this step receives the secret)'
BUILD_NAME = 'Build Core test base and CPU ZIP (hosted, no secret)'
SIGN_CONDITION = "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'"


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


class WorkflowStructureTest(WorkflowCase):

    def test_exact_job_names_and_no_needs_between_build_and_sign(self):
        self.assertEqual(set(self.jobs), {BUILD_JOB, SIGN_JOB})
        for name, job in self.jobs.items():
            with self.subTest(job=name):
                self.assertNotIn('needs', job)

    def test_triggers_are_pull_request_to_main_and_manual_dispatch_only(self):
        self.assertEqual(set(self.triggers), {'pull_request', 'workflow_dispatch'})
        self.assertEqual(self.triggers['pull_request']['branches'], ['main'])
        self.assertNotIn('pull_request_target', self.triggers)
        self.assertNotIn('push', self.triggers)
        for path in ('.github/workflows/windows-cpu-test-catalog.yml', 'packaging/**', 'scripts/**', 'src/**'):
            self.assertIn(path, self.triggers['pull_request']['paths'])

    def test_top_level_permissions_are_read_only(self):
        self.assertEqual(self.doc['permissions'], {'contents': 'read'})

    def test_no_job_has_write_permission_or_release_actions(self):
        values = [str(value).lower() for value in _all_values(self.doc)]
        self.assertNotIn('write', values)
        self.assertNotIn('write-all', values)
        for forbidden in ('gh release', 'action-gh-release', 'softprops', 'create-release', 'git push', 'git tag'):
            self.assertNotIn(forbidden, self.text)
        self.assertNotIn('GITHUB_RUN_NUMBER', self.text)

    def test_job_permissions_are_minimal(self):
        self.assertEqual(self.jobs[BUILD_JOB]['permissions'], {'contents': 'read'})
        self.assertEqual(self.jobs[SIGN_JOB]['permissions'], {'contents': 'read', 'actions': 'read'})

    def test_timeouts_match_the_design(self):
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

    def test_concurrency_group_and_cancel_only_for_pull_requests(self):
        self.assertEqual(self.doc['concurrency']['cancel-in-progress'], "${{ github.event_name == 'pull_request' }}")


class EnvironmentAndSecretTest(WorkflowCase):
    def test_environment_only_in_sign_job(self):
        self.assertEqual(self.jobs[SIGN_JOB]['environment'], 'cpu-test-signing')
        self.assertNotIn('environment', self.jobs[BUILD_JOB])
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

    def test_pull_request_job_has_no_environment_or_secret_reference(self):
        # 判斷的是 job 的鍵與引用，不是步驟名稱中的一般字詞（例如「Create base build environment」）。
        self.assertNotIn('environment', self.jobs[BUILD_JOB])
        build_text = yaml.safe_dump(self.jobs[BUILD_JOB])
        self.assertNotIn('secrets.', build_text)
        self.assertNotIn(SECRET_NAME, build_text)
        self.assertNotIn('cpu-test-signing', build_text)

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

    def test_sign_job_has_no_build_steps_or_zip_handling(self):
        run_text = '\n'.join(str(step.get('run', '')) for step in self.jobs[SIGN_JOB]['steps'])
        for forbidden in ('PyInstaller', 'package_cpu_worker', 'prepare_base_assets', 'prepare_worker_assets', '.zip'):
            self.assertNotIn(forbidden, run_text)


class ArtifactAllowlistTest(WorkflowCase):
    def test_build_job_uploads_only_allowed_json_records(self):
        uploads = upload_paths(self.jobs[BUILD_JOB])
        self.assertEqual(len(uploads), 1)
        names = [path.split('/')[-1] for path in uploads[0]]
        self.assertEqual(set(names), records.BUILD_ARTIFACT_FILES)
        self.assertTrue(all(path.startswith('out/records/') for path in uploads[0]))
        self.assertTrue(all(path.endswith('.json') for path in uploads[0]))

    def test_sign_job_uploads_only_catalog_and_summary(self):
        uploads = upload_paths(self.jobs[SIGN_JOB])
        self.assertEqual(len(uploads), 1)
        names = [path.split('/')[-1] for path in uploads[0]]
        self.assertEqual(set(names), records.SIGN_ARTIFACT_FILES)

    def test_retention_is_at_most_seven_days_everywhere(self):
        for name, job in self.jobs.items():
            for step in job['steps']:
                if str(step.get('uses', '')).startswith('actions/upload-artifact@'):
                    with self.subTest(job=name):
                        self.assertLessEqual(step['with']['retention-days'], 7)

    def test_no_zip_setup_worker_or_model_is_uploaded(self):
        for name, job in self.jobs.items():
            for paths in upload_paths(job):
                for path in paths:
                    with self.subTest(path=path):
                        self.assertFalse(re.search(r'\.(zip|exe|onnx|traineddata|msi)$', path, re.I))
                        self.assertNotIn('dist', path)
                        self.assertNotIn('package/', path)

    def test_artifact_checks_use_the_same_allowlists_as_the_script(self):
        # 每個 --allow 參數都要與腳本的白名單集合相同（順序不重要）；build 與 sign 各自的檢查都要出現。
        allow_lists = [set(token.split(',')) for token in re.findall(r'--allow (\S+)', self.text)]
        self.assertIn(records.BUILD_ARTIFACT_FILES, allow_lists)
        self.assertIn(records.SIGN_ARTIFACT_FILES, allow_lists)
        self.assertEqual(len(allow_lists), 3)
        for allowed in allow_lists:
            self.assertIn(allowed, (records.BUILD_ARTIFACT_FILES, records.SIGN_ARTIFACT_FILES))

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
    def test_build_job_uses_core_test_channel_inputs(self):
        steps = self.jobs[BUILD_JOB]['steps']
        channel = [s for s in steps if s.get('env', {}).get('MARKITDOWN_BASE_CHANNEL')]
        self.assertTrue(channel)
        for step in channel:
            self.assertEqual(step['env']['MARKITDOWN_BASE_CHANNEL'], 'cpu-test')
        base_build = next(s for s in steps if 'packaging/base.spec' in str(s.get('run', '')))
        self.assertEqual(base_build['env']['MARKITDOWN_BASE_CHANNEL'], 'cpu-test')
        # 只檢查 job 的實際內容（不含註解）：Core 版不帶 OCR 原生資產，也不引用 Tesseract。
        job_text = yaml.safe_dump(self.jobs[BUILD_JOB]).lower()
        self.assertNotIn('--native-assets', job_text)
        self.assertNotIn('tesseract', job_text)

    def test_cpu_zip_and_base_are_built_on_the_same_runner_in_the_same_job(self):
        self.assertEqual(self.jobs[BUILD_JOB]['runs-on'], 'windows-2022')
        run_text = '\n'.join(str(step.get('run', '')) for step in self.jobs[BUILD_JOB]['steps'])
        self.assertIn('packaging/base.spec', run_text)
        self.assertIn('packaging/ocr-worker.spec', run_text)
        self.assertIn('package_cpu_worker.py', run_text)

    def test_isolation_and_consistency_checks_are_present(self):
        run_text = '\n'.join(str(step.get('run', '')) for step in self.jobs[BUILD_JOB]['steps'])
        self.assertIn('check_test_channel_isolation.py', run_text)
        self.assertIn('--mode worker-scan', run_text)
        self.assertIn('--mode compare', run_text)
        self.assertIn('--mode build', run_text)
        self.assertIn('--mode verify', run_text)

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
        # 只檢查實際的 uses 步驟；註解中說明「不使用 actions/cache」不算。
        for job in self.jobs.values():
            for step in job['steps']:
                self.assertNotIn('actions/cache', str(step.get('uses', '')))

    def test_every_prepare_call_passes_models_from_the_fetch_output(self):
        # prepare 缺 --models 會失敗（B3-6a 必填），且模型目錄必須與取得步驟的輸出相同。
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

    def test_sign_job_pins_hash_locked_signing_requirements(self):
        install = next(s for s in self.jobs[SIGN_JOB]['steps'] if 'signing dependencies' in s.get('name', ''))
        self.assertIn('--require-hashes', install['run'])
        self.assertIn('--only-binary=:all:', install['run'])
        self.assertIn('packaging/cpu-test-channel/signing-requirements.txt', install['run'])

    def test_sign_job_does_not_write_back_to_the_repository(self):
        # 簽署只讀取 published-revisions.json；不得寫入 packaging/，也不得 commit 或 push（B3-12／13 才序列化寫回）。
        self.assertNotIn('--output packaging', self.text)
        self.assertNotRegex(self.text, r'>\s*packaging/')
        self.assertNotRegex(self.text, r'git\s+(commit|push)')



class InAppAcceptanceStepTest(WorkflowCase):
    """B3-7b2-3：應用程式內驗收步驟的靜態規則（PR 與 workflow_dispatch 都執行、不讀 secret、報告白名單化）。"""
    STEP_NAME = 'In-app acceptance'
    FROZEN_EXE = 'out/base-dist/MarkItDownBaseCore/MarkItDownBaseCore.exe'
    WORK_DIR = 'out/cpu-test-acceptance'

    def step(self):
        return next(s for s in self.jobs[BUILD_JOB]['steps'] if self.STEP_NAME in s.get('name', ''))

    def test_runs_for_pull_request_and_dispatch_without_any_condition(self):
        self.assertNotIn('if', self.step())

    def test_step_references_no_secret_and_no_environment(self):
        self.assertNotIn('secrets', yaml.safe_dump(self.step()))
        self.assertNotIn('env', self.step())

    def test_harness_runs_with_frozen_rejection_and_new_paths(self):
        run = self.step()['run']
        self.assertIn('scripts/cpu_test_channel_acceptance.py', run)
        self.assertIn('--frozen-exe ' + self.FROZEN_EXE, run)
        self.assertIn('--frozen-expect rejected', run)
        self.assertIn('--work ' + self.WORK_DIR, run)
        self.assertIn('--report out/records/cpu-test-acceptance-report.json', run)
        # 凍結端執行檔必須是 Core 基本包的主程式（與隔離檢查的 bundle 路徑一致）。
        bundle = self.FROZEN_EXE.rsplit('/', 1)[0]
        self.assertIn('--bundle ' + bundle, self.text)

    def test_runs_after_the_rehearsal_and_before_the_artifact_check(self):
        steps = self.jobs[BUILD_JOB]['steps']
        rehearsal = next(i for i, s in enumerate(steps) if 'Rehearse signing' in s.get('name', ''))
        acceptance = next(i for i, s in enumerate(steps) if self.STEP_NAME in s.get('name', ''))
        check = next(i for i, s in enumerate(steps) if 'check-artifact' in str(s.get('run', '')))
        self.assertLess(rehearsal, acceptance)
        self.assertLess(acceptance, check)

    def test_report_is_allowlisted_and_uploaded_as_the_only_new_file(self):
        self.assertIn('cpu-test-acceptance-report.json', records.BUILD_ARTIFACT_FILES)
        uploads = upload_paths(self.jobs[BUILD_JOB])
        self.assertEqual(len(uploads), 1)
        self.assertIn('out/records/cpu-test-acceptance-report.json', uploads[0])
        self.assertEqual(len(uploads[0]), len(records.BUILD_ARTIFACT_FILES))

    def test_working_directory_and_frozen_program_are_never_uploaded(self):
        for path in upload_paths(self.jobs[BUILD_JOB])[0]:
            with self.subTest(path=path):
                self.assertFalse(path.startswith(self.WORK_DIR + '/'))
                self.assertNotIn('MarkItDownBaseCore', path)
                self.assertFalse(path.endswith('.exe'))


if __name__ == '__main__':
    unittest.main()
