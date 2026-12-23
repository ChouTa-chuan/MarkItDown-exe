"""Windows 原生 CPU 選配 CI：建置環境與無 OCR 控制端分開，保存原始步驟與真實退出。"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tomllib
import traceback

ROOT = Path(__file__).resolve().parents[1]
# 前版 CPU 原始碼：提交 22eff21（應用程式 1.0.0，CPU 元件 1.0.1，範本相容上限 <2.0.0）。
PREVIOUS_SOURCE = '22eff211a4ac65bdc3847c357831f8116ee88fcb'
PREVIOUS_APPLICATION_VERSION = '1.0.0'
PREVIOUS_COMPONENT_VERSION = '1.0.1'
CURRENT_COMPONENT_VERSION = '1.0.2'


def public_summary(result):
    """GitHub公開註記最多4096字元；保留接受條件與六案實證，完整明細仍寫原報告。"""
    brief = {key: value for key, value in result.items() if key != 'commands'}
    for name in ('lifecycle', 'upgrade', 'recovery'):
        if name not in brief:
            continue
        section = {key: value for key, value in brief[name].items() if key not in ('checks', 'cases')}
        if name == 'recovery':
            section['cases'] = [{**{key: case[key] for key in ('operation', 'stage', 'maintenance_pid', 'recovery_pid',
                'termination_exitcode', 'active_after_recover')},
                'version': case['validation']['version'], 'frozen': case['validation']['frozen']}
                for case in brief[name]['cases']]
        brief[name] = section

    # 失敗詳情只縮短公開副本，保留尾端真正錯誤與完整報告，不直接截斷JSON。
    def size():
        return len(json.dumps(brief, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
    for key in ('failure_detail', 'error'):
        while size() > 3900 and isinstance(brief.get(key), str) and len(brief[key]) > 100:
            brief[key] = brief[key][-max(100, len(brief[key])//2):]
            brief['public_detail_shortened'] = True
    if size() > 4000:
        raise ValueError('Public CPU summary exceeds annotation budget')
    return brief


def verify_previous_source(directory):
    directory = Path(directory).absolute()

    # HEAD相同但有修改也拒絕；不以目前程式改描述冒充前一版。
    def git(*args):
        return subprocess.check_output(['git', '-C', str(directory), *args], text=True, timeout=30).strip()
    if git('rev-parse', 'HEAD') != PREVIOUS_SOURCE or git('status', '--porcelain'):
        raise ValueError('Previous CPU source must be the clean pinned commit')
    if tomllib.loads((directory/'pyproject.toml').read_text())['project']['version'] != PREVIOUS_APPLICATION_VERSION:
        raise ValueError('Previous application version mismatch')
    return directory


def run(output, previous_source=None):
    # 先拒絕錯誤平台，避免在Linux創建目錄後冒充Windows編譯結果。
    if sys.platform != 'win32' or sys.version_info[:2] != (3, 12) or struct.calcsize('P') != 8:
        raise RuntimeError('Requires actual Windows x64 CPython 3.12')
    output = Path(output).absolute()
    if output.exists():
        raise FileExistsError('Use a fresh CPU CI output directory')
    reports = output/'reports'
    reports.mkdir(parents=True)
    result = dict(check='windows-cpu-worker-ci', commit=os.environ.get('GITHUB_SHA'),
        source_version=tomllib.loads((ROOT/'pyproject.toml').read_text())['project']['version'],
        recorded_at=datetime.now(timezone.utc).isoformat(), accepted=False, windows_executed=True,
        build_verified=False, checks_passed=0, clean_machine_accepted=False, gpu_executed=False,
        traditional_chinese_quality_passed=False, release_ready=False, commands=[])
    env = {**os.environ, 'PYTHONUTF8': '1'}

    def call(label, argv):
        result['failed_step'] = label
        result['commands'].append(dict(label=label, argv=list(map(str, argv))))
        with (reports/(label+'.log')).open('wb') as log:
            subprocess.run(list(map(str, argv)), cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                           timeout=1200, check=True)
    try:
        build = output/'build-env'
        controller = output/'controller-env'
        python = build/'Scripts/python.exe'
        control = controller/'Scripts/python.exe'
        call('build-venv', [sys.executable, '-m', 'venv', build])
        call('build-dependencies', [python, '-m', 'pip', 'install', '--require-hashes', '-r', ROOT/'packaging/profiles/cpu-windows-build.txt'])
        call('build-application', [python, '-m', 'pip', 'install', '--no-deps', '--no-build-isolation', ROOT])
        call('verify-profiles', [python, ROOT/'scripts/cpu_worker_profiles.py'])
        call('build-pip-check', [python, '-m', 'pip', 'check'])
        assets = output/'assets'
        # B3-6a：先由固定 revision 取得官方 PP-OCRv6 small 模型與 yml，推導字表，再離線核對並複製進 worker 資產。
        # 本步驟需要 huggingface.co 連線；不用 actions/cache 保存模型，每次建置都重新取得並驗證。
        models = output/'ocr-models'
        call('fetch-ocr-models', [python, ROOT/'scripts/fetch_ppocrv6_models.py', '--output', models])
        call('worker-assets', [python, ROOT/'scripts/prepare_worker_assets.py', '--output', assets, '--models', models])
        env['MARKITDOWN_WORKER_ASSETS'] = str(assets)
        call('pyinstaller', [python, '-m', 'PyInstaller', '--noconfirm', '--clean', '--distpath', output/'dist',
                             '--workpath', output/'work', ROOT/'packaging/ocr-worker.spec'])
        result['build_verified'] = True
        package = output/'package'
        call('component-package', [python, ROOT/'scripts/package_cpu_worker.py', '--bundle', output/'dist/MarkItDownOCRWorker', '--output', package])
        call('bundle-provenance', [python, ROOT/'scripts/check_bundle_provenance.py', '--profile', 'cpu',
             '--bundle', output/'dist/MarkItDownOCRWorker', '--package-directory', package, '--report', reports/'bundle-provenance.json'])
        # 公開小摘要與完整artifact分開；不要把大型逐檔清單放進root annotation。
        print((reports/'bundle-provenance.log').read_text(encoding='utf-8'))
        result['provenance_accepted'] = True
        call('controller-venv', [sys.executable, '-m', 'venv', controller])
        call('controller-dependencies', [control, '-m', 'pip', 'install', '--require-hashes', '-r', ROOT/'packaging/profiles/cpu-windows-controller.txt'])
        call('controller-application', [control, '-m', 'pip', 'install', '--no-deps', '--no-build-isolation', ROOT])
        call('controller-pip-check', [control, '-m', 'pip', 'check'])
        call('native-acceptance', [control, ROOT/'scripts/check_cpu_worker_acceptance.py', '--package-directory', package,
                                   '--report', reports/'cpu-acceptance.json'])
        value = json.loads((reports/'cpu-acceptance.json').read_text(encoding='utf-8'))
        # B3-6b：凍結 worker 驗收新增三張固定樣本辨識與 v6 改檔拒絕兩項，Windows 共 13 項。
        if (not value['accepted'] or value['checks_passed'] != 13 or not value['windows_executed']
                or not value['runtime']['frozen'] or not value['controller_unchanged']):
            raise RuntimeError('Actual frozen CPU acceptance incomplete')
        if not value['lifecycle']['accepted'] or value['lifecycle']['checks_passed'] != 8:
            raise RuntimeError('Actual CPU maintenance acceptance incomplete')
        result['failed_step'] = 'previous-source'
        previous = verify_previous_source(previous_source)
        old_python = output/'previous-build-env/Scripts/python.exe'
        call('previous-venv', [sys.executable, '-m', 'venv', old_python.parent.parent])
        call('previous-dependencies', [old_python, '-m', 'pip', 'install', '--require-hashes', '-r', previous/'packaging/profiles/cpu-windows-build.txt'])
        call('previous-application', [old_python, '-m', 'pip', 'install', '--no-deps', '--no-build-isolation', previous])
        call('previous-profiles', [old_python, previous/'scripts/cpu_worker_profiles.py'])
        call('previous-pip-check', [old_python, '-m', 'pip', 'check'])
        old_assets = output/'previous-assets'
        # 前版（提交 2）的 prepare_worker_assets.py 已要求 --models；沿用本次已取得、雜湊固定的同一組模型。
        call('previous-assets', [old_python, previous/'scripts/prepare_worker_assets.py', '--output', old_assets, '--models', models])
        env['MARKITDOWN_WORKER_ASSETS'] = str(old_assets)
        call('previous-pyinstaller', [old_python, '-m', 'PyInstaller', '--noconfirm', '--clean', '--distpath', output/'previous-dist',
            '--workpath', output/'previous-work', previous/'packaging/ocr-worker.spec'])
        old_package = output/'previous-package'
        call('previous-package', [old_python, previous/'scripts/package_cpu_worker.py', '--bundle', output/'previous-dist/MarkItDownOCRWorker', '--output', old_package])
        call('cross-version-acceptance', [control, ROOT/'scripts/check_cpu_upgrade_acceptance.py',
            '--previous-package', old_package, '--package', package, '--report', reports/'cpu-upgrade.json'])
        upgrade = json.loads((reports/'cpu-upgrade.json').read_text(encoding='utf-8'))
        if (not upgrade['accepted'] or upgrade['checks_passed'] != 8 or not upgrade['windows_executed']
                or not upgrade['actual_frozen'] or not upgrade['controller_unchanged']
                or upgrade['previous_version'] != PREVIOUS_COMPONENT_VERSION or upgrade['current_version'] != CURRENT_COMPONENT_VERSION):
            raise RuntimeError('Actual CPU cross-version acceptance incomplete')
        call('process-recovery-acceptance', [control, ROOT/'scripts/check_cpu_recovery_acceptance.py',
            '--previous-package', old_package, '--package', package, '--report', reports/'cpu-recovery.json'])
        recovery = json.loads((reports/'cpu-recovery.json').read_text(encoding='utf-8'))
        if (not recovery['accepted'] or recovery['checks_passed'] != 6 or not recovery['windows_executed']
                or not recovery['process_termination_executed'] or not recovery['actual_frozen']
                or not recovery['controller_unchanged']):
            raise RuntimeError('Actual CPU process recovery acceptance incomplete')
        result.update(accepted=True, checks_passed=13, controller_unchanged=True,
            controller_native_packages=False, package_sha256=value['package_sha256'],
            actual_providers=value['actual_providers'], installed_notice_packages=value['installed_notice_packages'],
            lifecycle=value['lifecycle'], upgrade=upgrade, recovery=recovery, previous_source=PREVIOUS_SOURCE)
        result.pop('failed_step', None)
    except Exception as exc:
        result['error'] = type(exc).__name__+': '+str(exc)
        failed = reports/(result.get('failed_step', '')+'.log')
        if failed.is_file():
            # 公開頁只能保存短摘要；優先保留真實內層錯誤，而非只留下外層CalledProcessError。
            with failed.open('rb') as log:
                log.seek(max(0, failed.stat().st_size-2000))
                result['failure_detail'] = log.read().decode('utf-8', errors='replace')[-1200:]
        (reports/'driver-error.log').write_text(traceback.format_exc(), encoding='utf-8')
    (reports/'cpu-build.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    # 短摘要可從公開Actions頁保存；不把大型worker、模型、套件或測試金鑰上傳。
    brief = public_summary(result)
    message = json.dumps(brief, ensure_ascii=False, separators=(',', ':'))
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        print('::'+('notice' if result['accepted'] else 'error')+'::'+message.replace('%', '%25').replace('\n', '%0A').replace('\r', '%0D'))
    else:
        print(message)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--previous-source', type=Path, required=True)
    args = parser.parse_args()
    value = run(args.output, args.previous_source)
    raise SystemExit(0 if value['accepted'] else 1)
