"""B3-7b2-3 CPU 測試通道的應用程式內驗收（只在 windows-cpu-test-catalog.yml 的 build_and_verify 執行）。

責任：
1. 控制端（非凍結，與原始碼同一份）：以一次性金鑰簽出目錄，用臨時政策經 ComponentManagement 的服務介面依序
   「匯入目錄 → 離線匯入 ZIP → 健康檢查」，每一步都必須 state == completed。
2. 反例（各自獨立的資料根，避免狀態互相影響）：
   a. 他鑰簽的目錄用內建測試政策匯入，必須被拒絕（CatalogError 家族）。
   b. 不配對的 ZIP（成員相同、位元組不同）以同一目錄離線匯入，必須失敗。
   c. 健康通過後把已安裝檔改一個位元組，健康檢查必須失敗；還原後必須再次通過。
3. 凍結端（Windows，需 --frozen-exe）：以 settings.json 讓凍結 Core 基本包經 --cli 使用受管 CPU 元件，
   受管資料根與控制端相同。--frozen-expect rejected（預設）：臨時金鑰目錄必須被內建政策拒絕，且不產生輸出。
   converted 只給 B3-7b3 使用：真實簽章目錄時，輸出必須含固定樣本的期望文字。
4. 最後移除元件。報告只寫公開資料：臨時公鑰指紋、各步狀態、錯誤類別名稱、凍結端的返回碼與輸出雜湊。

限制與設計原因：
- build_and_verify 沒有私鑰 secret。偵測到私鑰環境變數即拒絕執行，避免建置 job 意外接觸私鑰。
- 臨時金鑰只存在於記憶體與工作目錄，簽署後立即刪除；工作目錄位於 out/ 之下，且不在上傳白名單內。
- 只驗服務層 ComponentManagement。Qt 對話框不在範圍內，但對話框呼叫的也是同一組服務。
- 真實 CPU worker 的健康檢查與凍結 --cli 只能在 hosted Windows 執行。Linux 單元測試以注入的假健康探針
  覆蓋服務序列；報告的 frozen.checked 會明確標示是否執行了凍結端，不把未執行說成通過。
- 「內建政策拒絕臨時目錄」只證明錯鑰會被拒；真實簽章目錄被接受要等 B3-7b3 從 main 實跑。
- 凍結包的模組收錄與公鑰位元組由 scripts/check_test_channel_isolation.py 負責（workflow 另一步），本程式不重做。
- 報告與錯誤訊息不含路徑、私鑰、目錄內容或凍結程式的 stderr。
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# 同目錄的演練腳本提供臨時簽署與臨時政策；直接匯入，避免兩處各自維護簽署流程。
sys.path.insert(0, str(HERE))
import cpu_test_channel_rehearsal as rehearsal  # noqa: E402

from desktop_app.components import test_channel  # noqa: E402
from desktop_app.components.catalog import CatalogError, CatalogVerifier  # noqa: E402
from desktop_app.components.management import ComponentManagement, TrustedSource  # noqa: E402
from desktop_app.components.registry import ComponentRegistry  # noqa: E402
from desktop_app.settings import ComponentPreference, Settings, save_settings  # noqa: E402

REPORT_CHECK = 'cpu-test-in-app-acceptance'
SCHEMA_VERSION = 1
COMPONENT_ID = 'onnx-cpu-ocr'
COMPONENT_VERSION = '1.0.1'
KEY = (COMPONENT_ID, COMPONENT_VERSION)
CATALOG_NAME = 'cpu-test-catalog.json'
SECRET_ENV = 'CPU_TEST_ED25519_PRIVATE_KEY_B64'
DATA_DIR = ROOT / 'src' / 'desktop_app' / 'data'
SAMPLE = DATA_DIR / 'worker-health.png'
SAMPLE_FACTS = DATA_DIR / 'worker-health.json'
FROZEN_EXPECT = ('rejected', 'converted')
NOT_COVERED = [
    'Qt 對話框的呼叫路徑（只驗服務層）',
    '真實簽章目錄被接受（B3-7b3 從 main 實跑）',
    '他鑰目錄在凍結端以外的建置環境被拒（已由內建政策檢查覆蓋）',
]


class AcceptanceError(Exception):
    """驗收無法進行或必要步驟失敗。訊息只用固定中文字串，不含路徑、金鑰或目錄內容。"""


def _catalog_error_names():
    """CatalogError 與其所有子類別的名稱；拒絕類別必須落在這個集合內，其他失敗型別都不算拒絕。"""
    names, pending = set(), [CatalogError]
    while pending:
        current = pending.pop()
        names.add(current.__name__)
        pending.extend(current.__subclasses__())
    return frozenset(names)


CATALOG_ERROR_NAMES = _catalog_error_names()


def error_class(message):
    """從 ComponentManagement 的失敗訊息（格式 `類別名稱: 說明`）只取類別名稱；取不到就回報 unclassified。"""
    head = str(message).split(':', 1)[0]
    return head if head.isidentifier() else 'unclassified'


def record_service(steps, name, result):
    """服務操作必須 completed；失敗時只記錄狀態與錯誤類別，不記錄訊息全文。"""
    passed = result.state == 'completed'
    steps.append(dict(name=name, passed=passed, detail=result.state if passed else error_class(result.message)))
    return passed


def record_refusal(steps, name, result):
    """錯誤目錄的拒絕：必須 failed，且類別屬於 CatalogError 家族。"""
    detail = error_class(result.message)
    passed = result.state == 'failed' and detail in CATALOG_ERROR_NAMES
    steps.append(dict(name=name, passed=passed, detail=detail if passed else result.state))
    return passed


def record_failure(steps, name, result):
    """其他預期失敗（例如不配對的 ZIP）：只要求 failed，並記下類別名稱。"""
    passed = result.state == 'failed'
    steps.append(dict(name=name, passed=passed, detail=error_class(result.message) if passed else result.state))
    return passed


def unpaired_copy(source, target):
    """成員與內容都相同，只改 ZIP 的封存註解：位元組與雜湊不同，因此目錄宣告的雜湊不再相符。

    不改成員內容，所以失敗原因只能是「不配對」，不是 ZIP 損壞。
    """
    with zipfile.ZipFile(source) as reader:
        members = [(info.filename, reader.read(info.filename)) for info in reader.infolist()]
    with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as writer:
        writer.comment = b'unpaired-copy'
        for filename, data in members:
            writer.writestr(filename, data)
    if hashlib.sha256(Path(target).read_bytes()).hexdigest() == hashlib.sha256(Path(source).read_bytes()).hexdigest():
        raise AcceptanceError('不配對 ZIP 與原檔相同，演練無效。')


def load_sample():
    """固定樣本與其期望文字。樣本雜湊必須等於事實檔記載的雜湊，避免換成其他影像仍被當成通過。"""
    facts = json.loads(SAMPLE_FACTS.read_bytes())
    digest = hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
    if digest != facts['sha256']:
        raise AcceptanceError('固定 OCR 樣本的雜湊與事實檔不符。')
    return facts['expected']


def write_settings(data_dir):
    """寫入只含 managed_cpu 與元件偏好的設定；凍結端與控制端讀同一個資料根。"""
    settings = Settings(ocr_backend='managed_cpu', reserve_mib=0,
                        component_preferences=(ComponentPreference('ocr.onnx.cpu', COMPONENT_ID, COMPONENT_VERSION),))
    path = data_dir / 'settings.json'
    save_settings(settings, path)
    return path


def frozen_check(frozen_exe, *, work, data_dir, expect, expected_text, runner):
    """以凍結 Core 基本包的 --cli 做受管 CPU 轉換。runner 為測試注入點；正式呼叫用 subprocess.run。

    rejected：返回碼非零且沒有輸出檔。這只證明凍結端拒絕此目錄，不證明拒絕原因（原因不在報告中逐字判斷）。
    converted：返回碼為零、輸出檔存在，且正規化後的文字含期望文字（只供 B3-7b3 使用）。
    """
    if expect not in FROZEN_EXPECT:
        raise AcceptanceError('凍結端預期值不合法。')
    settings_path = write_settings(data_dir)
    output = work / 'frozen-output.md'
    argv = [str(frozen_exe), '--cli', str(SAMPLE), str(output), '--settings', str(settings_path),
            '--ocr-backend', 'managed_cpu', '--component-id', COMPONENT_ID,
            '--component-version', COMPONENT_VERSION, '--reserve-mib', '0']
    completed = runner(argv, capture_output=True, timeout=900, check=False, cwd=str(work))
    produced = output.is_file()
    result = dict(checked=True, expect=expect, returncode=completed.returncode, output_created=produced)
    if expect == 'rejected':
        result['passed'] = completed.returncode != 0 and not produced
    else:
        text = output.read_text(encoding='utf-8', errors='replace') if produced else ''
        found = expected_text in ' '.join(text.split())
        result['expected_text_found'] = found
        result['output_sha256'] = hashlib.sha256(output.read_bytes()).hexdigest() if produced else None
        result['passed'] = completed.returncode == 0 and produced and found
    return result


def controller_checks(steps, *, template, build_record, verify_record, published, zip_path, run_id, run_attempt,
                      commit, work, host, health_checks, facts, key_generator):
    """控制端的正向鏈與反例。正向鏈任一步失敗即拋出 AcceptanceError；反例各自記錄，不中斷。

    key_generator 預設為 rehearsal.generate_ephemeral_key（ssh-keygen）；測試環境沒有 ssh-keygen 時以注入替代。
    """
    fingerprint_ok = test_channel.public_fingerprint() == test_channel.PUBLIC_KEY_FINGERPRINT
    steps.append(dict(name='builtin_fingerprint_matches_source', passed=fingerprint_ok, detail='checked'))
    if not fingerprint_ok:
        raise AcceptanceError('內建公鑰指紋與原始碼常數不符。')
    private, public_line = key_generator(work)
    catalog = work / 'catalog' / CATALOG_NAME
    try:
        catalog.parent.mkdir(parents=True)
        code, _ = rehearsal.sign_with_ephemeral_key(
            rehearsal.load_signer(), private, public_line, template=template, build_record=build_record,
            verify_record=verify_record, published=published, output=catalog, run_id=run_id,
            run_attempt=run_attempt, commit=commit)
    finally:
        # 無論成功與否都先刪除一次性私鑰；之後的步驟只用公開的臨時政策。
        for name in (rehearsal.KEY_NAME, rehearsal.KEY_NAME + '.pub'):
            (work / name).unlink(missing_ok=True)
    steps.append(dict(name='sign_with_one_time_key', passed=code == 0 and catalog.is_file(), detail='checked'))
    if code != 0 or not catalog.is_file():
        raise AcceptanceError('臨時金鑰簽署被拒絕。')
    facts['ephemeral_key_fingerprint'] = test_channel.public_fingerprint(public_line)
    policy = rehearsal.temporary_policy(public_line)
    component = CatalogVerifier(policy).load(catalog.read_bytes()).component(*KEY)

    def service(directory, source):
        return ComponentManagement(directory, source=source, host=host, health_checks=health_checks)

    # 正向鏈：匯入目錄 → 離線匯入 ZIP → 健康檢查 → 一個位元組改動 → 還原 → 健康 → 凍結端 → 移除。
    managed = work / 'managed'
    good = service(managed, TrustedSource(policy))
    if not record_service(steps, 'catalog_file_import', good.run('catalog_file', path=catalog)):
        raise AcceptanceError('目錄匯入失敗。')
    if not record_service(steps, 'offline_zip_install', good.run('offline', KEY, path=zip_path)):
        raise AcceptanceError('離線匯入 ZIP 失敗。')
    if not record_service(steps, 'health_after_install', good.run('health', KEY)):
        raise AcceptanceError('安裝後健康檢查失敗。')
    installed = ComponentRegistry(managed / 'component-state').installation_path(component)
    target = next(item for item in component.files if item.size > 0)
    path = installed / target.path
    original = path.read_bytes()
    path.write_bytes(bytes([original[0] ^ 0x01]) + original[1:])
    try:
        tampered = good.run('health', KEY)
        steps.append(dict(name='health_fails_after_one_byte_change', passed=tampered.state == 'failed',
                          detail=error_class(tampered.message) if tampered.state == 'failed' else tampered.state))
    finally:
        path.write_bytes(original)
    if not record_service(steps, 'health_after_restore', good.run('health', KEY)):
        raise AcceptanceError('還原位元組後健康檢查仍失敗。')
    # 反例 a：他鑰目錄在內建政策下必須被拒絕。
    refused = service(work / 'builtin-policy', TrustedSource(test_channel.policy()))
    record_refusal(steps, 'builtin_policy_refuses_one_time_catalog', refused.run('catalog_file', path=catalog))
    # 反例 b：不配對 ZIP 以同一目錄離線匯入必須失敗。
    unpaired = work / 'unpaired.zip'
    unpaired_copy(zip_path, unpaired)
    steps.append(dict(name='unpaired_zip_bytes_differ_from_catalog',
                      passed=not rehearsal.pairing_matches(component, unpaired.read_bytes()), detail='checked'))
    pairing = service(work / 'unpaired-managed', TrustedSource(policy))
    # 目錄本身必須先匯入成功；否則離線匯入會因目錄缺失而失敗，那樣的失敗不能算作「不配對」的證據。
    if record_service(steps, 'catalog_file_for_unpaired_case', pairing.run('catalog_file', path=catalog)):
        record_failure(steps, 'unpaired_zip_refused', pairing.run('offline', KEY, path=unpaired))
    return good


def run_acceptance(*, template, build_record, verify_record, published, zip_path, run_id, run_attempt, commit,
                   work, report_path, frozen_exe=None, frozen_expect='rejected', host=None, health_checks=None,
                   frozen_runner=subprocess.run, key_generator=rehearsal.generate_ephemeral_key):
    """執行整個驗收並寫入新報告。前置條件不符直接拋出 AcceptanceError，不寫報告。"""
    if os.environ.get(SECRET_ENV) is not None:
        raise AcceptanceError('建置 job 不得帶有測試通道私鑰 secret，拒絕執行。')
    if frozen_expect not in FROZEN_EXPECT:
        raise AcceptanceError('凍結端預期值不合法。')
    if work.exists() or report_path.exists():
        raise AcceptanceError('工作目錄或報告檔已存在，請使用新路徑。')
    expected_text = load_sample()
    work.mkdir(parents=True)
    steps, reasons, facts = [], [], {}
    frozen = dict(checked=False, reason='未提供凍結程式；只在 hosted Windows 執行。')
    try:
        good = controller_checks(steps, template=template, build_record=build_record, verify_record=verify_record,
                                 published=published, zip_path=zip_path, run_id=run_id, run_attempt=run_attempt,
                                 commit=commit, work=work, host=host, health_checks=health_checks, facts=facts,
                                 key_generator=key_generator)
        if frozen_exe is not None:
            frozen = frozen_check(frozen_exe, work=work, data_dir=good.directory, expect=frozen_expect,
                                  expected_text=expected_text, runner=frozen_runner)
            steps.append(dict(name='frozen_cli_' + frozen_expect, passed=frozen['passed'], detail='checked'))
        # 移除必須在凍結端之後，因為凍結端需要已安裝的元件。
        record_service(steps, 'remove_installed_component', good.run('remove', KEY))
    except AcceptanceError as exc:
        reasons.append(str(exc))
    accepted = not reasons and bool(steps) and all(step['passed'] for step in steps)
    if frozen_exe is not None and not frozen.get('passed'):
        accepted = False
    report = dict(check=REPORT_CHECK, schema_version=SCHEMA_VERSION, accepted=accepted, synthetic_github_metadata=True,
                  key_source='ssh-keygen-ephemeral', builtin_key_fingerprint=test_channel.PUBLIC_KEY_FINGERPRINT,
                  ephemeral_key_fingerprint=facts.get('ephemeral_key_fingerprint'), steps=steps, frozen=frozen,
                  reasons=reasons, not_covered=NOT_COVERED)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open('x', encoding='utf-8', newline='\n') as target:
        target.write(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + '\n')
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
    parser.add_argument('--work', type=Path, required=True, help='新的工作目錄；不得在上傳白名單內')
    parser.add_argument('--report', type=Path, required=True, help='新報告檔')
    parser.add_argument('--frozen-exe', type=Path, help='凍結 Core 基本包的主程式（只在 Windows 執行）')
    parser.add_argument('--frozen-expect', choices=FROZEN_EXPECT, default='rejected')
    args = parser.parse_args(argv)
    try:
        report = run_acceptance(template=args.template.resolve(), build_record=args.build_record.resolve(),
                                verify_record=args.verify_record.resolve(),
                                published=args.published_revisions.resolve(), zip_path=args.zip.resolve(),
                                run_id=args.run_id, run_attempt=args.run_attempt, commit=args.commit,
                                work=args.work.resolve(), report_path=args.report.resolve(),
                                frozen_exe=None if args.frozen_exe is None else args.frozen_exe.resolve(),
                                frozen_expect=args.frozen_expect)
    except AcceptanceError as exc:
        print(f'應用程式內驗收被拒絕：{exc}', file=sys.stderr)
        return 1
    except Exception as exc:  # 未預期錯誤只回報類別名稱。
        print(f'應用程式內驗收失敗：未預期的錯誤（{type(exc).__name__}），細節已隱藏。', file=sys.stderr)
        return 2
    summary = [dict(name=step['name'], passed=step['passed']) for step in report['steps']]
    print(json.dumps({'accepted': report['accepted'], 'steps': summary}, ensure_ascii=False))
    return 0 if report['accepted'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
