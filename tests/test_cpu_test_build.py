"""B3-12a：CPU 測試包計畫與拒絕路徑的測試。

只用 Linux 合成 fixture；redistribution_gates.assess 以假函式取代，只測試比對邏輯，
不代表真實義務已關閉。真實 base／cpu 審閱目前仍是舊 B1b 候選 b17d51…，會被直接拒絕。
"""
import ast
import glob
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import base_test_build  # noqa: E402
import cpu_test_build as build  # noqa: E402

SCRIPT = ROOT/'scripts/cpu_test_build.py'
CANDIDATE = '1'*40
CONTROL = '2'*40
OTHER = '3'*40
FLAG_NAMES = build.FLAG_ORDER
FORBIDDEN = ('windows-build.yml', 'gh workflow run', 'workflow_call', 'createWorkflowDispatch')


def fake_assess(report, registry, *, root=None):
    """假的 assess：依 profile 回傳預期向量，只用來測比對，不代表真實門檻判定。"""
    profile = report['profile']
    flags = dict(zip(FLAG_NAMES, build.EXPECTED_FLAGS[profile]))
    return dict(profile=profile, source_commit=report['selection']['source_commit'], **flags)


class CpuTestBuildTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patcher = mock.patch.object(build.gates, 'assess', side_effect=fake_assess)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.serial = 0

    def fixture(self, candidate=CANDIDATE):
        """建立審閱目錄與合成登記表；回傳 make_plan 的參數，各測試可再覆寫單一欄位。"""
        self.serial += 1
        base = self.root/str(self.serial)
        review_dir = base/'reviews'
        review_dir.mkdir(parents=True)
        shas = {}
        for profile, name in build.REVIEW_FILES.items():
            report = dict(check='candidate-source-review', schema_version=1, accepted=True, profile=profile,
                          selection=dict(source_commit=candidate))
            path = review_dir/name
            path.write_text(json.dumps(report, ensure_ascii=False), encoding='utf-8')
            shas[profile] = build.digest(path)
        registry = base/'obligations.json'
        registry.write_text('{}', encoding='utf-8')
        return dict(ref=build.MAIN_REF, event=build.EVENT, run_attempt=build.RUN_ATTEMPT, github_sha=CONTROL,
                    candidate=candidate, control=CONTROL, review_dir=review_dir, review_sha256=shas,
                    root=base, registry_path=registry)

    def plan(self, args, **overrides):
        args = dict(args, **overrides)
        return build.make_plan(**args)

    def test_switch_is_a_literal_false_and_never_read_from_the_environment(self):
        """以 AST 讀原始碼：常數只被賦值一次且為字面值 False；模組內沒有以字串名稱讀取它的地方。"""
        tree = ast.parse(SCRIPT.read_text(encoding='utf-8'))
        name = 'CPU_PUBLIC_UPLOAD_ENABLED'
        assigns = [node for node in tree.body if isinstance(node, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)]
        self.assertEqual(len(assigns), 1)
        self.assertIsInstance(assigns[0].value, ast.Constant)
        self.assertIs(assigns[0].value.value, False)
        stores = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Store)]
        self.assertEqual(len(stores), 1)
        literals = [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value == name]
        self.assertEqual(literals, [])
        self.assertIs(build.CPU_PUBLIC_UPLOAD_ENABLED, False)
        # 舊 B1b 開關在 B3 期間仍維持關閉，不能因為 CPU 流程而被打開。
        self.assertIs(base_test_build.PUBLIC_UPLOAD_ENABLED, False)

    def test_environment_and_inputs_cannot_enable_publish(self):
        """環境變數與 workflow 輸入都不被讀取；即使設定了同名變數，報告仍是 publish_allowed=false。"""
        args = self.fixture()
        out = self.root/'report.json'
        environ = {'GITHUB_REF': build.MAIN_REF, 'GITHUB_EVENT_NAME': build.EVENT, 'GITHUB_RUN_ATTEMPT': '1',
                   'GITHUB_SHA': CONTROL, 'CPU_PUBLIC_UPLOAD_ENABLED': 'true', 'PUBLISH': 'true',
                   'PUBLIC_UPLOAD_ENABLED': 'true'}
        argv = ['--review-dir', str(args['review_dir']), '--base-review-sha', args['review_sha256']['base'],
                '--cpu-review-sha', args['review_sha256']['cpu'], '--candidate', CANDIDATE,
                '--control', CONTROL, '--report', str(out)]
        self.assertEqual(build.main(argv, environ), 0)
        report = json.loads(out.read_text(encoding='utf-8'))
        self.assertIs(report['publish_allowed'], False)
        self.assertIs(report['public_upload_enabled'], False)

    def test_enabled_switch_is_refused_without_a_matching_authorization_record(self):
        """模擬開關為 True：缺授權紀錄、或紀錄綁錯 X／S 都拒絕；只有紀錄完整相符時才回報可公開。"""
        args = self.fixture()
        auth = self.root/'auth.json'
        with mock.patch.object(build, 'CPU_PUBLIC_UPLOAD_ENABLED', True):
            with self.assertRaisesRegex(ValueError, 'no valid authorization'):
                self.plan(args, authorization_path=auth)
            record = dict(check='cpu-test-upload-authorization', schema_version=1, candidate=OTHER,
                          control=CONTROL, decision_source='docs/history/status/2026-12-07-example.md')
            auth.write_text(json.dumps(record), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'no valid authorization'):
                self.plan(args, authorization_path=auth)
            record['candidate'] = CANDIDATE
            auth.write_text(json.dumps(record), encoding='utf-8')
            self.assertIs(self.plan(args, authorization_path=auth)['publish_allowed'], True)
        self.assertIs(self.plan(args, authorization_path=auth)['publish_allowed'], False)

    def test_authorization_record_must_match_every_field(self):
        """授權紀錄的每個欄位都鎖定：控制端 S、check、schema_version、多餘或缺少欄位、空的 decision_source 都拒絕。"""
        args = self.fixture()
        auth = self.root/'auth.json'
        good = dict(check='cpu-test-upload-authorization', schema_version=1, candidate=CANDIDATE,
                    control=CONTROL, decision_source='docs/history/status/2026-12-07-example.md')
        extra = dict(good, note='extra')
        missing = {k: v for k, v in good.items() if k != 'decision_source'}
        bad = {'control': dict(good, control=OTHER), 'check': dict(good, check='other'),
               'schema_version': dict(good, schema_version=2), 'extra-field': extra, 'missing-field': missing,
               'empty-source': dict(good, decision_source='')}
        with mock.patch.object(build, 'CPU_PUBLIC_UPLOAD_ENABLED', True):
            for name, record in bad.items():
                with self.subTest(case=name):
                    auth.write_text(json.dumps(record), encoding='utf-8')
                    with self.assertRaisesRegex(ValueError, 'no valid authorization'):
                        self.plan(args, authorization_path=auth)
            auth.write_text(json.dumps(good), encoding='utf-8')
            self.assertIs(self.plan(args, authorization_path=auth)['publish_allowed'], True)

    def test_forbidden_dispatch_and_reuse_tokens_absent_from_script_and_cpu_workflows(self):
        """新腳本與 CPU workflow 不得出現觸發舊發行、其他 workflow 或建立 dispatch 的字樣。"""
        paths = [SCRIPT] + [Path(p) for p in glob.glob(str(ROOT/'.github/workflows/*cpu*.yml'))]
        self.assertGreaterEqual(len(paths), 3)
        for path in paths:
            text = path.read_text(encoding='utf-8')
            for token in FORBIDDEN:
                with self.subTest(file=path.name, token=token):
                    self.assertNotIn(token, text)

    def test_matching_fixture_produces_report_with_publish_disallowed(self):
        """符合規格的合成輸入通過，四旗標依固定順序記錄，publish_allowed 為 False。"""
        plan = self.plan(self.fixture())
        self.assertEqual(plan['check'], 'cpu-test-build-plan')
        self.assertEqual(plan['candidate_source'], CANDIDATE)
        self.assertEqual(plan['control_source'], CONTROL)
        self.assertIs(plan['publish_allowed'], False)
        for profile in build.PROFILES:
            flags = plan['profiles'][profile]['flags']
            self.assertEqual(list(flags), list(FLAG_NAMES))
            self.assertEqual(tuple(flags.values()), build.EXPECTED_FLAGS[profile])
            self.assertTrue(all(type(v) is bool for v in flags.values()))

    def test_trigger_refusals(self):
        """非受保護 main、非手動事件或重跑一律拒絕，且在讀審閱檔之前就停止。"""
        args = self.fixture()
        cases = [dict(ref='refs/heads/claude/x'), dict(ref='refs/tags/main'), dict(ref='refs/pull/1/merge'),
                 dict(ref=''), dict(event='push'), dict(event='pull_request'), dict(event=''),
                 dict(run_attempt='2'), dict(run_attempt=''), dict(run_attempt='01')]
        for change in cases:
            with self.subTest(change=change):
                with mock.patch.object(build, 'read_review', side_effect=AssertionError('must stop first')):
                    with self.assertRaises(ValueError):
                        self.plan(args, **change)

    def test_candidate_and_control_refusals(self):
        """X 與 S 必須是完整 SHA；審閱的來源須等於 X；S 須等於本次 workflow 的 GITHUB_SHA。"""
        args = self.fixture()
        with self.assertRaisesRegex(ValueError, 'Review source differs'):
            self.plan(args, candidate=OTHER)
        with self.assertRaisesRegex(ValueError, 'Control commit differs'):
            self.plan(args, github_sha=OTHER)
        for bad in ('ABC', '1'*39, 'G'*40, '1'*41, ''):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'Invalid candidate'):
                self.plan(args, candidate=bad)

    def test_legacy_b1b_baseline_is_refused_even_with_matching_files(self):
        """舊 B1b 基準 b17d51… 即使審閱檔與登記表都相符，也不能作為 CPU 候選。"""
        legacy = build.LEGACY_B1B_CANDIDATE
        args = self.fixture(candidate=legacy)
        with self.assertRaisesRegex(ValueError, 'Legacy B1b baseline'):
            self.plan(args)

    def test_review_file_set_refuses_missing_or_extra_files(self):
        """審閱目錄少檔或多檔都拒絕；缺原件不會被當成通過。"""
        with self.subTest(case='missing'):
            args = self.fixture()
            (args['review_dir']/build.REVIEW_FILES['cpu']).unlink()
            with self.assertRaisesRegex(ValueError, 'Missing review file'):
                self.plan(args)
        with self.subTest(case='extra'):
            args = self.fixture()
            (args['review_dir']/'extra.json').write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Unexpected review file'):
                self.plan(args)

    def test_review_sha_mismatch_is_refused_before_parsing(self):
        """審閱檔 SHA-256 與預期不符時拒絕，而且不繼續解析或評估。"""
        args = self.fixture()
        shas = dict(args['review_sha256'], cpu='0'*64)
        with mock.patch.object(build, 'assess_profile', side_effect=AssertionError('must not assess')):
            with self.assertRaisesRegex(ValueError, 'SHA-256 differs for cpu'):
                self.plan(args, review_sha256=shas)

    def test_review_profile_mismatch_is_refused(self):
        """base 檔案內容宣告為 cpu（SHA 仍相符）時拒絕，避免錯 profile 混入。"""
        args = self.fixture()
        path = args['review_dir']/build.REVIEW_FILES['base']
        path.write_text(json.dumps(dict(profile='cpu', selection=dict(source_commit=CANDIDATE))), encoding='utf-8')
        shas = dict(args['review_sha256'], base=build.digest(path))
        with self.assertRaisesRegex(ValueError, 'Review profile differs'):
            self.plan(args, review_sha256=shas)

    def test_flag_vector_mismatch_is_refused(self):
        """任一旗標與預期向量不同即拒絕；這裡改 cpu 的 release_ready 為 True。"""
        def drifted(report, registry, *, root=None):
            result = fake_assess(report, registry, root=root)
            if report['profile'] == 'cpu':
                result['release_ready'] = True
            return result
        args = self.fixture()
        with mock.patch.object(build.gates, 'assess', side_effect=drifted):
            with self.assertRaisesRegex(ValueError, 'Gate flags differ from the expected vector: cpu'):
                self.plan(args)

    def test_flag_type_must_be_boolean(self):
        """旗標若是 1、0、字串或 None 都拒絕，即使數值看起來等同布林值。"""
        for bad in (1, 0, 'False', None):
            def typed(report, registry, *, root=None, bad=bad):
                result = fake_assess(report, registry, root=root)
                result['runtime_sbom_complete'] = bad
                return result
            with self.subTest(value=repr(bad)), mock.patch.object(build.gates, 'assess', side_effect=typed):
                with self.assertRaisesRegex(ValueError, 'not a boolean'):
                    self.plan(self.fixture())

    def test_real_legacy_review_directory_is_refused(self):
        """真實 repo 的 A13b 審閱目錄（候選 b17d51…）在 B3 下被拒絕，不需要任何 fixture。"""
        with mock.patch.object(build.gates, 'assess', side_effect=AssertionError('must stop before assessment')):
            with self.assertRaisesRegex(ValueError, 'Legacy B1b baseline'):
                build.make_plan(ref=build.MAIN_REF, event=build.EVENT, run_attempt='1', github_sha=CONTROL,
                                candidate=build.LEGACY_B1B_CANDIDATE, control=CONTROL,
                                review_dir=ROOT/'docs/development-records/runs/a13b-fixed-review-2026-11-18',
                                review_sha256=dict(base='0'*64, cpu='0'*64))

    def test_cli_refuses_non_main_and_writes_no_report(self):
        """命令列在非 main 時回傳非零並且不產生報告檔。"""
        args = self.fixture()
        out = self.root/'refused.json'
        argv = ['--review-dir', str(args['review_dir']), '--base-review-sha', args['review_sha256']['base'],
                '--cpu-review-sha', args['review_sha256']['cpu'], '--candidate', CANDIDATE,
                '--control', CONTROL, '--report', str(out)]
        environ = {'GITHUB_REF': 'refs/heads/claude/x', 'GITHUB_EVENT_NAME': build.EVENT,
                   'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_SHA': CONTROL}
        self.assertEqual(build.main(argv, environ), 1)
        self.assertFalse(out.exists())

    def test_cli_success_writes_new_report_once_and_rejects_publish_flag(self):
        """成功時只寫一次新報告；已存在則拒絕覆寫；未知的 --publish 參數由 argparse 直接以非零結束。"""
        args = self.fixture()
        out = self.root/'plan.json'
        argv = ['--review-dir', str(args['review_dir']), '--base-review-sha', args['review_sha256']['base'],
                '--cpu-review-sha', args['review_sha256']['cpu'], '--candidate', CANDIDATE,
                '--control', CONTROL, '--report', str(out)]
        environ = {'GITHUB_REF': build.MAIN_REF, 'GITHUB_EVENT_NAME': build.EVENT,
                   'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_SHA': CONTROL}
        self.assertEqual(build.main(argv, environ), 0)
        self.assertEqual(build.main(argv, environ), 1)
        self.assertIs(json.loads(out.read_text(encoding='utf-8'))['publish_allowed'], False)
        result = subprocess.run([sys.executable, str(SCRIPT), *argv, '--publish', 'true'],
                                capture_output=True, text=True, env={**os.environ, 'GITHUB_REF': build.MAIN_REF})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('--publish', result.stderr)


