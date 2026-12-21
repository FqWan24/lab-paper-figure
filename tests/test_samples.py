"""A clean-room rebuild using only the installed package and Python's standard library."""

import importlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

SKILL = Path(__file__).resolve().parents[1] / "lab-paper-figure"
sys.path.insert(0, str(SKILL / "scripts"))
try:
    Figure = importlib.import_module("labdraw").Figure
    scores = importlib.import_module("examples").scores
finally:
    sys.path.pop(0)


class SampleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_installed_bundle_can_build_and_check_all_examples(self):
        skill = self.root / "install" / "lab-paper-figure"
        shutil.copytree(SKILL, skill, ignore=shutil.ignore_patterns("__pycache__"))
        output = self.root / "paper" / "examples"

        def invoke(name, *args, status=0):
            result = subprocess.run(
                [sys.executable, "-S", "-B", "-X", "utf8", skill / "scripts" / name, *args],
                cwd=self.root,
                capture_output=True,
                encoding="utf-8",
                timeout=20,
            )
            self.assertEqual(result.returncode, status, result.stdout + result.stderr)

        invoke("examples.py", "--out", output)
        invoke("examples.py", "--out", output, status=2)
        for name, width in [
            ("intro", 396),
            ("framework", 396),
            ("intro-column", 216),
            ("bilevel", 274),
            ("phase-intro", 216),
            ("phase-framework", 450),
        ]:
            with self.subTest(name=name):
                deck = output / (name + ".pptx")
                report = output / (name + ".json")
                png = (skill / "assets" / (name + ".png")).read_bytes()
                self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
                invoke("style_check.py", deck, "--width-pt", str(width), "--strict", "--json", report)
                review = json.loads(report.read_text(encoding="utf-8"))
                slide = review["slides"][0]
                self.assertEqual(review["source_width_pt"], width)
                self.assertFalse(review["failed"])
                self.assertEqual(set(slide["latin_runs"]), {"Palatino Linotype"})
                self.assertTrue(6 <= slide["median_pt"] <= 9)
                self.assertGreaterEqual(slide["bold_ratio"], 0.7)
                self.assertTrue(slide["stroke_pt"])
                self.assertFalse(slide["off_palette_ratio"])
                with ZipFile(deck) as package:
                    root = ET.fromstring(package.read("ppt/slides/slide1.xml"))
                    self.assertFalse(root.findall(".//{*}pic"))
                    self.assertGreaterEqual(len(root.findall("./{*}cSld/{*}spTree/{*}grpSp")), 3)
                    self.assertGreater(len(root.findall(".//{*}t")), 8)
                    self.assertTrue(root.findall(".//{*}custGeom"))
                    if name == "phase-intro":
                        self.assertIn("Out = NA", [t.text for t in root.findall(".//{*}t")])
                    else:
                        self.assertTrue(root.findall(".//{*}rPr[@baseline='-23000']"))

    def test_coordinate_scale_does_not_change_the_print_style(self):
        one = Figure(396, 133)
        two = Figure(396, 133, grid=1584)
        for f, k in [(one, 1), (two, 4)]:
            with f.group("F1", "State"):
                f.text("x_{i}^{T}", 4 * k, 3 * k, 22 * k, 12 * k, "variable")
                f.encoder(30 * k, 8 * k, 50 * k, 20 * k, "cyan", "Model")
                f.matrix(95 * k, 8 * k, 10 * k, 12 * k, [[1, 0], [0, 1]], highlights=[(1, 1)])
                f.split(160 * k, 8 * k, 40 * k, 16 * k, 0.25, next_fraction=0.6)
                f.arrow([(130 * k, 10 * k), (154 * k, 10 * k)])
        self.assertEqual(one.pages, two.pages)
        runs = one.pages[0][0]["children"][0]["runs"]
        self.assertEqual([s["baseline"] for s in runs], [0, -23000, 33000])

    def test_explicit_profile_changes_theme_and_editable_ink(self):
        profile = json.loads((SKILL / "assets/style.json").read_text(encoding="utf-8"))
        profile["font"] = "Test Serif"
        profile["colors"]["cyan"] = "#AA55FF"
        custom = self.root / "custom.json"
        custom.write_text(json.dumps(profile), encoding="utf-8")
        fig = Figure(style=custom)
        with fig.group("F1"):
            fig.cell("Query", 7, 15, 25, 12, "cyan")
        fig.save(self.root / "example.pptx")
        with ZipFile(self.root / "example.pptx") as deck:
            for f in ["ppt/theme/theme1.xml", "ppt/slides/slide1.xml"]:
                self.assertIn(b"Test Serif", deck.read(f))
                self.assertIn(b"AA55FF", deck.read(f))

    def test_mechanism_and_invalid_inputs(self):
        self.assertEqual(scores(False), [0.64, -0.28, 0.28])
        self.assertEqual(scores(True), [0, 1, -1])
        f = Figure()
        f.arrow([(3, 6), (8, 6)])
        f.arrow([(3, 9), (8, 9)])
        with self.assertRaises(ValueError):
            f.arrow([(0, 0), (0, 0)])
        with self.assertRaises(ValueError):
            f.strip(1, 1, 80, 18, ["cyan", "gold"], ["1"])
        with self.assertRaises(ValueError):
            f.split(10, 15, 40, 12, 0.7, next_fraction=1.1)
        with self.assertRaises(ValueError):
            f.matrix(2, 2, 8, 9, [[1, 2], [3]])


if __name__ == "__main__":
    unittest.main()
