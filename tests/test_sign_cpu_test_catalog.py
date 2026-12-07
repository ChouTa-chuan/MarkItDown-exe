"""B3-7b2 驗收：CPU 測試通道的簽署腳本、範本與建置紀錄檢查。

所有私鑰都在測試內隨機產生，不寫入 repo；成功簽署時以 patch 把「已審閱公鑰」換成臨時公鑰，
內建真實政策則用來證明他鑰簽出的目錄會被拒。腳本以檔案路徑載入，並以子程序 `python -I` 執行，
確認它不依賴工作樹模組。
"""
import ast
from dataclasses import fields, replace
from datetime import datetime, timezone
import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from desktop_app.component_workers import protocol
from desktop_app.components import test_channel
from desktop_app.components.catalog import CatalogError, CatalogVerifier, canonical_json as app_canonical_json
from desktop_app.components.contracts import ComponentSpec

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT/'scripts'/'sign_cpu_test_catalog.py'
CHANNEL_DIR = ROOT/'packaging'/'cpu-test-channel'
TEMPLATE = CHANNEL_DIR/'component-template.json'
PUBLISHED = CHANNEL_DIR/'published-revisions.json'
REQUIREMENTS = CHANNEL_DIR/'signing-requirements.txt'
LINUX_LOCK = ROOT/'packaging'/'requirements-linux.txt'

_spec = importlib.util.spec_from_file_location('sign_cpu_test_catalog', SCRIPT)
signer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(signer)

NOW = datetime(2026, 12, 4, 1, 0, 0, tzinfo=timezone.utc)
COMMIT = 'a' * 40
SECRET_ENV = signer.SECRET_ENV
MEMBERS = {
    'NOTICE.txt': 'Development notice 中文授權說明。\n'.encode('utf-8'),
    'worker/onnx_worker.exe': b'MZ\x90\x00 fake worker bytes',
    'models/rec.onnx': bytes(range(256)) * 4,
}


def make_key():
    return Ed25519PrivateKey.generate()


def pem_of(key):
    return key.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption())


def public_line(key):
    return key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode('ascii')


def secret_of(pem):
    return base64.b64encode(pem).decode('ascii')


def environment(secret, *, run_id='7', attempt='1', commit=COMMIT, **extra):
    """模擬 GitHub Actions 的環境。GITHUB_RUN_NUMBER 刻意設為 1，證明腳本完全不讀它。"""
    env = {SECRET_ENV: secret, 'GITHUB_RUN_ID': run_id, 'GITHUB_RUN_ATTEMPT': attempt,
           'GITHUB_SHA': commit, 'GITHUB_REF': 'refs/heads/main', 'GITHUB_EVENT_NAME': 'workflow_dispatch',
           'GITHUB_RUN_NUMBER': '1'}
    env.update(extra)
    return env


def write_zip(path, members):
    with zipfile.ZipFile(path, 'x', compression=zipfile.ZIP_DEFLATED) as target:
        for name, data in sorted(members.items()):
            target.writestr(name, data)
    return path.read_bytes()


def records_from_zip(zip_path, members, *, run_id='7', attempt='1', commit=COMMIT, template_sha=None):
    """建置紀錄由 packager 的描述產生；獨立驗證紀錄則重新開 ZIP 讀取成員。兩者在測試中應該一致。"""
    template_sha = template_sha or signer.REVIEWED_TEMPLATE_SHA256
    zip_bytes = zip_path.read_bytes()
    package = dict(file_name='onnx-cpu-ocr-development.zip', sha256=hashlib.sha256(zip_bytes).hexdigest(),
                   bytes=len(zip_bytes))
    built_files = [dict(path=name, size=len(data), sha256=hashlib.sha256(data).hexdigest())
                   for name, data in sorted(members.items())]
    with zipfile.ZipFile(zip_path) as source:
        read_files = [dict(path=info.filename, size=info.file_size,
                           sha256=hashlib.sha256(source.read(info.filename)).hexdigest())
                      for info in sorted(source.infolist(), key=lambda item: item.filename)]
    common = dict(schema_version=1, run_id=run_id, run_attempt=attempt, commit=commit,
                  template_sha256=template_sha, component_id='onnx-cpu-ocr', version='1.0.1',
                  platform='windows', architecture='x86_64', package=package)
    build = dict(common, record='build', producer='build_and_verify', files=built_files)
    verify = dict(common, record='verify', producer='verify_zip_independent', files=read_files)
    return build, verify


