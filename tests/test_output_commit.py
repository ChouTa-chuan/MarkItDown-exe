"""輸出交易測試：命名、自動編號、排他提交、競態、取消／失敗清理、圖片資產整組與路徑長度。

直接驅動提交層與轉換前檢查，不依賴 Qt、OCR 或 MarkItDown；資產是測試注入的假檔案。
"""
import errno
import os
from pathlib import Path
import tempfile
import threading
import unittest
from threading import Barrier
from unittest.mock import patch

from desktop_app import conversion
from desktop_app.application import Runner
from desktop_app.conversion import (_write_chunks, asset_folder_for, convert_document, convert_text,
                                    default_destination, path_units)
from desktop_app.core import Cancelled, OutputPathTooLong, Request, State
from desktop_app.planning import analyze
from desktop_app.resources import MIB, Policy, Snapshot


def roomy():
    return Snapshot(8192*MIB, 4096*MIB, 100*MIB)


class OutputCommitTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "來源.txt"
        self.body = "繁體中文內容\n" * 10
        self.source.write_text(self.body, encoding="utf-8")
        self.noop = lambda *_: None

    def request(self, name="out.md", **kwargs):
        return Request(self.source, self.root / name, **kwargs)

    def leftovers(self):
        # 暫存 .md 與暫存資產都以 .conversion- 開頭；提交或清理後不得殘留。
        return sorted(path.name for path in self.root.glob(".conversion-*"))

    def make_assets(self, files):
        staged = self.root / ".conversion-assets-test"
        staged.mkdir()
        for name, data in files.items():
            (staged / name).write_bytes(data)
        return staged

    def test_default_name_drops_the_original_suffix(self):
        self.assertEqual(default_destination(self.root, Path("01_native.pdf")).name, "01_native.md")
        self.assertEqual(default_destination(self.root, Path("a.b.pdf")).name, "a.b.md")
        self.assertEqual(default_destination(self.root, Path("報告.docx")).name, "報告.md")

    def test_auto_number_continues_after_existing_outputs(self):
        (self.root / "來源.md").write_text("old", encoding="utf-8")
        published = []
        first = convert_text(self.request("來源.md", auto_number=True), self.noop, sink=published.append)
        second = convert_text(self.request("來源.md", auto_number=True), self.noop)
        self.assertEqual(first.name, "來源(1).md")
        self.assertEqual(second.name, "來源(2).md")
        self.assertEqual(published, [first])
        self.assertEqual((self.root / "來源.md").read_text(encoding="utf-8"), "old")
        self.assertEqual(first.read_bytes(), self.body.encode("utf-8"))
        self.assertEqual(self.leftovers(), [])

    def test_explicit_destination_still_refuses_and_does_not_number(self):
        (self.root / "out.md").write_text("keep", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            convert_text(self.request(), self.noop)
        self.assertEqual((self.root / "out.md").read_text(encoding="utf-8"), "keep")
        self.assertFalse((self.root / "out(1).md").exists())
        self.assertEqual(self.leftovers(), [])

    def test_document_entry_point_keeps_summary_contract_and_reports_path(self):
        # convert_document 的回傳值是給工作程序當訊息用的摘要；文字路徑必須維持 None，路徑只走 sink。
        published = []
        result = convert_document(self.request("out.md", auto_number=True), self.noop, sink=published.append)
        self.assertIsNone(result)
        self.assertEqual([path.name for path in published], ["out.md"])

    def test_markdown_source_is_never_overwritten(self):
        source = self.root / "筆記.md"
        source.write_text("source text", encoding="utf-8")
        published = convert_text(Request(source, default_destination(self.root, source), auto_number=True),
                                 self.noop)
        self.assertEqual(published.name, "筆記(1).md")
        self.assertEqual(source.read_text(encoding="utf-8"), "source text")

    def test_planning_defers_existing_outputs_to_numbering_only_when_auto(self):
        (self.root / "來源.md").write_text("old", encoding="utf-8")
        analyze(Request(self.source, self.root / "來源.md", auto_number=True))
        with self.assertRaises(FileExistsError):
            analyze(Request(self.source, self.root / "來源.md"))
        source = self.root / "筆記.md"
        source.write_text("x", encoding="utf-8")
        analyze(Request(source, source, auto_number=True))
        with self.assertRaises(ValueError):
            analyze(Request(source, source))

    def test_numbering_exhaustion_fails_clearly_without_leftovers(self):
        (self.root / "來源.md").write_text("0", encoding="utf-8")
        for number in range(1, 4):
            (self.root / f"來源({number}).md").write_text(str(number), encoding="utf-8")
        with patch.object(conversion, "MAX_NUMBERED_OUTPUTS", 3):
            with self.assertRaises(FileExistsError) as caught:
                convert_text(self.request("來源.md", auto_number=True), self.noop)
        self.assertIn("自動編號已用盡", str(caught.exception))
        self.assertFalse((self.root / "來源(4).md").exists())
        self.assertEqual(self.leftovers(), [])

    def test_concurrent_commits_never_share_a_name(self):
        count = 6
        barrier = Barrier(count)
        results, errors = [], []
        lock = threading.Lock()

        def commit():
            def progress(stage):
                # 所有執行緒在提交前同時到達，最大化搶同一個名稱的機會。
                if stage == "提交輸出":
                    barrier.wait(30)
            try:
                path = convert_text(self.request("out.md", auto_number=True), self.noop, progress)
                with lock:
                    results.append(path)
            except BaseException as exc:
                with lock:
                    errors.append(exc)

        threads = [threading.Thread(target=commit) for _ in range(count)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual(errors, [])
        self.assertEqual(len(set(results)), count)
        expected = {"out.md"} | {f"out({number}).md" for number in range(1, count)}
        self.assertEqual({path.name for path in results}, expected)
        for path in results:
            self.assertEqual(path.read_bytes(), self.body.encode("utf-8"))
        self.assertEqual(self.leftovers(), [])

    def test_cancel_before_commit_removes_temp_and_staged_assets(self):
        assets = self.make_assets({"a.png": b"1"})
        calls = 0

        def checkpoint():
            nonlocal calls
            calls += 1
            if calls >= 3:
                raise Cancelled("已取消")

        request = self.request("out.md", auto_number=True, save_images=True)
        with self.assertRaises(Cancelled):
            _write_chunks(request, iter([self.body]), checkpoint, self.noop, assets=assets)
        self.assertFalse((self.root / "out.md").exists())
        self.assertFalse((self.root / "out_images").exists())
        self.assertEqual(self.leftovers(), [])

    def test_failure_while_moving_assets_rolls_back_the_whole_group(self):
        assets = self.make_assets({"a.png": b"1", "b.png": b"2"})
        real_replace = os.replace
        calls = []

        def flaky_replace(src, dst):
            calls.append(Path(src).name)
            if len(calls) == 2:
                raise OSError(errno.EXDEV, "模擬跨磁碟搬移失敗")
            return real_replace(src, dst)

        request = self.request("out.md", auto_number=True, save_images=True)
        with patch.object(conversion.os, "replace", side_effect=flaky_replace):
            with self.assertRaises(OSError):
                _write_chunks(request, iter([self.body]), self.noop, self.noop, assets=assets)
        self.assertFalse((self.root / "out.md").exists())
        self.assertFalse((self.root / "out_images").exists())
        self.assertEqual(self.leftovers(), [])

    def test_failed_rollback_keeps_the_original_exception(self):
        assets = self.make_assets({"a.png": b"1", "b.png": b"2"})
        real_replace = os.replace
        calls = []

        def flaky_replace(src, dst):
            calls.append(Path(src).name)
            if len(calls) == 2:
                raise OSError(errno.EXDEV, "模擬跨磁碟搬移失敗")
            return real_replace(src, dst)

        real_rmdir = os.rmdir

        def failing_rmdir(path, *args, **kwargs):
            # 只讓圖片資料夾的回滾失敗；暫存目錄的清理（shutil.rmtree）仍走真實實作。
            if Path(path).name.endswith("_images"):
                raise OSError(errno.EACCES, "模擬回滾時無法移除資料夾")
            return real_rmdir(path, *args, **kwargs)

        request = self.request("out.md", auto_number=True, save_images=True)
        with patch.object(conversion.os, "replace", side_effect=flaky_replace), \
                patch.object(conversion.os, "rmdir", side_effect=failing_rmdir):
            with self.assertRaises(OSError) as caught:
                _write_chunks(request, iter([self.body]), self.noop, self.noop, assets=assets)
        # 回滾錯誤不能蓋掉真正的失敗原因：仍是搬移失敗（EXDEV），並附加說明。
        self.assertEqual(caught.exception.errno, errno.EXDEV)
        self.assertTrue(any("回滾也失敗" in note for note in caught.exception.__notes__))
        self.assertFalse((self.root / "out.md").exists())

    def test_failed_rollback_after_number_conflict_raises_with_cause(self):
        assets = self.make_assets({"a.png": b"1"})

        def progress(stage):
            if stage == "提交輸出":
                (self.root / "out.md").write_text("other", encoding="utf-8")

        real_rmdir = os.rmdir

        def failing_rmdir(path, *args, **kwargs):
            # 只讓圖片資料夾的回滾失敗；暫存目錄的清理（shutil.rmtree）仍走真實實作。
            if Path(path).name.endswith("_images"):
                raise OSError(errno.EACCES, "模擬回滾時無法移除資料夾")
            return real_rmdir(path, *args, **kwargs)

        request = self.request("out.md", auto_number=True, save_images=True)
        # 模擬競態：預先檢查時看不到 out.md（os.path.lexists 為假），衝突只在 os.link 才發生。
        with patch.object(conversion.os, "rmdir", side_effect=failing_rmdir), \
                patch.object(conversion.os.path, "lexists", return_value=False):
            with self.assertRaises(OSError) as caught:
                _write_chunks(request, iter([self.body]), self.noop, progress, assets=assets)
        # 換號時回滾失敗不可默默留下半套資料夾：明確報錯，並保留衝突與回滾兩段原因。
        self.assertIsInstance(caught.exception.__cause__, OSError)
        self.assertIn("回滾失敗", str(caught.exception))

    def test_asset_group_conflict_rolls_back_and_retries_next_number(self):
        assets = self.make_assets({"a.png": b"1"})

        def progress(stage):
            # 第一號的 .md 在提交前被他人建立，資料夾必須跟著回滾，資產保留給下一號。
            if stage == "提交輸出":
                (self.root / "out.md").write_text("other", encoding="utf-8")

        request = self.request("out.md", auto_number=True, save_images=True)
        # 同上：預先檢查看不到衝突，才能走到 os.link 失敗後的回滾與換號路徑。
        with patch.object(conversion.os.path, "lexists", return_value=False):
            published = _write_chunks(request, iter([self.body]), self.noop, progress, assets=assets)
        self.assertEqual(published.name, "out(1).md")
        self.assertEqual((self.root / "out.md").read_text(encoding="utf-8"), "other")
        self.assertFalse((self.root / "out_images").exists())
        self.assertEqual((self.root / "out(1)_images" / "a.png").read_bytes(), b"1")
        self.assertEqual(self.leftovers(), [])

    def test_existing_asset_folder_moves_the_group_to_the_next_number(self):
        (self.root / "out_images").mkdir()
        (self.root / "out_images" / "user.png").write_bytes(b"keep")
        assets = self.make_assets({"a.png": b"1"})
        request = self.request("out.md", auto_number=True, save_images=True)
        published = _write_chunks(request, iter([self.body]), self.noop, self.noop, assets=assets)
        self.assertEqual(published.name, "out(1).md")
        self.assertEqual((self.root / "out_images" / "user.png").read_bytes(), b"keep")
        self.assertFalse((self.root / "out_images" / "a.png").exists())
        self.assertEqual((self.root / "out(1)_images" / "a.png").read_bytes(), b"1")
        self.assertEqual(self.leftovers(), [])

    def test_assets_are_refused_unless_save_images_is_enabled(self):
        assets = self.make_assets({"a.png": b"1"})
        with self.assertRaises(ValueError):
            _write_chunks(self.request("out.md", auto_number=True), iter([self.body]), self.noop, self.noop,
                          assets=assets)
        self.assertFalse((self.root / "out.md").exists())
        self.assertEqual(self.leftovers(), [])

    def test_save_images_without_assets_creates_no_folder(self):
        published = _write_chunks(self.request("out.md", auto_number=True, save_images=True),
                                  iter([self.body]), self.noop, self.noop)
        self.assertEqual(published.name, "out.md")
        self.assertFalse((self.root / "out_images").exists())

    def test_asset_folder_follows_the_markdown_stem(self):
        self.assertEqual(asset_folder_for(Path("/x/a.b(1).md")).name, "a.b(1)_images")

    def test_path_units_count_utf16_units(self):
        self.assertEqual(path_units("abc"), 3)
        # 非 BMP 字元在 Windows 路徑上限中佔兩個 UTF-16 單位。
        self.assertEqual(path_units("\U00020000"), 2)

    def test_overlong_output_fails_before_conversion(self):
        long_name = "長" * 260 + ".md"
        request = Request(self.source, self.root / long_name, auto_number=True)
        with self.assertRaises(OutputPathTooLong) as caught:
            analyze(request)
        self.assertIn("259", str(caught.exception))
        runner = Runner(Policy(budget=1024*MIB, reserve=0), read_snapshot=roomy, poll_seconds=0.01,
                        max_resource_wait=1)
        outcome = runner.run(request)
        self.assertEqual(outcome.state, State.FAILED)
        self.assertIn("OutputPathTooLong", outcome.message)
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["來源.txt"])

    def test_asset_folder_path_is_checked_only_when_images_are_enabled(self):
        prefix = os.fspath(self.root) + os.sep
        # .md 剛好在上限內；資料夾名稱（_images）比 .md 多 4 個單位，因此會超過上限。
        stem = "a" * (257 - path_units(prefix) - 3)
        destination = self.root / (stem + ".md")
        self.assertEqual(path_units(destination.absolute()), 257)
        analyze(Request(self.source, destination, auto_number=True))
        with self.assertRaises(OutputPathTooLong):
            analyze(Request(self.source, destination, auto_number=True, save_images=True))

    def test_runner_reports_the_actual_numbered_output(self):
        (self.root / "來源.md").write_text("old", encoding="utf-8")
        runner = Runner(Policy(budget=1024*MIB, reserve=0), read_snapshot=roomy, poll_seconds=0.01,
                        max_resource_wait=1)
        outcome = runner.run(Request(self.source, default_destination(self.root, self.source), auto_number=True))
        self.assertEqual(outcome.state, State.COMPLETED, outcome.message)
        self.assertEqual(outcome.output_path.name, "來源(1).md")
        self.assertEqual(outcome.output_path.parent, self.root)
        self.assertEqual(outcome.output_path.read_bytes(), self.body.encode("utf-8"))
        self.assertEqual((self.root / "來源.md").read_text(encoding="utf-8"), "old")


if __name__ == "__main__":
    unittest.main()
