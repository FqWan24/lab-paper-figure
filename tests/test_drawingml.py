"""Independent, offline checks of the resulting drawing parts and package graph."""

import io
import posixpath
import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab-paper-figure/scripts"))
from drawingml import write_pptx

sys.path.pop(0)


def figure():
    mark = dict(kind="ellipse", name="Dot", x=11, y=26, w=5, h=5, fill="#BBDED3")
    label = dict(
        kind="text",
        name="Score",
        x=12,
        y=17,
        w=30,
        h=11,
        size=7.5,
        italic=True,
        runs=[
            dict(text="s"),
            dict(text="ij", italic=False, baseline=-23000),
            dict(text="*", baseline=33000, color="#BD171E"),
            dict(text=" < x & y", bold=False),
        ],
    )
    guide = dict(
        kind="path",
        name="Return",
        points=[(46, 38), (11, 38)],
        stroke="#135F72",
        lw=0.9,
        dash=True,
    )
    block = dict(kind="group", name="F1 | Target", children=[label, mark])
    outer = dict(kind="group", name="F2 | Update", children=[block, guide])
    buf = io.BytesIO()
    write_pptx(buf, 396, 158, [[outer], [dict(mark, kind="rect")]])
    return buf.getvalue()


class DrawingMLTest(unittest.TestCase):
    def test_reproducible_relations_and_shapes(self):
        binary = figure()
        self.assertEqual(binary, figure())
        with ZipFile(io.BytesIO(binary)) as deck:
            parts = {name: ET.fromstring(deck.read(name)) for name in deck.namelist()}
        for name, root in parts.items():
            if name.endswith(".rels"):
                base = posixpath.dirname(posixpath.dirname(name))
                for link in root:
                    target = posixpath.join(base, link.get("Target"))
                    self.assertIn(posixpath.normpath(target), parts)
        pres = parts["ppt/presentation.xml"]
        self.assertEqual(len(pres.find("{*}sldIdLst")), 2)
        self.assertEqual(pres.find("{*}sldSz").get("cx"), str(396 * 12700))
        sheet = parts["ppt/slides/slide1.xml"]
        ids = [n.get("id") for n in sheet.iterfind(".//{*}cNvPr")]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(sheet.findall(".//{*}grpSp")), 2)
        self.assertEqual(len(sheet.findall(".//{*}sp")), 3)
        self.assertFalse(sheet.findall(".//{*}pic"))
        xf = sheet.find(".//{*}grpSp/{*}grpSpPr/{*}xfrm")
        self.assertEqual(xf.find("{*}off").attrib, xf.find("{*}chOff").attrib)
        self.assertEqual(xf.find("{*}ext").attrib, xf.find("{*}chExt").attrib)
        self.assertEqual(xf.find("{*}ext").get("cx"), str(35 * 12700))
        self.assertEqual(xf.find("{*}ext").get("cy"), str(21 * 12700 + 1))
        line = sheet.find(".//{*}path")
        self.assertEqual(line.get("h"), "1")
        self.assertEqual(line.find("{*}lnTo/{*}pt").get("x"), "0")
        self.assertEqual(sheet.find(".//{*}prstDash").get("val"), "dash")
        self.assertEqual(sheet.find(".//{*}txBody/{*}bodyPr").get("wrap"), "none")
        runs = sheet.findall(".//{*}rPr")
        self.assertEqual([r.get("baseline") for r in runs], ["0", "-23000", "33000", "0"])
        self.assertEqual([r.get("b") for r in runs], ["1", "1", "1", "0"])
        self.assertTrue(all(r.find("{*}latin").get("typeface") == "Palatino Linotype" for r in runs))
        self.assertEqual(sheet.findall(".//{*}t")[-1].text, " < x & y")

    def test_bad_input_cannot_truncate_existing_output(self):
        out = io.BytesIO(b"previous")
        for pages in (
            [],
            [[dict(kind="group", name="Empty", children=[])]],
            [[dict(kind="path", name="Point", points=[(1, 2)])]],
            [[dict(kind="rect", name="Bad color", x=0, y=0, w=2, h=2, fill="#zzzzzz")]],
        ):
            with self.subTest(pages=pages), self.assertRaises(ValueError):
                write_pptx(out, 200, 150, pages)
            self.assertEqual(out.getvalue(), b"previous")


if __name__ == "__main__":
    unittest.main()
