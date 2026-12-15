"""只建置不安裝的基本包 Setup 建置器：Linux 上的靜態與合約測試。

Linux 無法真跑 Windows 與 Inno Setup，因此這裡只驗證：參數、拒絕非 Windows、輸出目錄保護、
原始碼沒有偽造 CI 設定或安裝呼叫、以假 runner 驗證步驟順序與參數、摘要欄位與失敗行為。
真正的 Setup 編譯與 Windows 執行仍未驗證，見回報。
"""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
sys.path.insert(0, str(ROOT/'src'))
import build_windows_base_setup as builder

SCRIPT = ROOT/'scripts/build_windows_base_setup.py'
VERSION = '0.16.0'
EXPECTED_LABELS = [
    'git-head', 'expect-commit', 'worktree-clean', 'locate-iscc', 'create-venv', 'locked-dependencies', 'local-projects', 'profile-locks', 'native-assets',
    'base-assets', 'stage-reports', 'qt-sources-publish', 'cryptography-publish', 'pyinstaller',
    'test-channel-isolation', 'read-version', 'windows-validation', 'qt-replacement', 'seal-bundle',
    'compile-installer', 'bundle-provenance', 'installer-lifecycle', 'upgrade-lifecycle',
    'recovery-lifecycle',
]


def make_inputs(root):
    """建立最小的原生 OCR 輸入目錄；內容只是佔位，因為子程序都由假 runner 取代。"""
    inputs = root/'inputs'
    (inputs/'candidate').mkdir(parents=True)
    (inputs/'models').mkdir()
    (inputs/'build-evidence.json').write_text('{}', encoding='utf-8')
    return inputs


class FakeRunner:
    """假子程序：記錄 label、argv 與 env；compile-installer 會在 OutputDir 產生固定位元組的 Setup。"""

    def __init__(self, fail_label=None):
        self.fail_label = fail_label
        self.calls = []

    def __call__(self, label, argv, env, log_path):
        self.calls.append(dict(label=label, argv=[str(item) for item in argv], env=dict(env)))
        log_path.write_text(f'fake {label}\n', encoding='utf-8')
        if label == self.fail_label:
            raise subprocess.CalledProcessError(3, argv)
        if label == 'compile-installer':
            out = next(item for item in argv if str(item).startswith('/DOutputDir=')).split('=', 1)[1]
            Path(out).mkdir(parents=True, exist_ok=True)
            (Path(out)/f'MarkItDownBase-Setup-{VERSION}-windows-x64.exe').write_bytes(b'fake setup bytes')

    def labels(self):
        return [call['label'] for call in self.calls]

    def argv(self, label):
        return next(call['argv'] for call in self.calls if call['label'] == label)


class BuildSetupTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.inputs = make_inputs(self.root)
        self.iscc = self.root/'ISCC.exe'
        self.iscc.write_bytes(b'fake compiler')
        self.output = self.root/'out'

    def args(self, *extra, output=None):
        return builder.build_parser().parse_args(
            ['--inputs', str(self.inputs), '--output', str(output or self.output), '--iscc', str(self.iscc), *extra])

    def patched(self, *, rules=None):
        """替換需要真實 bundle 的檔案步驟；它們的真實行為由單獨的測試覆蓋。"""
        rules_path = self.root/'transition-rules.iss'
        stubs = [
            patch.object(builder, 'stage_reports', lambda assets, reports: None),
            patch.object(builder, 'read_version', lambda bundle: VERSION),
            patch.object(builder, 'seal_bundle', lambda bundle, version, reports, work: dict(
                rules=rules_path, catalog_files=7, catalog_sha256='c' * 64)),
            patch.object(builder, 'git_head', lambda: 'a' * 40),
            patch.object(builder, 'git_worktree_clean', lambda: True),
        ]
        for stub in stubs:
            stub.start()
            self.addCleanup(stub.stop)

    # 參數與拒絕條件

    def test_parser_defaults_and_flags(self):
        args = builder.build_parser().parse_args(['--inputs', 'in', '--output', 'out'])
        self.assertIsNone(args.iscc)
        self.assertFalse(args.run_acceptance)
        self.assertEqual(builder.default_iscc().name, 'ISCC.exe')
        self.assertIn('Inno Setup 6', str(builder.default_iscc()))

    def test_only_real_windows_cpython_312_is_accepted(self):
        builder.require_windows_cpython312('win32', (3, 12, 4), 'CPython')
        for platform_name, version, implementation in [
            ('linux', (3, 12, 4), 'CPython'),
            ('win32', (3, 11, 9), 'CPython'),
            ('win32', (3, 13, 0), 'CPython'),
            ('win32', (3, 12, 4), 'PyPy'),
        ]:
            with self.subTest(platform_name=platform_name, version=version, implementation=implementation):
                with self.assertRaises(RuntimeError):
                    builder.require_windows_cpython312(platform_name, version, implementation)

    def test_main_refuses_existing_output_before_anything_else(self):
        self.output.mkdir()
        with self.assertRaises(SystemExit) as caught:
            builder.main(['--inputs', str(self.inputs), '--output', str(self.output), '--iscc', str(self.iscc)],
                         runner=FakeRunner(), environ={})
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_main_refuses_missing_inputs(self):
        with self.assertRaises(SystemExit):
            builder.main(['--inputs', str(self.root/'nope'), '--output', str(self.root/'new')], runner=FakeRunner(), environ={})
        self.assertFalse((self.root/'new').exists())

    def test_main_refuses_non_windows_without_creating_output(self):
        runner = FakeRunner()
        code = builder.main(['--inputs', str(self.inputs), '--output', str(self.output), '--iscc', str(self.iscc)],
                            runner=runner, environ={})
        self.assertEqual(code, 2)
        self.assertFalse(self.output.exists())
        self.assertEqual(runner.calls, [])

    def test_channel_variable_cannot_turn_a_test_build_into_a_formal_setup(self):
        # 即使宿主檢查通過，cpu-test 也必須在建立任何輸出前被拒絕。
        runner = FakeRunner()
        with patch.object(builder, 'require_windows_cpython312', lambda *a: None):
            code = builder.main(['--inputs', str(self.inputs), '--output', str(self.output)],
                                runner=runner, environ={'MARKITDOWN_BASE_CHANNEL': 'cpu-test'})
        self.assertEqual(code, 2)
        self.assertFalse(self.output.exists())
        self.assertEqual(runner.calls, [])

    # 原始碼護欄

    def test_source_has_no_spoofed_ci_and_no_installer_or_uninstaller_calls(self):
        text = SCRIPT.read_text(encoding='utf-8')
        self.assertNotIn('GITHUB_ACTIONS', text)
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertFalse(any('check_windows_base_installer' in alias.name for alias in node.names))
            if isinstance(node, ast.ImportFrom):
                self.assertNotIn('check_windows_base_installer', node.module or '')
        # 只檢查程式字串；模組與函式的說明文字會提到被排除的腳本名稱，不算呼叫。
        docstrings = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body:
                first = node.body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                    docstrings.add(id(first.value))
        for node in ast.walk(tree):
            if id(node) in docstrings:
                continue
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for forbidden in ['check_windows_base_installer', 'unins000', '/VERYSILENT', '--installer',
                                  'GITHUB_ACTIONS', 'GITHUB_SHA', 'RUNNER_OS']:
                    self.assertNotIn(forbidden, node.value)

    def test_no_argv_or_environment_reaches_installer_or_registry(self):
        self.patched()
        runner = FakeRunner()
        builder.main(['--inputs', str(self.inputs), '--output', str(self.output), '--iscc', str(self.iscc)],
                     runner=runner, environ={'PATH': os.environ.get('PATH', '')})
        for call in runner.calls:
            joined = ' '.join(call['argv'])
            for forbidden in ['unins000', 'VERYSILENT', '/SP-', 'reg.exe', 'winreg', 'Start Menu']:
                self.assertNotIn(forbidden, joined)
            self.assertEqual(call['env']['LOCALAPPDATA'], str(self.output/'isolated-local-app-data'))

    # 步驟順序與參數（假 runner）

    def test_step_order_matches_ci_build_without_installation(self):
        self.patched()
        runner = FakeRunner()
        summary = builder.build(self.args(), runner=runner, environ={})
        self.assertTrue(summary['build_complete'])
        self.assertEqual(runner.labels(), [
            'create-venv', 'locked-dependencies', 'local-projects', 'profile-locks', 'native-assets',
            'base-assets', 'pyinstaller', 'test-channel-isolation', 'compile-installer', 'bundle-provenance'])
        self.assertEqual([step['label'] for step in summary['steps']], EXPECTED_LABELS)

    def test_key_command_arguments(self):
        self.patched()
        runner = FakeRunner()
        builder.build(self.args(), runner=runner, environ={})
        self.assertIn('--require-hashes', runner.argv('locked-dependencies'))
        self.assertIn('packaging/profiles/base-windows-build.txt', runner.argv('locked-dependencies'))
        self.assertIn('--no-build-isolation', runner.argv('local-projects'))
        pyinstaller = runner.argv('pyinstaller')
        self.assertEqual(pyinstaller[-1], 'packaging/base.spec')
        self.assertIn('--distpath', pyinstaller)
        self.assertEqual(runner.argv('test-channel-isolation')[runner.argv('test-channel-isolation').index('--channel') + 1], 'none')
        compile_argv = runner.argv('compile-installer')
        self.assertEqual(compile_argv[0], str(self.iscc))
        self.assertIn(f'/DAppVersion={VERSION}', compile_argv)
        self.assertIn('/DTransitionRules=' + str(self.root/'transition-rules.iss'), compile_argv)
        self.assertTrue(any(item.endswith('/DOutputDir=' + str(self.output/'setup')) for item in compile_argv))
        self.assertEqual(compile_argv[-1], str(builder.INSTALLER_SCRIPT))
        self.assertFalse(any(item.startswith('/DPreviousBundle') for item in compile_argv))
        self.assertEqual(runner.argv('create-venv')[0], sys.executable)

    def test_acceptance_is_skipped_by_default_and_recorded_as_skipped(self):
        self.patched()
        summary = builder.build(self.args(), runner=FakeRunner(), environ={})
        step = next(s for s in summary['steps'] if s['label'] == 'windows-validation')
        self.assertEqual(step['status'], 'skipped')
        self.assertIn('--run-acceptance', step['reason'])
        self.assertIsNone(summary['validation_accepted'])

    def test_acceptance_flag_runs_check_windows_base_offline(self):
        self.patched()
        runner = FakeRunner()
        original = runner.__call__

        def with_acceptance(label, argv, env, log_path):
            original(label, argv, env, log_path)
            if label == 'windows-validation':
                target = self.output/'reports/acceptance'
                target.mkdir(parents=True, exist_ok=True)
                (target/'windows-acceptance.json').write_text(json.dumps(dict(accepted=True)), encoding='utf-8')

        summary = builder.build(self.args('--run-acceptance'), runner=with_acceptance, environ={})
        self.assertTrue(summary['validation_accepted'])
        self.assertIn('scripts/check_windows_base.py', runner.argv('windows-validation'))

    def test_ci_only_steps_are_listed_as_skipped_not_passed(self):
        self.patched()
        summary = builder.build(self.args(), runner=FakeRunner(), environ={})
        statuses = {step['label']: step['status'] for step in summary['steps']}
        for label in ['qt-sources-publish', 'cryptography-publish', 'qt-replacement',
                      'installer-lifecycle', 'upgrade-lifecycle', 'recovery-lifecycle']:
            self.assertEqual(statuses[label], 'skipped', label)

    # 摘要與失敗行為

    def test_summary_fields_and_setup_digest(self):
        self.patched()
        summary = builder.build(self.args(), runner=FakeRunner(), environ={})
        report = json.loads((self.output/'reports/build-only-summary.json').read_text(encoding='utf-8'))
        self.assertEqual(report['commit'], 'a' * 40)
        self.assertEqual(report['version'], VERSION)
        self.assertFalse(report['installed'])
        self.assertFalse(report['clean_machine_accepted'])
        self.assertFalse(report['release_ready'])
        self.assertFalse(report['uploaded'])
        self.assertFalse(report['signed'])
        setup = self.output/'setup'/f'MarkItDownBase-Setup-{VERSION}-windows-x64.exe'
        self.assertEqual(report['setup']['bytes'], len(b'fake setup bytes'))
        self.assertEqual(report['setup']['path'], str(setup))
        import hashlib
        self.assertEqual(report['setup']['sha256'], hashlib.sha256(b'fake setup bytes').hexdigest())
        self.assertEqual(report['iscc']['path'], str(self.iscc))
        self.assertEqual(len(report['iscc']['sha256']), 64)
        self.assertEqual(summary, report)

    def test_failure_stops_before_compile_keeps_logs_and_reports_failure(self):
        self.patched()
        runner = FakeRunner(fail_label='pyinstaller')
        summary = builder.build(self.args(), runner=runner, environ={})
        self.assertFalse(summary['build_complete'])
        self.assertIn('CalledProcessError', summary['error'])
        self.assertNotIn('compile-installer', runner.labels())
        self.assertIsNone(summary['setup'])
        failed = next(s for s in summary['steps'] if s['status'] == 'failed')
        self.assertEqual(failed['label'], 'pyinstaller')
        self.assertTrue((self.output/'reports/pyinstaller.log').is_file())
        self.assertTrue((self.output/'reports/build-error.log').is_file())
        self.assertFalse((self.output/'setup').exists())

    def test_expect_commit_mismatch_fails_before_any_build_step(self):
        self.patched()
        runner = FakeRunner()
        summary = builder.build(self.args('--expect-commit', 'b' * 40), runner=runner, environ={})
        self.assertFalse(summary['build_complete'])
        self.assertIn('--expect-commit', summary['error'])
        self.assertEqual(runner.labels(), [])

    def test_dirty_worktree_is_refused_before_any_build_step(self):
        self.patched()
        runner = FakeRunner()

        def dirty():
            raise RuntimeError('工作樹有未提交的修改')

        with patch.object(builder, 'git_worktree_clean', dirty):
            summary = builder.build(self.args(), runner=runner, environ={})
        self.assertFalse(summary['build_complete'])
        failed = next(s for s in summary['steps'] if s['status'] == 'failed')
        self.assertEqual(failed['label'], 'worktree-clean')
        self.assertEqual(runner.labels(), [])

    def test_missing_iscc_fails_before_the_expensive_build(self):
        self.patched()
        runner = FakeRunner()
        self.iscc.unlink()
        summary = builder.build(self.args(), runner=runner, environ={})
        self.assertFalse(summary['build_complete'])
        failed = next(s for s in summary['steps'] if s['status'] == 'failed')
        self.assertEqual(failed['label'], 'locate-iscc')
        self.assertEqual(runner.labels(), [])

    def test_worktree_check_allows_only_this_script_as_untracked(self):
        name = Path(builder.__file__).name

        def fake(lines):
            return lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=lines, stderr='')

        with patch.object(builder.subprocess, 'run', fake('?? scripts/' + name + '\n')):
            self.assertTrue(builder.git_worktree_clean())
        with patch.object(builder.subprocess, 'run', fake('?? scripts/' + name + '\n M src/x.py\n')):
            with self.assertRaises(RuntimeError):
                builder.git_worktree_clean()

    def test_main_returns_nonzero_and_does_not_print_success_on_failure(self):
        self.patched()
        with patch.object(builder, 'require_windows_cpython312', lambda *a: None):
            with patch('builtins.print') as printed:
                code = builder.main(['--inputs', str(self.inputs), '--output', str(self.output),
                                     '--iscc', str(self.iscc)], runner=FakeRunner(fail_label='base-assets'), environ={})
        self.assertEqual(code, 1)
        self.assertFalse(any('建置完成' in str(call.args[0]) for call in printed.call_args_list if call.args))

    def test_main_success_prints_skipped_list_and_no_install_claim(self):
        self.patched()
        with patch.object(builder, 'require_windows_cpython312', lambda *a: None):
            with patch('builtins.print') as printed:
                code = builder.main(['--inputs', str(self.inputs), '--output', str(self.output),
                                     '--iscc', str(self.iscc)], runner=FakeRunner(), environ={})
        self.assertEqual(code, 0)
        text = '\n'.join(str(call.args[0]) for call in printed.call_args_list if call.args)
        self.assertIn('未安裝', text)
        self.assertIn('qt-replacement', text)

    # 真實（不替換）的小型步驟

    def test_stage_reports_copies_json_and_rejects_oversized_qt_report(self):
        assets = self.root/'assets'
        (assets/'licenses').mkdir(parents=True)
        (assets/'licenses'/builder.QT_SOURCES).write_text('{"ok": 1}', encoding='utf-8')
        (assets/builder.CRYPTO_REPORT).parent.mkdir(parents=True, exist_ok=True)
        (assets/builder.CRYPTO_REPORT).write_text('{"ok": 2}', encoding='utf-8')
        reports = self.root/'reports'
        reports.mkdir()
        builder.stage_reports(assets, reports)
        self.assertEqual((reports/'qt-release-sources.json').read_text(encoding='utf-8'), '{"ok": 1}')
        self.assertEqual((reports/'cryptography-openssl.json').read_text(encoding='utf-8'), '{"ok": 2}')
        (assets/'licenses'/builder.QT_SOURCES).write_text('x' * (builder.MAX_QT_REPORT_BYTES + 1), encoding='utf-8')
        with self.assertRaises(ValueError):
            builder.stage_reports(assets, reports)

    def test_seal_bundle_writes_catalog_copy_and_rules_for_a_fixture_bundle(self):
        bundle = self.root/'bundle'
        profile = bundle/'_internal/desktop_app/data/build-profile.json'
        profile.parent.mkdir(parents=True)
        profile.write_text(json.dumps(dict(id='base', platform='windows', source_version=VERSION,
                                           native_ocr_integrated=True)), encoding='utf-8')
        (bundle/'MarkItDownBase.exe').write_bytes(b'synthetic executable, never run')
        (bundle/'_internal/eng.traineddata').write_bytes(b'synthetic model')
        reports = self.root/'reports'
        reports.mkdir()
        result = builder.seal_bundle(bundle, VERSION, reports, self.root/'installer-work')
        self.assertTrue((bundle/builder.CATALOG).is_file())
        self.assertEqual((reports/builder.CATALOG).read_bytes(), (bundle/builder.CATALOG).read_bytes())
        self.assertEqual(result['catalog_files'], 3)
        rules = (self.root/'installer-work/transition-rules.iss').read_text(encoding='utf-8-sig')
        self.assertIn('TargetCatalogHash', rules)
        # 本建置沒有前版，規則中的前版版本必須為空字串。
        self.assertIn("PreviousVersion = '';", rules)


if __name__ == '__main__':
    unittest.main()
