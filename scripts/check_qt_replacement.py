"""hosted Windows 上用不同 Qt6Core bytes 驗 frozen GUI，暫存副本不作為產品。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import traceback
import urllib.request
import zipfile

from build_provenance import sha256

ROOT = Path(__file__).resolve().parents[1]
INPUT = 'packaging/qt/6.12.0/replacement-input.json'


def extract_replacement(wheel, destination, record):
    """只抽出已釘 hash 的 Core DLL，不安裝 PyQt、不改依賴鎖檔或正式 bundle。"""
    if wheel.stat().st_size != record['bytes'] or sha256(wheel) != record['sha256']:
        raise ValueError('Replacement wheel fingerprint differs')
    with zipfile.ZipFile(wheel) as archive:
        data = archive.read(record['member'])
    if len(data) != record['member_bytes'] or hashlib.sha256(data).hexdigest() != record['member_sha256']:
        raise ValueError('Replacement DLL fingerprint differs')
    destination.write_bytes(data)


def validate_success(value, expected_path, expected_hash):
    """視窗與正常退出之外，必須載入本次副本內的正確 DLL，不能偷偷借宿主 Qt。"""
    if (value.get('opened') is not True or value.get('normal_exit') is not True or value.get('returncode') != 0
            or value.get('qt_core', {}).get('sha256') != expected_hash
            or Path(value.get('qt_core', {}).get('path', '')).resolve() != expected_path.resolve()):
        raise ValueError('Frozen GUI did not load the expected Qt6Core')


def validate_missing(returncode, log, *, core_absent_before, core_absent_after):
    """缺 Core 控制組：判定依據是「啟動前後 Core 都確實不存在」且「程序非 0 結束」（逾時由呼叫端判為失敗）。

    回傳 loader_message_observed：log 是否含 Qt6Core／QtCore 字樣，只供記錄，不是通過條件。
    原因：基本包已改為視窗模式（console=False），未處理的載入錯誤可能完全不寫輸出；
    若要求 log 字樣，驗收會因無輸出而誤判失敗（PR 137 的 hosted 驗證即因此逾時）。
    """
    if core_absent_before is not True or core_absent_after is not True:
        raise ValueError('Qt6Core.dll was present during the missing-Core control')
    if type(returncode) is not int or returncode == 0:
        raise ValueError('Missing Qt6Core control did not exit with a failure code')
    return bool(re.search(r'Qt(?:6)?Core', log, re.I))


def validate_report(report, record, original_hash, input_hash):
    """保存後可在 Linux 重驗 Windows 結果契約；不把重驗本身記成 Windows 執行。"""
    if (report.get('check') != 'qt-replacement' or report.get('schema_version') != 1
            or report.get('platform') != 'win32' or report.get('hosted_ci') is not True
            or report.get('accepted') is not True or report.get('original_bundle_unchanged') is not True
            or any(report.get(k) is not False for k in ('clean_machine_accepted', 'physical_machine_accepted',
                'gpu_executed', 'redistribution_approved', 'release_ready'))
            or 'error' in report or report.get('original_sha256') != original_hash
            or report.get('replacement_sha256') != record['member_sha256']
            or report.get('input_sha256') != input_hash or original_hash == record['member_sha256']):
        raise ValueError('Qt replacement report is not accepted Windows evidence')
    phases = report['phases']
    if set(phases) != {'baseline', 'replaced', 'missing', 'restored'}:
        raise ValueError('Qt replacement phase coverage differs')
    paths = set()
    for label, digest in [('baseline', original_hash), ('replaced', record['member_sha256']), ('restored', original_hash)]:
        phase = phases[label]
        path = phase['qt_core']['path'].replace('\\', '/')
        if (phase.get('opened') is not True or phase.get('normal_exit') is not True
                or type(phase.get('returncode')) is not int or phase['returncode'] != 0
                or phase['qt_core']['sha256'] != digest
                or not path.endswith('/_internal/PySide6/Qt6Core.dll')):
            raise ValueError('Qt replacement successful phase differs')
        paths.add(path)
    missing = phases['missing']
    # 較新的欄位為選配：舊報告（視窗模式前保存的證據）沒有這些欄位，仍須能重驗；出現時必須符合。
    if (len(paths) != 1 or type(missing.get('returncode')) is not int or missing['returncode'] == 0
            or missing.get('expected_loader_failure') is not True
            or not re.fullmatch('[0-9a-f]{64}', missing.get('log_sha256', ''))
            or any(missing[key] is not True for key in ('core_absent_before', 'core_absent_after') if key in missing)
            or ('loader_message_observed' in missing and type(missing['loader_message_observed']) is not bool)):
        raise ValueError('Qt replacement missing-Core control differs')
    if 'timeout_diagnostics' in report:
        validate_timeout_diagnostics(report['timeout_diagnostics'])


MISSING_TIMEOUT_SECONDS = 45
MAX_DIAGNOSTIC_ITEMS = 8
MAX_DIAGNOSTIC_PROCESSES = 12
MAX_DIAGNOSTIC_TEXT = 120


class MissingControlTimeout(ValueError):
    """缺 Core 控制程序逾時：仍是失敗（不能當通過）；diagnostics 是有界的現場摘要，供判斷卡在哪裡。"""

    def __init__(self, diagnostics):
        super().__init__(f'Missing Qt6Core control did not exit within {MISSING_TIMEOUT_SECONDS} seconds; '
                         'see timeout_diagnostics')
        self.diagnostics = diagnostics


def _short(value):
    return str(value)[:MAX_DIAGNOSTIC_TEXT]


def _bounded(row):
    """任何進入摘要的字串都截到上限，不依賴收集器自己截斷。"""
    return {key: _short(value) if isinstance(value, str) else value for key, value in row.items()}


def collect_process_rows(root_pid):
    """程序樹（根與所有後代）的名稱與 pid。刻意不記錄命令列，避免 runner 路徑進入公開摘要。"""
    import psutil
    root = psutil.Process(root_pid)
    rows = []
    for process in [root, *root.children(recursive=True)]:
        try:
            rows.append(dict(pid=process.pid, name=_short(process.name())))
        except psutil.Error:
            continue  # 診斷期間程序可能已結束，忽略即可。
    return rows


def collect_window_rows(pids):
    """以 Win32 列舉可見頂層視窗的標題與類別。已無回應的視窗跳過標題讀取（讀取可能被卡住）。"""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    rows = []

    def visit(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        hung = bool(user32.IsHungAppWindow(hwnd))
        title = ctypes.create_unicode_buffer(256)
        if not hung:
            user32.GetWindowTextW(hwnd, title, 256)
        klass = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, klass, 256)
        rows.append(dict(pid=int(pid.value), owned=int(pid.value) in pids, hung=hung,
                         title=_short(title.value), class_name=_short(klass.value)))
        return True

    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(visit)
    user32.EnumWindows(callback, 0)
    return rows


def timeout_diagnostics(root_pid, *, process_rows=None, window_rows=None, log_bytes=None):
    """逾時現場摘要（有界）。收集器失敗只記入 collection_notes，不遮蔽逾時這個失敗本身。"""
    notes = []
    if process_rows is None:
        try:
            process_rows = collect_process_rows(root_pid)
        except Exception as exc:  # 診斷本身不可以改變判定結果。
            process_rows = []
            notes.append('process: ' + type(exc).__name__)
    if window_rows is None:
        try:
            window_rows = collect_window_rows({row['pid'] for row in process_rows} | {root_pid})
        except Exception as exc:
            window_rows = []
            notes.append('window: ' + type(exc).__name__)
    owned = [_bounded(row) for row in window_rows if row.get('owned')]
    others = [_bounded(row) for row in window_rows if not row.get('owned')]
    return dict(root_pid=int(root_pid), process_count=len(process_rows),
                processes=[_bounded(row) for row in process_rows[:MAX_DIAGNOSTIC_PROCESSES]],
                window_count=len(window_rows),
                owned_windows=owned[:MAX_DIAGNOSTIC_ITEMS],
                other_visible_windows=others[:MAX_DIAGNOSTIC_ITEMS],
                log_bytes=log_bytes,
                collection_notes=notes)


def terminate_tree(child):
    """逾時後終止整棵程序樹；先記下後代，避免根程序先結束後後代脫離追蹤。"""
    try:
        import psutil
        victims = psutil.Process(child.pid).children(recursive=True)
    except Exception:
        victims = []
    for victim in victims:
        try:
            victim.kill()
        except Exception:
            pass
    try:
        child.kill()
    except OSError:
        pass
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def run_missing_control(app, environment, work, reports, *, timeout=MISSING_TIMEOUT_SECONDS,
                        popen=subprocess.Popen, clock=time.monotonic, pause=time.sleep,
                        diagnose=timeout_diagnostics, terminate=terminate_tree):
    """啟動缺 Core 的凍結程式並等待結束，回傳 (returncode, 輸出文字)。

    輸出直接導向檔案而非 PIPE：孫程序若持有管線，communicate 會一直等到它結束。
    逾時一律拋出 MissingControlTimeout（仍是失敗），並在終止前寫出現場摘要。
    popen／clock／pause／diagnose／terminate 為測試注入點，正式呼叫使用預設值。
    """
    log_path = reports / 'missing.log'
    with log_path.open('wb') as log:
        child = popen([str(app.resolve())], cwd=work, env=environment, stdout=log, stderr=subprocess.STDOUT)
        deadline = clock() + timeout
        while child.poll() is None and clock() < deadline:
            pause(0.2)
        if child.poll() is None:
            # 逾時時子程序仍在跑；記下它到目前為止寫入日誌的位元組數，判斷是否還在輸出。
            diagnostics = diagnose(child.pid)
            diagnostics['log_bytes'] = log_path.stat().st_size
            (reports / 'missing-timeout-diagnostics.json').write_text(
                json.dumps(diagnostics, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            terminate(child)
            raise MissingControlTimeout(diagnostics)
    return child.returncode, log_path.read_text(encoding='utf-8', errors='replace')


def validate_timeout_diagnostics(value):
    """逾時診斷是選配欄位：只檢查形狀與上限，確保公開摘要有界、只含固定欄位。"""
    keys = {'root_pid', 'process_count', 'processes', 'window_count', 'owned_windows',
            'other_visible_windows', 'log_bytes', 'collection_notes'}
    if (not isinstance(value, dict) or set(value) != keys or type(value['root_pid']) is not int
            or (value['log_bytes'] is not None and type(value['log_bytes']) is not int)
            or type(value['process_count']) is not int or type(value['window_count']) is not int
            or not isinstance(value['collection_notes'], list)
            or not isinstance(value['processes'], list) or len(value['processes']) > MAX_DIAGNOSTIC_PROCESSES
            or not isinstance(value['owned_windows'], list) or len(value['owned_windows']) > MAX_DIAGNOSTIC_ITEMS
            or not isinstance(value['other_visible_windows'], list)
            or len(value['other_visible_windows']) > MAX_DIAGNOSTIC_ITEMS):
        raise ValueError('Qt replacement timeout diagnostics differs')
    for row in value['processes'] + value['owned_windows'] + value['other_visible_windows']:
        if not isinstance(row, dict) or any(not isinstance(item, (int, str, bool)) or len(str(item)) > MAX_DIAGNOSTIC_TEXT
                                            for item in row.values()):
            raise ValueError('Qt replacement timeout diagnostics differs')


def check(bundle, work, reports, *, root=ROOT):
    if work.exists() or reports.exists():
        raise FileExistsError('Qt replacement outputs must be new')
    work.mkdir(parents=True)
    reports.mkdir(parents=True)
    report = dict(schema_version=1, check='qt-replacement', accepted=False, platform=sys.platform,
        hosted_ci=os.environ.get('GITHUB_ACTIONS') == 'true', clean_machine_accepted=False,
        physical_machine_accepted=False, gpu_executed=False, redistribution_approved=False,
        release_ready=False, input_sha256=sha256(Path(root)/INPUT), phases={})
    original = bundle/'_internal/PySide6/Qt6Core.dll'
    before = None
    try:
        if sys.platform != 'win32' or os.environ.get('GITHUB_ACTIONS') != 'true':
            raise ValueError('Qt replacement acceptance requires hosted Windows CI')
        # 控制端先在未安裝 app 的宿主 Python 啟動；只有已建置的隔離子程序才需要 app 匯入。
        from check_windows_base import gui_check, native_environment
        before = sha256(original)
        report['original_sha256'] = before
        record = json.loads((Path(root)/INPUT).read_text(encoding='utf-8'))
        if record['member_sha256'] == before:
            raise ValueError('Replacement DLL must have different bytes')
        wheel = work/record['wheel']
        # 固定 HTTPS 測試輸入；實際下載完整位元組與內部 DLL 各自驗 hash。
        if not record['url'].startswith('https://files.pythonhosted.org/packages/'):
            raise ValueError('Unexpected replacement input host')
        with urllib.request.urlopen(record['url'], timeout=90) as response, wheel.open('wb') as stream:
            shutil.copyfileobj(response, stream)
        replacement = work/'replacement.dll'
        extract_replacement(wheel, replacement, record)
        target = work/'bundle'
        shutil.copytree(bundle, target)
        core = target/'_internal/PySide6/Qt6Core.dll'
        app = target/'MarkItDownBase.exe'
        environment = native_environment()
        report['replacement_sha256'] = record['member_sha256']
        for label, digest in [('baseline', before), ('replaced', record['member_sha256']), ('restored', before)]:
            report['active_phase'] = label
            if label == 'replaced':
                shutil.copyfile(replacement, core)
            if label == 'restored':
                report['active_phase'] = 'missing'
                core.unlink()
                # 啟動前後都要確認 Core 確實缺席，避免控制組其實仍載入了 DLL。
                core_absent_before = not core.exists()
                import ctypes
                kernel = ctypes.windll.kernel32
                old_mode = kernel.SetErrorMode(0x0001 | 0x8000)
                try:
                    returncode, text = run_missing_control(app, {**environment,
                        'LOCALAPPDATA': str(work/'missing-settings')}, work, reports)
                except MissingControlTimeout as exc:
                    report['timeout_diagnostics'] = exc.diagnostics
                    raise
                finally:
                    kernel.SetErrorMode(old_mode)
                core_absent_after = not core.exists()
                loader_observed = validate_missing(returncode, text, core_absent_before=core_absent_before,
                                                   core_absent_after=core_absent_after)
                # expected_loader_failure 的意思是「控制組的預期：Core 缺席且程序非 0 結束」；loader 字樣另記於 loader_message_observed。
                report['phases']['missing'] = dict(returncode=returncode, log_sha256=sha256(reports/'missing.log'),
                    expected_loader_failure=True, core_absent_before=core_absent_before,
                    core_absent_after=core_absent_after, loader_message_observed=loader_observed)
                shutil.copyfile(original, core)
                report['active_phase'] = label
            phase = reports/label
            phase.mkdir()
            result = gui_check(app.resolve(), work.resolve(), phase, environment)
            validate_success(result, core, digest)
            report['phases'][label] = result
        report['original_bundle_unchanged'] = sha256(original) == before
        if not report['original_bundle_unchanged']:
            raise ValueError('Production bundle changed during replacement test')
        report['accepted'] = True
        validate_report(report, record, before, report['input_sha256'])
    except Exception as exc:
        report['accepted'] = False
        report['error'] = type(exc).__name__+': '+str(exc)
        phase = report.get('active_phase')
        log = reports/str(phase)/'gui.log'
        if log.is_file():
            report['error_log_tail'] = log.read_text(encoding='utf-8', errors='replace')[-500:]
        (reports/'error.log').write_text(traceback.format_exc(), encoding='utf-8')
    finally:
        if before is not None:
            report['original_bundle_unchanged'] = sha256(original) == before
        (reports/'qt-replacement.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return report


def publish(report):
    """只公開小型驗收 metadata；wheel、DLL 與暫存執行檔均在 reports 外。"""
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        message = json.dumps(report, ensure_ascii=False, separators=(',', ':'))
        if len(message.encode('utf-8')) > 3900 and 'timeout_diagnostics' in report:
            # 診斷只為了讓失敗可判讀；超出預算時省略，完整摘要仍在 reports 的 missing-timeout-diagnostics.json。
            report = {key: value for key, value in report.items() if key != 'timeout_diagnostics'}
            report['timeout_diagnostics_omitted'] = True
            message = json.dumps(report, ensure_ascii=False, separators=(',', ':'))
        if len(message.encode('utf-8')) > 3900:
            raise ValueError('Qt replacement summary exceeds annotation budget')
        print('::notice title=Qt replacement::'+message.replace('%', '%25').replace('\n', '%0A').replace('\r', '%0D'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--reports', type=Path, required=True)
    args = parser.parse_args()
    result = check(args.bundle, args.work, args.reports)
    publish(result)
    raise SystemExit(0 if result['accepted'] else 1)
