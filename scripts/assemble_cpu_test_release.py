"""用 B3-12b2 報告與本機檔案組裝未公開的 CPU 測試目錄。"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

from check_native_transfer import SCHEMA_VERSION as NATIVE_TRANSFER_SCHEMA_VERSION
from check_test_channel_isolation import SCHEMA_VERSION as ISOLATION_SCHEMA_VERSION
import cpu_test_build as plan_rules
from cpu_test_report_schema import ACCEPTANCE_SCHEMA_VERSION, REHEARSAL_SCHEMA_VERSION
import make_cpu_test_build_records as records

ROOT = Path(__file__).resolve().parents[1]
# 各產生器的版本獨立演進。演練與應用程式驗收共用純常數模組，以維持本機工具的標準函式庫界線。
REPORT_SCHEMAS = {
    'base-package-report.json': records.SCHEMA_VERSION,
    'build-record.json': records.SCHEMA_VERSION,
    'verify-record.json': records.SCHEMA_VERSION,
    'isolation-report.json': ISOLATION_SCHEMA_VERSION,
    'worker-isolation-report.json': records.SCHEMA_VERSION,
    'rehearsal-report.json': REHEARSAL_SCHEMA_VERSION,
    'cpu-test-acceptance-report.json': ACCEPTANCE_SCHEMA_VERSION,
    'native-transfer-report.json': NATIVE_TRANSFER_SCHEMA_VERSION,
}
REPORT_TYPES = {
    'isolation-report.json': 'test-channel-isolation',
    'worker-isolation-report.json': records.WORKER_REPORT_CHECK,
    'rehearsal-report.json': 'cpu-test-channel-rehearsal',
    'cpu-test-acceptance-report.json': 'cpu-test-in-app-acceptance',
    'native-transfer-report.json': 'cpu-test-native-transfer',
}
RUN_KEYS = ('run_id', 'run_attempt', 'commit')
README = """# MarkItDown 測試版草稿

這是本機組裝的未公開測試版。base/ 內是含四語 Tesseract 與 CPU 測試通道的基本安裝包。
cpu/ 內是同次建置的 CPU 選配元件 ZIP。請保留這組檔案並依 SHA256SUMS.txt 核對指紋。

