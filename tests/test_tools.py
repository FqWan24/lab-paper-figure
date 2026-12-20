"""Offline CLI checks. Run from the repository root with python -m unittest discover -s tests."""

import base64
import gzip
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / "lab-paper-figure" / "scripts"
GALLERY = "https://topconf-paper-figure-gallery.cn/"
PIXEL = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
# Fail even if a script catches the connection error and falls back to local data.
OFFLINE = """
import runpy, sys
def guard(event, args):
    if event.startswith("socket."):
        print("Unexpected socket operation", event, file=sys.stderr)
        raise RuntimeError(event)
sys.addaudithook(guard)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class ToolTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def cli(self, tool, *args, fail=False):
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-X",
                "utf8",
                "-c",
                OFFLINE,
                SCRIPTS / (tool + ".py"),
                *args,
            ],
            cwd=self.root,
            capture_output=True,
            check=False,
            encoding="utf-8",
            timeout=20,
        )
        self.assertNotIn("Unexpected socket operation", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode != 0, fail, result.stdout + result.stderr)


class GalleryTest(ToolTest):
    def setUp(self):
        super().setUp()
        self.out = self.root / "local results"
        self.index = self.root / "catalog.json.gz"
        self.notes = self.root / "notes.tsv"
        items = [
            {
                "id": f"item-{n}",
                "title": f"Sampling signal {n}",
                "venue": "demo",
                "year": 2025,
                "pattern": "framework",
                "w": 600,
                "h": 300,
                "edit": "n",
                "paper": f"https://example.org/paper/{n}",
                "image": f"images/{n}.jpg",
            }
            for n in range(23)
        ]
        items[0]["title"] = "Sampling <signal> with projection"
        items[21]["title"] = "Sampling excluded paper"
        items.extend(
            [
                dict(
                    items[1], id="same-title", title="SAMPLING signal-1!", paper="https://example.org/b"
                ),
                dict(items[2], id="same-url", title="Another name", paper=items[2]["paper"] + "/"),
            ]
        )
        data = {"source": GALLERY, "utc": "2025-01-01T00:00:00+00:00", "items": items}
        self.index.write_bytes(gzip.compress(json.dumps(data).encode()))

    def search(self, *args, fail=False):
        self.cli(
            "gallery",
            "search",
            "--offline",
            "--index",
            self.index,
            "--topic",
            "sampling",
            "--structure",
            "projection",
            "--exclude",
            "EXCLUDED",
            "--exclude",
            "item-22",
            "--out",
            self.out,
            *args,
            fail=fail,
        )

    def pick(self, ranks, fail=False):
        lines = [f"{n}\tObserved {n}\tAdapt {n}\tOmit {n}" for n in ranks]
        self.notes.write_text("\n".join(lines), encoding="utf-8-sig")
        self.cli("gallery", "pick", "--notes", self.notes, "--out", self.out, fail=fail)

    def test_search_deduplicates_and_excludes(self):
        self.search("--previews")
        pool = read_json(self.out / "pool.json")["rows"]
        self.assertCountEqual([r["id"] for r in pool], [f"item-{n}" for n in range(21)])
        self.assertEqual(pool[0]["structure_hits"], ["projection"])
        self.assertIn("&lt;signal&gt;", (self.out / "pool.html").read_text(encoding="utf-8"))
        self.assertFalse((self.out / "top20.json").exists())

    def test_missing_offline_index_fails(self):
        self.index.unlink()
        self.search(fail=True)
        self.assertFalse((self.out / "pool.json").exists())

    def test_review_preserves_manual_order_and_protects_results(self):
        self.search()
        pool = read_json(self.out / "pool.json")["rows"]
        ranks = list(range(21, 1, -1))
        self.pick(ranks)
        reviewed = self.out / "top20.json"
        rows = read_json(reviewed)["rows"]
        self.assertEqual([r["pool_rank"] for r in rows], ranks)
        self.assertEqual([r["id"] for r in rows], [pool[n - 1]["id"] for n in ranks])
        self.assertEqual(rows[0]["adapt"], "Adapt 21")
        self.assertIn("Omit 21", (self.out / "top20.html").read_text(encoding="utf-8"))
        self.search(fail=True)
        self.assertEqual(read_json(reviewed)["rows"], rows)

    def test_incomplete_duplicate_or_out_of_range_review_fails(self):
        self.search()
        first = list(range(1, 20))
        for ranks in (first, first + [1], first + [22]):
            with self.subTest(ranks=ranks):
                self.pick(ranks, fail=True)
                self.assertFalse((self.out / "top20.json").exists())


def make_deck(path):
    """Minimal OOXML fixture. Slide 1 uses slide3.xml and a scaled, offset group."""
    schema = "http://schemas.openxmlformats.org"
    rel = schema + "/officeDocument/2006/relationships"
    ns = (
        f'xmlns:p="{schema}/presentationml/2006/main" '
        f'xmlns:a="{schema}/drawingml/2006/main" xmlns:r="{rel}"'
    )

    def link(kind, target):
        return (
            f'<Relationships xmlns="{schema}/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{rel}/{kind}" Target="{target}"/></Relationships>'
        )

    def box(x, y, w, h, child=False):
        # Use points for the fixture, converting to slide EMUs in the XML.
        off, ext = ("chOff", "chExt") if child else ("off", "ext")
        return f'<a:{off} x="{x * 12700}" y="{y * 12700}"/><a:{ext} cx="{w * 12700}" cy="{h * 12700}"/>'

    def label(number, y, text):
        return f"""<p:sp>
          <p:nvSpPr><p:cNvPr id="{number}" name="Label {number}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
          <p:spPr><a:xfrm>{box(14, y, 20, 6)}</a:xfrm></p:spPr>
          <p:txBody><a:bodyPr/><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody>
        </p:sp>"""

    with ZipFile(path, "w") as deck:
        deck.writestr(
            "[Content_Types].xml",
            f"""<Types xmlns="{schema}/package/2006/content-types">
          <Default Extension="xml" ContentType="application/xml"/>
          <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
          <Default Extension="png" ContentType="image/png"/>
          <Override PartName="/ppt/presentation.xml"
            ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
          <Override PartName="/ppt/slides/slide3.xml"
            ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
        </Types>""",
        )
        deck.writestr("_rels/.rels", link("officeDocument", "ppt/presentation.xml"))
        deck.writestr("ppt/_rels/presentation.xml.rels", link("slide", "slides/slide3.xml"))
        deck.writestr(
            "ppt/presentation.xml",
            f"""<p:presentation {ns}>
          <p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst>
          <p:sldSz cx="2540000" cy="1270000"/></p:presentation>""",
        )
        deck.writestr(
            "ppt/slides/slide3.xml",
            f"""<p:sld {ns}><p:cSld><p:spTree>
          <p:grpSp>
            <p:nvGrpSpPr><p:cNvPr id="2" name="I1 | Signals"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
            <p:grpSpPr><a:xfrm>{box(20, 10, 80, 40)}{box(10, 10, 40, 20, True)}</a:xfrm></p:grpSpPr>
            {label(3, 12, "A &amp; B")}{label(4, 22, "Other")}
          </p:grpSp>
          <p:pic>
            <p:nvPicPr><p:cNvPr id="5" name="Sample"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr>
            <p:blipFill><a:blip r:embed="rId1"/></p:blipFill>
            <p:spPr><a:xfrm>{box(110, 10, 40, 40)}</a:xfrm></p:spPr>
          </p:pic>
        </p:spTree></p:cSld></p:sld>""",
        )
        deck.writestr("ppt/slides/_rels/slide3.xml.rels", link("image", "../media/pixel.png"))
        deck.writestr("ppt/media/pixel.png", PIXEL)


class DeckTest(ToolTest):
    def setUp(self):
        super().setUp()
        self.deck = self.root / "sample.pptx"
        make_deck(self.deck)

    def test_inspect_and_keep_one_child(self):
        original = self.deck.read_bytes()
        out = self.root / "inspect"
        self.cli("ppt_parts", self.deck, "--out", out, "--keep", "3")
        objects = {o["id"]: o for o in read_json(out / "objects.json")["objects"]}
        self.assertEqual(set(objects), {2, 3, 4, 5})
        self.assertEqual(objects[3]["parents"], [2])
        self.assertEqual(objects[3]["box_pt"], [28, 14, 40, 12])
        self.assertEqual(objects[3]["text"], "A & B")
        self.assertIn("A &amp; B", (out / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(self.deck.read_bytes(), original)
        with ZipFile(out / "parts.pptx") as subset:
            self.assertNotIn("ppt/media/pixel.png", subset.namelist())
            self.assertEqual(len(ET.fromstring(subset.read("ppt/slides/_rels/slide3.xml.rels"))), 0)
            slide = ET.fromstring(subset.read("ppt/slides/slide3.xml"))
            self.assertEqual([e.get("id") for e in slide.iterfind(".//{*}cNvPr")], ["2", "3"])
            self.assertEqual(slide.findtext(".//{*}grpSp/{*}sp//{*}t"), "A & B")

    def test_keep_group_and_picture(self):
        out = self.root / "whole"
        self.cli("ppt_parts", self.deck, "--out", out, "--keep", "2,5")
        with ZipFile(out / "parts.pptx") as subset:
            self.assertEqual(subset.read("ppt/media/pixel.png"), PIXEL)
            slide = ET.fromstring(subset.read("ppt/slides/slide3.xml"))
            self.assertEqual([e.text for e in slide.iterfind(".//{*}t")], ["A & B", "Other"])

    def test_unknown_object_fails_without_creating_deck(self):
        out = self.root / "unknown"
        self.cli("ppt_parts", self.deck, "--out", out, "--keep", "99", fail=True)
        self.assertFalse((out / "parts.pptx").exists())

    def test_reference_map_uses_group_bounds_and_embeds_previews(self):
        (self.root / "preview.png").write_bytes(PIXEL)
        plan = self.root / "plan.json"
        style = {
            "slide": 1,
            "name": "Demo",
            "preview": "preview.png",
            "label": "Signal",
            "heading": "Spacing",
            "why": "A < B",
            "source": [[10, 0, 50, 50]],
            "groups": ["I1"],
        }
        data = {
            "title": "Comparison",
            "slides": [{"name": "Intro", "preview": "preview.png"}],
            "styles": [style],
        }
        plan.write_text(json.dumps(data), encoding="utf-8")
        out = self.root / "map.html"
        self.cli("reference_map", "--plan", plan, "--out", out, "--pptx", self.deck)
        html = out.read_text(encoding="utf-8")
        match = re.search(
            r'<script id="payload" type="application/json">(.*?)</script>', html, re.DOTALL
        )
        self.assertIsNotNone(match)
        payload = json.loads(match.group(1))
        self.assertEqual(payload["styles"][0]["targets"], [["I1 | Signals", [10, 10, 40, 40]]])
        self.assertEqual(payload["styles"][0]["why"], "A < B")
        self.assertNotIn("A < B", match.group(1))
        self.assertTrue(payload["images"]["1"].startswith("data:image/png;base64,"))


if __name__ == "__main__":
    unittest.main()
