"""圖片資產共用基礎（F3a）測試：收集器、去重、命名、上限、佔位改寫、提交整組與清理。

只用假資料（位元組與假文字），不接任何真實文件來源；F3、F4 的格式轉換另行測試。
"""
from pathlib import Path
import random
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from markdownify import markdownify

# 收集器啟用時 convert_document 會註冊 Office 圖片子類別（見 office_images）；此處的假 markitdown 需要
# 真實的 markitdown 套件來定義子類別，因此與 test_office_images 相同，必要時把 vendor 路徑加入 sys.path。
import importlib.util
import pathlib
if importlib.util.find_spec("markitdown") is None:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "vendor" / "markitdown" / "src"))

from desktop_app import conversion, image_assets, office_images  # noqa: E402,F401
from desktop_app.conversion import _write_chunks, convert_text
from desktop_app.core import Cancelled, Request
from desktop_app.image_assets import ImageCollector, collecting, current, folder_link_prefix, normalize_extension
from desktop_app.image_assets import rewrite_placeholder


def read_raw(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


PNG = b"\x89PNG-fake-1"
JPG = b"\xff\xd8-fake-2"


class CollectorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_identical_bytes_share_one_file_and_one_link(self):
        collector = ImageCollector(self.root)
        first = collector.add(PNG, "png")
        second = collector.add(PNG, "PNG")
        self.assertEqual(first, second)
        self.assertEqual(collector.count, 1)
        self.assertEqual(sorted(p.name for p in collector.staged_dir.iterdir()), ["img-0001.png"])
        collector.discard()

    def test_names_are_sequential_by_unique_image_and_extension_is_normalized(self):
        collector = ImageCollector(self.root)
        self.assertIn("img-0001.png", collector.add(PNG, ".PNG"))
        self.assertIn("img-0002.jpg", collector.add(JPG, "JPG"))
        self.assertIn("img-0003.jpeg", collector.add(b"x", "jpeg"))
        self.assertIn("img-0004.svg", collector.add(b"<svg/>", "image/svg+xml"))
        self.assertEqual(collector.count, 4)
        collector.discard()

    def test_unknown_extension_becomes_bin_and_is_recorded(self):
        collector = ImageCollector(self.root)
        link = collector.add(b"data", "xyz")
        self.assertIn("img-0001.bin", link)
        self.assertEqual(len(collector.warnings), 1)
        self.assertIn("bin", collector.warnings[0])
        self.assertEqual(normalize_extension("TIFF"), ("tiff", True))
        self.assertEqual(normalize_extension(""), ("bin", False))
        collector.discard()

    def test_link_uses_the_per_collector_placeholder_and_angle_brackets(self):
        collector = ImageCollector(self.root)
        link = collector.add(PNG, "png")
        self.assertEqual(link, f"![img-0001](<{collector.placeholder}img-0001.png>)")
        other = ImageCollector(self.root)
        self.assertNotEqual(other.placeholder, collector.placeholder)
        collector.discard()
        other.discard()

    def test_no_image_means_no_staging_folder(self):
        collector = ImageCollector(self.root / "out")
        self.assertIsNone(collector.staged_dir)
        self.assertFalse((self.root / "out").exists())
        collector.discard()

    def test_count_limit_stops_collection_with_a_warning(self):
        collector = ImageCollector(self.root, max_images=2)
        first_link = collector.add(b"a", "png")
        self.assertIsNotNone(first_link)
        self.assertIsNotNone(collector.add(b"b", "png"))
        self.assertIsNone(collector.add(b"c", "png"))
        self.assertTrue(collector.closed)
        self.assertEqual(collector.add(b"a", "png"), first_link, "已收集的重複內容超限後仍回傳原連結")
        self.assertIsNone(collector.add(b"z", "png"), "新圖片超限仍回傳 None")
        self.assertEqual(collector.count, 2)
        self.assertTrue(any("張數" in note for note in collector.warnings))
        collector.discard()

    def test_duplicate_after_limit_returns_existing_link_but_new_image_is_refused(self):
        collector = ImageCollector(self.root, max_images=1)
        first = collector.add(PNG, "png")
        self.assertIsNone(collector.add(JPG, "jpg"))
        self.assertTrue(collector.closed)
        self.assertEqual(collector.add(PNG, "png"), first, "已收集的相同內容超限後仍回傳原連結")
        self.assertIsNone(collector.add(b"new", "png"), "新圖片超限仍回傳 None")
        self.assertEqual(collector.count, 1)
        collector.discard()

    def test_total_and_single_size_limits(self):
        collector = ImageCollector(self.root, max_image_bytes=4, max_total_bytes=6)
        self.assertIsNone(collector.add(b"12345", "png"))
        self.assertTrue(collector.closed)
        collector = ImageCollector(self.root, max_image_bytes=4, max_total_bytes=6)
        self.assertIsNotNone(collector.add(b"1234", "png"))
        self.assertIsNone(collector.add(b"567", "png"))
        self.assertTrue(any("總量" in note for note in collector.warnings))
        collector.discard()

    def test_empty_image_is_skipped_without_closing(self):
        collector = ImageCollector(self.root)
        self.assertIsNone(collector.add(b"", "png"))
        self.assertFalse(collector.closed)
        self.assertIsNotNone(collector.add(PNG, "png"))
        collector.discard()

    def test_discard_removes_staging_and_blocks_further_adds(self):
        collector = ImageCollector(self.root)
        collector.add(PNG, "png")
        staged = collector.staged_dir
        collector.discard()
        self.assertFalse(staged.exists())
        self.assertIsNone(collector.add(JPG, "jpg"))
        self.assertEqual(list(self.root.glob(".conversion-assets-*")), [])


class ContextTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_disabled_context_yields_none_and_keeps_current_empty(self):
        with collecting(self.root, enabled=False) as collector:
            self.assertIsNone(collector)
            self.assertIsNone(current())
        self.assertFalse((self.root / "x").exists())

    def test_enabled_context_exposes_collector_then_resets(self):
        with collecting(self.root, enabled=True) as collector:
            self.assertIs(current(), collector)
            collector.add(PNG, "png")
        self.assertIsNone(current())
        self.assertEqual(list(self.root.glob(".conversion-assets-*")), [])

    def test_exception_inside_context_cleans_staging_and_resets(self):
        with self.assertRaises(RuntimeError):
            with collecting(self.root, enabled=True) as collector:
                collector.add(PNG, "png")
                raise RuntimeError("模擬轉換器失敗")
        self.assertIsNone(current())
        self.assertEqual(list(self.root.glob(".conversion-assets-*")), [])


class PlaceholderTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_folder_link_prefix_encodes_only_unsafe_characters(self):
        self.assertEqual(folder_link_prefix("報告 摘要(1)_images"), "報告 摘要(1)_images/")
        self.assertEqual(folder_link_prefix("100%#a?b<c>d\\e_images"), "100%25%23a%3Fb%3Cc%3Ed%5Ce_images/")
        self.assertEqual(folder_link_prefix("x\x01y_images"), "x%01y_images/")
        self.assertEqual(folder_link_prefix("A&amp;B_images"), "A%26amp;B_images/")

    def test_rewrite_matches_plain_replace_for_every_chunk_boundary(self):
        placeholder = "\x01ASSETDIR-0123456789abcdef\x01/"
        rng = random.Random(7)
        pieces = ["甲乙", "abc", "\n", placeholder, placeholder[:5], "\x01ASSETDIR", "x" * 9]
        text = "".join(rng.choice(pieces) for _ in range(400))
        expected = text.replace(placeholder, "報告(1)_images/")
        source = self.root / "src.tmp"
        source.write_text(text, encoding="utf-8", newline="")
        for chunk in (1, 2, 3, 5, 8, 13, 64, 65536):
            target = self.root / f"out-{chunk}.tmp"
            with patch.object(image_assets, "_CHUNK", chunk):
                rewrite_placeholder(source, target, placeholder, "報告(1)_images/")
            self.assertEqual(read_raw(target), expected, f"chunk={chunk}")

    def test_rewrite_keeps_text_with_a_split_placeholder_at_end(self):
        placeholder = "\x01ASSETDIR-aa\x01/"
        source = self.root / "src.tmp"
        source.write_text("tail " + placeholder, encoding="utf-8", newline="")
        target = self.root / "out.tmp"
        with patch.object(image_assets, "_CHUNK", 3):
            rewrite_placeholder(source, target, placeholder, "d/")
        self.assertEqual(read_raw(target), "tail d/")

    def test_rewrite_refuses_to_overwrite_an_existing_target(self):
        source = self.root / "src.tmp"
        source.write_text("a", encoding="utf-8")
        target = self.root / "out.tmp"
        target.write_text("keep", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            rewrite_placeholder(source, target, "\x01P\x01", "x")
        self.assertEqual(target.read_text(encoding="utf-8"), "keep")

    def test_placeholder_survives_markdownify_unchanged(self):
        collector = ImageCollector(self.root)
        link = collector.add(PNG, "png")
        placeholder = collector.placeholder
        html = f"<p>前文 {placeholder}img-0001.png 後文</p><img src='{placeholder}img-0001.png' alt='a_b*c'>"
        converted = markdownify(html)
        self.assertIn(placeholder + "img-0001.png", converted)
        self.assertIn(f"![img-0001](<{placeholder}img-0001.png>)", link)
        collector.discard()


class CommitTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "來源.docx"
        self.noop = lambda *_: None

    def request(self, name, **kwargs):
        kwargs.setdefault("save_images", True)
        kwargs.setdefault("auto_number", True)
        return Request(self.source, self.root / name, **kwargs)

    def run_with_images(self, name, body_template, images, **kwargs):
        """模擬 F3 的使用方式：請求期間收集圖片，文字含收集器回傳的圖片語法，再交給提交層。"""
        request = self.request(name, **kwargs)
        with collecting(request.destination.absolute().parent, enabled=request.save_images) as collector:
            links = [collector.add(data, ext) for data, ext in images]
            text = body_template.format(*links)
            published = _write_chunks(request, iter([text]), self.noop, self.noop, collector=collector)
        return Path(published), collector

    def test_images_are_committed_as_a_group_with_relative_links(self):
        published, _ = self.run_with_images("報告 摘要.md", "前文\n\n{}\n", [(PNG, "png")])
        self.assertEqual(published.name, "報告 摘要.md")
        self.assertEqual(published.read_text(encoding="utf-8"), "前文\n\n![img-0001](<報告 摘要_images/img-0001.png>)\n")
        self.assertEqual((self.root / "報告 摘要_images" / "img-0001.png").read_bytes(), PNG)
        self.assertEqual(list(self.root.glob(".conversion-*")), [])

    def test_auto_number_rewrites_links_to_the_numbered_folder(self):
        (self.root / "out.md").write_text("old", encoding="utf-8")
        published, _ = self.run_with_images("out.md", "{}", [(PNG, "png")])
        self.assertEqual(published.name, "out(1).md")
        self.assertEqual(published.read_text(encoding="utf-8"), "![img-0001](<out(1)_images/img-0001.png>)")
        self.assertEqual((self.root / "out(1)_images" / "img-0001.png").read_bytes(), PNG)
        self.assertFalse((self.root / "out_images").exists())

    def test_existing_folder_forces_next_number_and_matching_links(self):
        (self.root / "out_images").mkdir()
        published, _ = self.run_with_images("out.md", "{}", [(JPG, "jpg")])
        self.assertEqual(published.name, "out(1).md")
        self.assertIn("<out(1)_images/img-0001.jpg>", published.read_text(encoding="utf-8"))
        self.assertTrue((self.root / "out(1)_images" / "img-0001.jpg").exists())
        self.assertEqual(list((self.root / "out_images").iterdir()), [], "既有資料夾不得被搬入資產")

    def test_many_existing_numbers_are_skipped_without_moving_assets(self):
        (self.root / "out.md").write_text("old", encoding="utf-8")
        for number in range(1, 301):
            (self.root / f"out({number}).md").write_text("old", encoding="utf-8")
        real_move = conversion._move_assets
        moves = []

        def spy(assets, folder, moved):
            moves.append(folder.name)
            return real_move(assets, folder, moved)

        with patch.object(conversion, "_move_assets", side_effect=spy):
            published, _ = self.run_with_images("out.md", "{}", [(PNG, "png")])
        self.assertEqual(published.name, "out(301).md")
        self.assertEqual(moves, ["out(301)_images"], "既有號碼不得做無謂的資產搬移")
        self.assertEqual(published.read_text(encoding="utf-8"), "![img-0001](<out(301)_images/img-0001.png>)")

    def test_existing_folder_alone_is_skipped_before_moving(self):
        (self.root / "out_images").mkdir()
        real_move = conversion._move_assets
        moves = []

        def spy(assets, folder, moved):
            moves.append(folder.name)
            return real_move(assets, folder, moved)

        with patch.object(conversion, "_move_assets", side_effect=spy):
            published, _ = self.run_with_images("out.md", "{}", [(PNG, "png")])
        self.assertEqual(moves, ["out(1)_images"])
        self.assertEqual(published.name, "out(1).md")

    def test_chinese_and_space_names_are_encoded_only_where_needed(self):
        published, _ = self.run_with_images("中文 名稱 (1).md", "{}", [(PNG, "png")])
        text = published.read_text(encoding="utf-8")
        self.assertEqual(text, "![img-0001](<中文 名稱 (1)_images/img-0001.png>)")
        self.assertTrue((self.root / "中文 名稱 (1)_images" / "img-0001.png").exists())

    def test_literal_placeholder_like_text_is_not_rewritten(self):
        published, collector = self.run_with_images(
            "out.md", "\x01ASSETDIR-0000000000000000\x01/keep {}", [(PNG, "png")])
        text = published.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("\x01ASSETDIR-0000000000000000\x01/keep "))
        self.assertIn("<out_images/img-0001.png>", text)

    def test_no_images_keeps_output_identical_and_creates_no_folder(self):
        body = "只有文字\n"
        plain = self.root / "plain.md"
        _write_chunks(self.request("plain.md", save_images=False), iter([body]), self.noop, self.noop)
        with_collector = self.root / "with.md"
        request = self.request("with.md")
        with collecting(self.root, enabled=True) as collector:
            _write_chunks(request, iter([body]), self.noop, self.noop, collector=collector)
        self.assertEqual(with_collector.read_bytes(), plain.read_bytes())
        self.assertFalse((self.root / "with_images").exists())
        self.assertEqual(list(self.root.glob(".conversion-*")), [])

    def test_save_images_false_path_is_unchanged(self):
        request = self.request("off.md", save_images=False)
        published = _write_chunks(request, iter(["abc"]), self.noop, self.noop)
        self.assertEqual(Path(published).read_bytes(), b"abc")
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["off.md"])

    def test_collector_with_save_images_false_is_rejected(self):
        with self.assertRaises(ValueError):
            _write_chunks(self.request("x.md", save_images=False), iter(["a"]), self.noop, self.noop,
                          collector=ImageCollector(self.root))

    def test_cancel_during_write_removes_temp_staging_and_folder(self):
        request = self.request("c.md")
        calls = 0

        def checkpoint():
            nonlocal calls
            calls += 1
            if calls >= 3:  # 開始、唯一區塊、提交前三次檢查點
                raise Cancelled("已取消")

        with collecting(self.root, enabled=True) as collector:
            collector.add(PNG, "png")
            with self.assertRaises(Cancelled):
                _write_chunks(request, iter(["![x](<" + collector.placeholder + "img-0001.png>)"]),
                              checkpoint, self.noop, collector=collector)
        self.assertFalse((self.root / "c.md").exists())
        self.assertFalse((self.root / "c_images").exists())
        self.assertEqual(list(self.root.glob(".conversion-*")), [])

    def test_failure_while_rewriting_rolls_back_the_folder_and_leaves_no_output(self):
        request = self.request("f.md")
        with collecting(self.root, enabled=True) as collector:
            collector.add(PNG, "png")
            with patch.object(conversion.image_assets, "rewrite_placeholder",
                              side_effect=OSError("模擬改寫失敗")):
                with self.assertRaises(OSError):
                    _write_chunks(request, iter(["{}".format(collector.placeholder)]), self.noop, self.noop,
                                  collector=collector)
        self.assertFalse((self.root / "f.md").exists())
        self.assertFalse((self.root / "f_images").exists())
        self.assertEqual(list(self.root.glob(".conversion-*")), [])

    def test_convert_text_passes_the_collector_through(self):
        source = self.root / "來源.txt"
        source.write_text("正文", encoding="utf-8")
        request = Request(source, self.root / "來源.md", save_images=True, auto_number=True)
        with collecting(self.root, enabled=True) as collector:
            collector.add(PNG, "png")
            published = convert_text(request, self.noop, collector=collector)
            # convert_text 只寫正文、沒有引用圖片；提交層只在文字含佔位時才提交資產，因此不建立資料夾。
        self.assertEqual(Path(published).name, "來源.md")
        self.assertFalse((self.root / "來源_images").exists())


