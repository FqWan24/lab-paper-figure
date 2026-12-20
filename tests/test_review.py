"""Offline, synthetic fixtures for the review CLI. No Pin fetches or presentation renderer."""

import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "lab-paper-figure/scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    from labdraw import Figure
finally:
    sys.path.pop(0)


def preview(n, metadata=b"", level=-1):
    """Small grayscale test pattern with optional metadata independent of its pixels."""

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", 120, 40, 8, 0, 0, 0, 0)
    row = b"\x00" + b"\xee" * (10 * n) + b"\x22" * (120 - 10 * n)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + (chunk(b"tEXt", b"Comment\x00" + metadata) if metadata else b"")
        + chunk(b"IDAT", zlib.compress(row * 40, level))
        + chunk(b"IEND", b"")
    )


def deck(path, n, other_page=1, dense=False):
    f = Figure(396, 132)
    with f.group("F1", "Selection"):
        for row in range(3):
            f.strip(5, 4 + 43 * row, 386, 32 + n, ["cyan", "mint", "light"], [4, 6, 1])
        if dense:
            f.text("X" * 440, 5, 4, 386, 12)
    f.page()
    f.text(str(other_page), 5, 4, 386, 12)
    f.save(path)


class ReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for n in range(1, 8):
            (self.root / f"{n}.png").write_bytes(preview(n))
        for n in range(1, 4):
            deck(self.root / f"{n}.pptx", n)
        rows = [
            dict(id=str(i), title=f"Paper {i}", seen=f"Strip {i}", adapt="Align rows", omit="Frame")
            for i in range(1, 21)
        ]
        (self.root / "gallery.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")
        pins = [
            dict(
                url=f"https://www.pinterest.com/pin/{i}/",
                purpose=p,
                figure="Fig",
                query=f"diagram {p}",
                seen=f"Top {p}",
                use="Common axis",
                omit="Heading",
            )
            for i, p in enumerate(("layout", "mechanism"), 1)
        ]
        point = dict(
            name="Selection",
            source="Report §1",
            group="F1",
            operation="Keep maximum",
            ranks=[20],
            a="Aligned cells",
            b="Three branches",
            chosen="a",
            why="Shared baseline",
            visible="The second cell is selected",
        )
        self.fig = dict(
            name="Fig",
            kind="framework",
            page=1,
            width_pt=396,
            sketch_a="4.png",
            sketch_b="5.png",
            rounds=[
                dict(pptx="1.pptx", png="1.png", observation="Rows feel disconnected"),
                dict(pptx="2.pptx", png="2.png", observation="Thin marks", change="Reduce gaps"),
                dict(pptx="3.pptx", png="3.png", observation="All rows visible", change="Taller bars"),
            ],
            chosen=3,
            masked_png="6.png",
            gray_png="7.png",
            read_order="Row by row",
            whitespace="Gap separates rows",
            partitions="No extra frames",
            masked_read="Middle column",
            print_read="Legible numbers",
            decision="Tallest bars <clear>",
            concepts=[point],
        )
        self.plan = dict(
            core_points=["Selection"], gallery="gallery.json", pinterest=pins, figures=[self.fig]
        )
        self.count = 0

    def cli(self, expected=2, *flags):
        self.count += 1
        name = f"proof-{self.count}"
        (self.root / "plan.json").write_text(json.dumps(self.plan), encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-X",
                "utf8",
                SCRIPTS / "figure_review.py",
                "plan.json",
                "--out",
                name,
                *flags,
            ],
            cwd=self.root,
            capture_output=True,
            encoding="utf-8",
            timeout=20,
        )
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
        out = self.root / f"{name}.json"
        html = self.root / f"{name}.html"
        if expected == 2:
            self.assertFalse(out.exists() or html.exists())
            return result.stderr
        return json.loads(out.read_text(encoding="utf-8")), html.read_text(encoding="utf-8")

    def test_complete_summary_and_local_html(self):
        data, page = self.cli(0, "--require-full")
        self.assertEqual(data["status"], "complete")
        self.assertEqual((data["gallery_count"], data["pin_count"]), (20, 2))
        result = data["figures"][0]
        self.assertEqual(result["chosen"], 3)
        self.assertEqual(len(result["rounds"]), 3)
        self.assertEqual(result["rounds"][2]["groups"], ["F1"])
        self.assertIn("&lt;clear&gt;", page)
        self.assertNotIn('src="https:', page)

    def test_limited_sources_require_disclosure(self):
        self.plan.update(gallery="", pinterest=[])
        self.fig["concepts"][0].update(ranks=[], alternative="Original sketch from report")
        self.cli()
        self.plan.update(gallery_limit="Offline", pinterest_limit="No network access")
        for data, _ in (self.cli(0), self.cli(1, "--require-full")):
            self.assertEqual(data["status"], "limited")
            self.assertEqual(len(data["limits"]), 2)

    def test_sketch_and_proof_images_cannot_be_reused(self):
        for key, repeat in (("sketch_b", "4.png"), ("masked_png", "3.png"), ("gray_png", "6.png")):
            with self.subTest(key=key):
                original = self.fig[key]
                self.fig[key] = repeat
                self.cli()
                self.fig[key] = original

    def test_changed_png_comment_or_unrelated_slide_is_not_a_revision(self):
        path = self.root / "3.png"
        path.write_bytes(preview(1, b"Different comment"))
        self.assertIn("PNG", self.cli())
        path.write_bytes(preview(3))
        deck(self.root / "3.pptx", 1, other_page=10)
        self.assertIn("PPTX", self.cli())

    def test_damaged_and_recompressed_png(self):
        path = self.root / "3.png"
        path.write_bytes(preview(1, level=0))
        self.assertIn("PNG", self.cli())
        raw = bytearray(preview(3))
        raw[raw.index(b"IDAT") + 4] ^= 1
        path.write_bytes(raw)
        self.assertIn("PNG", self.cli())

    def test_distinct_selected_figures(self):
        self.plan["figures"].append(dict(self.fig, name="Intro", kind="intro"))
        self.assertIn("distinct selected", self.cli())

    def test_hidden_group_does_not_verify_concept(self):
        from zipfile import ZipFile

        path = self.root / "3.pptx"
        with ZipFile(path) as archive:
            entries = {key: archive.read(key) for key in archive.namelist()}
        slide = "ppt/slides/slide1.xml"
        entries[slide] = entries[slide].replace(
            b"</p:spTree>",
            b'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="90" name="F2" hidden="1"/></p:nvGrpSpPr>'
            b'<p:sp><p:nvSpPr><p:cNvPr id="91" name="Hidden"/></p:nvSpPr></p:sp></p:grpSp></p:spTree>',
        )
        with ZipFile(path, "w") as archive:
            for key, value in entries.items():
                archive.writestr(key, value)
        self.assertIn(b'name="F2"', entries[slide])
        self.fig["concepts"][0]["group"] = "F2"
        self.assertIn("visible group", self.cli())

    def test_selecting_a_clean_earlier_draft(self):
        deck(self.root / "3.pptx", 3, dense=True)
        self.assertIn("density", self.cli())
        self.fig["chosen"] = 2
        self.assertIn("review_notes", self.cli())
        self.fig["review_notes"] = "The bottom margin leaves an intentional gap."
        data, _ = self.cli(0)
        self.assertEqual(data["figures"][0]["chosen"], 2)
        self.fig["rounds"].pop()
        self.cli()

    def test_missing_mechanism_or_invalid_mapping(self):
        self.plan["core_points"].append("Normalization")
        self.cli()
        self.plan["core_points"].pop()
        point = self.fig["concepts"][0]
        for key, value in (("group", "F2"), ("ranks", [21]), ("b", point["a"].upper())):
            with self.subTest(key=key):
                original = point[key]
                point[key] = value
                self.cli()
                point[key] = original

    def test_bad_pin_sources(self):
        pin = self.plan["pinterest"][1]
        for url in (
            "https://www.pinterest.com/search/pins/?q=test",
            "https://pinterest.com.example.org/pin/2/",
            "https://pinterest.com/pin/1/",
            "https://example.org@pinterest.com/pin/2/",
        ):
            with self.subTest(url=url):
                pin["url"] = url
                self.cli()
        pin.update(url="https://pinterest.com/pin/2/", purpose="layout")
        self.cli()

    def test_duplicate_and_uninspected_papers(self):
        path = self.root / "gallery.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        for field, value in (("title", "Paper 2"), ("id", "2"), ("seen", "")):
            with self.subTest(field=field):
                first = doc["rows"][0]
                original = first[field]
                first[field] = value
                path.write_text(json.dumps(doc), encoding="utf-8")
                self.cli()
                first[field] = original


if __name__ == "__main__":
    unittest.main()
