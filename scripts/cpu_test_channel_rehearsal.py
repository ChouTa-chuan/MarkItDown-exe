"""PR 上的臨時金鑰演練（B3-7b2-2）。只在 windows-cpu-test-catalog.yml 的 pull_request 執行。

責任：
1. 以標準工具 `ssh-keygen` 產生一次性 Ed25519 金鑰（不讀取任何 secret）。
2. 以與正式相同的簽署腳本 scripts/sign_cpu_test_catalog.py 簽出目錄；腳本的已審閱公鑰常數只在本行程的模組物件上換成臨時公鑰。
3. 用「臨時政策」驗證目錄可被接受，並核對目錄宣告的 ZIP 雜湊與長度等於本次建置的 ZIP（配對）。
4. 用應用程式內建的測試政策驗證同一份目錄，必須被拒絕（他鑰簽的目錄不可被內建政策接受）。
5. 刪除一次性私鑰；報告只含公開資料（臨時公鑰指紋、結果與拒絕類別名稱）。

限制與設計原因：
- 簽署腳本要求 GITHUB_REF 為 refs/heads/main、事件為 workflow_dispatch；PR 無法滿足，因此這裡傳入「合成」的這兩個值。
  報告以 synthetic_github_metadata=true 標明。本演練只證明金鑰、簽章與驗證路徑，真實閘門由 sign_catalog job 與測試保證。
- 私鑰檔放在 RUNNER_TEMP 的獨立目錄，演練後立即刪除，不進入 out/ 或任何 artifact。
- 不演練 Qt 匯入、受管安裝、CLI 轉換或「同提交不配對 ZIP」的建置流程；這些需要尚未存在的 CI 驗收介面，留待後續。
- 錯誤訊息只用固定中文字串；未預期錯誤只回報類別名稱。
"""
import argparse
import base64
import contextlib
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_ssh_public_key

from desktop_app.components import test_channel
from desktop_app.components.catalog import CatalogError, CatalogVerifier, TrustPolicy

HERE = Path(__file__).resolve().parent
# 測試也會直接從檔案路徑載入本模組。
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from cpu_test_report_schema import REHEARSAL_SCHEMA_VERSION as SCHEMA_VERSION

SIGNER_PATH = HERE / 'sign_cpu_test_catalog.py'
KEY_NAME = 'ephemeral-ed25519'
REPORT_CHECK = 'cpu-test-channel-rehearsal'
SECRET_ENV = 'CPU_TEST_ED25519_PRIVATE_KEY_B64'
COMPONENT_ID = 'onnx-cpu-ocr'
COMPONENT_VERSION = '1.0.1'


class RehearsalError(Exception):
    """演練失敗。訊息只能是固定中文說明，不含私鑰、Base64 或目錄內容。"""


