"""CPU 測試包單次公開與結案驗證樁。

以標準輸入讀取呼叫端整理的 JSON。清單只列指定 workflow 在 main 的手動執行，
包含取消和失敗的 run。complete 必須涵蓋全部分頁與產品查核。結案的 live_previous_revision
由呼叫端從當前 main 取得，與收據內的前值分開驗證。輸入的真實性須由後續接線確認。
未接線，待使用者授權上傳後才由後續階段接入。
"""

import argparse
from datetime import datetime
import json
import re
import sys


WORKFLOW_PATH = '.github/workflows/windows-cpu-test-catalog.yml'
MAX_INPUT_BYTES = 2 * 1024 * 1024
MAX_RUN_ID = 10**18 - 1
# 本機工具只用標準函式庫。測試核對此下限與隔離的簽署腳本一致。
MINIMUM_REVISION = 1


class GuardError(Exception):
    """以固定中文提示回報拒絕原因。"""


def require(condition, message):
    if not condition:
        raise GuardError(message) from None


def exact_object(value, keys, message):
    require(isinstance(value, dict) and set(value) == set(keys), message)


def valid_number(value, minimum=0):
    return type(value) is int and minimum <= value <= MAX_RUN_ID


def valid_sha(value, length):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{' + str(length) + r'}', value) is not None


def first_attempt(value):
    return type(value) is int and value == 1


def validate_single_run(request):
    """核對當前開啟提交、前值，以及同一開啟提交只有一個已安排的手動 run。"""
    exact_object(request, ('opening_commit', 'live_main', 'upload_enabled', 'previous_revision',
                           'live_previous_revision', 'run_id', 'run_attempt', 'run_listing'),
                 '單次執行輸入欄位不符。')
    opening = request['opening_commit']
    live_main = request['live_main']
    require(valid_sha(opening, 40) and valid_sha(live_main, 40), '開啟提交或主分支提交格式不符。')
    require(opening == live_main, '主分支已離開本次公開的開啟提交。')
    require(request['upload_enabled'] is True, '公開開關未明確啟用。')
    previous = request['previous_revision']
    live_previous = request['live_previous_revision']
    run_id = request['run_id']
    require(valid_number(previous) and valid_number(live_previous) and previous == live_previous,
            '預期的已公開版次與目前前值不符。')
    require(valid_number(run_id, MINIMUM_REVISION) and run_id > previous, '本次版次未嚴格高於前值。')
    require(first_attempt(request['run_attempt']), '只允許第一次執行。')

    listing = request['run_listing']
    exact_object(listing, ('workflow_path', 'complete', 'total_count', 'workflow_runs', 'product_artifact_count'),
                 '手動執行清單缺少完整的查核資料。')
    runs = listing['workflow_runs']
    require(listing['workflow_path'] == WORKFLOW_PATH and listing['complete'] is True
            and isinstance(runs, list) and valid_number(listing['total_count'])
            and listing['total_count'] == len(runs), '無法確認手動執行清單完整且屬於指定流程。')
    product_count = listing['product_artifact_count']
    require(type(product_count) is int and product_count == 0, '已有產品或無法確認產品狀態。')

    seen = set()
    matching = []
    for run in runs:
        exact_object(run, ('id', 'run_attempt', 'event', 'head_branch', 'head_sha'), '手動執行紀錄欄位不符。')
        identifier = run['id']
        require(valid_number(identifier, 1) and valid_number(run['run_attempt'], 1)
                and valid_sha(run['head_sha'], 40) and run['event'] == 'workflow_dispatch'
                and run['head_branch'] == 'main', '手動執行紀錄與指定範圍不符。')
        require(identifier not in seen, '手動執行清單含重複紀錄。')
        seen.add(identifier)
        if run['head_sha'] == opening:
            matching.append(run)
    # 取消或失敗的執行也已使用窗口。呼叫端不得先按執行結果篩除。
    require(len(matching) == 1 and matching[0]['id'] == run_id
            and first_attempt(matching[0]['run_attempt']), '無法確認本次為唯一的首次手動執行。')