目前尚未附上可供應用程式信任的簽署目錄，請等 B3-12c2 完成配對驗收後再匯入 CPU 元件。
建置與驗收報告來自 CI；乾淨機驗收、升級、回復與正式發布仍需另外確認。請勿公開分發。
請使用同次 CI 的原始建置報告，以及同一來源提交的建置計畫。組裝檢查的是所提供資料的一致性。
"""


class AssemblyError(Exception):
    """輸入或輸出不符合本機組裝契約。只回報固定訊息。"""


class Parser(argparse.ArgumentParser):
    def error(self, _message):
        raise AssemblyError('命令列參數不完整或無效。') from None


def require(condition, message):
    if not condition:
        raise AssemblyError(message) from None


def sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def fingerprint(value):
    return (isinstance(value, dict) and sha(value.get('sha256'))
            and type(value.get('bytes')) is int and value['bytes'] > 0)


def local_file(path):
    return path.is_file() and not path.is_symlink()


def read_record(path, expected_schema):
    require(local_file(path), '紀錄缺失或不是一般檔案。')
    with path.open('rb') as source:
        raw = source.read(records.MAX_ARTIFACT_BYTES + 1)
    require(len(raw) <= records.MAX_ARTIFACT_BYTES, '組裝紀錄超過大小上限。')
    try:
        value = records.parse_json(raw, '組裝紀錄')
    except records.RecordError:
        raise AssemblyError('組裝紀錄不是有效的 JSON。') from None
    require(isinstance(value, dict) and type(value.get('schema_version')) is int
            and value['schema_version'] == expected_schema, '組裝紀錄的格式版本不符。')
    return value, dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def validate_plan(plan, commit):
    # B3-12b2 報告只證明建置與驗收，四旗標須用與同一來源綁定的 B3-12a 計畫。
    require(plan_rules.CPU_PUBLIC_UPLOAD_ENABLED is False and plan.get('public_upload_enabled') is False
            and plan.get('publish_allowed') is False, '公開開關與本機組裝限制不符。')
    require(plan.get('check') == 'cpu-test-build-plan' and plan.get('candidate_source') == commit,
            '建置計畫種類或來源提交與報告不符。')
    control = plan.get('control_source')
    require(isinstance(control, str) and re.fullmatch(r'[0-9a-f]{40}', control)
            and sha(plan.get('registry_sha256')), '建置計畫缺少控制提交或登記表指紋。')
    profiles = plan.get('profiles')
    require(isinstance(profiles, dict) and set(profiles) == set(plan_rules.PROFILES),
            '建置計畫缺少基本包或 CPU 的旗標。')
    result = {}
    for profile in plan_rules.PROFILES:
        entry = profiles[profile]
        flags = entry.get('flags') if isinstance(entry, dict) else None
        require(isinstance(flags, dict) and set(flags) == set(plan_rules.FLAG_ORDER)
                and all(type(value) is bool for value in flags.values())
                and tuple(flags[key] for key in plan_rules.FLAG_ORDER) == plan_rules.EXPECTED_FLAGS[profile],
                '測試版四旗標與預期不符。')
        require(entry.get('review_file') == plan_rules.REVIEW_FILES[profile] and sha(entry.get('review_sha256')),
                '建置計畫缺少來源審閱指紋。')
        result[profile] = flags
    return result


def validate_reports(documents):
    base = documents['base-package-report.json']
    build = documents['build-record.json']
    verify = documents['verify-record.json']
    require(base.get('check') == records.BASE_CHECK, '基本包報告種類不符。')
    try:
        run = records.check_run(*(base.get(key) for key in RUN_KEYS))
    except records.RecordError:
        raise AssemblyError('建置報告的提交或執行編號格式不符。') from None
    for report, kind, producer in ((build, 'build', records.PRODUCER_BUILD), (verify, 'verify', records.PRODUCER_VERIFY)):
        require(set(report) == records.RECORD_KEYS and report['record'] == kind and report['producer'] == producer,
                'CPU 建置或驗證紀錄的格式不符。')
        require(all(report[key] == run[key] for key in RUN_KEYS), '建置報告的提交或執行編號不一致。')
    require(all(build[key] == verify[key] for key in records.BINDING_KEYS)
            and build['component_id'] == records.COMPONENT_ID and build['platform'] == 'windows'
            and build['architecture'] == 'x86_64' and sha(build['template_sha256']),
            'CPU 建置與驗證紀錄不一致。')

    profile = base.get('profile')
    version = profile.get('source_version') if isinstance(profile, dict) else None
    require(isinstance(version, str) and re.fullmatch(r'[0-9][A-Za-z0-9.+-]{0,63}', version)
            and profile.get('bundle_name') == records.BASE_BUNDLE_NAME and profile.get('platform') == 'windows'
            and profile.get('test_channel') == records.TEST_CHANNEL and profile.get('native_ocr_integrated') is True,
            '基本包未符合四語 CPU 測試通道規格。')
    lifecycle = base.get('lifecycle')
    base_isolation = base.get('isolation')
    require(isinstance(lifecycle, dict) and set(lifecycle) == set(records.BASE_LIFECYCLE_TRUE + records.BASE_LIFECYCLE_NULL)
            and all(lifecycle[key] is True for key in records.BASE_LIFECYCLE_TRUE)
            and all(lifecycle[key] is None for key in records.BASE_LIFECYCLE_NULL)
            and isinstance(base_isolation, dict) and base_isolation.get('accepted') is True
            and base_isolation.get('channel') == records.TEST_CHANNEL,
            '基本包的建置、隔離或安裝驗收不符。')
    # 測試通道基本包報告的 release_ready 恆為 False；這與 gates 的 release_ready 旗標不同（後者 base 已為 True），不要混為一談。
    require(all(base.get(key) is False for key in ('setup_uploaded', 'zip_uploaded', 'release_ready', 'clean_machine_accepted')),
            '基本包報告的上傳或驗收旗標不符。')

    setup = base.get('setup')
    package = build.get('package')
    cpu = base.get('cpu_zip')
    require(fingerprint(setup) and setup.get('file_name') == f'MarkItDownBase-Setup-{version}-windows-x64.exe',
            '基本包安裝檔的指紋紀錄不符。')
    require(fingerprint(package) and fingerprint(cpu)
            and package.get('file_name') == records.PACKAGE_FILE_NAME
            and all(type(cpu.get(key)) is type(package[key]) and cpu[key] == package[key]
                    for key in ('file_name', 'bytes', 'sha256')), 'CPU ZIP 的指紋紀錄不一致。')
    files = build['files']
    require(isinstance(files, list) and 0 < len(files) <= records.MAX_FILES
            and all(isinstance(item, dict) and sha(item.get('sha256'))
                    and type(item.get('size')) is int and item['size'] >= 0 for item in files)
            and type(cpu.get('files')) is int and cpu['files'] == len(files)
            and type(cpu.get('unpacked_bytes')) is int and cpu['unpacked_bytes'] == sum(item['size'] for item in files),
            'CPU ZIP 成員數或解壓長度與紀錄不符。')

    # 這些報告沒有 run 欄位。檢查本身結果，並把本次讀到的指紋留給查核者。
    for filename, check in REPORT_TYPES.items():
        report = documents[filename]
        require(report.get('check') == check and report.get('accepted') is True, '建置或驗收報告未通過。')
    isolation = documents['isolation-report.json']
    require(isolation.get('expected') == isolation.get('declared') == records.TEST_CHANNEL,
            '基本包的測試通道隔離報告不符。')
    worker = documents['worker-isolation-report.json']
    require(worker.get('expected') == 'none' and worker.get('module_present') is False
            and worker.get('key_present') is False, 'CPU worker 的隔離報告不符。')
    rehearsal = documents['rehearsal-report.json']
    require(type(rehearsal.get('revision')) is int and rehearsal['revision'] == int(run['run_id'])
            and rehearsal.get('pairing_matches') is True, 'CPU 演練的版次或配對結果不符。')
    frozen = documents['cpu-test-acceptance-report.json'].get('frozen')
    require(isinstance(frozen, dict) and frozen.get('checked') is True and frozen.get('passed') is True
            and frozen.get('expect') == 'rejected', '凍結程式的測試通道拒絕驗收不符。')
    return run, version, setup, package


def copy_verified(source, target, expected):
    # 同一串位元組同時計算指紋與寫入，避免驗完之後再複製到另一組內容。
    require(local_file(source), '安裝檔或 CPU ZIP 缺失或不是一般檔案。')
    digest, size = hashlib.sha256(), 0
    with source.open('rb') as incoming, target.open('xb') as outgoing:
        while chunk := incoming.read(records.CHUNK):
            size += len(chunk)
            require(size <= expected['bytes'], '安裝檔或 CPU ZIP 的雜湊或長度不符。')
            digest.update(chunk)
            outgoing.write(chunk)
    require(size == expected['bytes'] and digest.hexdigest() == expected['sha256'],
            '安裝檔或 CPU ZIP 的雜湊或長度不符。')


def write_text(path, text):
    with path.open('x', encoding='utf-8', newline='\n') as output:
        output.write(text)


def assemble(*, artifact, plan, setup, cpu_zip, output):
    # 拒絕 Windows UNC 等網路路徑。輸出位於本機 repo 之外的新目錄。
    require(all(not str(path.absolute()).startswith(('//', '\\\\')) for path in (artifact, plan, setup, cpu_zip, output)),
            '組裝只能使用本機路徑。')
    require(not output.exists() and not output.is_symlink(), '輸出目錄已存在，拒絕覆寫。')
    output = output.resolve()
    require(not output.is_relative_to(ROOT), '輸出目錄必須位於專案工作樹之外。')
    require(output.parent.is_dir(), '輸出目錄的上層目錄不存在或不是資料夾。')
    require(artifact.is_dir() and not artifact.is_symlink(), '建置報告目錄缺失或不是一般目錄。')
    require({path.name for path in artifact.iterdir()} == records.BUILD_ARTIFACT_FILES,
            '建置報告目錄缺少或多出檔案。')
    documents, evidence = {}, {}
    for name in sorted(records.BUILD_ARTIFACT_FILES):
        documents[name], evidence[name] = read_record(artifact / name, REPORT_SCHEMAS[name])
    run, version, setup_receipt, zip_receipt = validate_reports(documents)
    plan_data, plan_fingerprint = read_record(plan, plan_rules.SCHEMA_VERSION)
    flags = validate_plan(plan_data, run['commit'])

    # 先在輸出旁的暫存目錄核對及組裝。僅在通過後建立目標，並以獨占 mkdir 避免覆寫。
    with TemporaryDirectory(prefix='.markitdown-assemble-', dir=output.parent) as temporary:
        stage = Path(temporary)
        paths = {'base': 'base/' + setup_receipt['file_name'], 'cpu': 'cpu/' + zip_receipt['file_name']}
        for profile, source, receipt in (('base', setup, setup_receipt), ('cpu', cpu_zip, zip_receipt)):
            target = stage / paths[profile]
            target.parent.mkdir()
            copy_verified(source, target, receipt)
        write_text(stage / 'README.md', README)
        readme = README.encode('utf-8')
        files = {
            paths['base']: {key: setup_receipt[key] for key in ('sha256', 'bytes')},
            paths['cpu']: {key: zip_receipt[key] for key in ('sha256', 'bytes')},
            'README.md': dict(sha256=hashlib.sha256(readme).hexdigest(), bytes=len(readme)),
        }
        info = dict(schema_version=1, **run, source_version=version, flags=flags, files=files,
                    build_reports=evidence, plan=plan_fingerprint, public_upload_enabled=False,
                    catalog_included=False, published=False, test_only=True)
        info_text = json.dumps(info, ensure_ascii=False, sort_keys=True, indent=2) + '\n'
        write_text(stage / 'BUILD-INFO.json', info_text)
        sums = {name: entry['sha256'] for name, entry in files.items()}
        sums['BUILD-INFO.json'] = hashlib.sha256(info_text.encode('utf-8')).hexdigest()
        write_text(stage / 'SHA256SUMS.txt', ''.join(f'{digest}  {name}\n' for name, digest in sorted(sums.items())))
        try:
            output.mkdir()
        except FileExistsError:
            raise AssemblyError('輸出目錄已存在，拒絕覆寫。') from None
        try:
            for path in sorted(stage.iterdir()):
                path.rename(output / path.name)
        except OSError:
            shutil.rmtree(output)
            raise


def main(argv=None):
    parser = Parser(description=__doc__)
    parser.add_argument('--artifact-dir', type=Path, required=True, help='解壓後的 cpu-test-build-records 目錄')
    parser.add_argument('--plan', type=Path, required=True, help='同一來源提交的 B3-12a 建置計畫 JSON')
    parser.add_argument('--setup', type=Path, required=True)
    parser.add_argument('--cpu-zip', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    try:
        args = parser.parse_args(argv)
        assemble(artifact=args.artifact_dir, plan=args.plan, setup=args.setup, cpu_zip=args.cpu_zip, output=args.output)
    except AssemblyError as error:
        print(f'組裝被拒：{error}', file=sys.stderr)
        return 1
    except (OSError, ValueError, RuntimeError):
        print('組裝被拒：無法安全讀寫組裝檔案。', file=sys.stderr)
        return 1
    print('本機測試目錄已組裝。')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