def load_signer():
    """以檔案路徑載入簽署腳本的獨立模組物件；每次呼叫都是新物件，patch 不會外溢到其他程式。"""
    spec = importlib.util.spec_from_file_location('sign_cpu_test_catalog_rehearsal', SIGNER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def generate_ephemeral_key(work):
    """用 ssh-keygen 產生無密碼的一次性 Ed25519 金鑰。回傳 (私鑰 bytes, 兩段式公鑰字串)。"""
    tool = shutil.which('ssh-keygen')
    if tool is None:
        raise RehearsalError('找不到 ssh-keygen，無法產生一次性金鑰。')
    key = work / KEY_NAME
    result = subprocess.run([tool, '-q', '-t', 'ed25519', '-N', '', '-f', str(key)],
                            capture_output=True, timeout=120, check=False)
    if result.returncode != 0 or not key.is_file():
        raise RehearsalError('一次性金鑰產生失敗。')
    private = key.read_bytes()
    public_parts = (work / (KEY_NAME + '.pub')).read_text(encoding='ascii').split()
    if len(public_parts) < 2 or public_parts[0] != 'ssh-ed25519':
        raise RehearsalError('一次性公鑰格式不是 ssh-ed25519。')
    # 只取演算法與 Base64 兩段，與簽署腳本的常數格式相同（不含 ssh-keygen 的註解）。
    return private, ' '.join(public_parts[:2])


def raw_public_bytes(public_line):
    key = load_ssh_public_key(public_line.encode('ascii'))
    return key.public_bytes(Encoding.Raw, PublicFormat.Raw)


def pairing_matches(component, zip_bytes):
    """目錄宣告的 ZIP 雜湊與長度必須等於本次 ZIP；不符即代表目錄與 ZIP 不是同一次建置。"""
    return (component.package_sha256 == hashlib.sha256(zip_bytes).hexdigest()
            and component.download_bytes == len(zip_bytes))


def sign_with_ephemeral_key(signer, private, public_line, *, template, build_record, verify_record,
                            published, output, run_id, run_attempt, commit):
    """以臨時公鑰替換簽署腳本的已審閱公鑰常數，然後呼叫正式的 main；回傳退出碼與 stdout 摘要。"""
    environ = {SECRET_ENV: base64.b64encode(private).decode('ascii'), 'GITHUB_RUN_ID': run_id,
               'GITHUB_RUN_ATTEMPT': run_attempt, 'GITHUB_SHA': commit,
               'GITHUB_REF': 'refs/heads/main', 'GITHUB_EVENT_NAME': 'workflow_dispatch'}
    argv = ['--template', str(template), '--build-record', str(build_record), '--verify-record', str(verify_record),
            '--published-revisions', str(published), '--output', str(output)]
    out = io.StringIO()
    with patch.object(signer, 'PUBLIC_KEY_OPENSSH', public_line), contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(io.StringIO()):
        code = signer.main(argv, environ=environ, now=datetime.now(timezone.utc))
    return code, out.getvalue()


def temporary_policy(public_line):
    """臨時政策：與內建政策同識別、同版本與同限制，只把公鑰換成本次臨時公鑰。"""
    return TrustPolicy(
        policy_version=test_channel.POLICY_VERSION,
        catalog_id=test_channel.CATALOG_ID,
        minimum_revision=test_channel.MINIMUM_REVISION,
        keys={test_channel.KEY_ID: raw_public_bytes(public_line)},
        revoked_keys=frozenset(),
        allowed_origins=(test_channel.ALLOWED_ORIGIN,),
        max_validity_seconds=test_channel.MAX_VALIDITY_SECONDS,
        offline_only=True,
    )


def run_rehearsal(*, signer, private, public_line, zip_path, template, build_record, verify_record, published,
                  work, run_id, run_attempt, commit):
    """執行演練並回傳報告 dict。任何一項未通過，報告的 accepted 為 False。"""
    output = work / 'cpu-test-catalog.json'
    code, summary = sign_with_ephemeral_key(signer, private, public_line, template=template,
                                            build_record=build_record, verify_record=verify_record,
                                            published=published, output=output, run_id=run_id,
                                            run_attempt=run_attempt, commit=commit)
    reasons = []
    report = dict(check=REPORT_CHECK, schema_version=SCHEMA_VERSION, key_source='ssh-keygen-ephemeral',
                  synthetic_github_metadata=True, key_fingerprint=test_channel.public_fingerprint(public_line),
                  signing_exit_code=code)
    if code != 0 or not output.is_file():
        reasons.append('臨時金鑰簽署被拒絕。')
        return finish(report, reasons)
    envelope = output.read_bytes()
    zip_bytes = zip_path.read_bytes()
    component = None
    # 第一步：臨時政策必須接受自己簽出的目錄，並且目錄宣告的 ZIP 與本次 ZIP 配對。
    try:
        verified = CatalogVerifier(temporary_policy(public_line)).load(envelope)
        component = verified.component(COMPONENT_ID, COMPONENT_VERSION)
        report['temporary_policy_accepted'] = True
        report['revision'] = verified.revision
    except CatalogError as exc:
        report['temporary_policy_accepted'] = False
        reasons.append('臨時政策拒絕自己簽出的目錄：' + type(exc).__name__)
    if component is not None:
        report['pairing_matches'] = pairing_matches(component, zip_bytes)
        if not report['pairing_matches']:
            reasons.append('目錄宣告的 ZIP 雜湊或長度與本次建置的 ZIP 不符。')
        # 不配對演練：同一份 ZIP 改一個位元組後，目錄宣告的雜湊必須不再相符。
        tampered = bytearray(zip_bytes)
        tampered[-1] ^= 0x01
        report['unpaired_rejected'] = not pairing_matches(component, bytes(tampered))
        if not report['unpaired_rejected']:
            reasons.append('不配對的 ZIP 沒有被偵測出來。')
    # 第二步：內建測試政策必須拒絕他鑰簽出的目錄。
    try:
        CatalogVerifier(test_channel.policy()).load(envelope)
        report['builtin_policy_rejected'] = False
        reasons.append('內建測試政策接受了他鑰簽出的目錄。')
    except CatalogError as exc:
        report['builtin_policy_rejected'] = True
        report['builtin_rejection'] = type(exc).__name__
    return finish(report, reasons)


def finish(report, reasons):
    report['reasons'] = reasons
    report['accepted'] = not reasons
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--template', type=Path, required=True)
    parser.add_argument('--build-record', type=Path, required=True)
    parser.add_argument('--verify-record', type=Path, required=True)
    parser.add_argument('--published-revisions', type=Path, required=True)
    parser.add_argument('--zip', type=Path, required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--run-attempt', required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--work', type=Path, required=True, help='獨立的暫存目錄（應位於 RUNNER_TEMP），不得上傳')
    parser.add_argument('--report', type=Path, required=True, help='新報告檔')
    args = parser.parse_args(argv)
    try:
        if args.work.exists():
            raise RehearsalError('演練工作目錄已存在，請使用新目錄。')
        if args.report.exists():
            raise RehearsalError('報告檔已存在，拒絕覆寫。')
        args.work.mkdir(parents=True)
        private, public_line = generate_ephemeral_key(args.work)
        try:
            report = run_rehearsal(signer=load_signer(), private=private, public_line=public_line,
                                   zip_path=args.zip, template=args.template, build_record=args.build_record,
                                   verify_record=args.verify_record, published=args.published_revisions,
                                   work=args.work, run_id=args.run_id, run_attempt=args.run_attempt,
                                   commit=args.commit)
        finally:
            # 無論成功或失敗都先刪除一次性私鑰檔；報告不含私鑰內容。
            for name in (KEY_NAME, KEY_NAME + '.pub'):
                (args.work / name).unlink(missing_ok=True)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open('x', encoding='utf-8', newline='\n') as target:
            target.write(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + '\n')
    except RehearsalError as exc:
        print(f'演練被拒絕：{exc}', file=sys.stderr)
        return 1
    except Exception as exc:  # 未預期錯誤只回報類別名稱。
        print(f'演練失敗：未預期的錯誤（{type(exc).__name__}），細節已隱藏。', file=sys.stderr)
        return 2
    print(json.dumps({'accepted': report['accepted'], 'reasons': report['reasons']}, ensure_ascii=False))
    return 0 if report['accepted'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
