"""格式轉換與輸出保護：串流寫入暫存，完成後以排他方式提交結果。

輸出交易規則（見 _publish）：
- 候選名稱依序為 `名稱.md`；自動編號時再試 `名稱(1).md` 至 `名稱(9999).md`。
- 每個候選都以排他操作搶佔：`os.mkdir` 建立圖片資料夾、`os.link` 建立 .md。
  兩個程序或執行緒同時提交時，同一名稱只會有一方成功，另一方自動換下一號。
  刻意不採「先檢查不存在、再建立」，那個順序有競態。
- 有圖片資產時，.md 與 `<主檔名>_images` 視為同一組：先建立資料夾並搬入資產，最後才建立 .md；
  .md 失敗就把資產搬回暫存、移除新資料夾，再試下一號。使用者不會看到缺圖的正式 .md。
- 圖片連結的佔位在每個候選號都改寫成該號的資料夾名稱（串流改寫到另一個暫存檔再連結），
  所以 `名稱(1).md` 內的連結指向 `名稱(1)_images/`。
- 取消或失敗時，暫存 .md 與暫存資產一律清除，不留下正式結果。
"""
import os
from pathlib import Path
import re
import shutil
import tempfile

from . import image_assets
from .core import Request, Quality, OutputPathTooLong

# Windows 一般路徑上限為 260 字元（含結尾 NUL），因此完整路徑最多 259 個 UTF-16 字元。
MAX_OUTPUT_PATH_UNITS = 259
# 自動編號的最大號碼；超過時清楚失敗，而不是無止境地嘗試。
MAX_NUMBERED_OUTPUTS = 9999
ASSET_FOLDER_SUFFIX = "_images"

# 快速模式（原生 MarkItDown，無 OCR）對掃描檔的空輸出偵測（F8a）。
# 快速模式不做 OCR，純影像 PDF 常常只抽得出空白、換頁字元，或只剩圖片連結與說明列。
# 「無文字」判定只看這些以外的內容；說明列前綴與 pdf_images.NOTE_PREFIX（「註」）一致，這裡直接寫死，
# 避免為了一個常數在轉換流程一開始就載入 pdf_images。
_FAST_NOTE_LINE_PREFIX = "> 註："
_IMAGE_LINK_LINE = re.compile(r"^!\[[^\]]*\]\([^)]*\)$")


class NoTextExtracted(RuntimeError):
    """快速模式轉出的 PDF 沒有任何文字，而且也沒有可交付的另存圖片：標失敗，不產生任何輸出。

    工作程序會以 `NoTextExtracted: 訊息` 的形式回報失敗（見 workers.py），訊息本身即是使用者看到的說明。
    """


# 精準模式另存圖片且文件含 OCR 頁時，摘要末尾附上的提示（F8c）。
# 用字與快速模式的掃描檔警告（F8a）一致；OCR 頁本來就不另存整頁圖片，這裡只是讓使用者在介面看到原因。
OCR_IMAGE_NOTE = "掃描（OCR）頁不另存整頁圖片；若為掃描檔請另行保存原頁影像。"


def precise_summary(reports, save_images: bool) -> str:
    """精準模式的完成摘要（狀態列與預覽顯示的文字）。

    只改摘要字串、不改轉換行為：另存圖片且有 OCR 頁時，才在摘要後附上 OCR_IMAGE_NOTE。
    純函式，供測試直接驗證，不需要真的跑 OCR。
    """
    ocr_pages = sum(report["route"] == "ocr" for report in reports)
    warnings = sum(len(report["warnings"]) for report in reports)
    summary = f"逐頁分析 {len(reports)} 頁，OCR {ocr_pages} 頁，品質提醒 {warnings} 項。"
    if save_images and ocr_pages:
        summary += OCR_IMAGE_NOTE
    return summary


def _markdown_has_text(markdown: str) -> bool:
    """除了空白、換頁字元、圖片連結列與說明列之外，還有沒有任何文字。"""
    for line in markdown.splitlines():
        # str.splitlines 也會以換頁字元分列，strip 會去掉 \f 與其他空白。
        stripped = line.strip()
        if not stripped or stripped.startswith(_FAST_NOTE_LINE_PREFIX):
            continue
        if _IMAGE_LINK_LINE.match(stripped):
            continue
        return True
    return False


