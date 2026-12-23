"""在可拋棄 Windows CI 安裝／同版修復／移除基本包；不宣稱乾淨機或完整升級驗收。"""
import argparse
import ctypes
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
import uuid

from base_install_catalog import APP_ID,CATALOG,ENTRY,create,verify,assert_managed_removed
from pathlib import PureWindowsPath
from base_install_transition import write_rules
from desktop_app.components.registry import _chain
from desktop_app.native_assets import file_hash
from check_windows_base import native_environment

ROOT=Path(__file__).resolve().parents[1]
SHORTCUT='MarkItDown Base.lnk'
# 舊 Preview 測試版（MarkItDownBasePreview，舊 AppId）。去 Preview 後不安裝、不升級它；這裡只用來核對新舊並存互不影響。
OLD_PREVIEW_APP_ID='{DB61BCA4-7678-4BEA-9140-27B548460D75}'
OLD_PREVIEW_SHORTCUT='MarkItDown Base Preview.lnk'
OLD_PREVIEW_DIR='MarkItDownBasePreview'
# 舊 MarkItDownDesktop 預覽安裝器（windows-installer.iss）的 AppId；新 AppId 不得與它相同。
OLD_DESKTOP_APP_ID='{28905A59-5D70-42DD-8C28-2D41A93E1B66}'
# 設定與元件資料位置（相對於 %LOCALAPPDATA%），由程式的 AppLocalDataLocation 決定，與安裝位置無關；新舊版共用，不含 Preview。
SHARED_DATA_RELATIVE=('MarkItDownDesktop','MarkItDownDesktop')


def known_folder(number):
    from ctypes import wintypes
    shell=ctypes.windll.shell32.SHGetFolderPathW
    shell.argtypes=[wintypes.HWND,ctypes.c_int,wintypes.HANDLE,ctypes.c_uint32,wintypes.LPWSTR]
    shell.restype=ctypes.c_long
    buffer=ctypes.create_unicode_buffer(32768)
    if shell(None,number,None,0,buffer)!=0:raise RuntimeError('Windows known folder unavailable')
    return Path(buffer.value)


def registration(app_id=APP_ID):
    import winreg
    records=[]
    name='Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\'+app_id+'_is1'
    for view in [winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY]:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,name,0,winreg.KEY_READ|view) as key:
                values={}
                for value in ['InstallLocation','Inno Setup: App Path','DisplayVersion','UninstallString']:
                    try:values[value]=winreg.QueryValueEx(key,value)[0]
                    except FileNotFoundError:pass
                records.append(values)
        except FileNotFoundError:pass
    return records


def wait_until(operation,*,timeout=30):
    deadline=time.monotonic()+timeout
    while True:
        try:
            if operation():return
        except (OSError,ValueError):pass
        if time.monotonic()>=deadline:raise TimeoutError('Installer finalization exceeded deadline')
        time.sleep(0.2)


def _same_windows_path(left,right):
    # Windows 路徑不分大小寫；用 PureWindowsPath 比對，Linux 單元測試也能跑。
    return str(PureWindowsPath(left)).casefold()==str(PureWindowsPath(right)).casefold()


def _nested(left,right):
    a=str(PureWindowsPath(left)).casefold().rstrip('\\')+'\\'
    b=str(PureWindowsPath(right)).casefold().rstrip('\\')+'\\'
    return a.startswith(b) or b.startswith(a)


def coexistence_violations(phase,observed):
    """新舊並存的純判斷（Linux 可測，不碰登錄檔）。

    phase='both'：新舊版都已安裝，兩者登錄鍵、捷徑與安裝位置各自獨立。
    phase='new-removed'：只解除安裝新版之後，舊版的登錄鍵、捷徑與安裝位置必須原樣保留。
    observed 需含 new_key、old_key、new_shortcut、old_shortcut、old_location_exists（bool），以及 new_location、old_location（字串）。
    回傳違反項目清單；空清單代表通過。
    """
    problems=[]
    if APP_ID in (OLD_PREVIEW_APP_ID,OLD_DESKTOP_APP_ID):
        problems.append('new AppId collides with an old identity')
    if phase=='both':
        if not observed['new_key']:problems.append('new registration missing while both are installed')
        if not observed['old_key']:problems.append('old Preview registration disturbed by the new install')
        if not observed['new_shortcut']:problems.append('new Start menu shortcut missing')
        if not observed['old_shortcut']:problems.append('old Preview shortcut disturbed by the new install')
        if not observed['old_location_exists']:problems.append('old Preview application folder disturbed by the new install')
        if _same_windows_path(observed['new_location'],observed['old_location']):
            problems.append('new and old installations share one folder')
        if _nested(observed['new_location'],observed['old_location']):
            problems.append('new and old installation folders are nested')
    elif phase=='new-removed':
        if observed['new_key']:problems.append('new registration remains after uninstalling the new version')
        if observed['new_shortcut']:problems.append('new Start menu shortcut remains after uninstalling the new version')
        if not observed['old_key']:problems.append('uninstalling the new version removed the old Preview registration')
        if not observed['old_shortcut']:problems.append('uninstalling the new version removed the old Preview shortcut')
        if not observed['old_location_exists']:problems.append('uninstalling the new version removed the old Preview folder')
    else:
        problems.append('unknown coexistence phase: '+str(phase))
    return problems


