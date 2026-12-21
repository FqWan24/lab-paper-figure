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
            focus=dict(
                takeaway="Selecting the maximum keeps the middle value.",
                primary="Selection",
                expand="Line up the candidates with the cut and the output slot.",
                first_read="The marked middle cell stands out across all rows.",
                second_read="The two marks above the line compete for one slot. Only the higher one connects.",
                cuts=[dict(item="Tie rule", to="caption", why="The top value is unique.")],
            ),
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
        self.plan = dict(gallery="gallery.json", pinterest=pins, figures=[self.fig])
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
        if expected == 2 or "--plan-only" in flags:
            self.assertFalse(out.exists() or html.exists())
            return result.stderr if expected == 2 else result.stdout
        return json.loads(out.read_text(encoding="utf-8")), html.read_text(encoding="utf-8")

    def test_complete_summary_and_local_html(self):
        data, page = self.cli(0, "--require-full")
        self.assertEqual(data["status"], "complete")
        self.assertEqual((data["gallery_count"], data["pin_count"]), (20, 2))
        result = data["figures"][0]
        self.assertEqual(result["chosen"], 3)
        self.assertEqual(len(result["rounds"]), 3)
        self.assertEqual(result["rounds"][2]["groups"], ["F1"])
        self.assertEqual(
            (result["primary"], result["focus_group"], result["off_page"]), ("Selection", "F1", 1)
        )
        self.assertIn("&lt;clear&gt;", page)
        self.assertIn(self.fig["focus"]["second_read"], page)
        self.assertNotIn('src="https:', page)

    def test_plan_before_sources_or_rendering(self):
        focus = self.fig["focus"]
        del focus["first_read"]
        del focus["second_read"]
        self.cli()  # A final review must report what stood out in the actual rendering.
        self.plan = dict(
            figures=[dict(name="Fig", kind="framework", focus=focus, concepts=[dict(name="Selection")])]
        )
        self.assertIn("planned", self.cli(0, "--plan-only"))
        self.cli(2, "--plan-only", "--require-full")
        focus["primary"] = "Unlisted"
        self.cli(2, "--plan-only")

    def test_expand_and_close_inspection_must_add_information(self):
        focus = self.fig["focus"]
        for field in ("takeaway", "first_read", "expand"):
            focus["second_read"] = focus[field].upper().rstrip(".") + "!"
            self.cli()
        focus["expand"] = focus["primary"]
        self.cli(2, "--plan-only")

    def test_older_focus_is_readable_but_not_complete(self):
        focus = self.fig["focus"]
        del focus["expand"], focus["second_read"]
        self.cli(2, "--plan-only")
        data, page = self.cli(0)
        self.assertEqual(data["status"], "limited")
        self.assertIn("second_read", page)
        self.cli(1, "--require-full")

    def test_first_read_cannot_be_a_copy_of_the_intended_message(self):
        focus = self.fig["focus"]
        for text in (focus["primary"], focus["takeaway"].upper().rstrip(".") + "!"):
            with self.subTest(text=text):
                focus["first_read"] = text
                self.cli()

    def test_one_identifiable_primary_and_takeaway(self):
        focus = self.fig["focus"]
        for key, value in (
            ("primary", ""),
            ("primary", ["Selection"]),
            ("primary", "Tie rule"),
            ("takeaway", " "),
        ):
            with self.subTest(key=key, value=value):
                self.fig["focus"] = dict(focus, **{key: value})
                self.cli(2, "--plan-only")
        self.fig["focus"] = focus
        self.fig["concepts"].append(dict(self.fig["concepts"][0]))
        self.cli(2, "--plan-only")

    def test_support_requires_a_reason_even_when_it_shares_the_main_group(self):
        supporting = dict(self.fig["concepts"][0], name="Row order")
        self.fig["concepts"].append(supporting)
        self.cli(2, "--plan-only")
        self.cli()
        supporting["needed"] = "Without row alignment, a single winner could be mistaken for three."
        self.cli(0, "--plan-only")
        self.cli(0, "--require-full")
        self.fig["focus"]["cuts"][0]["item"] = "Row order"
        self.cli()

    def test_cuts_must_be_explained_and_off_the_page(self):
        cut = self.fig["focus"]["cuts"][0]
        for key, value in (("item", "Selection"), ("item", ""), ("to", "figure"), ("why", "")):
            with self.subTest(key=key, value=value):
                self.fig["focus"]["cuts"] = [dict(cut, **{key: value})]
                self.cli(2, "--plan-only")
        self.fig["focus"]["cuts"] = [cut, dict(cut, item="TIE RULE.", to="body")]
        self.cli(2, "--plan-only")
        self.fig["focus"]["cuts"] = []
        self.cli()
        self.fig["focus"]["minimal"] = "Removing the only comparison would hide what won."
        self.cli(0, "--require-full")

    def test_shared_subject_can_support_two_different_readings(self):
        intro = dict(self.fig, name="Intro", kind="intro", focus=dict(self.fig["focus"]))
        self.plan["figures"].append(intro)
        self.cli(2, "--plan-only")
        intro["focus"]["takeaway"] = "The first item loses despite its early position."
        intro["focus"]["cuts"] = [
            dict(item="Full scoring procedure", to="other_figure", why="The method explains scoring."),
            dict(item="Optimizer", to="body", why="Training is outside this example."),
            dict(item="Repeated legend", to="omit", why="The shared row labels suffice."),
        ]
        self.cli(0, "--plan-only")
        self.plan["core_points"] = ["Selection"]
        del intro["focus"]
        self.cli(2, "--plan-only")

    def test_legacy_inventory_cannot_claim_a_full_focus_review(self):
        del self.fig["focus"]
        self.cli()
        self.plan["core_points"] = ["Selection", "Tie rule"]
        for data, _ in (self.cli(0), self.cli(1, "--require-full")):
            self.assertEqual(data["status"], "limited")
            self.assertTrue(data["limits"])

    def test_focus_and_removed_details_escape_markup(self):
        focus = self.fig["focus"]
        focus["takeaway"] = "Choose <winner> & keep its position."
        focus["cuts"][0]["item"] = "<script>fake()</script>"
        _, page = self.cli(0)
        self.assertIn("&lt;winner&gt; &amp; keep its position.", page)
        self.assertIn("&lt;script&gt;fake()&lt;/script&gt;", page)
        self.assertNotIn("<script>fake()", page)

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
        focus = dict(self.fig["focus"], takeaway="The first item loses despite its early position.")
        self.plan["figures"].append(dict(self.fig, name="Intro", kind="intro", focus=focus))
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

    def test_invalid_mapping(self):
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