def convert_text(request: Request, checkpoint, progress=lambda stage: None, sink=None, collector=None):
    """在固定大小的文字處理邊界接受暫停或取消；回傳實際輸出路徑。"""
    with request.source.open(encoding="utf-8-sig", newline="") as source:
        def chunks():
            while True:
                block = source.read(64*1024)
                if not block:
                    break
                yield block
        return _write_chunks(request, chunks(), checkpoint, progress, sink=sink, collector=collector)


def convert_document(request: Request, checkpoint, progress=lambda stage: None, *, component_context=None,
                     policy=None,cancel=None,permit=None,owner_pid=None,resource_wait=30,record_component=lambda evidence:None,
                     resource_event=None, sink=None):
    # 圖片收集器只在 save_images 為真時存在；整個請求期間由 contextvar 提供給格式轉換器
    # （F3 的 Office 子類別、F4 的 PDF 流程），結束時不論成敗都會清除暫存（見 image_assets.collecting）。
    with image_assets.collecting(request.destination.absolute().parent, enabled=request.save_images) as collector:
        return _convert_document(request, checkpoint, progress, collector, component_context=component_context,
                                 policy=policy, cancel=cancel, permit=permit, owner_pid=owner_pid,
                                 resource_wait=resource_wait, record_component=record_component,
                                 resource_event=resource_event, sink=sink)


def _convert_document(request, checkpoint, progress, collector, *, component_context, policy, cancel, permit,
                      owner_pid, resource_wait, record_component, resource_event, sink):
    # sink 會在提交成功後收到實際輸出路徑；自動編號時它可能不是 request.destination。
    if request.source.suffix.lower() in {".txt", ".md"}:
        # 文字路徑不回傳摘要（與原行為相同）；convert_text 回傳的是輸出路徑，不能當成訊息傳出。
        convert_text(request, checkpoint, progress, sink=sink, collector=collector)
        return None
    if request.source.suffix.lower() == ".pdf" and request.quality == Quality.PRECISE:
        from .devices import ocr_backend
        progress("運算裝置：" + ocr_backend(request.device, request.ocr_backend))
        from .pdf_pipeline import pdf_chunks
        reports = []
        from contextlib import nullcontext
        session=nullcontext(None)
        if request.ocr_backend=='managed_cpu':
            from .component_workers.managed import ManagedOCRSession
            session=ManagedOCRSession(component_context,request,checkpoint,progress,policy=policy,cancel=cancel,
                                      permit=permit,owner_pid=owner_pid,resource_wait=resource_wait,record_component=record_component,
                                      resource_event=resource_event)
        with session as managed:
            def output_progress(stage):
                progress(stage)
                if stage=='提交輸出' and managed is not None: managed.validate(for_commit=True)
            _write_chunks(request, pdf_chunks(request.source, checkpoint, progress, reports,
                                             request.ocr_executable, request.ocr_data_dir,
                                             request.ocr_backend, request.device, request.cpu_threads,
                                             request.vram_budget_mib,managed=managed,
                                             languages=request.ocr_languages,
                                             crop_figures=request.crop_figures), checkpoint, output_progress, sink=sink,
                          collector=collector)
        return precise_summary(reports, request.save_images)
    checkpoint()
    progress("載入本機轉換器")
    from markitdown import MarkItDown
    converter = MarkItDown(enable_plugins=False)
    pdf_images_converter = None
    if collector is not None:
        # 只在要求保存圖片時註冊圖片轉換器（F3 Office、F4 PDF 快速模式）；收集器為 None 時不執行，輸出維持原行為。
        from . import office_images
        from .pdf_images import register_fast_pdf_images
        office_images.register(converter)
        pdf_images_converter = register_fast_pdf_images(converter, collector, checkpoint,
                                                                 crop_figures=request.crop_figures)
    checkpoint()
    progress("解析文件（原生套件可能無法立即暫停）")
    result = converter.convert_local(str(request.source.resolve()))
    if pdf_images_converter is not None:
        # MarkItDown 會吞掉轉換器內的例外，取消在包裝器內被記下，這裡重新拋出（見 FastPdfImageConverter）。
        pdf_images_converter.raise_if_cancelled()
    checkpoint()
    markdown = result.text_content
    # 取消已在上面兩道檢查處理完畢；只有非取消的結果才判定空輸出，避免取消時改拋另一種例外。
    warning = None
    if request.source.suffix.lower() == ".pdf" and not _markdown_has_text(markdown):
        # 只有 Markdown 真正引用了圖片（佔位存在）時，另存的圖片才算可交付的產物。
        saved = collector.count if collector is not None and collector.placeholder in markdown else 0
        if saved == 0:
            # 在寫入暫存前拋出：不留 0 位元組的 .md、.conversion-* 暫存或 _images（收集器由 collecting 清除）。
            raise NoTextExtracted("快速模式沒有取得任何文字（這份 PDF 可能是掃描檔或純影像），因此未產生輸出。"
                                  "若為掃描檔，請改用精準模式（OCR）處理。")
        # 有另存圖片時輸出不是空的（只剩圖片連結），仍照常提交，並以摘要通知使用者。
        warning = f"快速模式沒有取得任何文字，只另存了 {saved} 張圖片；若為掃描檔請改用精準模式。"
    _write_chunks(request, (markdown[i:i+64*1024] for i in range(0, len(markdown), 64*1024)),
                  checkpoint, progress, sink=sink, collector=collector)
    return warning


