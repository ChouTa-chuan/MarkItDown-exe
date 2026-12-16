# C04 基本開發包；可帶同平台四語 OCR，Windows 仍須原生建置與驗收。
from pathlib import Path
import os
import sys
from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

root = Path(SPECPATH).parent
sys.path.insert(0, str(root/'scripts'))
from prepare_base_assets import refresh_manifest
import base_channel
from prepare_worker_assets import native_notices
from python_archive_inventory import BASE_EXCLUDED_MODULES, verify_base_runtime_modules, write_pure_manifest
from bundle_filters import drop_os_ucrt, drop_untracked_openssl, find_vc_redist, official_vc_runtime
from desktop_app.build_profile import load_profile, verify_assets

assets = Path(os.environ['MARKITDOWN_BASE_ASSETS'])
profile = load_profile(assets)
if profile is None:
    raise RuntimeError('Run prepare_base_assets.py in the isolated base build environment first')
if profile['platform'] != {'linux':'linux','win32':'windows'}.get(sys.platform):
    raise RuntimeError('Profile assets must be prepared for the native build platform')
verify_assets(profile, assets)
# 測試通道是建置輸入：正式基本包排除測試政策模組，cpu-test 才收錄；兩者都必須與 profile 宣告一致。
channel = base_channel.from_environment()
if profile.get('test_channel', 'none') != channel:
    raise RuntimeError('建置輸入的測試通道與資產 profile 宣告不符，請重新執行 prepare_base_assets.py。')
if channel == 'cpu-test' and not (root/base_channel.TEST_MODULE_PATH).is_file():
    raise RuntimeError('cpu-test 建置缺少測試政策模組：' + base_channel.TEST_MODULE_PATH)
datas, binaries, hiddenimports = collect_all('magika')
hiddenimports += collect_submodules('markitdown')
if channel == 'cpu-test':
    hiddenimports += [base_channel.TEST_MODULE]
for name in [*profile['runtime_packages'], 'markitdown-desktop', 'markitdown']:
    datas += copy_metadata(name)
if profile['native_ocr_integrated']:
    from desktop_app.bundled_ocr import validate_payload
    native = validate_payload(assets/'native', expected_platform=profile['platform'], assets=profile['assets'])
    engine = assets/'native'/native['entrypoint']
    # 原生入口交由 BINARY dependency analysis；不要再以 DATA 重複收集。
    binaries += [(str(engine), 'desktop_app/data/native/bin')]
    datas += [(str(p), 'desktop_app/data/'+p.parent.relative_to(assets).as_posix())
              for p in assets.rglob('*') if p.is_file() and p != engine]
else:
    datas += [(str(assets), 'desktop_app/data')]
datas += [(str(root/'THIRD_PARTY_NOTICES'), '.')]
analysis = Analysis([str(root/'packaging/desktop_entry.py')], pathex=[str(root/'src')],
    binaries=binaries, datas=datas, hiddenimports=hiddenimports,
    excludes=['rapidocr_onnxruntime','cv2','pyclipper','shapely','yaml','docx','reportlab',
              'PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets','tkinter','pytest',
              # urllib3 的選用 backports 匯入可經 PyInstaller 別名拉入整套 setuptools。
              # 基本包只使用預建 runtime；保留建置環境的工具，排除 frozen 程式中的副本。
              *BASE_EXCLUDED_MODULES, *base_channel.excluded_modules(channel)], noarchive=False)
# 排除 Qt OpenSSL TLS 外掛及它從建置機系統路徑帶進來、來源不可追溯的 OpenSSL；
# 必須在記錄 binary 來源之前做，隨包清單才與實際內容一致。
analysis.binaries, dropped_openssl = drop_untracked_openssl(analysis.binaries)
print('Excluded untracked OpenSSL binaries:', dropped_openssl)
# Windows：Universal CRT 由作業系統提供、不隨包；來源不在 CPython 或 wheel 的 VC runtime 改用
# Visual Studio 可再散布目錄的檔案。必須在記錄 binary 來源之前做。
# 根目錄的 vcruntime140*.dll 即使來自 CPython 官方安裝，也改用 Redist 版本（A13-1 b）；
# 子目錄內 wheel 自帶的複本（numpy.libs、PySide6 等）照現狀保留，並在授權揭露中說明。
if sys.platform == 'win32':
    import sysconfig
    analysis.binaries, dropped_ucrt = drop_os_ucrt(analysis.binaries)
    analysis.binaries, replaced_vc = official_vc_runtime(
        analysis.binaries, find_vc_redist(), (sys.base_prefix, sysconfig.get_path('purelib')), redist_for_root=True)
    print('Excluded OS Universal CRT files:', len(dropped_ucrt))
    print('VC runtime taken from the official redistributable directory:', replaced_vc)
# 保存此輪真正收集的 binary 來源；更新資產雜湊後再交給 COLLECT。
native_root = assets/'licenses/native'
native_notices(analysis.binaries, native_root)
# 純 Python 模組清單與 native manifest 同目錄；必須在 refresh_manifest 之前寫入，才會納入資產雜湊。
modules = write_pure_manifest(analysis.pure, native_root/'python-modules.json', [root/'src'])
verify_base_runtime_modules(modules)
refresh_manifest(assets)
analysis.datas += [('desktop_app/data/'+p.relative_to(assets).as_posix(),str(p),'DATA')
                  for p in native_root.rglob('*') if p.is_file()]
pyz = PYZ(analysis.pure)
name = 'MarkItDownBase' if profile['native_ocr_integrated'] else 'MarkItDownBaseCore'
# frozen 會隔離外部 Python 環境；直接固定 UTF-8 mode，讓四語 CLI／子程序診斷不依賴系統 locale。
# console=False：基本包不開黑色 cmd 視窗；外部 console 子程序由 desktop_app.process_flags 加 CREATE_NO_WINDOW。選配 ocr-worker 另檔維持 console=True。
# disable_windowed_traceback=True 保留但無法阻止對話框：它只去掉 bootloader 的 traceback 文字，視窗模式的未處理例外仍會彈出
# 「Unhandled exception」模態對話框（hosted 第三輪診斷已證實）。實際處理在 packaging/desktop_entry.py：GUI 啟動的例外由入口攔截，
# 寫 stderr 後以結束碼 1 自行退出；這個參數只是無害的額外保險。
exe = EXE(pyz, analysis.scripts, [('X utf8', None, 'OPTION')], exclude_binaries=True, name=name, console=False,
          disable_windowed_traceback=True, upx=False)
bundle = COLLECT(exe, analysis.binaries, analysis.datas, name=name, upx=False)