def observe_coexistence(install,old_install):
    """Windows 端讀取實際登錄鍵與捷徑，組成 coexistence_violations 的輸入。"""
    programs=known_folder(2)
    return dict(new_key=bool(registration(APP_ID)),old_key=bool(registration(OLD_PREVIEW_APP_ID)),
        new_shortcut=(programs/SHORTCUT).is_file(),old_shortcut=(programs/OLD_PREVIEW_SHORTCUT).is_file(),
        old_location_exists=Path(old_install).is_dir(),new_location=str(install),old_location=str(old_install))


def write_synthetic_old_registration(location,version):
    """在可拋棄 CI 帳戶寫入合成的舊 Preview 登錄鍵，只用來測並存；不是真正的舊安裝包。"""
    import winreg
    name='Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\'+OLD_PREVIEW_APP_ID+'_is1'
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,name,0,winreg.KEY_WRITE|winreg.KEY_WOW64_64KEY) as key:
        winreg.SetValueEx(key,'InstallLocation',0,winreg.REG_SZ,str(location))
        winreg.SetValueEx(key,'DisplayVersion',0,winreg.REG_SZ,version)


def remove_synthetic_old_registration():
    import winreg
    name='Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\'+OLD_PREVIEW_APP_ID+'_is1'
    try:winreg.DeleteKeyEx(winreg.HKEY_CURRENT_USER,name,winreg.KEY_WOW64_64KEY,0)
    except FileNotFoundError:pass