def default_destination(directory: Path, source: Path) -> Path:
    """桌面預設輸出名：去掉原副檔名再加 .md（報告.pdf → 報告.md；a.b.pdf → a.b.md）。"""
    return Path(directory) / (source.stem + ".md")


def asset_folder_for(markdown: Path) -> Path:
    """圖片資產資料夾與 .md 同名主檔（`<主檔名>_images`），兩者組成一組提交。"""
    markdown = Path(markdown)
    return markdown.with_name(markdown.stem + ASSET_FOLDER_SUFFIX)


def path_units(path) -> int:
    """以 UTF-16 字元數計算路徑長度；與 Windows 路徑上限的計算單位一致（非 BMP 字元計 2）。"""
    return len(os.fspath(path).encode("utf-16-le")) // 2


def ensure_output_path_length(path):
    """完整路徑超過上限時明確失敗；不截斷、不改名，由使用者縮短輸出位置或檔名。"""
    absolute = Path(path).absolute()
    units = path_units(absolute)
    if units > MAX_OUTPUT_PATH_UNITS:
        raise OutputPathTooLong(
            f"輸出路徑共 {units} 字元，超過 {MAX_OUTPUT_PATH_UNITS} 字元的上限；"
            f"請改用較短的輸出資料夾或檔名。路徑：{absolute}")


def ensure_output_directory(destination):
    """轉換前確認輸出位置可用：最近的既有上層必須是資料夾，且可寫入（缺少的層級由它建立）。"""
    probe = Path(destination).absolute().parent
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    if not probe.is_dir():
        raise NotADirectoryError(f"輸出位置不是資料夾：{probe}")
    if not os.access(probe, os.W_OK):
        raise PermissionError(f"輸出資料夾不可寫入：{probe}")


def _candidates(destination: Path, auto_number: bool):
    """依序產生候選 .md 路徑；明確指定的目的地只有原名稱一個候選。"""
    yield destination
    if auto_number:
        for number in range(1, MAX_NUMBERED_OUTPUTS + 1):
            yield destination.with_name(f"{destination.stem}({number}){destination.suffix}")


def _write_chunks(request, chunks, checkpoint, progress, assets=None, sink=None, collector=None):
    """把文字區塊寫入暫存並交易式提交，回傳實際輸出的 .md 路徑。

    兩種資產來源擇一：
    - collector：圖片收集器（正式路徑）。提交時才讀取它的暫存資料夾與佔位；沒有圖片就不建立資料夾，
      文字也不會含佔位，輸出與無圖片時逐位元組相同。
    - assets：呼叫端已寫好的資產暫存目錄（既有測試與舊呼叫的介面），不做佔位改寫。
    只有 request.save_images 為真時才會發布成 `<主檔名>_images`。成功或失敗，暫存目錄都由本函式清除。
    sink 若提供，會在提交成功後以實際路徑呼叫。
    """
    if collector is not None and assets is not None:
        raise ValueError("collector 與 assets 只能擇一。")
    destination = request.destination.absolute()
    temporary = None
    try:
        if (assets is not None or collector is not None) and not request.save_images:
            raise ValueError("資產目錄只能在 save_images 為真時提交。")
        checkpoint()
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                dir=destination.parent, prefix=".conversion-", suffix=".tmp", delete=False) as output:
            temporary = Path(output.name)
            progress("寫入 Markdown")
            for block in chunks:
                checkpoint()
                output.write(block)
            output.flush()
            os.fsync(output.fileno())
        checkpoint()
        progress("提交輸出")
        # 沒有圖片時 staged 為 None，佔位也不會出現在文字中，因此不傳佔位，輸出與原本逐位元組相同。
        if collector is not None:
            staged = collector.staged_dir
            placeholder = collector.placeholder if staged is not None else None
            # 收集到圖片但最終文字沒有任何佔位（例如掛鉤失敗、整張退回原生表示）：不提交孤兒資產資料夾。
            if staged is not None and not image_assets.file_contains(temporary, placeholder):
                collector.warnings.append("圖片未被文字引用，未建立圖片資料夾。")
                collector.discard()
                staged, placeholder = None, None
        else:
            staged, placeholder = assets, None
        if collector is not None and collector.warnings:
            progress("圖片提醒：" + "；".join(collector.warnings[:3]))
        published = _publish(request, temporary, staged, placeholder)
    finally:
        if hasattr(chunks, "close"):
            chunks.close()
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        if assets is not None:
            shutil.rmtree(assets, ignore_errors=True)
        if collector is not None:
            collector.discard()
    if sink is not None:
        sink(published)
    return published


