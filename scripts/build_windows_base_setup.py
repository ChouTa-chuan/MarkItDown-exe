"""日常 Windows 電腦用的「只建置、不安裝」基本包 Setup 建置器。

責任：重現 run_windows_base_ci.py 的建置步驟，編譯
MarkItDownBase-Setup-<版本>-windows-x64.exe，並寫出 reports/build-only-summary.json。
全程不安裝、不修復、不移除，不寫登錄檔，不建立開始功能表捷徑；子程序的 LOCALAPPDATA
重導到輸出目錄內；不上傳、不簽署、不建立 Release 或 tag。

為何不呼叫 check_windows_base_installer.py：它的 check() 只允許可拋棄的 GitHub Actions 帳戶執行，
而且會真的安裝、修復與移除，並寫入登錄檔與開始功能表。本腳本只沿用它的 catalog、
transition rules 與 ISCC 編譯這段，呼叫方式與 check() 相同，安裝與移除階段完全不納入。

不以偽造 CI 環境變數繞過護欄：本腳本不讀取、也不設定任何 CI 識別變數。

GitHub 專屬步驟的處理（明列於摘要的 steps，略過不等於通過）：
- Qt 來源與 OpenSSL 註記的 publish：只在 CI 輸出註記，本機只複製 JSON 到 reports。
- qt-replacement：只能在託管 Windows CI 執行，本機沒有對等做法，略過。
離線驗收 check_windows_base.py 預設不執行：它會啟動 frozen 程式，並可能開啟視窗。Qt 的
AppLocalDataLocation 由系統已知資料夾取得，不受 LOCALAPPDATA 環境變數影響，因此無法保證
不碰真正的 LocalAppData。需要時以 --run-acceptance 明確開啟。

限制：只接受真正 Windows CPython 3.12；Linux 只能跑測試，不能產生 Setup。
只產生正式建置；MARKITDOWN_BASE_CHANNEL 若設為 cpu-test 即拒絕，避免測試包被當成正式 Setup。
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
# 與 check_windows_base_installer.py 相同：catalog 與 transition 模組只依賴標準庫及 src 內的契約。
sys.path.insert(0, str(ROOT/'src'))
sys.path.insert(0, str(ROOT/'scripts'))

import base_channel
from base_install_catalog import CATALOG, create, verify
from base_install_transition import write_rules
from cryptography_notice import REPORT as CRYPTO_REPORT
from desktop_app.native_assets import file_hash
from qt_sources import STAGED as QT_SOURCES

PROFILE_LOCK = 'packaging/profiles/base-windows-build.txt'
BASE_SPEC = 'packaging/base.spec'
INSTALLER_SCRIPT = ROOT/'packaging/base-installer.iss'
COMMAND_TIMEOUT = 1200
MAX_QT_REPORT_BYTES = 128*1024
MAX_SETUP_BYTES = 512*1024**2
# 本機略過的 GitHub 專屬步驟與安裝階段；寫入摘要，讓讀者看見確切範圍。
NOTE_CI_ONLY = '只在 GitHub 託管 CI 輸出註記；本機只複製 JSON 到 reports，未公開。'
NOTE_QT_REPLACEMENT = '需要 GitHub 託管 Windows 帳戶，本機沒有對等做法；未執行。'
NOTE_NO_INSTALL = '設計上不安裝：本腳本不執行安裝、修復、升級或移除。'


def now():
    return datetime.now(timezone.utc).isoformat()


def require_windows_cpython312(platform_name, version_info, implementation):
    """只接受真正 Windows CPython 3.12；模擬平台或其他直譯器一律拒絕。"""
    if platform_name != 'win32' or tuple(version_info[:2]) != (3, 12) or implementation != 'CPython':
        raise RuntimeError('此建置器只接受真正 Windows CPython 3.12，未產生任何輸出。')


def default_iscc():
    """預設位置與 check_windows_base_installer.py 相同；以 %ProgramFiles(x86)% 為準。"""
    return Path(os.environ.get('ProgramFiles(x86)', 'C:/Program Files (x86)'))/'Inno Setup 6/ISCC.exe'


def git_head():
    """來源 commit 是摘要的必要欄位；取不到就讓建置失敗，不寫入假值。"""
    result = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'],
                            capture_output=True, text=True, check=True, timeout=20)
    return result.stdout.strip()


def git_worktree_clean():
    """工作樹有未提交修改時，建出的 Setup 內容就不等於該 commit；因此拒絕建置，不只是記錄。

    唯一的例外是本腳本自己：X′ 的 commit 不含這支腳本，使用者要把它複製進 X′ 的 checkout 才能執行，
    所以允許「本腳本是唯一的未追蹤檔」。其他任何變更都拒絕。
    """
    result = subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain', '--untracked-files=all'],
                            capture_output=True, text=True, check=True, timeout=60)
    own = '?? scripts/' + Path(__file__).name
    dirty = [line for line in result.stdout.splitlines() if line.strip() and line.strip() != own]
    if dirty:
        raise RuntimeError('工作樹有未提交的修改或其他未追蹤檔案，建出的 Setup 不等於該 commit：' + '；'.join(dirty[:5]))
    return True


def check_expected_commit(actual, expected):
    """使用者可用 --expect-commit 釘住要驗收的候選 commit；不符就在建置前失敗。"""
    if expected is not None and actual != expected:
        raise RuntimeError(f'HEAD 是 {actual}，與 --expect-commit {expected} 不符。')
    return True


def run_logged(label, argv, env, log_path):
    """正式子程序執行器：stdout 與 stderr 原樣寫入日誌；失敗時日誌保留供查看。"""
    with log_path.open('wb') as log:
        subprocess.run(argv, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                       check=True, timeout=COMMAND_TIMEOUT)


def stage_reports(assets, reports):
    """複製 Qt 來源與 OpenSSL 註記的 JSON 到 reports，並保留原本的大小與 JSON 檢查。

    原 run_windows_base_ci.py 還會呼叫 publish 函式；那些函式只在 CI 輸出註記，這裡不呼叫。
    """
    qt = assets/'licenses'/QT_SOURCES
    if qt.stat().st_size > MAX_QT_REPORT_BYTES:
        raise ValueError('Qt source report exceeds CI budget')
    json.loads(qt.read_text(encoding='utf-8'))
    shutil.copyfile(qt, reports/'qt-release-sources.json')
    crypto = assets/CRYPTO_REPORT
    json.loads(crypto.read_text(encoding='utf-8'))
    shutil.copyfile(crypto, reports/'cryptography-openssl.json')


def read_version(bundle):
    """版本以 bundle 內的 build-profile 為準，與 check_windows_base_installer.py 相同。"""
    profile = json.loads((bundle/'_internal/desktop_app/data/build-profile.json').read_text(encoding='utf-8'))
    return profile['source_version']


def seal_bundle(bundle, version, reports, work):
    """為剛建好的 bundle 產生可信安裝清單與 Inno 規則；只新增，不覆寫既有檔案。

    步驟與 check_windows_base_installer.check() 相同：create 後立刻 verify，複製 catalog 到
    reports，再 write_rules 產生靜態規則。本建置沒有前版，因此不產生跨版規則。
    """
    work.mkdir(parents=True)
    source = create(bundle, version)
    verify(bundle, source)
    shutil.copyfile(bundle/CATALOG, reports/CATALOG)
    rules = work/'transition-rules.iss'
    write_rules(rules, bundle, source)
    return dict(rules=rules, catalog_files=len(source['files']),
                catalog_sha256=file_hash(bundle/CATALOG)[0])


def locate_iscc(path):
    """找不到編譯器就直接失敗，不嘗試安裝 Inno Setup。"""
    path = Path(path).absolute()
    if not path.is_file():
        raise FileNotFoundError(f'找不到 ISCC：{path}；請安裝 Inno Setup 6，或以 --iscc 指定。')
    return path


def build(args, *, runner, environ=None):
    """依序執行建置步驟；任何失敗都停止、保留日誌，摘要的 build_complete 維持 False。

    runner(label, argv, env, log_path) 為可注入的子程序執行器，測試可換成假呼叫。
    回傳摘要字典；呼叫端依 build_complete 決定離開碼。
    """
    environ = os.environ if environ is None else environ
    output = args.output
    reports = output/'reports'
    inputs = args.inputs
    summary = dict(check='windows-base-build-only', recorded_at=now(), commit=None,
                   platform=platform.platform(), python=sys.version.split()[0],
                   channel='none', version=None, steps=[], commands=[], setup=None, iscc=None,
                   validation_accepted=None, build_complete=False, installed=False,
                   clean_machine_accepted=False, release_ready=False, uploaded=False,
                   signed=False, error=None)
    steps = summary['steps']
    commands = summary['commands']
    output.mkdir(parents=True)
    reports.mkdir()
    # 所有子程序的 LOCALAPPDATA 重導到輸出目錄，pip 快取等也落在此處。
    isolated = output/'isolated-local-app-data'
    isolated.mkdir()
    env = {**environ, 'PYTHONUTF8': '1', 'QT_QPA_PLATFORM': 'offscreen', 'LOCALAPPDATA': str(isolated)}

    def record(label, status, reason=''):
        steps.append(dict(label=label, status=status, reason=reason))

    def call(label, argv):
        argv = [str(item) for item in argv]
        commands.append(dict(label=label, argv=argv))
        try:
            runner(label, argv, env, reports/(label+'.log'))
        except Exception as exc:
            code = getattr(exc, 'returncode', None)
            record(label, 'failed', f'{type(exc).__name__}' + (f' 退出碼 {code}' if code is not None else ''))
            raise
        record(label, 'pass')

    def inproc(label, function, *arguments):
        try:
            result = function(*arguments)
        except Exception as exc:
            record(label, 'failed', f'{type(exc).__name__}: {exc}')
            raise
        record(label, 'pass')
        return result

    try:
        summary['commit'] = inproc('git-head', git_head)
        inproc('expect-commit', check_expected_commit, summary['commit'], args.expect_commit)
        inproc('worktree-clean', git_worktree_clean)
        # ISCC 不存在要在耗時的建置前就發現，不要等 PyInstaller 跑完。
        compiler = inproc('locate-iscc', locate_iscc, args.iscc)
        venv = output/'build-venv'
        python = venv/'Scripts/python.exe'
        call('create-venv', [sys.executable, '-m', 'venv', venv])
        call('locked-dependencies', [python, '-m', 'pip', 'install', '--require-hashes', '-r', PROFILE_LOCK])
        call('local-projects', [python, '-m', 'pip', 'install', '--no-deps', '--no-build-isolation',
                                './vendor/markitdown', '.'])
        call('profile-locks', [python, 'scripts/packaging_profiles.py'])
        native = output/'native-assets'
        call('native-assets', [python, 'scripts/prepare_bundled_ocr.py',
                               '--windows-candidate', inputs/'candidate',
                               '--build-evidence', inputs/'build-evidence.json',
                               '--tessdata', inputs/'models', '--output', native])
        assets = output/'base-assets'
        call('base-assets', [python, 'scripts/prepare_base_assets.py', '--native-assets', native,
                             '--output', assets])
        inproc('stage-reports', stage_reports, assets, reports)
        record('qt-sources-publish', 'skipped', NOTE_CI_ONLY)
        record('cryptography-publish', 'skipped', NOTE_CI_ONLY)
        env['MARKITDOWN_BASE_ASSETS'] = str(assets.resolve())
        call('pyinstaller', [python, '-m', 'PyInstaller', '--noconfirm', '--clean',
                             '--distpath', output/'dist', '--workpath', output/'work', BASE_SPEC])
        bundle = output/'dist/MarkItDownBase'
        call('test-channel-isolation', [python, 'scripts/check_test_channel_isolation.py',
                                        '--bundle', bundle, '--channel', summary['channel'],
                                        '--output', reports/'test-channel-isolation.json'])
        version = inproc('read-version', read_version, bundle)
        summary['version'] = version
        if args.run_acceptance:
            call('windows-validation', [python, 'scripts/check_windows_base.py', '--executable',
                                        bundle/'MarkItDownBase.exe', '--output', reports/'acceptance'])
            accepted = json.loads((reports/'acceptance/windows-acceptance.json')
                                  .read_text(encoding='utf-8'))['accepted']
            summary['validation_accepted'] = accepted
            if not accepted:
                raise RuntimeError('離線驗收未通過，已停止產生 Setup。')
        else:
            record('windows-validation', 'skipped', '未加 --run-acceptance；離線驗收不是建置必要條件，預設不啟動 frozen 程式。')
        record('qt-replacement', 'skipped', NOTE_QT_REPLACEMENT)
        seal = inproc('seal-bundle', seal_bundle, bundle, version, reports, output/'installer-work')
        summary['iscc'] = dict(path=str(compiler), sha256=file_hash(compiler)[0])
        setup_dir = output/'setup'
        call('compile-installer', [compiler, '/DBundleDir=' + str(bundle), '/DOutputDir=' + str(setup_dir),
                                   '/DAppVersion=' + version, '/DTransitionRules=' + str(seal['rules']),
                                   INSTALLER_SCRIPT])
        setup = setup_dir/f'MarkItDownBase-Setup-{version}-windows-x64.exe'
        if not setup.is_file():
            raise FileNotFoundError('ISCC 回報成功，但沒有產生預期的 Setup 檔。')
        digest, size = file_hash(setup, MAX_SETUP_BYTES)
        summary['setup'] = dict(path=str(setup), sha256=digest, bytes=size, catalog_files=seal['catalog_files'],
                                catalog_sha256=seal['catalog_sha256'])
        call('bundle-provenance', [python, 'scripts/check_bundle_provenance.py', '--profile', 'base',
                                   '--bundle', bundle, '--report', reports/'bundle-provenance.json'])
        for label in ['installer-lifecycle', 'upgrade-lifecycle', 'recovery-lifecycle']:
            record(label, 'skipped', NOTE_NO_INSTALL)
        summary['build_complete'] = True
    except Exception as exc:
        summary['error'] = f'{type(exc).__name__}: {exc}'
        (reports/'build-error.log').write_text(traceback.format_exc(), encoding='utf-8')
    (reports/'build-only-summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n',
                                                   encoding='utf-8')
    return summary


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--inputs', type=Path, required=True,
                        help='原生 OCR 輸入目錄，需含 candidate、models 與 build-evidence.json')
    parser.add_argument('--output', type=Path, required=True, help='新的輸出目錄，必須不存在')
    parser.add_argument('--iscc', type=Path, help='ISCC.exe 路徑；預設為 %%ProgramFiles(x86)%%\\Inno Setup 6\\ISCC.exe')
    parser.add_argument('--expect-commit', help='要求 HEAD 等於此 40 碼 commit，不符即在建置前失敗')
    parser.add_argument('--run-acceptance', action='store_true',
                        help='另跑離線驗收 check_windows_base.py（會啟動 frozen 程式，預設不跑）。LOCALAPPDATA 重導不保證隔離，Qt 走 Windows 已知資料夾 API，'
                             '可能在 %%LOCALAPPDATA%%\\MarkItDownDesktop 留下資料；請只在能接受的帳戶使用，並於前後自行檢查該資料夾。')
    return parser


def main(argv=None, *, runner=None, environ=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    args.inputs = args.inputs.absolute()
    args.output = args.output.absolute()
    args.iscc = Path(args.iscc).absolute() if args.iscc else default_iscc()
    if args.output.exists():
        parser.error('輸出目錄已存在，為避免覆寫既有證據，請指定新路徑。')
    missing = [name for name in ('candidate', 'models', 'build-evidence.json') if not (args.inputs/name).exists()]
    if missing:
        parser.error('原生 OCR 輸入缺少：' + ', '.join(missing))
    environ = os.environ if environ is None else environ
    try:
        require_windows_cpython312(sys.platform, sys.version_info, platform.python_implementation())
        channel = base_channel.from_environment(environ)
        if channel != 'none':
            raise RuntimeError('此建置器只產生正式基本包；測試通道請使用其他流程。')
    except (RuntimeError, ValueError) as exc:
        print(f'拒絕建置：{exc}', file=sys.stderr)
        return 2
    summary = build(args, runner=runner or run_logged, environ=environ)
    if not summary['build_complete']:
        print(f'建置失敗：{summary["error"]}；原始日誌在 {args.output/"reports"}', file=sys.stderr)
        return 1
    skipped = [step['label'] for step in summary['steps'] if step['status'] == 'skipped']
    print('建置完成：Setup 已產生；未安裝、未驗乾淨機、未上傳。')
    print('略過（非通過）：' + ', '.join(skipped))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