def check(bundle,work,reports,*,iscc=None,previous_bundle=None):
    # 必須先拒絕錯平台；Linux 單元測試不可產生假 Windows 安裝報告。
    if sys.platform!='win32':raise RuntimeError('Requires actual Windows')
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('RUNNER_OS')!='Windows':
        raise RuntimeError('This lifecycle tool is restricted to a disposable Windows CI account')
    bundle,work,reports=Path(bundle).absolute(),Path(work).absolute(),Path(reports).absolute()
    _chain(work);_chain(reports)
    if work.exists() or reports.exists():raise FileExistsError('Use fresh installer work and report directories')
    shortcut=known_folder(2)/SHORTCUT
    if registration() or shortcut.exists():
        raise RuntimeError('Existing registration/shortcut for this AppId; refusing to replace it')
    work.mkdir(parents=True);reports.mkdir(parents=True)
    result=dict(check='C11-base-installer-smoke',recorded_at=datetime.now(timezone.utc).isoformat(),
        accepted=False,windows_executed=True,install_verified=False,repair_verified=False,
        uninstall_verified=False,user_data_preserved=False,shortcut_verified=False,
        clean_machine_accepted=False,upgrade_verified=False,rollback_verified=False,
        human_ui_accepted=False,full_c11_complete=False,release_ready=False,gpu_executed=False,
        checks=[],commands=[])
    install=work/'中文 安裝目錄'/'MarkItDownBase'
    fixture=known_folder(0x1c)/'MarkItDownDesktop/MarkItDownDesktop'/('installer-probe-'+uuid.uuid4().hex)
    source=None;expected_user={};installed=False
    old_location=fixture/OLD_PREVIEW_DIR
    old_shortcut=known_folder(2)/OLD_PREVIEW_SHORTCUT
    synthetic_old=False

    def call(label,argv,*,environment=None,timeout=600):
        result['commands'].append(dict(label=label,argv=list(map(str,argv))))
        with (reports/(label+'.log')).open('wb') as log:
            subprocess.run(list(map(str,argv)),cwd=ROOT,env=environment or os.environ,
                stdout=log,stderr=subprocess.STDOUT,check=True,timeout=timeout)
    try:
        version=json.loads((bundle/'_internal/desktop_app/data/build-profile.json').read_text(encoding='utf-8'))['source_version']
        result['source_version']=version
        source=create(bundle,version)
        verify(bundle,source)
        (reports/CATALOG).write_bytes((bundle/CATALOG).read_bytes())
        result['bundle_catalog_sha256']=file_hash(bundle/CATALOG)[0]
        result['catalog_files']=len(source['files'])
        result['checks'].append('Source base bundle catalog and embedded version verified')
        compiler=Path(iscc) if iscc else Path(os.environ.get('ProgramFiles(x86)','C:/Program Files (x86)'))/'Inno Setup 6/ISCC.exe'
        _chain(compiler)
        result['compiler_sha256']=file_hash(compiler)[0]
        license_path=compiler.parent/'license.txt'
        if license_path.is_file():
            shutil.copyfile(license_path,reports/'inno-setup-license.txt')
            result['compiler_license_sha256']=file_hash(license_path)[0]
        setup_dir=work/'setup'
        previous=None
        if previous_bundle is not None:
            previous_bundle=Path(previous_bundle)
            old_version=json.loads((previous_bundle/'_internal/desktop_app/data/build-profile.json').read_text(encoding='utf-8'))['source_version']
            previous=create(previous_bundle,old_version)
        rules=work/'transition-rules.iss'
        result['transition_rules']=write_rules(rules,bundle,source,previous_bundle,previous)
        call('compile-installer',[compiler,'/DBundleDir='+str(bundle),'/DOutputDir='+str(setup_dir),
            '/DAppVersion='+version,'/DTransitionRules='+str(rules),ROOT/'packaging/base-installer.iss'])
        setup=setup_dir/f'MarkItDownBase-Setup-{version}-windows-x64.exe'
        result['installer_sha256'],result['installer_bytes']=file_hash(setup,512*1024**2)
        result['checks'].append('Actual Inno per-user base installer compiled; no Release created')
        # 只新增自己唯一的 fixture 子目錄，不覆寫真正 settings／模型／SQLite 或使用者文件。
        _chain(fixture)
        fixture.mkdir(parents=True)
        for name in ['settings.json','models/local.bin','component-state/state.sqlite','outputs/report.md','cache/local.bin']:
            target=fixture/name;target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(('KEEP SYNTHETIC USER DATA: '+name).encode())
            expected_user[name]=file_hash(target)

        def assert_user():
            for name,expected in expected_user.items():
                _chain(fixture/name)
                if file_hash(fixture/name)!=expected:raise RuntimeError('External user-data fixture changed')

        flags=['/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-','/DIR='+str(install)]
        # 並存前置：先放入合成的舊 Preview 登錄鍵、資料夾與捷徑（只存在於本次 CI 帳戶），再安裝新版。
        # 保護：若本機已有真實的舊 Preview 登錄鍵或捷徑就拒絕，避免寫入合成資料後又被清除而覆蓋真實安裝。
        if registration(OLD_PREVIEW_APP_ID) or old_shortcut.exists():
            raise RuntimeError('Existing old Preview registration/shortcut; refusing to write synthetic data over it')
        old_location.mkdir(parents=True)
        (old_location/'synthetic-old-marker.txt').write_bytes(b'SYNTHETIC OLD PREVIEW MARKER')
        old_shortcut.write_bytes(b'')
        write_synthetic_old_registration(old_location,'0.16.0')
        synthetic_old=True
        installed=True
        call('install',[setup,*flags,'/LOG='+str(reports/'install-inno.log')])
        result['windows_executed']=True
        registrations=registration()
        if not registrations:raise RuntimeError('Per-user uninstall registration missing')
        for item in registrations:
            location=item.get('InstallLocation',item.get('Inno Setup: App Path',''))
            if Path(location).resolve()!=install.resolve() or item.get('DisplayVersion')!=version:
                raise RuntimeError('Installer registry target/version differs from this test')
        verify(install,source,installed=True);assert_user()
        if not shortcut.is_file():raise RuntimeError('Per-user Start menu shortcut missing')
        result['shortcut_verified']=True
        result['checks'].append('Installed source hashes, per-user registry, Unicode path and Start menu verified')
        both=coexistence_violations('both',observe_coexistence(install,old_location))
        if both:raise RuntimeError('Side-by-side install (both present): '+'; '.join(both))
        result['coexistence_both_verified']=True
        result['checks'].append('Old Preview registration, folder and shortcut stay independent while the new AppId is installed')
        call('installed-application',[sys.executable,ROOT/'scripts/check_windows_base.py','--executable',install/ENTRY,
             '--output',reports/'installed-acceptance'])
        acceptance=json.loads((reports/'installed-acceptance/windows-acceptance.json').read_text(encoding='utf-8'))
        if not acceptance['accepted'] or acceptance['checks_passed']!=10:raise RuntimeError('Installed application did not pass all base checks')
        result['installed_app_checks']=acceptance['checks_passed'];result['install_verified']=True
        result['checks'].append('Actually installed application passes all ten Windows base checks')
        note=install/'使用者保留文件.txt';note.write_bytes('KEEP UNTRACKED USER NOTE'.encode())
        note_hash=file_hash(note)
        # 真正移除入口並破壞英語模型，再用同版安裝器修復；不冒充跨版本升級／回復。
        (install/ENTRY).unlink()
        (install/'_internal/desktop_app/data/native/tessdata/eng.traineddata').write_bytes(b'corrupt test model')
        try:verify(install,source,allowed_extras={note.name:note_hash},installed=True)
        except (OSError,ValueError,RuntimeError):pass
        else:raise RuntimeError('Damage control was not detected')
        call('repair',[setup,*flags,'/LOG='+str(reports/'repair-inno.log')])
        verify(install,source,allowed_extras={note.name:note_hash},installed=True);assert_user()
        call('repaired-self-test',[install/ENTRY,'--self-test','--report',reports/'repaired-self-test.json'],environment=native_environment())
        repaired=json.loads((reports/'repaired-self-test.json').read_text(encoding='utf-8'))
        if not repaired['complete'] or not repaired['native_ocr_verified']:raise RuntimeError('Repaired embedded OCR not healthy')
        result['repair_verified']=True
        result['checks'].append('Same-version reinstall restores missing EXE/corrupt model and four-language self-test')
        call('uninstall',[install/'unins000.exe','/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',
                          '/LOG='+str(reports/'uninstall-inno.log')])
        def removed():
            assert_managed_removed(install,source)
            return not registration() and not shortcut.exists() and not (install/'unins000.exe').exists()
        wait_until(removed)
        installed=False
        after=coexistence_violations('new-removed',observe_coexistence(install,old_location))
        if after:raise RuntimeError('Side-by-side uninstall: '+'; '.join(after))
        result['coexistence_uninstall_verified']=True
        result['checks'].append('Uninstalling the new AppId leaves the old Preview registration, folder and shortcut intact')
        assert_user()
        if file_hash(note)!=note_hash:raise RuntimeError('Uninstall removed the untracked user note')
        result['uninstall_verified']=True;result['user_data_preserved']=True
        result['checks'].append('Uninstall removes owned files/registry/shortcut and preserves external data plus untracked note')
        note.unlink()
        result['accepted']=True
    except Exception as exc:
        result['error']=f'{type(exc).__name__}: {exc}'
        (reports/'driver-error.log').write_text(traceback.format_exc(),encoding='utf-8')
    finally:
        # 失敗後只處理自己剛建立的安裝；不能以 cleanup 成功覆寫主要驗收失敗。
        if installed and (install/'unins000.exe').is_file():
            try:call('failed-test-uninstall',[install/'unins000.exe','/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'])
            except Exception as exc:result['cleanup_error']=str(exc)
        # 合成的舊 Preview 只在本次 CI 建立，結束時一律清除（不論成功或失敗）。
        if synthetic_old:
            try:remove_synthetic_old_registration()
            except OSError as exc:result['cleanup_error']=str(exc)
            try:
                old_shortcut.unlink(missing_ok=True)
                if old_location.is_dir():
                    for path in sorted(old_location.rglob('*'),reverse=True):
                        if path.is_file():path.unlink()
                        elif path.is_dir():path.rmdir()
                    old_location.rmdir()
            except OSError as exc:result['cleanup_error']=str(exc)
        if expected_user and fixture.is_dir():
            for name in expected_user:
                path=fixture/name
                try:_chain(path);path.unlink(missing_ok=True)
                except OSError:pass
            for path in sorted(fixture.rglob('*'),reverse=True):
                if path.is_dir() and not path.is_symlink():
                    try:path.rmdir()
                    except OSError:pass
            try:fixture.rmdir()
            except OSError:pass
        result['checks_passed']=len(result['checks'])
        (reports/'installer-lifecycle.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--reports',type=Path,required=True)
    parser.add_argument('--previous-bundle',type=Path)
    args=parser.parse_args()
    outcome=check(args.bundle,args.output,args.reports,previous_bundle=args.previous_bundle)
    print('Installer lifecycle accepted:',outcome['accepted'],'checks:',outcome['checks_passed'])
    raise SystemExit(0 if outcome['accepted'] else 1)