class SignerCase(unittest.TestCase):
    """每個案例使用獨立的暫存目錄、臨時金鑰與紀錄，避免版次或檔案狀態互相影響。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.key = make_key()
        self.pem = pem_of(self.key)
        self.zip_path = self.dir/'package.zip'
        zip_bytes = write_zip(self.zip_path, MEMBERS)
        self.build, self.verify = records_from_zip(self.zip_path, MEMBERS)
        self.assertEqual(len(zip_bytes), self.build['package']['bytes'])
        self.published = self.write_published(0)
        self.output = self.dir/'cpu-test-catalog.json'

    def tearDown(self):
        self._tmp.cleanup()

    def write_json(self, name, value):
        path = self.dir/name
        path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2), encoding='utf-8')
        return path

    def write_published(self, highest, catalog_id=signer.CATALOG_ID):
        return self.write_json('published.json', {'schema_version': 1,
                                                  'catalogs': {catalog_id: {'highest_published_revision': highest}}})

    def run_main(self, env=None, *, template=TEMPLATE, build=None, verify=None, published=None,
                 output=None, now=NOW, patch_public=True):
        """呼叫腳本的 main，回傳 (退出碼, stdout, stderr)。patch_public 會把已審閱公鑰換成本次臨時金鑰。"""
        build_path = self.write_json('build-record.json', build if build is not None else self.build)
        verify_path = self.write_json('verify-record.json', verify if verify is not None else self.verify)
        argv = ['--template', str(template), '--build-record', str(build_path), '--verify-record', str(verify_path),
                '--published-revisions', str(published or self.published),
                '--output', str(output or self.output)]
        environ = env if env is not None else environment(secret_of(self.pem))
        out, err = io.StringIO(), io.StringIO()
        public = patch.object(signer, 'PUBLIC_KEY_OPENSSH', public_line(self.key)) if patch_public else contextlib.nullcontext()
        with public, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = signer.main(argv, environ=environ, now=now)
        return code, out.getvalue(), err.getvalue()

    def assertRejected(self, result, fragment=None, output_exists=False):
        code, out, err = result
        self.assertEqual(code, 1, msg=f'應被拒絕，實際 stdout={out!r} stderr={err!r}')
        if output_exists:
            self.assertTrue(self.output.exists(), '既有輸出檔必須保留')
        else:
            self.assertFalse(self.output.exists(), '被拒絕時不得留下目錄檔')
        if fragment:
            self.assertIn(fragment, err)

    def assertAccepted(self, result):
        code, out, err = result
        self.assertEqual(code, 0, msg=f'應被接受，stderr={err!r}')
        self.assertTrue(self.output.exists())
        return json.loads(out)

    def mutate_record(self, name, mutate):
        record = json.loads(json.dumps(self.build if name == 'build' else self.verify))
        mutate(record)
        return record

    def leak_fragments(self):
        """私鑰相關的可辨識片段：整份 Base64、PEM 本文中段一行，以及 Base64 的中段。"""
        secret = secret_of(self.pem)
        body_line = self.pem.decode('ascii').splitlines()[2]
        mid = len(secret) // 2
        return [secret, secret[mid:mid + 40], body_line, body_line[5:35]]


class CanonicalAndConstantTests(unittest.TestCase):
    def test_canonical_json_matches_application_bytes_including_chinese(self):
        sample = {'显示': '繁體中文 ✓', 'b': [1, None, True, {'z': 'ü', 'a': '測試'}], 'a': 0, 'nested': {'k': 'v'}}
        self.assertEqual(signer.canonical_json(sample), app_canonical_json(sample))
        self.assertIn('測試'.encode('utf-8'), signer.canonical_json(sample))

    def test_canonical_json_matches_real_component_descriptor(self):
        template = json.loads(TEMPLATE.read_text(encoding='utf-8'))
        spec = ComponentSpec.from_dict(dict(template, package_sha256='f' * 64, download_bytes=9, unpacked_bytes=9,
                                            files=[dict(path='NOTICE.txt', sha256='0' * 64, size=9)]))
        self.assertEqual(signer.canonical_json(spec.to_dict()), app_canonical_json(spec.to_dict()))

    def test_constants_match_application_policy_and_protocol(self):
        self.assertEqual(signer.CATALOG_ID, test_channel.CATALOG_ID)
        self.assertEqual(signer.KEY_ID, test_channel.KEY_ID)
        self.assertEqual(signer.POLICY_VERSION, test_channel.POLICY_VERSION)
        self.assertEqual(signer.MINIMUM_REVISION, test_channel.MINIMUM_REVISION)
        self.assertEqual(signer.PUBLIC_KEY_OPENSSH, test_channel.PUBLIC_KEY_OPENSSH)
        self.assertEqual(signer.reviewed_public_keys(), {test_channel.KEY_ID: test_channel.PUBLIC_KEY_OPENSSH})
        self.assertEqual(signer.MAX_VALIDITY.total_seconds(), test_channel.MAX_VALIDITY_SECONDS)
        self.assertEqual(signer.COMPONENT_ID, protocol.COMPONENT_ID)
        self.assertEqual(signer.COMPONENT_VERSION, protocol.COMPONENT_VERSION)

    def test_reviewed_template_pin_matches_repository_file(self):
        digest = hashlib.sha256(TEMPLATE.read_bytes()).hexdigest()
        self.assertEqual(signer.REVIEWED_TEMPLATE_SHA256, digest)

    def test_template_keys_are_exactly_component_spec_fields(self):
        self.assertEqual(signer.TEMPLATE_KEYS, frozenset(field.name for field in fields(ComponentSpec)))

    def test_template_fixed_values_are_accepted_by_component_spec(self):
        template = json.loads(TEMPLATE.read_text(encoding='utf-8'))
        spec = ComponentSpec.from_dict(dict(template, package_sha256='f' * 64, download_bytes=1, unpacked_bytes=1,
                                            files=[dict(path='NOTICE.txt', sha256='0' * 64, size=1)]))
        self.assertEqual(spec.source_url, 'https://example.invalid/markitdown-development/onnx-cpu-ocr-development.zip')
        self.assertEqual(spec.platforms, ('windows',))
        self.assertEqual(spec.architectures, ('x86_64',))
        self.assertEqual(spec.key, (protocol.COMPONENT_ID, protocol.COMPONENT_VERSION))

    def test_published_revisions_start_at_zero_for_this_catalog(self):
        value = json.loads(PUBLISHED.read_text(encoding='utf-8'))
        self.assertEqual(value, {'schema_version': 1, 'catalogs': {'markitdown-cpu-test': {'highest_published_revision': 0}}})

    def test_signing_requirements_are_pinned_to_linux_lock_hashes(self):
        lock = LINUX_LOCK.read_text(encoding='utf-8')
        lines = [line.strip() for line in REQUIREMENTS.read_text(encoding='utf-8').splitlines()
                 if line.strip() and not line.lstrip().startswith('#')]
        joined = ' '.join(line.rstrip('\\').strip() for line in lines)
        pins = [item.strip() for item in joined.split('--hash=') if item.strip()]
        names = {part.split('==')[0] for part in joined.split() if '==' in part}
        self.assertEqual(names, {'cffi', 'cryptography', 'pycparser'})
        for name, version in (('cryptography', '50.0.2'), ('cffi', '2.1.1'), ('pycparser', '3.12')):
            self.assertIn(f'{name}=={version} \\', lock)
        hashes = [item.split()[0].removeprefix('sha256:') for item in pins if item.startswith('sha256:')]
        self.assertEqual(len(hashes), 8)
        for digest in hashes:
            self.assertIn(digest, lock)


class StaticBoundaryTests(unittest.TestCase):
    def test_script_imports_only_standard_library_and_cryptography(self):
        tree = ast.parse(SCRIPT.read_text(encoding='utf-8'))
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0, '不得使用相對匯入')
                modules.add(node.module.split('.')[0])
        allowed = set(sys.stdlib_module_names) | {'cryptography'}
        self.assertTrue(modules <= allowed, f'非允許的匯入：{sorted(modules - allowed)}')
        self.assertNotIn('desktop_app', modules)
        self.assertNotIn('scripts', modules)

    def test_script_runs_under_isolated_mode_without_arguments(self):
        result = subprocess.run([sys.executable, '-I', str(SCRIPT)], capture_output=True, text=True,
                                cwd=tempfile.gettempdir(), env={'PATH': os.environ.get('PATH', '')}, timeout=60)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn('Traceback', result.stderr)
        self.assertIn('--template', result.stderr)


class KeyHandlingTests(SignerCase):
    def test_missing_secret_is_rejected(self):
        env = environment('')
        del env[SECRET_ENV]
        self.assertRejected(self.run_main(env), '缺少簽署私鑰')

    def test_empty_secret_is_rejected(self):
        self.assertRejected(self.run_main(environment('')), '缺少簽署私鑰')

    def test_base64_errors_are_rejected(self):
        good = secret_of(self.pem)
        bad_values = {
            'non_alphabet': good[:10] + '!' + good[11:],
            'truncated': good[:-1],
            'embedded_newline': good[:20] + '\n' + good[20:],
            'trailing_space': good + ' ',
            'non_ascii': good[:12] + '金' + good[13:],
        }
        for name, value in bad_values.items():
            with self.subTest(name=name):
                result = self.run_main(environment(value))
                self.assertRejected(result, '嚴格的標準 Base64')
                self.assertNotIn(good[:40], result[2])

    def test_base64_of_non_openssh_text_is_rejected(self):
        self.assertRejected(self.run_main(environment(base64.b64encode(b'hello world').decode())), '無法以 OpenSSH 格式載入')

    def test_non_ed25519_key_is_rejected(self):
        ecdsa = ec.generate_private_key(ec.SECP256R1())
        pem = ecdsa.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption())
        self.assertRejected(self.run_main(environment(secret_of(pem))), '不是 Ed25519')

    def test_key_not_matching_reviewed_public_key_is_rejected(self):
        # 不 patch 公鑰：內建的已審閱公鑰與臨時金鑰不符，必須拒絕。
        result = self.run_main(patch_public=False)
        self.assertRejected(result, '不匹配')

    def test_two_reviewed_keys_keep_signing_under_the_current_id(self):
        other_line = public_line(make_key())
        with patch.object(signer, 'ADDITIONAL_REVIEWED_KEYS', (('other-test-key', other_line),)):
            summary = self.assertAccepted(self.run_main())
        self.assertEqual(summary['key_id'], signer.KEY_ID)
        envelope = json.loads(self.output.read_text(encoding='utf-8'))
        self.assertEqual(envelope['signature']['key_id'], signer.KEY_ID)

    def test_reviewed_key_with_other_id_is_refused_even_if_env_selects_it(self):
        other = make_key()
        with patch.object(signer, 'ADDITIONAL_REVIEWED_KEYS', (('other-test-key', public_line(other)),)):
            result = self.run_main(environment(secret_of(pem_of(other)), CPU_TEST_KEY_ID='other-test-key'))
        self.assertRejected(result, '不匹配')

    def test_duplicate_reviewed_id_is_refused(self):
        with patch.object(signer, 'ADDITIONAL_REVIEWED_KEYS', ((signer.KEY_ID, public_line(make_key())),)):
            self.assertRejected(self.run_main(), '含重複的 key_id')

    def test_duplicate_reviewed_public_key_is_refused(self):
        with patch.object(signer, 'ADDITIONAL_REVIEWED_KEYS', (('other-test-key', public_line(self.key)),)):
            self.assertRejected(self.run_main(), '含重複的公鑰')

    def test_bad_reviewed_public_key_format_is_refused_without_input_in_output(self):
        for line in ('ssh-ed25519 eA==', public_line(self.key) + ' unexpected-comment', None):
            with self.subTest(line=line), patch.object(signer, 'ADDITIONAL_REVIEWED_KEYS', (('other-test-key', line),)):
                result = self.run_main()
                self.assertRejected(result, 'OpenSSH Ed25519 格式無效')
                self.assertNotIn('unexpected-comment', result[2])

    def test_bad_reviewed_entry_or_id_is_refused(self):
        for entry, message in (((public_line(self.key),), '項目格式無效'),
                               (('bad identifier', public_line(self.key)), 'key_id 格式無效')):
            with self.subTest(message=message), patch.object(signer, 'ADDITIONAL_REVIEWED_KEYS', (entry,)):
                self.assertRejected(self.run_main(), message)

    def test_openssh_key_with_crlf_is_normalized_and_signs(self):
        crlf = self.pem.replace(b'\n', b'\r\n')
        result = self.run_main(environment(secret_of(crlf)))
        summary = self.assertAccepted(result)
        self.assertEqual(summary['revision'], 7)

    def test_lone_carriage_return_is_rejected(self):
        broken = self.pem.replace(b'\n', b'\r\r\n', 1)
        self.assertRejected(self.run_main(environment(secret_of(broken))), '行尾無效')
        trailing = self.pem + b'\r'
        self.assertRejected(self.run_main(environment(secret_of(trailing))), '行尾無效')

    def test_corrupted_key_body_is_rejected(self):
        lines = self.pem.split(b'\n')
        body = bytearray(lines[2])
        body[0] = ord('B') if body[0] != ord('B') else ord('C')
        lines[2] = bytes(body)
        self.assertRejected(self.run_main(environment(secret_of(b'\n'.join(lines)))))

    def test_failures_never_leak_key_material_to_output(self):
        good = secret_of(self.pem)
        cases = {
            'missing': environment(''),
            'base64': environment(good[:-1]),
            'mismatch': None,
            'lone_cr': environment(secret_of(self.pem.replace(b'\n', b'\r\r\n', 1))),
        }
        for name, env in cases.items():
            with self.subTest(name=name):
                if env is None:
                    result = self.run_main(patch_public=False)
                else:
                    result = self.run_main(env)
                code, out, err = result
                self.assertEqual(code, 1)
                for fragment in self.leak_fragments():
                    self.assertNotIn(fragment, out + err)

    def test_successful_run_does_not_print_key_or_secret(self):
        result = self.run_main(environment(secret_of(self.pem)))
        self.assertAccepted(result)
        for fragment in self.leak_fragments():
            self.assertNotIn(fragment, result[1] + result[2])
        self.assertNotIn(self.pem.decode('ascii').splitlines()[1], self.output.read_text(encoding='utf-8'))

    def test_subprocess_isolated_mode_rejects_without_leaking(self):
        good = secret_of(self.pem)
        base_env = {'PATH': os.environ.get('PATH', '')}
        argv = [sys.executable, '-I', str(SCRIPT), '--template', str(TEMPLATE),
                '--build-record', str(self.write_json('b.json', self.build)),
                '--verify-record', str(self.write_json('v.json', self.verify)),
                '--published-revisions', str(self.published), '--output', str(self.output)]
        for name, secret in (('missing', None), ('corrupt', good[:-3] + '!!!')):
            with self.subTest(name=name):
                env = dict(base_env, GITHUB_RUN_ID='7', GITHUB_RUN_ATTEMPT='1', GITHUB_SHA=COMMIT,
                           GITHUB_REF='refs/heads/main', GITHUB_EVENT_NAME='workflow_dispatch')
                if secret is not None:
                    env[SECRET_ENV] = secret
                result = subprocess.run(argv, capture_output=True, text=True, env=env, cwd=self.dir, timeout=120)
                self.assertEqual(result.returncode, 1)
                self.assertNotIn('Traceback', result.stderr)
                for fragment in self.leak_fragments():
                    self.assertNotIn(fragment, result.stdout + result.stderr)


class RevisionTests(SignerCase):
    def test_run_attempt_must_exist_and_equal_one(self):
        for attempt in ('2', '', '01'):
            with self.subTest(attempt=attempt):
                self.assertRejected(self.run_main(environment(secret_of(self.pem), attempt=attempt)), 'GITHUB_RUN_ATTEMPT')
        env = environment(secret_of(self.pem))
        del env['GITHUB_RUN_ATTEMPT']
        self.assertRejected(self.run_main(env), 'GITHUB_RUN_ATTEMPT')

    def records_for(self, run_id):
        """建置與驗證紀錄綁定指定的 run ID，讓測試只觸發版次規則本身。"""
        return (self.mutate_record('build', lambda r: r.update(run_id=run_id)),
                self.mutate_record('verify', lambda r: r.update(run_id=run_id)))

    def test_run_id_must_be_positive_integer_above_minimum(self):
        for run_id in ('0', '12a', '+3', '01', '', ' 7', '1' * 19):
            with self.subTest(run_id=run_id):
                build, verify = self.records_for(run_id)
                self.assertRejected(self.run_main(environment(secret_of(self.pem), run_id=run_id),
                                                  build=build, verify=verify), 'GITHUB_RUN_ID')

    def test_run_id_must_be_strictly_greater_than_published_revision(self):
        self.assertRejected(self.run_main(published=self.write_published(7)), '未大於')
        self.assertRejected(self.run_main(published=self.write_published(8)), '未大於')
        summary = self.assertAccepted(self.run_main(published=self.write_published(6)))
        self.assertEqual(summary['revision'], 7)

    def test_missing_published_source_is_rejected(self):
        self.assertRejected(self.run_main(published=self.dir/'absent.json'), '不存在')
        self.assertRejected(self.run_main(published=self.write_published(0, catalog_id='other-catalog')), '缺少本通道')
        bad = self.write_json('bad.json', {'schema_version': 1, 'catalogs': {signer.CATALOG_ID: {'highest_published_revision': '3'}}})
        self.assertRejected(self.run_main(published=bad), '數值無效')

    def test_workflow_rebuild_resetting_run_number_does_not_change_revision(self):
        env = environment(secret_of(self.pem), run_id='9000')
        env['GITHUB_RUN_NUMBER'] = '1'
        build, verify = self.records_for('9000')
        summary = self.assertAccepted(self.run_main(env, build=build, verify=verify, published=self.write_published(8999)))
        self.assertEqual(summary['revision'], 9000)
        self.output.unlink()
        self.assertRejected(self.run_main(env, build=build, verify=verify, published=self.write_published(9000)), '未大於')

    def test_run_gate_requires_main_and_workflow_dispatch(self):
        self.assertRejected(self.run_main(environment(secret_of(self.pem), GITHUB_REF='refs/heads/feature')), '保護分支')
        self.assertRejected(self.run_main(environment(secret_of(self.pem), GITHUB_EVENT_NAME='push')), '保護分支')


class RecordBindingTests(SignerCase):
    def test_record_bound_to_other_run_is_rejected(self):
        build = self.mutate_record('build', lambda r: r.update(run_id='8'))
        verify = self.mutate_record('verify', lambda r: r.update(run_id='8'))
        self.assertRejected(self.run_main(build=build, verify=verify), '與本次 GitHub run 不符')

    def test_record_bound_to_other_commit_is_rejected(self):
        build = self.mutate_record('build', lambda r: r.update(commit='b' * 40))
        verify = self.mutate_record('verify', lambda r: r.update(commit='b' * 40))
        self.assertRejected(self.run_main(build=build, verify=verify), '提交')

    def test_record_bound_to_other_attempt_is_rejected(self):
        build = self.mutate_record('build', lambda r: r.update(run_attempt='2'))
        verify = self.mutate_record('verify', lambda r: r.update(run_attempt='2'))
        self.assertRejected(self.run_main(build=build, verify=verify))

    def test_two_records_must_agree_on_every_binding_field(self):
        for key, value in (('run_id', '8'), ('commit', 'c' * 40), ('template_sha256', '1' * 64),
                           ('version', '1.0.0'), ('platform', 'linux'), ('architecture', 'arm64')):
            with self.subTest(key=key):
                verify = self.mutate_record('verify', lambda r: r.update({key: value}))
                self.assertRejected(self.run_main(verify=verify))

    def test_template_hash_recorded_must_match_current_template(self):
        build = self.mutate_record('build', lambda r: r.update(template_sha256='2' * 64))
        verify = self.mutate_record('verify', lambda r: r.update(template_sha256='2' * 64))
        self.assertRejected(self.run_main(build=build, verify=verify), '範本雜湊')

    def test_package_digest_or_length_mismatch_between_records_is_rejected(self):
        cases = {
            'build_sha': lambda r: r['package'].update(sha256='3' * 64),
            'verify_sha': lambda r: r['package'].update(sha256='4' * 64),
            'build_bytes': lambda r: r['package'].update(bytes=r['package']['bytes'] + 1),
        }
        for name, change in cases.items():
            with self.subTest(name=name):
                build = self.mutate_record('build', change) if name != 'verify_sha' else self.build
                verify = self.mutate_record('verify', change) if name == 'verify_sha' else self.verify
                self.assertRejected(self.run_main(build=build, verify=verify), '不一致')

    def test_per_file_digest_size_or_path_mismatch_is_rejected(self):
        def item(record, index):
            return record['files'][index]
        cases = {
            'verify_digest': ('verify', lambda r: item(r, 0).update(sha256='5' * 64)),
            'build_size': ('build', lambda r: item(r, 0).update(size=item(r, 0)['size'] + 1)),
            'build_path': ('build', lambda r: item(r, 1).update(path='models/rec2.onnx')),
        }
        for name, (which, change) in cases.items():
            with self.subTest(name=name):
                record = self.mutate_record(which, change)
                build = record if which == 'build' else self.build
                verify = record if which == 'verify' else self.verify
                self.assertRejected(self.run_main(build=build, verify=verify), '不一致')

    def test_member_added_or_removed_in_only_one_record_is_rejected(self):
        extra = {'path': 'models/extra.bin', 'size': 3, 'sha256': '6' * 64}

        def add_only(record):
            record['files'].append(extra)
            record['files'].sort(key=lambda item: item['path'])
        added_in_verify = self.mutate_record('verify', add_only)
        self.assertRejected(self.run_main(verify=added_in_verify), '不一致')
        removed_from_build = self.mutate_record('build', lambda r: r['files'].pop())
        self.assertRejected(self.run_main(build=removed_from_build), '不一致')

    def test_member_set_consistent_in_both_records_is_accepted(self):
        extra = {'path': 'models/extra.bin', 'size': 3, 'sha256': hashlib.sha256(b'abc').hexdigest()}

        def add(record):
            record['files'].append(extra)
            record['files'].sort(key=lambda item: item['path'])
        summary = self.assertAccepted(self.run_main(build=self.mutate_record('build', add),
                                                    verify=self.mutate_record('verify', add)))
        self.assertEqual(summary['files'], len(MEMBERS) + 1)

    def test_missing_license_or_unsafe_or_unsorted_paths_are_rejected(self):
        def drop_notice(record):
            record['files'] = [item for item in record['files'] if item['path'] != 'NOTICE.txt']
        self.assertRejected(self.run_main(build=self.mutate_record('build', drop_notice),
                                          verify=self.mutate_record('verify', drop_notice)), '授權檔案')
        for bad_path in ('../escape.txt', 'C:/abs.txt', 'worker\\x.exe', 'CON.txt', 'trailing./x'):
            def set_path(record, bad=bad_path):
                record['files'][-1]['path'] = bad
                record['files'].sort(key=lambda item: item['path'])
            with self.subTest(path=bad_path):
                self.assertRejected(self.run_main(build=self.mutate_record('build', set_path),
                                                  verify=self.mutate_record('verify', set_path)), '路徑')

        def reverse(record):
            record['files'].reverse()
        self.assertRejected(self.run_main(build=self.mutate_record('build', reverse),
                                          verify=self.mutate_record('verify', reverse)), '排序')

        def duplicate(record):
            record['files'].append(dict(record['files'][0], path=record['files'][0]['path'].upper()))
        self.assertRejected(self.run_main(build=self.mutate_record('build', duplicate),
                                          verify=self.mutate_record('verify', duplicate)), '重複')

    def test_record_shape_violations_are_rejected(self):
        def add_field(record):
            record['extra'] = 1
        self.assertRejected(self.run_main(build=self.mutate_record('build', add_field)), '欄位')

        def wrong_kind(record):
            record['record'] = 'verify'
        self.assertRejected(self.run_main(build=self.mutate_record('build', wrong_kind)), '種類')

        def wrong_schema(record):
            record['schema_version'] = 2
        self.assertRejected(self.run_main(verify=self.mutate_record('verify', wrong_schema)), '版本')

    def test_record_size_and_json_hazards_are_rejected(self):
        big = self.dir/'big.json'
        big.write_text(' ' * (signer.MAX_RECORD_BYTES + 1), encoding='utf-8')
        argv_result = self.run_main_with_paths(build_path=big)
        self.assertRejected(argv_result, '大小超出限制')
        duplicate = self.dir/'dup.json'
        duplicate.write_text('{"schema_version": 1, "schema_version": 1}', encoding='utf-8')
        self.assertRejected(self.run_main_with_paths(build_path=duplicate), '重複欄位')
        nan_path = self.dir/'nan.json'
        nan_path.write_text('{"schema_version": NaN}', encoding='utf-8')
        self.assertRejected(self.run_main_with_paths(build_path=nan_path), 'NaN')

    def run_main_with_paths(self, build_path):
        verify_path = self.write_json('verify-record.json', self.verify)
        out, err = io.StringIO(), io.StringIO()
        argv = ['--template', str(TEMPLATE), '--build-record', str(build_path), '--verify-record', str(verify_path),
                '--published-revisions', str(self.published), '--output', str(self.output)]
        with patch.object(signer, 'PUBLIC_KEY_OPENSSH', public_line(self.key)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = signer.main(argv, environ=environment(secret_of(self.pem)), now=NOW)
        return code, out.getvalue(), err.getvalue()


class TemplateTests(SignerCase):
    def mutated_template(self, mutate):
        template = json.loads(TEMPLATE.read_text(encoding='utf-8'))
        mutate(template)
        return self.write_json('template.json', template)

    def run_with_template(self, template_path):
        """建置紀錄綁定到被改動範本的雜湊，讓「範本固定欄位檢查」成為唯一能拒絕的關卡。"""
        digest = hashlib.sha256(template_path.read_bytes()).hexdigest()
        build, verify = records_from_zip(self.zip_path, MEMBERS, template_sha=digest)
        return self.run_main(template=template_path, build=build, verify=verify)

    def test_each_fixed_field_change_is_rejected(self):
        changes = {
            'source_url': lambda t: t.update(source_url='https://example.invalid/other.zip'),
            'platforms': lambda t: t.update(platforms=['linux']),
            'architectures': lambda t: t.update(architectures=['arm64']),
            'component_id': lambda t: t.update(component_id='other-ocr'),
            'version': lambda t: t.update(version='1.0.0'),
            'kind': lambda t: t.update(kind='model'),
            'license_path': lambda t: t.update(license_path='LICENSE.txt'),
            'capabilities': lambda t: t.update(capabilities=['ocr.onnx.cpu']),
            'resources': lambda t: t['resources'].update(disk_mib=1),
            'health_check': lambda t: t.update(health_check='other.health'),
            'required': lambda t: t.update(required=True),
            'app_versions': lambda t: t.update(app_versions={'minimum': '0.1.0', 'maximum_exclusive': '1.0.0'}),
            'display_name': lambda t: t.update(display_name='另一個名稱'),
            'placeholder_sha': lambda t: t.update(package_sha256='7' * 64),
        }
        for name, change in changes.items():
            with self.subTest(field=name):
                self.assertRejected(self.run_with_template(self.mutated_template(change)), '範本與已審閱')

    def test_added_or_removed_template_field_is_rejected(self):
        self.assertRejected(self.run_with_template(self.mutated_template(lambda t: t.update(extra_field=1))), '範本與已審閱')
        self.assertRejected(self.run_with_template(self.mutated_template(lambda t: t.pop('health_check'))), '範本與已審閱')

    def test_structural_checks_hold_even_when_pin_matches_mutated_template(self):
        """固定欄位與結構檢查各自獨立：假設已審閱雜湊同步更新，欄位增減或非佔位值仍要被拒。"""
        def pinned(template):
            raw = json.dumps(template, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
            return hashlib.sha256(raw).hexdigest(), self.write_json('pinned.json', template)

        base = json.loads(TEMPLATE.read_text(encoding='utf-8'))
        extra = dict(base, extra_field=1)
        digest, path = pinned(extra)
        with patch.object(signer, 'REVIEWED_TEMPLATE_SHA256', digest):
            with self.assertRaisesRegex(signer.SigningError, '欄位增減'):
                signer.load_template(path)
        placeholder = dict(base, files=[{'path': 'NOTICE.txt', 'sha256': '8' * 64, 'size': 1}])
        digest, path = pinned(placeholder)
        with patch.object(signer, 'REVIEWED_TEMPLATE_SHA256', digest):
            with self.assertRaisesRegex(signer.SigningError, '佔位值'):
                signer.load_template(path)

    def test_build_component_rejects_disk_overflow(self):
        template = json.loads(TEMPLATE.read_text(encoding='utf-8'))
        template['resources']['disk_mib'] = 0
        build = json.loads(json.dumps(self.build))
        with self.assertRaisesRegex(signer.SigningError, '磁碟需求'):
            signer.build_component(template, build)

    def test_generated_component_is_accepted_by_app_spec_and_verifier(self):
        summary = self.assertAccepted(self.run_main())
        self.assertEqual(summary['package_sha256'], self.build['package']['sha256'])
        envelope = json.loads(self.output.read_text(encoding='utf-8'))
        component = envelope['payload']['components'][0]
        self.assertEqual(component['files'], sorted(component['files'], key=lambda item: item['path']))
        self.assertEqual(component['unpacked_bytes'], sum(len(data) for data in MEMBERS.values()))
        self.assertEqual(component['download_bytes'], self.build['package']['bytes'])
        verifier = CatalogVerifier(replace(test_channel.policy(), keys={signer.KEY_ID: self.key.public_key().public_bytes_raw()}),
                                   clock=lambda: NOW)
        catalog = verifier.load(self.output.read_bytes())
        self.assertEqual(catalog.revision, 7)
        self.assertEqual(catalog.component(protocol.COMPONENT_ID, protocol.COMPONENT_VERSION).package_sha256,
                         self.build['package']['sha256'])


class EnvelopeAndVerifierTests(SignerCase):
    def temp_policy(self):
        return replace(test_channel.policy(), keys={signer.KEY_ID: self.key.public_key().public_bytes_raw()})

    def test_envelope_shape_and_signature_fields(self):
        self.assertAccepted(self.run_main())
        envelope = json.loads(self.output.read_text(encoding='utf-8'))
        self.assertEqual(set(envelope), {'payload', 'signature'})
        self.assertEqual(set(envelope['signature']), {'algorithm', 'key_id', 'value'})
        self.assertEqual(envelope['signature']['algorithm'], 'ed25519')
        self.assertEqual(envelope['signature']['key_id'], test_channel.KEY_ID)
        payload = envelope['payload']
        self.assertEqual(set(payload), {'schema_version', 'catalog_id', 'revision', 'trust_policy_version',
                                        'issued_at', 'expires_at', 'components'})
        self.assertEqual((payload['schema_version'], payload['trust_policy_version']), (1, 1))

    def test_signature_is_ed25519_over_canonical_payload_bytes(self):
        self.assertAccepted(self.run_main())
        envelope = json.loads(self.output.read_text(encoding='utf-8'))
        signature = base64.b64decode(envelope['signature']['value'], validate=True)
        self.key.public_key().verify(signature, app_canonical_json(envelope['payload']))

    def test_issued_and_expires_are_utc_and_thirty_days_apart(self):
        self.assertAccepted(self.run_main(now=datetime(2026, 12, 4, 1, 0, 0, 999999, tzinfo=timezone.utc)))
        payload = json.loads(self.output.read_text(encoding='utf-8'))['payload']
        self.assertEqual(payload['issued_at'], '2026-12-04T01:00:00Z')
        self.assertEqual(payload['expires_at'], '2027-01-03T01:00:00Z')
        self.assertEqual(len(payload['issued_at']), 20)

    def test_app_verifier_accepts_with_temp_policy_and_rejects_builtin_policy(self):
        self.assertAccepted(self.run_main())
        raw = self.output.read_bytes()
        catalog = CatalogVerifier(self.temp_policy(), clock=lambda: NOW).load(raw)
        self.assertEqual(catalog.revision, 7)
        with self.assertRaisesRegex(CatalogError, '簽章'):
            CatalogVerifier(test_channel.policy(), clock=lambda: NOW).load(raw)

    def test_tampered_payload_is_rejected_by_verifier(self):
        self.assertAccepted(self.run_main())
        envelope = json.loads(self.output.read_text(encoding='utf-8'))
        envelope['payload']['revision'] = 8
        with self.assertRaises(CatalogError):
            CatalogVerifier(self.temp_policy(), clock=lambda: NOW).load(json.dumps(envelope).encode('utf-8'))

    def test_output_is_never_overwritten(self):
        self.assertAccepted(self.run_main())
        before = self.output.read_bytes()
        self.assertRejected(self.run_main(), '已存在', output_exists=True)
        self.assertEqual(self.output.read_bytes(), before)

    def test_output_contains_no_private_material(self):
        self.assertAccepted(self.run_main(environment(secret_of(self.pem))))
        text = self.output.read_text(encoding='utf-8')
        for fragment in self.leak_fragments():
            self.assertNotIn(fragment, text)


if __name__ == '__main__':
    unittest.main()