def _publish(request, temporary, assets, placeholder=None):
    """依候選名稱交易式提交一組輸出；每一號都先搶佔，遇到既有項目就回滾並換下一號。

    既有連結（含懸空連結）也視為既有項目：mkdir 與 link 都不會跟隨連結，因此不會覆寫連結目標。
    有佔位（placeholder）時，每一號都把佔位串流改寫成該號的資料夾名稱，寫到同目錄的新暫存檔再連結；
    改寫檔用完即刪，原暫存 .md 保留給下一號使用。
    """
    destination = request.destination.absolute()
    for candidate in _candidates(destination, request.auto_number):
        ensure_output_path_length(candidate)
        folder = asset_folder_for(candidate) if assets is not None else None
        # 只是加速：明顯已存在的號碼先略過，避免為它搬移整組資產再回滾。
        # 正確性仍由下方 os.mkdir／os.link 的排他判定負責（檢查與建立之間仍可能被他人搶先）。
        if os.path.lexists(candidate) or (folder is not None and os.path.lexists(folder)):
            continue
        if folder is not None:
            ensure_output_path_length(folder)
            try:
                os.mkdir(folder)
            except FileExistsError:
                continue
        moved = []
        linked = None
        try:
            if assets is not None:
                _move_assets(assets, folder, moved)
            source = temporary
            if placeholder is not None:
                if folder is None:
                    raise RuntimeError("有圖片佔位但沒有資產資料夾，這是內部錯誤。")
                linked = temporary.with_name(temporary.stem + "-linked.tmp")
                image_assets.rewrite_placeholder(temporary, linked, placeholder,
                                                 image_assets.folder_link_prefix(folder.name))
                source = linked
            # 同磁碟硬連結以排他方式提交；目的地已存在或不支援時直接失敗，避免覆寫既有輸出。
            os.link(source, candidate)
            return candidate
        except FileExistsError:
            # 這號被他人搶走，只是換號；若回滾也失敗，必須明確報錯，不能默默留下半套資料夾。
            try:
                _rollback_assets(assets, folder, moved)
            except OSError as rollback_error:
                raise OSError(f"輸出名稱衝突後回滾失敗，請手動檢查圖片資料夾：{folder}") from rollback_error
        except BaseException as original:
            # 原例外是真正的失敗原因，回滾失敗時保留原例外，只附加說明，不能被回滾錯誤蓋掉。
            try:
                _rollback_assets(assets, folder, moved)
            except OSError as rollback_error:
                original.add_note(f"圖片資料夾回滾也失敗，請手動檢查：{folder}（{rollback_error}）")
            raise
        finally:
            if linked is not None:
                linked.unlink(missing_ok=True)
    if not request.auto_number:
        raise FileExistsError(f"輸出檔或圖片資料夾已存在，未覆寫：{destination}")
    raise FileExistsError(
        f"輸出名稱 {destination.name} 及 1 至 {MAX_NUMBERED_OUTPUTS} 號都已存在，自動編號已用盡；"
        "請清理輸出資料夾或更換輸出位置。")


def _move_assets(assets, folder, moved):
    """把暫存資產搬進剛建立的資料夾；每搬成功一個就記下，失敗時才能完整回滾。"""
    for entry in sorted(assets.iterdir(), key=lambda item: item.name):
        target = folder / entry.name
        ensure_output_path_length(target)
        os.replace(entry, target)
        moved.append(entry.name)


def _rollback_assets(assets, folder, moved):
    """撤回本號搬入的資產、移除自己建立的資料夾；資產回到暫存，之後仍可換號重試。"""
    if folder is None:
        return
    for name in reversed(moved):
        os.replace(folder / name, assets / name)
    moved.clear()
    os.rmdir(folder)