def valid_expiry(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', value):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def validate_closeout(request):
    """核對收據的結案意圖。逾期或事後下架仍可憑曾公開的證據結案。"""
    exact_object(request, ('live_previous_revision', 'receipt'), '結案輸入欄位不符。')
    receipt = request['receipt']
    exact_object(receipt, ('candidate_source', 'control_source', 'run_id', 'run_attempt', 'catalog_revision',
                           'previous_revision', 'next_revision', 'artifact', 'setup_sha256', 'cpu_zip_sha256',
                           'api_check', 'status', 'close_switch', 'keep_pending'), '結案收據欄位不符。')
    require(valid_sha(receipt['candidate_source'], 40) and valid_sha(receipt['control_source'], 40),
            '結案收據的來源或開啟提交格式不符。')
    run_id = receipt['run_id']
    require(valid_number(run_id, MINIMUM_REVISION) and first_attempt(receipt['run_attempt']),
            '結案收據必須對應第一次執行。')
    revision = receipt['catalog_revision']
    previous = receipt['previous_revision']
    next_revision = receipt['next_revision']
    live_previous = request['live_previous_revision']
    require(valid_number(live_previous) and valid_number(previous) and previous == live_previous,
            '結案收據的前值與目前已公開版次不符。')
    require(valid_number(revision, MINIMUM_REVISION) and revision == run_id and revision > previous
            and valid_number(next_revision) and next_revision >= previous, '結案版次倒退或與執行編號不符。')
    require(receipt['close_switch'] is True and type(receipt['keep_pending']) is bool, '結案開關或未決紀錄設定不符。')

    artifact = receipt['artifact']
    if artifact is not None:
        exact_object(artifact, ('id', 'digest', 'size_in_bytes', 'expires_at'), '產物收據欄位不符。')
        digest = artifact['digest']
        require(valid_number(artifact['id'], 1) and valid_number(artifact['size_in_bytes'], 1)
                and isinstance(digest, str) and digest.startswith('sha256:') and valid_sha(digest[7:], 64)
                and valid_expiry(artifact['expires_at']), '產物收據的編號、雜湊、大小或到期日格式不符。')
    for digest in (receipt['setup_sha256'], receipt['cpu_zip_sha256']):
        require(digest is None or valid_sha(digest, 64), '安裝檔或 CPU ZIP 的雜湊格式不符。')

    api = receipt['api_check']
    exact_object(api, ('workflow_path', 'head_sha', 'run_id', 'run_attempt', 'complete', 'publication', 'artifact_id'),
                 '對帳紀錄欄位不符。')
    artifact_id = api['artifact_id']
    require(api['workflow_path'] == WORKFLOW_PATH and api['head_sha'] == receipt['control_source']
            and valid_number(api['run_id'], 1) and api['run_id'] == run_id and first_attempt(api['run_attempt'])
            and type(api['complete']) is bool and api['publication'] in ('published', 'not_published', 'unknown')
            and (artifact_id is None or (valid_number(artifact_id, 1)
                                         and artifact is not None and artifact_id == artifact['id'])),
            '對帳紀錄與本次執行或產物不符。')

    status = receipt['status']
    if status == 'success':
        require(api['complete'] and api['publication'] == 'published' and artifact_id is not None
                and receipt['setup_sha256'] is not None and receipt['cpu_zip_sha256'] is not None
                and next_revision == revision and not receipt['keep_pending'],
                '公開成功的收據必須證明曾公開、提高版次並結清。')
    elif status == 'failed':
        require(api['complete'] and api['publication'] == 'not_published' and artifact is None
                and next_revision == previous and not receipt['keep_pending'],
                '失敗收據必須確認從未公開、維持版次並結清。')
    elif status == 'unknown':
        require(api['publication'] == 'unknown' and next_revision == previous and receipt['keep_pending'],
                '結果不明時必須維持版次並保留未決紀錄。')
    else:
        raise GuardError('結案結果狀態不符。') from None


def unique_fields(pairs):
    value = dict(pairs)
    require(len(value) == len(pairs), 'JSON 含重複欄位。')
    return value


def reject_constant(_name):
    raise GuardError('JSON 含非標準數值。') from None


class GuardParser(argparse.ArgumentParser):
    def error(self, _message):
        raise GuardError('請指定單次執行或結案驗證模式。') from None


def main(argv=None):
    parser = GuardParser(description='從標準輸入讀取單次執行或結案驗證樁 JSON。')
    checks = {'single-run': validate_single_run, 'closeout': validate_closeout}
    parser.add_argument('mode', choices=checks)
    try:
        args = parser.parse_args(argv)
        raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
        require(len(raw) <= MAX_INPUT_BYTES, '驗證輸入超過大小上限。')
        try:
            value = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields, parse_constant=reject_constant)
        except (ValueError, RecursionError):
            raise GuardError('驗證輸入不是有效的 UTF-8 JSON。') from None
        checks[args.mode](value)
    except GuardError as error:
        print(f'驗證被拒：{error}', file=sys.stderr)
        return 1
    except OSError:
        print('驗證被拒：無法讀取驗證輸入。', file=sys.stderr)
        return 1
    print('驗證樁檢查通過。')
    return 0


if __name__ == '__main__':
    # Windows 重導輸出時仍使用 UTF-8，讓固定中文診斷不依賴主機的預設編碼。
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    raise SystemExit(main())