def vector_assess(vectors, blocked=None):
    """回傳假的 assess：依 vectors 給每個 profile 的四旗標，blocked 給各 profile 的阻擋條目。只用來測觀測報告的結構。"""
    def assess(report, registry, *, root=None):
        profile = report['profile']
        flags = dict(zip(FLAG_NAMES, vectors[profile]))
        return dict(profile=profile, source_commit=report['selection']['source_commit'],
                    blocked_by_gate=(blocked or {}).get(profile, {}), **flags)
    return assess


# 目前真實 gates 的預期情況（合成）：B3-11d 後 cpu 為 (F,T,T,F)，再散布已無阻擋；runtime_sbom_complete 與 release_ready 仍擋住。
CURRENT_CPU_VECTOR = (False, True, True, False)
CURRENT_BLOCKS = {'cpu': {'runtime_sbom_complete': ['cpu-cpython', 'cpu-wheels'],
                          'release_ready': ['cpu-clean-machine-manual']}}
# B3-11 之前的 cpu 向量（再散布仍被 cpu-redistribution-decision 擋住），用來證明向量不符時 observe 不會放行。
PRE_B311D_CPU_VECTOR = (False, True, False, False)
PRE_B311D_BLOCKS = {'cpu': {'redistribution_approved': ['cpu-redistribution-decision']}}


