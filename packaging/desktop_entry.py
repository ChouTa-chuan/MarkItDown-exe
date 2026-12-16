"""打包程式入口：先處理子程序啟動，再載入自我檢查、CLI 或 Qt。"""
import multiprocessing
import os
import sys
import traceback

# 錯誤對話框的 Windows 常數：MB_ICONERROR、MB_SETFOREGROUND。
MB_ICONERROR = 0x10
MB_SETFOREGROUND = 0x10000


def ensure_standard_streams():
    """基本包為 GUI 子系統，無主控台時 sys.stdin／stdout／stderr 會是 None。

    標準函式庫的 print 與 argparse 對 None 串流有容忍，但並非所有第三方程式庫都容忍（例如直接呼叫
    write、flush 或 fileno 的套件）。因此在入口統一把缺少的串流改接 devnull 作為防禦；
    有主控台時三者都存在，本函式不做任何事，行為與原來相同。
    每個程序（包括 spawn 的多程序子程序）啟動時都會先執行本檔頂層，所以放在頂層而非 __main__ 區塊內。
    """
    for name, mode in (('stdin', 'r'), ('stdout', 'w'), ('stderr', 'w')):
        if getattr(sys, name) is None:
            try:
                setattr(sys, name, open(os.devnull, mode, encoding='utf-8'))
            except OSError:
                pass


def show_error(message, platform=sys.platform):
    """Windows 無主控台時唯一看得到的錯誤通道是原生對話框；對話框失敗或非 Windows 退回 stderr。

    hosted CI（GITHUB_ACTIONS=true，與 repo 其他 CI 判斷一致）沒有人會按確定，模態對話框會讓
    無人值守的執行卡到逾時，因此 CI 只寫 stderr，不顯示對話框。
    """
    if platform == 'win32' and os.environ.get('GITHUB_ACTIONS') != 'true':
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, 'MarkItDown', MB_ICONERROR | MB_SETFOREGROUND)
            return
        except Exception:
            pass
    print(message, file=sys.stderr)


STARTUP_FAILURE_TEXT = 'MarkItDown 無法啟動，可能缺少元件；請重新執行安裝程式修復。'


def startup_failure_message(exc):
    """給使用者看的簡短訊息：固定開頭、例外型別，以及單行截斷的細節。完整 traceback 只寫 stderr。"""
    detail = ' '.join(str(exc).split())[:200]
    lines = [STARTUP_FAILURE_TEXT, '', '錯誤類型：' + type(exc).__name__]
    if detail:
        lines.append(detail)
    return '\n'.join(lines)


def report_startup_failure(exc):
    """GUI 啟動階段的未預期例外：完整 traceback 寫 stderr，再以友善訊息通知，回傳固定結束碼 1。

    原因：視窗模式的 PyInstaller bootloader 會對未處理例外彈出模態對話框（無人按確定就卡住），
    disable_windowed_traceback 只去掉文字，無法阻止它；因此由入口攔截，改為自行處理後直接結束。
    """
    try:
        traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)
    except Exception:
        pass  # stderr 寫入失敗也不能阻止後面的通知與結束。
    show_error(startup_failure_message(exc))
    return 1


ensure_standard_streams()


def installation_incomplete(executable, frozen):
    """來源模式不受安裝標記影響；打包模式在任何核心匯入前阻擋半套程式。"""
    if not frozen:return False
    from pathlib import Path
    return any((Path(executable).parent/name).exists() or (Path(executable).parent/name).is_symlink()
               for name in ('.markitdown-install.pending','.markitdown-install.pending.new'))


if __name__ == "__main__":
    multiprocessing.freeze_support()
    # 尚未修復的安裝不能進入診斷／轉換；只檢查本程式目錄，不讀取使用者文件。
    if installation_incomplete(sys.executable,getattr(sys,'frozen',False)):
        show_error('安裝尚未完成，請重新執行原安裝程式完成修復。')
        raise SystemExit(3)
    if '--self-test' in sys.argv:
        sys.argv.remove('--self-test')
        from desktop_app.diagnostics import main
        raise SystemExit(main(sys.argv[1:]))
    if '--verify-help-assets' in sys.argv:
        from desktop_app.build_profile import load_profile
        if load_profile() is not None:
            from desktop_app.diagnostics import verify_help
            verify_help()
            raise SystemExit(0)
        from importlib.resources import files
        from pathlib import Path
        import json,hashlib
        for name in ['user-guide.md','third-party.md']:
            assert len(files('desktop_app').joinpath('data/'+name).read_text(encoding='utf-8'))>100
        root=Path(files('desktop_app').joinpath('data/licenses'))
        inventory=json.loads((root/'windows/inventory.json').read_text())
        assert inventory['package_count']==len(inventory['packages'])>0
        for name,digest in inventory['files'].items():
            assert hashlib.sha256((root/'windows'/name).read_bytes()).hexdigest()==digest
        assert (root/'python-runtime/LICENSE.txt').is_file()
        assert (root/'models/tessdata-fast-Apache-2.0.txt').is_file()
        raise SystemExit(0)
    if "--verify-model-manifest" in sys.argv:
        from desktop_app.models import manifest
        spec = manifest()
        assert set(spec["files"]) == {"chi_tra.traineddata", "eng.traineddata", "LICENSE"}
        raise SystemExit(0)
    if "--verify-onnx-models" in sys.argv:
        from desktop_app.onnx_ocr import verify_models
        verify_models()
        raise SystemExit(0)
    if "--cli" in sys.argv:
        # CLI 沒有 GUI，不走啟動失敗對話框；維持原本的結束碼與錯誤路徑。
        sys.argv.remove("--cli")
        from desktop_app.cli import main
        raise SystemExit(main())
    # 只包住 GUI 啟動（匯入 desktop 與執行 main）。SystemExit、KeyboardInterrupt 不是 Exception，原樣傳出。
    try:
        from desktop_app.desktop import main
        exit_code = main()
    except Exception as exc:
        raise SystemExit(report_startup_failure(exc))
    raise SystemExit(exit_code)
