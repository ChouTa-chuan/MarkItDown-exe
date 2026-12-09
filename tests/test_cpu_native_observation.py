"""用合成檔和假模組驗證證據邊界，不把 Linux 測試稱為 Windows 觀測。"""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from cpu_native_observation import build_declarations, delayed_windows_records, load_basis, sha


class DelayedWindowsTests(unittest.TestCase):
    def test_build_lines_are_complete_and_not_mislabelled(self):
        raw = "General:\n  Trace: YES (with Intel ITT(3.25.4))\n    Intel IPP: 2026.0.0  [2026.0.0]\n  Orbbec: YES\n  JPEG: builtin\n  Unrelated: value"
        self.assertEqual(build_declarations(raw), raw.splitlines()[1:5])

    def sample(self, root, **overrides):
        cv2 = SimpleNamespace(getBuildInformation=lambda: "  Orbbec: YES\n  Trace: NO")
        numpy = SimpleNamespace(show_config=lambda *, mode: {"Build Dependencies": {
            "blas": {"version": "0.3.34", "name": "scipy-openblas", "lib directory": "private path",
                     "pc file directory": "private pkgconfig"}}}
            if mode == "dicts" else None)
        ort = SimpleNamespace(get_version_string=lambda: "1.31.1", get_build_info=lambda: "synthetic build")
        rels = ("cv2/cv2.pyd", "onnxruntime/capi/onnxruntime_pybind11_state.pyd",
                "numpy.libs/libscipy_openblas64.dll")
        for file in rels:
            p = root / file
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(file, encoding="utf-8")
        kwargs = dict(site=root, loaded={root / p for p in rels}, exact=lambda p: root / p)
        kwargs.update(overrides)
        return delayed_windows_records(cv2, ort, numpy, **kwargs)

    def test_api_and_hashes_tied_to_observed_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = self.sample(root)
            self.assertEqual(report["onnxruntime"]["get_build_info"], "synthetic build")
            self.assertEqual(report["onnxruntime"]["get_version_string"], "1.31.1")
            self.assertEqual(report["loaded_modules"]["cv2/cv2.pyd"], sha(root / "cv2/cv2.pyd"))
            self.assertEqual(report["numpy"]["openblas_loaded"], ["numpy.libs/libscipy_openblas64.dll"])
            self.assertEqual(report["numpy"]["blas_build_declarations"]["version"], "0.3.34")
            self.assertNotIn("private path", json.dumps(report))

    def test_orbbec_declaration_does_not_imply_loaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self.sample(Path(tmp))["opencv"]
            self.assertIn("  Orbbec: YES", record["build_declarations"])
            self.assertEqual(record["orbbec_loaded"], [])
            self.assertEqual(record["orbbec_outside_site_packages"], [])

    def test_orbbec_by_basename_across_site_packages_and_outside(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            site = root / "site-packages"
            inside = site / "opencv_python.libs" / "OrBbEcSDK.dll"
            outside = root / "external" / "liborbbec.dll"
            other = site / "orbbec_folder" / "other.dll"
            for path in (inside, outside, other):
                path.parent.mkdir(parents=True)
                path.write_bytes(path.name.encode('ascii'))
            loaded = {inside, outside, other, site / "cv2/cv2.pyd",
                      site / "onnxruntime/capi/onnxruntime_pybind11_state.pyd"}
            record = self.sample(site, loaded=loaded)
            inside_rel = inside.relative_to(site).as_posix()
            self.assertEqual(record['opencv']['orbbec_loaded'], [inside_rel])
            self.assertEqual(record['opencv']['orbbec_outside_site_packages'], [
                dict(file=outside.name, location='outside-site-packages', sha256=sha(outside))])
            self.assertEqual(record['site_packages_loaded_modules'], {
                path.relative_to(site).as_posix(): sha(path) for path in loaded if path.is_relative_to(site)})
            self.assertNotIn(inside_rel, record['loaded_modules'])
            self.assertNotIn(str(root), json.dumps(record))

    def test_blas_pkgconfig_path_is_excluded_from_public_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self.sample(Path(tmp))
            self.assertEqual(record['numpy']['blas_build_declarations'],
                             {'version': '0.3.34', 'name': 'scipy-openblas'})
            self.assertNotIn('private pkgconfig', json.dumps(record))

    def test_cv2_on_disk_is_insufficient(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "OpenCV"):
            self.sample(Path(tmp), loaded=set())

    def test_ort_on_disk_is_insufficient(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "ORT"):
            root = Path(tmp)
            self.sample(root, loaded={root / "cv2/cv2.pyd"})

    def test_custom_basis_is_checked_and_stays_inside_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            basis = root / "candidate.json"
            basis.write_text(json.dumps(dict(profile="cpu", selection=dict(source_commit="a" * 40))))
            self.assertEqual(load_basis(root, "candidate.json")[0], basis)
            with self.assertRaises(ValueError):
                load_basis(root, str(basis))
            basis.write_text('{"profile":"base"}')
            with self.assertRaises(ValueError):
                load_basis(root, "candidate.json")
