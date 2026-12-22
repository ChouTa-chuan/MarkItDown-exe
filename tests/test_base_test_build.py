"""B1b 組裝／來源／上傳界線；本地合成 fixture 不代表真的 Windows 安裝驗收。"""
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import base_test_build as build


class BaseTestBuildTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.serial = 0

    def fixture(self):
        self.serial += 1
        root = self.root/str(self.serial)
        bundle, candidate, reports = root/'bundle', root/'candidate', root/'reports'
        def put(directory, name, data):
            path = directory/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
            return path
        put(bundle, '_internal/desktop_app/data/build-profile.json', b'{"source_version":"0.19.1"}')
        native = put(bundle,'_internal/example.dll',b'SYNTHETIC native bytes, never executed')
        notice = put(bundle,'_internal/desktop_app/data/licenses/example/LICENSE.txt',b'SYNTHETIC original notice')
        for name in build.DISCLOSURES:
            data = b'{"schema_version":1,"accepted_gaps":{}}' if name.endswith('.json') else ('合成說明：'+name).encode()
            put(bundle,'_internal/desktop_app/data/licenses/'+name,data)
            put(candidate,'src/desktop_app/data/licenses/'+name,data)
        installer = put(root,'MarkItDownBase-Setup-0.19.1-windows-x64.exe',b'SYNTHETIC installer bytes, never executed')
        plan = dict(candidate_source=build.SOURCE,source_version='0.19.1',publish_allowed=False,
                    approval_policy=dict(source_commit='c'*40,flags=build.EXPECTED_FLAGS))
        review = dict(selection=dict(source_commit=build.SOURCE),candidate=dict(sha256='0'*64),classification=dict(files=[]),
             classification_input=dict(report=dict(native_files=[dict(file='example.dll',bundled_sha256=build.digest(native))])),
             packages=[dict(notices=[dict(path=notice.relative_to(bundle).as_posix(),sha256=build.digest(notice))])])
        reports.mkdir(parents=True)
        build.write(reports/'plan.json',plan)
        return dict(bundle=bundle,installer=installer,product=root/'product',reports=reports,plan=plan,review=review,candidate=candidate,
                    comparison=dict(mode='full-inventory', accepted=True, candidate_source=build.SOURCE, full_path_set_verified=True))

    def fake_api(self, *, expired=False, conclusion='success', path='.github/workflows/windows-base-validation.yml', digest=True):
        run=dict(id=123,status='completed',conclusion=conclusion,path=path,head_sha='d'*40)
        artifact=dict(id=456,name='windows-ocr-ci-inputs',expired=expired,expires_at='2099-01-01T00:00:00Z',
                      digest='sha256:'+'1'*64 if digest else None)
        def api(endpoint):
            if '/artifacts?' in endpoint:return dict(artifacts=[artifact])
            if '/runs?' in endpoint:return dict(workflow_runs=[run])
            if endpoint=='actions/runs/123':return run
            self.fail('Unexpected API call: '+endpoint)
        return api

    def test_policy_accepts_fixed_candidate_x_and_refuses_legacy_or_other_commits(self):
        # B3-12f1：政策綁固定候選 Y；2026-12-22 依使用者「現在就關」關閉 base-clean-machine-manual，旗標為 (F,T,T,T)。舊 b17d51b 與其他提交一律拒絕。
        result = build.policy(ROOT)
        self.assertEqual(result['flags'], dict(zip(build.FLAGS, (False, True, True, True))))
        self.assertEqual(result['flags'], build.EXPECTED_FLAGS)
        self.assertEqual(result['source_review']['path'], build.REVIEW)
        self.assertEqual(build.SOURCE, 'f411afaa50c3d5358b28c6ff6e5017cbd524e118')
        self.assertIn('f7a-y-review-2026-12-21', build.REVIEW)
        with mock.patch.object(build, 'SOURCE', build.LEGACY_SOURCE), \
             self.assertRaisesRegex(ValueError, 'Superseded B1b candidate b17d51b'):
            build.policy(ROOT)
        with mock.patch.object(build, 'SOURCE', build.LEGACY_SOURCE), \
             self.assertRaisesRegex(ValueError, 'Superseded B1b candidate b17d51b'):
            build.make_plan(api=self.fake_api())
        with mock.patch.object(build, 'SOURCE', '0'*40), \
             self.assertRaisesRegex(ValueError, 'differs from the fixed candidate X'):
            build.policy(ROOT)
        # 登記表若被改指其他提交（即使 SOURCE 不變），也必須拒絕。
        import redistribution_gates as gates
        real_read_json = gates.read_json
        def tampered(path):
            data = real_read_json(path)
            if str(path).endswith('obligations.json'):
                data = copy.deepcopy(data)
                data['profiles']['base']['source_commit'] = 'e'*40
            return data
        with mock.patch.object(gates, 'read_json', side_effect=tampered), \
             self.assertRaisesRegex(ValueError, 'differs from the fixed candidate X'):
            build.policy(ROOT)
        for ref in ('refs/heads/codex/b1b', 'refs/tags/main', 'refs/pull/38/merge', ''):
            with self.subTest(ref=ref), mock.patch.dict(build.os.environ, {'GITHUB_REF': ref}), \
                 self.assertRaisesRegex(ValueError, 'requires refs/heads/main'):
                build.make_plan(publish=True, api=lambda _:self.fail('Non-main must fail before network access'))
        with mock.patch.dict(build.os.environ, {'GITHUB_REF': build.MAIN_REF}), \
             mock.patch.object(build, 'PUBLIC_UPLOAD_ENABLED', False), self.assertRaisesRegex(ValueError, 'disabled'):
            build.make_plan(publish=True, api=lambda _:self.fail('Disabled upload must fail before network access'))

    def test_saved_baseline_run_is_refused_with_explanation_before_any_network_call(self):
        # 反例：舊的 saved_baseline_run（含原試跑 run 與舊 run 44295039865）一律拒絕；
        # 訊息需說明基準已固定為 Y 的保存 provenance，並點名已停用的舊 artifact 名稱。
        for value in ('50987319350', '44295039865', '1'):
            with self.subTest(value=value):
                with self.assertRaises(ValueError) as caught:
                    build.make_plan(baseline_run=value, api=lambda _:self.fail('Refusal must precede network access'))
                message = str(caught.exception)
                self.assertIn('保存基準已停用', message)
                self.assertIn('Y 的保存 provenance', message)
                self.assertIn('run 50987319350', message)
                self.assertIn('retained-candidate-provenance', message)
                self.assertIn('b1b-fixed-baseline-report', message)
                self.assertIn('請留空', message)

    def test_empty_saved_baseline_run_keeps_the_fixed_provenance_plan(self):
        # 正例：空字串與 None 仍走原路徑，基準固定為 X 的保存 provenance，不再產生舊 artifact 名稱。
        fixed = dict(source_commit='c'*40, flags=build.EXPECTED_FLAGS)
        git_show = b'[project]\nversion = "0.19.1"\n'
        real_check_output = build.subprocess.check_output
        def fake_check_output(command, *args, **kwargs):
            if command[:2] == ['git', 'show']:
                return git_show
            return real_check_output(command, *args, **kwargs)
        for value in ('', None):
            with self.subTest(value=value), \
                 mock.patch.object(build, 'policy', return_value=fixed), \
                 mock.patch.object(build.subprocess, 'check_output', side_effect=fake_check_output):
                plan = build.make_plan(baseline_run=value, api=self.fake_api())
                self.assertEqual(plan['baseline_run'], build.equivalence.BASELINE_RUN)
                self.assertEqual(plan['baseline_run'], 50987319350)
                self.assertEqual(plan['baseline_artifact'], 'retained-candidate-provenance')
                self.assertNotIn('b1b-fixed-baseline-report', json.dumps(plan, ensure_ascii=False))
                self.assertFalse(plan['publish_requested'])
                self.assertFalse(plan['retained_review'])

    def test_saved_baseline_run_input_description_declares_it_disabled(self):
        # 工作流程輸入說明必須與腳本行為一致：已停用，填入會被拒絕。只檢查 description，不看其他步驟。
        workflow = self.load_workflow()
        inputs = (workflow.get('on') or workflow.get(True))['workflow_dispatch']['inputs']
        description = inputs['saved_baseline_run']['description']
        self.assertIn('已停用', description)
        self.assertIn('會被拒絕', description)
        self.assertIn('請留空', description)
        self.assertNotIn('留空（預設', description)

    def test_input_artifact_selection_refuses_expired_failed_or_wrong_workflow(self):
        result=build.select_inputs(api=self.fake_api())
        self.assertEqual(result['run_id'],123)
        for changes in (dict(expired=True),dict(conclusion='failure'),dict(path='.github/workflows/windows-build.yml'),dict(digest=False)):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                build.select_inputs(api=self.fake_api(**changes))
        with self.assertRaises(ValueError):
            build.select_inputs('../other-run',api=self.fake_api())
        with self.assertRaisesRegex(ValueError,'No unexpired'):
            build.select_inputs(api=self.fake_api(),now=datetime(2100,1,1,tzinfo=timezone.utc))

    def test_inputs_must_match_candidate_ocr_bytes_not_the_artifact_name(self):
        inputs,candidate=self.root/'inputs',self.root/'candidate'
        contract=candidate/'packaging/native/minimal-windows.json'
        contract.parent.mkdir(parents=True)
        contract.write_text('{}')
        records=[]
        for name in ('chi_tra','eng','jpn','kor'):
            path=inputs/'models'/(name+'.traineddata')
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(('SYNTHETIC '+name).encode())
            records.append(dict(path='_internal/desktop_app/data/native/tessdata/'+path.name,sha256=build.digest(path)))
        exe=inputs/'candidate/tesseract.exe'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'SYNTHETIC native fixture')
        records.append(dict(path='_internal/desktop_app/data/native/bin/tesseract.exe',sha256=build.digest(exe)))
        build.write(inputs/'build-evidence.json',dict(candidate=dict(sha256=build.digest(exe)),source_contract_sha256=build.digest(contract)))
        review=dict(classification=dict(files=records))
        with mock.patch.object(build,'git_source',return_value=build.SOURCE):
            build.validate_inputs(inputs,candidate,review)
            (inputs/'models/jpn.traineddata').write_bytes(b'wrong model')
            with self.assertRaisesRegex(ValueError,'differ from the fixed candidate'):
                build.validate_inputs(inputs,candidate,review)
        with mock.patch.object(build,'git_source',return_value='0'*40),self.assertRaisesRegex(ValueError,'checkout differs'):
            build.validate_inputs(inputs,candidate,review)

    def test_generated_source_receipt_binds_current_inputs_without_reusing_old_run_hash(self):
        inputs,candidate,bundle=self.root/'inputs',self.root/'candidate',self.root/'bundle'
        inputs.mkdir()
        contract=candidate/'packaging/native/minimal-windows.json'
        contract.parent.mkdir(parents=True)
        contract.write_text('{}')
        build.write(inputs/'build-evidence.json',dict(windows_utf8_manifest={'synthetic':True}))
        source=bundle/build.NATIVE_SOURCE
        source.parent.mkdir(parents=True)
        expected=dict(kind='ci-rebuilt-windows-minimal',evidence_sha256=build.digest(inputs/'build-evidence.json'),
                      source_contract_sha256=build.digest(contract),upstream_version='5.5.3',windows_executed=False,
                      windows_utf8_manifest={'synthetic':True})
        build.write(source,expected)
        self.assertEqual(build.validate_generated_receipt(bundle,inputs,candidate),build.digest(source))
        build.write(source,dict(expected,evidence_sha256='0'*64))
        with self.assertRaisesRegex(ValueError,'not bound'):
            build.validate_generated_receipt(bundle,inputs,candidate)
        build.write(source,expected)
        (inputs/'build-evidence.json').write_text('{"windows_utf8_manifest":{"synthetic":false}}')
        with self.assertRaisesRegex(ValueError,'not bound'):
            build.validate_generated_receipt(bundle,inputs,candidate)

    def test_product_has_required_attachments_but_reports_never_contain_installer(self):
        fixture=self.fixture()
        result=build.assemble(**fixture)
        self.assertTrue(result['accepted'])
        self.assertTrue(result['report_only'])
        self.assertEqual({p.name for p in fixture['reports'].iterdir()},build.REPORT_NAMES)
        self.assertTrue((fixture['product']/fixture['installer'].name).is_file())
        self.assertFalse(any(p.suffix.lower() in ('.exe','.dll','.zip') for p in fixture['reports'].rglob('*')))
        info=build.load(fixture['reports']/'BUILD-INFO.json')
        self.assertEqual(info['candidate_source'],build.SOURCE)
        self.assertEqual(info['workflow_source'],'c'*40)
        self.assertEqual(info['installer']['sha256'],build.digest(fixture['installer']))
        for directory in ('reports','product'):
            self.assertEqual(info['content_equivalence_sha256'], build.digest(fixture[directory]/'CONTENT-EQUIVALENCE.json'))
        readme = (fixture['product']/'README.md').read_text(encoding='utf-8')
        for term in ('登入 GitHub', '30 天', 'certutil -hashfile', 'SmartScreen', '解除安裝', 'GitHub Issues'):
            self.assertIn(term, readme)
        self.assertIn('對應產品目錄', (fixture['reports']/'README.md').read_text(encoding='utf-8'))
        files=build.load(fixture['reports']/'LICENSE-FILES.json')['files']
        for row in files:self.assertEqual(build.digest(fixture['bundle']/row['path']),row['sha256'])
        for name in build.DISCLOSURES:
            self.assertEqual((fixture['reports']/name).read_bytes(),(fixture['product']/name).read_bytes())

    def test_modified_native_notices_disclosures_or_version_abort_assembly(self):
        changes=('_internal/example.dll','_internal/desktop_app/data/licenses/example/LICENSE.txt',
                 '_internal/desktop_app/data/licenses/known-gaps.json','_internal/desktop_app/data/build-profile.json')
        for relative in changes:
            with self.subTest(relative=relative):
                fixture=self.fixture()
                (fixture['bundle']/relative).write_bytes(b'{"source_version":"wrong"}' if relative.endswith('build-profile.json') else b'changed')
                with self.assertRaises(ValueError):build.assemble(**fixture)
        fixture=self.fixture()
        fixture['review']['selection']['source_commit']='0'*40
        with self.assertRaisesRegex(ValueError,'source differs'):build.assemble(**fixture)

    def test_report_and_product_paths_cannot_overlap_even_on_failure(self):
        for nested in ('same','product-in-reports','reports-in-product'):
            fixture=self.fixture()
            if nested=='same':
                fixture['product']=fixture['reports']/'new'
                fixture['reports']=fixture['product']
            elif nested=='product-in-reports':fixture['product']=fixture['reports']/'new'
            else:fixture['reports']=fixture['product']/'new'
            with self.subTest(nested=nested),self.assertRaisesRegex(ValueError,'disjoint'):
                build.assemble(**fixture)
        with self.assertRaisesRegex(ValueError,'Unsafe'):
            build.checked_file(self.root,'../outside')

    def test_copy_damage_is_not_relabelled_as_a_new_valid_manifest(self):
        fixture=self.fixture()
        original=shutil.copyfile
        def corrupt(source,target,*args,**kwargs):
            result=original(source,target,*args,**kwargs)
            if Path(target).suffix=='.exe':Path(target).write_bytes(b'copy damaged')
            return result
        with mock.patch.object(build.shutil,'copyfile',side_effect=corrupt),self.assertRaisesRegex(ValueError,'Copied attachment fingerprint'):
            build.assemble(**fixture)

    def test_public_report_parts_are_complete_bounded_and_contain_no_product_bytes(self):
        fixture=self.fixture()
        build.assemble(**fixture)
        (fixture['reports']/'README.md').write_bytes(b'# CRLF report\r\n\r\nExact Windows bytes\r\n')
        parts=build.public_parts(fixture['reports'])
        files=build.decode_parts(list(reversed(parts)))
        self.assertEqual(set(files),build.REPORT_NAMES)
        for name,text in files.items():self.assertEqual(text.encode('utf-8'),(fixture['reports']/name).read_bytes())
        cases=(parts[:-1],[dict(p,sha256='0'*64) for p in parts],
               [dict(p,part=len(parts)+1) if i==0 else p for i,p in enumerate(parts)])
        for case in cases:
            with self.subTest(case=case),self.assertRaises(ValueError):build.decode_parts(case)
        downloaded=self.root/'downloaded-artifact'
        shutil.copytree(fixture['reports'],downloaded)
        verified=build.verify_report_artifact(fixture['reports'],downloaded)
        self.assertTrue(verified['accepted'])
        self.assertFalse(verified['installer_present'])
        (downloaded/'README.md').write_bytes(b'changed archive content')
        with self.assertRaisesRegex(ValueError,'bytes differ'):
            build.verify_report_artifact(fixture['reports'],downloaded)
        (downloaded/'leaked.exe').write_bytes(b'SYNTHETIC binary')
        with self.assertRaisesRegex(ValueError,'extra'):
            build.verify_report_artifact(fixture['reports'],downloaded)
        (fixture['reports']/'leaked.exe').write_bytes(b'SYNTHETIC binary')
        with self.assertRaisesRegex(ValueError,'Unsafe public report'):build.public_parts(fixture['reports'])

    def test_collect_checks_host_and_distinguishes_workflow_from_payload_source(self):
        with mock.patch.object(build.sys,'platform','linux'),self.assertRaisesRegex(ValueError,'hosted Windows'):
            build.collect(None,None,None,None,None,None)
        with mock.patch.object(build.sys,'platform','win32'),mock.patch.dict(build.os.environ,{'GITHUB_ACTIONS':'false'}),self.assertRaisesRegex(ValueError,'hosted Windows'):
            build.collect(None,None,None,None,None,None)
        root=self.root/'collect'
        reports=root/'build/reports'
        (reports/'installer').mkdir(parents=True)
        policy=dict(source_commit='a'*40)
        build.write(root/'plan.json',dict(check='base-test-build-plan',approval_policy=policy,publish_requested=False,publish_allowed=False,retained_review=False,baseline_run=build.equivalence.BASELINE_RUN,source_version='0.19.1'))
        build.write(reports/'windows-build.json',dict(commit='a'*40,**{name:True for name in
                    ('build_verified','validation_accepted','installer_accepted','provenance_accepted','qt_replacement_accepted','overall_accepted')}))
        (root/'inputs').mkdir()
        (root/'inputs/build-evidence.json').write_text('{}')
        installer=root/'build/installer-work/setup/MarkItDownBase-Setup-0.19.1-windows-x64.exe'
        installer.parent.mkdir(parents=True)
        installer.write_bytes(b'SYNTHETIC installer, never executed')
        lifecycle=dict(accepted=True,windows_executed=True,source_version='0.19.1',installer_sha256=build.digest(installer),
                       install_verified=True,repair_verified=True,uninstall_verified=True)
        build.write(reports/'installer/installer-lifecycle.json',lifecycle)
        (reports/'acceptance').mkdir()
        build.write(reports/'acceptance/windows-acceptance.json',dict(accepted=True,windows_executed=True,checks_passed=5))
        provenance=dict(source_commit='a'*40,accepted=True,profile='base',source_version='0.19.1')
        build.write(reports/'bundle-provenance.json',provenance)
        with mock.patch.object(build.sys,'platform','win32'),mock.patch.dict(build.os.environ,{'GITHUB_ACTIONS':'true'}),\
             mock.patch.object(build,'policy',return_value=policy),mock.patch.object(build,'validate_inputs'),\
             mock.patch.object(build,'validate_generated_receipt',return_value='f'*64),\
             mock.patch.object(build.equivalence,'provenance_input',return_value=(None,{})),\
             mock.patch.object(build.equivalence,'compare'),\
             mock.patch.object(build,'checked_file',return_value=installer),\
             mock.patch.object(build,'assemble',return_value=dict(accepted=True)),\
             mock.patch.object(build.isolation_check,'check_bundle',return_value=dict(accepted=True,reasons=[])):
            # 合成 bundle 沒有 build profile；隔離規則由 test_test_channel_isolation 直接驗證，這裡只驗既有分支契約。
            result=build.collect(root/'plan.json',root/'inputs',None,root/'build',None,reports,root=ROOT)
            self.assertTrue(result['windows_executed'])  # 只驗分支契約，此 fixture 不作實際 Windows 證據。
            build.write(reports/'bundle-provenance.json',dict(source_commit=build.SOURCE))
            with self.assertRaisesRegex(ValueError,'workflow source differs'):
                build.collect(root/'plan.json',root/'inputs',None,root/'build',None,reports,root=ROOT)
            build.write(reports/'bundle-provenance.json',provenance)
            build.write(reports/'installer/installer-lifecycle.json',dict(lifecycle,installer_sha256='0'*64))
            with self.assertRaisesRegex(ValueError,'Actual tested installer differs'):
                build.collect(root/'plan.json',root/'inputs',None,root/'build',None,reports,root=ROOT)

    def test_authorize_upload_rejects_changes_after_validated_setup(self):
        fixture = self.fixture()
        plan, product, reports = (fixture[k] for k in ('plan', 'product', 'reports'))
        plan.update(publish_requested=True, publish_allowed=True, retained_review=False)
        plan_file = reports/'plan.json'
        build.write(plan_file,plan)
        with mock.patch.object(build,'PUBLIC_UPLOAD_ENABLED',True):
            audit = build.assemble(**fixture)
        windows = self.root/'windows'
        receipt = windows/'reports/installer/installer-lifecycle.json'
        receipt.parent.mkdir(parents=True)
        build.write(receipt,dict(accepted=True,installer_sha256=build.digest(fixture['installer'])))
        audit['installer_validation_sha256'] = build.digest(receipt)
        build.write(reports/'package-audit.json',audit)
        with mock.patch.dict(build.os.environ,{'GITHUB_REF':build.MAIN_REF, 'GITHUB_RUN_ATTEMPT':'1'}), \
             mock.patch.object(build,'PUBLIC_UPLOAD_ENABLED',True), \
             mock.patch.object(build,'policy',return_value=plan['approval_policy']):
            build.authorize_upload(plan_file,windows,product,reports)
            (product/'CONTENT-EQUIVALENCE.json').write_bytes(b'changed comparison')
            with self.assertRaisesRegex(ValueError,'comparison'):
                build.authorize_upload(plan_file,windows,product,reports)
            shutil.copyfile(reports/'CONTENT-EQUIVALENCE.json', product/'CONTENT-EQUIVALENCE.json')
            (product/fixture['installer'].name).write_bytes(b'changed Setup')
            with self.assertRaisesRegex(ValueError,'Staged product'):
                build.authorize_upload(plan_file,windows,product,reports)

    def test_workflow_has_separate_trial_job_and_explicit_text_only_report_paths(self):
        text=(ROOT/'.github/workflows/windows-base-validation.yml').read_text()
        job=text.split('  b1-test-build:')[1]
        self.assertIn("github.event_name == 'workflow_dispatch' && inputs.prepare_test_build",job)
        self.assertIn("steps.plan.outputs.publish_allowed == 'true'",job)
        # B3-12f2 移除原件重新上傳步驟後，30 天 artifact 只剩公開安裝包與報告兩個。
        self.assertEqual(job.count('retention-days: 30'),2)
        upload=job.split('name: Upload installer package only when B1b is enabled')[1]
        self.assertIn("github.ref == 'refs/heads/main'", upload)
        self.assertIn("steps.authorize.outcome == 'success'", upload)
        report_upload=job.split('name: base-test-build-reports')[1].split('retention-days: 30')[0]
        self.assertNotIn('path: out/test-build-reports/',report_upload)
        for name in build.REPORT_NAMES:self.assertIn('out/test-build-reports/'+name,report_upload)
        self.assertNotIn('.exe',report_upload)
        self.assertNotIn('/actions/workflows/windows-build.yml/dispatches',text)
        self.assertIn('ref: ${{ env.MARKITDOWN_CANDIDATE_SOURCE }}',job)
        # B3-12f2：workflow 已改綁固定候選 X；舊 b17d51b 不得再出現在 b1-test-build 的 env 或 checkout ref。
        self.assertIn('MARKITDOWN_CANDIDATE_SOURCE: '+build.SOURCE,job)
        self.assertNotIn('MARKITDOWN_CANDIDATE_SOURCE: '+build.LEGACY_SOURCE,job)
        self.assertNotEqual(build.LEGACY_SOURCE, build.SOURCE)
        self.assertIn("python-version: '3.12.10'",job)

    def test_public_upload_switch_is_literal_false_in_source(self):
        # 以 AST 確認 PUBLIC_UPLOAD_ENABLED 只有一個模組層級指派，且字面值為 False（不是運算式或 True）。
        import ast
        tree = ast.parse((ROOT/'scripts/base_test_build.py').read_text(encoding='utf-8'))
        assigns = [node for node in tree.body if isinstance(node, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'PUBLIC_UPLOAD_ENABLED' for t in node.targets)]
        self.assertEqual(len(assigns), 1)
        value = assigns[0].value
        self.assertIsInstance(value, ast.Constant)
        self.assertIs(value.value, False)
        self.assertEqual(build.PUBLIC_UPLOAD_ENABLED, False)

    def load_workflow(self):
        # 以 YAML 解析而非字串切片，避免註解或縮排變動造成誤判。
        import yaml
        return yaml.safe_load((ROOT/'.github/workflows/windows-base-validation.yml').read_text(encoding='utf-8'))

    def test_b1_test_build_is_bound_to_fixed_candidate_x_and_not_the_old_default_run(self):
        # B3-12f2：b1-test-build 的候選固定為 X，預設基準為 X 的保存 provenance，不再指向舊 run 44295039865。
        workflow = self.load_workflow()
        job = workflow['jobs']['b1-test-build']
        self.assertEqual(job['env']['MARKITDOWN_CANDIDATE_SOURCE'], build.SOURCE)
        self.assertEqual(build.SOURCE, 'f411afaa50c3d5358b28c6ff6e5017cbd524e118')
        checkout = [s for s in job['steps'] if s.get('uses') == 'actions/checkout@v4'
                    and s.get('with', {}).get('ref') == '${{ env.MARKITDOWN_CANDIDATE_SOURCE }}']
        self.assertEqual(len(checkout), 1)
        text = (ROOT/'.github/workflows/windows-base-validation.yml').read_text(encoding='utf-8')
        section = text.split('  b1-test-build:')[1]
        self.assertNotIn(build.LEGACY_SOURCE, section)
        self.assertNotIn('44295039865', section)
        self.assertIn('50987319350', text)
        self.assertEqual(build.equivalence.BASELINE_RUN, 50987319350)
        self.assertNotIn(build.LEGACY_SOURCE, build.REVIEW)

    def test_only_publish_path_uploads_installer_or_package_and_no_new_baseline_artifact(self):
        # 所有 upload-artifact 的路徑若含安裝包、ZIP、產品目錄或產品名稱，都必須只在 publish_allowed 的步驟。
        # 原件保存 artifact 不再於 b1-test-build 重新上傳（原 b1b-fixed-baseline-report 已移除）。
        workflow = self.load_workflow()
        risky = ('Setup', '.zip', 'MarkItDownBase', 'out/test-build-package', 'out/windows/dist', 'installer')
        uploads = []
        for job_name, job in workflow['jobs'].items():
            for step in job.get('steps', []):
                if str(step.get('uses', '')).startswith('actions/upload-artifact'):
                    uploads.append((job_name, step))
                    path = str(step.get('with', {}).get('path', ''))
                    if any(term in path for term in risky):
                        self.assertIn("publish_allowed == 'true'", str(step.get('if', '')),
                                      'Installer-like upload outside publish path: '+path)
                    self.assertNotEqual(step.get('with', {}).get('name'), 'b1b-fixed-baseline-report')
        self.assertTrue(any(s.get('with', {}).get('name') == 'base-test-build-reports' for _, s in uploads))

    def test_baseline_download_fetches_retained_candidate_provenance_into_fixed_path(self):
        # 下載 X 的保存 provenance 到 out/test-build-baseline；腳本以固定路徑 raw/base-bundle-provenance.json 讀取。
        workflow = self.load_workflow()
        steps = workflow['jobs']['b1-test-build']['steps']
        downloads = [s for s in steps if str(s.get('uses', '')).startswith('actions/download-artifact')
                     and s.get('with', {}).get('path') == 'out/test-build-baseline']
        self.assertEqual(len(downloads), 1)
        self.assertEqual(downloads[0]['with']['name'], '${{ steps.plan.outputs.baseline_artifact }}')
        self.assertEqual(downloads[0]['with']['run-id'], '${{ steps.plan.outputs.baseline_run }}')
        self.assertEqual(build.equivalence.BASELINE_ARTIFACT, 'retained-candidate-provenance')
        self.assertEqual(build.equivalence.PROVENANCE_PATHS['base'], 'raw/base-bundle-provenance.json')
        verify = [s for s in steps if '--verify-baseline' in str(s.get('run', ''))]
        self.assertEqual(len(verify), 1)
        self.assertNotIn('--baseline-copy', verify[0]['run'])


if __name__=='__main__':
    unittest.main()
