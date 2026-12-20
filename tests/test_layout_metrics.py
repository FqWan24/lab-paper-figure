"""Composition checks on native figures serialized to PowerPoint in memory."""

import io
import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab-paper-figure" / "scripts"))
try:
    from drawingml import write_pptx
    from labdraw import Figure
    from layout_metrics import analyze, walk
finally:
    sys.path.pop(0)


def slide(fig):
    data = io.BytesIO()
    write_pptx(data, fig.width, fig.height, fig.pages, style=fig.style)
    with ZipFile(data) as archive:
        size = ET.fromstring(archive.read("ppt/presentation.xml")).find("{*}sldSz")
        tree = ET.fromstring(archive.read("ppt/slides/slide1.xml")).find(".//{*}spTree")
    return tree, int(size.get("cx")), int(size.get("cy"))


def corners(f):
    for i, (x, y) in enumerate([(4, 3), (357, 3), (4, 115), (357, 115)]):
        with f.group(f"F{i}"):
            f.cell("Term", x, y, 35, 14, "cyan", role="label")


class LayoutTest(unittest.TestCase):
    def test_corners_and_overlay(self):
        f = Figure(396, 132)
        corners(f)
        base = analyze(*slide(f), {})
        self.assertGreater(base["metrics"]["largest_void"], 0.7)
        self.assertEqual(base["issues"][0]["level"], "error")
        self.assertEqual(base["issues"][0]["code"], "whitespace")
        f.rect(1, 1, 394, 130, "cyanPale")
        f.rect(104, 52, 189, 28, "cyan", edge=None)
        tree, w, h = slide(f)
        ET.SubElement(tree.findall("{*}sp")[-1].find("{*}spPr/{*}solidFill/*"), "alpha", val="0")
        self.assertEqual(analyze(tree, w, h, {}), base)

    def test_diagonal_and_oversized_label_do_not_fill_page(self):
        f = Figure(396, 132)
        corners(f)
        f.arrow([(23, 23), (375, 103)])
        f.text("X", 1, 1, 394, 130)
        result = analyze(*slide(f), {})
        self.assertLess(result["metrics"]["coverage"], 0.09)
        self.assertEqual(result["issues"][0]["level"], "error")

    def test_repeated_cards(self):
        f = Figure(396, 132)
        for i in range(10):
            x, y = 4 + i % 5 * 78, 3 + 65 * (i // 5)
            with f.group(f"F{i}"):
                f.rect(x, y, 73, 60, "cyanPale")
                f.text(f"Part {i}", x + 3, y + 3, 67, 12, "heading")
                f.text("Input", x + 3, y + 29, 67, 11)
        page = slide(f)
        result = analyze(*page, {})
        self.assertEqual(result["metrics"]["panels"], 10)
        self.assertEqual(result["issues"][0]["code"], "fragmentation")
        self.assertEqual(result["issues"][0]["level"], "error")
        self.assertEqual(analyze(*page, {"max_panels": 10})["issues"], [])

    def test_nested_content_keeps_the_outer_cards(self):
        f = Figure(396, 132)
        for i in range(10):
            x, y = 4 + i % 5 * 78, 3 + 65 * (i // 5)
            with f.group(f"F{i}"):
                f.rect(x, y, 73, 60, "cyanPale", name="Panel")
                f.text(f"Part {i}", x + 3, y + 3, 67, 12, "heading")
                f.rect(x + 12, y + 20, 45, 34, "mint", name="Inner")
                f.text("Input", x + 12, y + 21, 45, 11)
                f.strip(x + 16, y + 34, 37, 14, ["cyan", "gold", "mint"])
        result = analyze(*slide(f), {})
        self.assertEqual(result["metrics"]["panels"], 10)
        [issue] = result["issues"]
        self.assertEqual((issue["code"], issue["level"]), ("fragmentation", "error"))
        self.assertTrue(all(name.startswith("Panel ") for name in issue["objects"]))

    def test_separated_data_cells_and_centered_labels_are_not_panels(self):
        for role in ("cell", "label"):
            with self.subTest(role=role):
                f = Figure(396, 132)
                for i, value in enumerate(("Rain", "Wind", "Fire", "Snow", "Fog", "Ice")):
                    x, y = 6 + i % 3 * 128, 6 + i // 3 * 60
                    f.cell(value, x, y, 127, 59, "cyan", role=role)
                result = analyze(*slide(f), {})
                self.assertEqual(result["metrics"]["panels"], 0)
                self.assertFalse(any(issue["level"] == "error" for issue in result["issues"]))

    def test_cell_labels_are_not_titles_of_their_surrounding_frames(self):
        f = Figure(396, 132)
        for i in range(6):
            x, y = 6 + i % 3 * 128, 6 + i // 3 * 60
            f.rect(x, y, 122, 54, "light")
            f.strip(x + 4, y + 4, 114, 16, ["mint", "cyan"], ["Low", "High"])
        result = analyze(*slide(f), {})
        self.assertEqual(result["metrics"]["panels"], 0)

    def test_triptych_and_feature_strips(self):
        f = Figure(396, 132)
        for i in range(3):
            x = 4 + i * 132
            f.rect(x, 4, 124, 124, "cyanPale")
            f.text(f"Case {i}", x + 4, 8, 116, 12, "heading")
            for row in range(3):
                f.strip(x + 8, 30 + row * 31, 108, 24, ["mint", "cyan", "mint"])
        result = analyze(*slide(f), {})
        self.assertEqual(result["metrics"]["panels"], 3)
        self.assertEqual(result["issues"], [])

    def test_touching_cells_are_not_cards(self):
        f = Figure(396, 132)
        f.matrix(6, 6, 96, 30, [["Low", "High"] * 2 for _ in range(4)])
        result = analyze(*slide(f), {})
        self.assertEqual(result["metrics"]["panels"], 0)
        self.assertEqual(result["issues"], [])

    def test_touching_titled_frames_are_not_separated(self):
        f = Figure(396, 132)
        for i in range(8):
            x, y = 6 + i % 4 * 96, 6 + i // 4 * 60
            f.rect(x, y, 96, 60, "cyanPale")
            f.text(f"Case {i}", x, y + 4, 96, 12, "heading")
        result = analyze(*slide(f), {})
        self.assertEqual(result["metrics"]["panels"], 0)
        self.assertEqual(result["issues"], [])

    def test_one_title_is_inconclusive(self):
        f = Figure(396, 132)
        f.text("Encoder", 6, 4, 384, 124)
        self.assertEqual(analyze(*slide(f), {})["issues"], [])

    def test_nested_nonuniform_scaling(self):
        tree = ET.fromstring("""<spTree>
          <grpSp><nvGrpSpPr><cNvPr name="Outer"/></nvGrpSpPr><grpSpPr><xfrm>
            <off x="100" y="80"/><ext cx="200" cy="120"/>
            <chOff x="10" y="20"/><chExt cx="100" cy="40"/>
          </xfrm></grpSpPr>
          <grpSp><nvGrpSpPr><cNvPr name="Inner"/></nvGrpSpPr><grpSpPr><xfrm>
            <off x="15" y="22"/><ext cx="40" cy="10"/>
            <chOff x="10" y="10"/><chExt cx="20" cy="10"/>
          </xfrm></grpSpPr>
          <sp><nvSpPr><cNvPr name="Unit"/></nvSpPr><spPr><xfrm>
            <off x="11" y="13"/><ext cx="2" cy="3"/>
          </xfrm></spPr></sp>
          </grpSp></grpSp></spTree>""")
        [(_, _, bounds, _)] = walk(tree, self.fail)
        self.assertEqual(bounds, (114, 95, 122, 104))


if __name__ == "__main__":
    unittest.main()