class CpuObserveTests(unittest.TestCase):
    """B3-12f3：observe() 只報告實際向量與阻擋條目，不改預期、不放行、永不輸出 publish_allowed 為 True。"""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.review_dir = self.root/'reviews'
        self.review_dir.mkdir()
        self.shas = {}
        for profile, name in build.REVIEW_FILES.items():
            path = self.review_dir/name
            report = dict(check='candidate-source-review', schema_version=1, accepted=True, profile=profile,
                          selection=dict(source_commit=CANDIDATE))
            path.write_text(json.dumps(report, ensure_ascii=False), encoding='utf-8')
            self.shas[profile] = build.digest(path)
        self.registry = self.root/'obligations.json'
        self.registry.write_text('{}', encoding='utf-8')

    def observe(self, assess, **overrides):
        args = dict(candidate=CANDIDATE, control=CONTROL, review_dir=self.review_dir, review_sha256=self.shas,
                    root=self.root, registry_path=self.registry)
        args.update(overrides)
        with mock.patch.object(build.gates, 'assess', side_effect=assess):
            return build.observe(**args)

    def test_current_cpu_vector_is_eligible_but_still_never_publish(self):
        """B3-11d：cpu 實際向量 (F,T,T,F) 與 EXPECTED_FLAGS 吻合，observe 報告 eligible，但 publish_allowed 恆為 False。"""
        vectors = {'base': build.EXPECTED_FLAGS['base'], 'cpu': CURRENT_CPU_VECTOR}
        report = self.observe(vector_assess(vectors, CURRENT_BLOCKS))
        cpu = report['profiles']['cpu']
        self.assertEqual(cpu['actual_vector'], list(CURRENT_CPU_VECTOR))
        self.assertEqual(cpu['expected_vector'], list(build.EXPECTED_FLAGS['cpu']))
        self.assertIs(cpu['eligible'], True)
        self.assertEqual(cpu['blocked_by_gate']['runtime_sbom_complete'], ['cpu-cpython', 'cpu-wheels'])
        self.assertIs(report['profiles']['base']['eligible'], True)
        self.assertIs(report['eligible'], True)
        self.assertIs(report['publish_allowed'], False)

    def test_pre_b311d_cpu_vector_is_not_eligible_with_redistribution_block(self):
        """B3-11 之前的 (F,T,F,F) 與預期不符，observe 必須報告 not eligible 並列出再散布阻擋條目。"""
        vectors = {'base': build.EXPECTED_FLAGS['base'], 'cpu': PRE_B311D_CPU_VECTOR}
        report = self.observe(vector_assess(vectors, PRE_B311D_BLOCKS))
        cpu = report['profiles']['cpu']
        self.assertEqual(cpu['actual_vector'], list(PRE_B311D_CPU_VECTOR))
        self.assertIs(cpu['eligible'], False)
        self.assertIn('cpu-redistribution-decision', cpu['blocked_by_gate']['redistribution_approved'])
        self.assertIs(report['eligible'], False)
        self.assertIs(report['publish_allowed'], False)

    def test_matching_vectors_are_eligible_but_still_never_publish(self):
        vectors = {profile: build.EXPECTED_FLAGS[profile] for profile in build.PROFILES}
        report = self.observe(vector_assess(vectors))
        self.assertIs(report['eligible'], True)
        self.assertIs(report['publish_allowed'], False)

    def test_publish_flag_true_in_source_does_not_change_observation(self):
        vectors = {profile: build.EXPECTED_FLAGS[profile] for profile in build.PROFILES}
        with mock.patch.object(build, 'CPU_PUBLIC_UPLOAD_ENABLED', True):
            report = self.observe(vector_assess(vectors))
        self.assertIs(report['publish_allowed'], False)

    def test_non_boolean_flag_is_recorded_as_null_and_not_eligible(self):
        vectors = {'base': build.EXPECTED_FLAGS['base'], 'cpu': ('no', True, True, False)}
        report = self.observe(vector_assess(vectors))
        self.assertIsNone(report['profiles']['cpu']['actual_vector'][0])
        self.assertIs(report['profiles']['cpu']['eligible'], False)

    def test_observe_accepts_readme_and_manifest_beside_the_review_files(self):
        """12f4b：b3-9-x-review 目錄實際含 README.md 與 manifest.json；observe 必須接受它們，不再因此整個拒絕。"""
        (self.review_dir/'README.md').write_text('說明', encoding='utf-8')
        (self.review_dir/'manifest.json').write_text('{}', encoding='utf-8')
        vectors = {profile: build.EXPECTED_FLAGS[profile] for profile in build.PROFILES}
        report = self.observe(vector_assess(vectors))
        self.assertTrue(report['eligible'])
        self.assertIs(report['publish_allowed'], False)

    def test_observe_still_refuses_other_unexpected_files_and_links(self):
        """允許清單只放行兩個說明檔；其他額外檔案仍拒絕，連結形式的說明檔也拒絕。"""
        vectors = {profile: build.EXPECTED_FLAGS[profile] for profile in build.PROFILES}
        (self.review_dir/'extra.json').write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Unexpected review file: extra.json'):
            self.observe(vector_assess(vectors))
        (self.review_dir/'extra.json').unlink()
        (self.review_dir/'README.md').write_text('說明', encoding='utf-8')
        target = self.root/'elsewhere.md'
        target.write_text('x', encoding='utf-8')
        (self.review_dir/'README.md').unlink()
        (self.review_dir/'README.md').symlink_to(target)
        with self.assertRaisesRegex(ValueError, 'not a regular file: README.md'):
            self.observe(vector_assess(vectors))

    def test_make_plan_keeps_the_strict_review_directory_rule(self):
        """make_plan 不接受 README.md／manifest.json；只有 observe 放寬這兩個說明檔。"""
        with self.assertRaisesRegex(ValueError, 'Unexpected review file: README.md'):
            build.check_review_dir(self.review_dir_with(README='x'))

    def test_real_review_directory_passes_the_observe_directory_rule(self):
        """回歸：repo 內 f7a-y-review 目錄（候選 Y 的審閱目錄，12f4 實跑的輸入）必須通過 observe 的目錄檢查。"""
        real = ROOT/'docs/development-records/runs/f7a-y-review-2026-12-21'
        build.check_review_dir(real, build.OBSERVE_EXTRA_REVIEW_FILES)
        with self.assertRaisesRegex(ValueError, 'Unexpected review file: README.md, manifest.json'):
            build.check_review_dir(real)

    def review_dir_with(self, **extra):
        """建立含兩份審閱與指定額外檔案的目錄（只給目錄檢查用）。"""
        directory = self.root/'listing'
        directory.mkdir(exist_ok=True)
        for name in list(build.REVIEW_FILES.values()) + [key + '.md' for key in extra]:
            (directory/name).write_text('x', encoding='utf-8')
        return directory

    def test_identity_or_review_hash_problems_still_refuse(self):
        vectors = {profile: build.EXPECTED_FLAGS[profile] for profile in build.PROFILES}
        with self.assertRaises(ValueError):
            self.observe(vector_assess(vectors), review_sha256=dict(self.shas, cpu='0'*64))
        with self.assertRaises(ValueError):
            self.observe(vector_assess(vectors), candidate='9'*40)
        with self.assertRaises(ValueError):
            self.observe(vector_assess(vectors), control='xyz')

    def test_expected_flags_literal_and_publish_allowed_literal_in_observe_source(self):
        """以 AST 讀取：EXPECTED_FLAGS 的 base 為 (F,T,T,T)、cpu 仍為 (F,T,T,F)；observe 內 publish_allowed 只能是字面值 False。"""
        tree = ast.parse(SCRIPT.read_text(encoding='utf-8'))
        assigns = [n for n in tree.body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'EXPECTED_FLAGS' for t in n.targets)]
        self.assertEqual(len(assigns), 1)
        expected = ast.literal_eval(assigns[0].value)
        self.assertEqual(expected['base'], (False, True, True, True))
        self.assertEqual(expected['cpu'], (False, True, True, False))
        observe_fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'observe')
        keywords = [n for n in ast.walk(observe_fn) if isinstance(n, ast.keyword) and n.arg == 'publish_allowed']
        self.assertEqual(len(keywords), 1)
        self.assertIsInstance(keywords[0].value, ast.Constant)
        self.assertIs(keywords[0].value.value, False)


if __name__ == '__main__':
    unittest.main()