class ConvertDocumentIntegrationTests(unittest.TestCase):
    """端到端：convert_document 建立收集器，假的 markitdown 轉換器透過 current() 加圖，提交層整組寫出。"""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.noop = lambda *_: None

    def fake_markitdown(self, produce):
        class FakeResult:
            text_content = ""

        class FakeConverter:
            def __init__(self, **_):
                pass

            def register_converter(self, *_args, **_kwargs):
                # 收集器啟用時 office_images／pdf_images 會呼叫此方法；替身不需要真的登錄。
                pass

            def convert_local(self, _path):
                result = FakeResult()
                result.text_content = produce()
                return result

        module = types.ModuleType("markitdown")
        module.MarkItDown = FakeConverter
        return module

    def test_converter_sees_the_request_collector_and_images_are_committed(self):
        source = self.root / "報告.docx"
        source.write_bytes(b"not really docx")

        def produce():
            # 格式轉換器只透過 current() 取得收集器；不支援圖片時 current() 為 None。
            collector = image_assets.current()
            return "文字\n\n" + collector.add(PNG, "png") + "\n"

        request = Request(source, self.root / "報告.md", save_images=True, auto_number=True)
        with patch.dict(sys.modules, {"markitdown": self.fake_markitdown(produce)}):
            conversion.convert_document(request, self.noop, self.noop)
        text = (self.root / "報告.md").read_text(encoding="utf-8")
        self.assertIn("![img-0001](<報告_images/img-0001.png>)", text)
        self.assertEqual((self.root / "報告_images" / "img-0001.png").read_bytes(), PNG)
        self.assertEqual(list(self.root.glob(".conversion-*")), [])
        self.assertIsNone(image_assets.current())

    def test_converter_gets_no_collector_when_images_are_off(self):
        source = self.root / "報告.docx"
        source.write_bytes(b"x")
        seen = []

        def produce():
            seen.append(image_assets.current())
            return "文字\n"

        request = Request(source, self.root / "報告.md", save_images=False, auto_number=True)
        with patch.dict(sys.modules, {"markitdown": self.fake_markitdown(produce)}):
            conversion.convert_document(request, self.noop, self.noop)
        self.assertEqual(seen, [None])
        self.assertEqual((self.root / "報告.md").read_bytes(), "文字\n".encode("utf-8"))
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["報告.docx", "報告.md"])

    def test_cancel_inside_converter_leaves_no_output_or_staging(self):
        source = self.root / "報告.docx"
        source.write_bytes(b"x")

        def produce():
            image_assets.current().add(PNG, "png")
            raise Cancelled("已取消")

        request = Request(source, self.root / "報告.md", save_images=True, auto_number=True)
        with patch.dict(sys.modules, {"markitdown": self.fake_markitdown(produce)}):
            with self.assertRaises(Cancelled):
                conversion.convert_document(request, self.noop, self.noop)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["報告.docx"])
        self.assertIsNone(image_assets.current())


class FolderNameTests(unittest.TestCase):
    def test_asset_folder_follows_the_markdown_stem(self):
        self.assertEqual(conversion.asset_folder_for(Path("/x/a b(1).md")).name, "a b(1)_images")


if __name__ == "__main__":
    unittest.main()
