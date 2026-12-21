"""Exercise the installed-style CLI with generated, offline test slides."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

SKILL = Path(__file__).resolve().parents[1] / "lab-paper-figure"
CHECK = SKILL / "scripts/style_check.py"


def label(runs, name="Head", x=100000, fill="A2D6DC"):
    return f"""<sp><nvSpPr><cNvPr name="{name}"/></nvSpPr>
    <spPr><xfrm><off x="{x}" y="100000"/><ext cx="4800000" cy="1500000"/></xfrm>
    <solidFill><srgbClr val="{fill}"/></solidFill></spPr>
    <txBody><lstStyle><lvl1pPr><defRPr b="1" sz="1500"><latin typeface="+mn-lt"/>
    <ea typeface="SimSun"/></defRPr></lvl1pPr></lstStyle><p>{runs}</p></txBody></sp>"""


def group(items, scale=1):
    return f"""<grpSp><nvGrpSpPr><cNvPr name="Group"/></nvGrpSpPr><grpSpPr>
    <xfrm><off x="0" y="0"/><ext cx="{scale * 100}" cy="{scale * 100}"/>
    <chOff x="0" y="0"/><chExt cx="100" cy="100"/></xfrm></grpSpPr>{items}</grpSp>"""


class StyleTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.deck = self.root / "test.pptx"
        self.report = self.root / "report.json"

    def write(self, *slides):
        # Presentation order deliberately differs from slide filenames.
        ids, links = "", ""
        with ZipFile(self.deck, "w") as z:
            for n, data in enumerate(slides):
                i = len(slides) - n
                ids += f'<sldId id="{256 + n}" r:id="s{i}"/>'
                links += f'<Relationship Type="p/slide" Id="s{i}" Target="slides/slide{i}.xml"/>'
                z.writestr(
                    f"ppt/slides/slide{i}.xml", f"<sld><cSld><spTree>{data}</spTree></cSld></sld>"
                )
            z.writestr(
                "ppt/presentation.xml",
                '<presentation xmlns:r="rel">'
                f'<sldIdLst>{ids}</sldIdLst><sldSz cx="10058400" cy="3352800"/></presentation>',
            )
            z.writestr(
                "ppt/_rels/presentation.xml.rels",
                f"<Relationships>{links}"
                '<Relationship Type="p/theme" Id="theme" Target="/ppt/theme.xml"/></Relationships>',
            )
            z.writestr(
                "ppt/theme.xml",
                '<theme><fontScheme><minorFont><latin typeface="Palatino Linotype"/>'
                "</minorFont></fontScheme></theme>",
            )

    def cli(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", CHECK, self.deck, "--json", self.report, *args],
            encoding="utf-8",
            capture_output=True,
            cwd=self.root,
            timeout=20,
        )
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
        if expected != 2:
            return json.loads(self.report.read_text(encoding="utf-8"))["slides"]

    def test_inherited_styles_mixed_runs_and_presentation_order(self):
        runs = '<r><rPr i="1"/><t>Features</t></r><r><rPr b="0"/><t> 1</t></r>'
        self.write(group(group(label(runs), scale=2)), "<pic/>")
        first, last = self.cli("--width-pt", "396")
        self.assertEqual(first["issues"], [])
        self.assertEqual(first["latin_runs"], {"Palatino Linotype": 2})  # Label and numeric run.
        self.assertEqual(first["median_pt"], 7.5)
        self.assertEqual(first["fully_bold_boxes"], 0)
        self.assertAlmostEqual(first["bold_ratio"], 8 / 9, places=4)
        self.assertIn("no_text", {i["code"] for i in last["issues"]})
        self.cli("--page", "1", "--strict")
        self.cli("--page", "2", "--strict", expected=1)
        self.cli("--page", "3", expected=2)

    def test_font_and_paper_scale_affect_actual_runs(self):
        runs = '<r><t>A</t></r><r><rPr b="0"><latin typeface="Other"/></rPr><t>Different family</t></r>'
        self.write(group(label(runs, "Pair role=label", fill="AA44CC"), scale=2))
        issues = self.cli("--strict", "--width-pt", "198", expected=1)[0]["issues"]
        by_code = {i["code"]: i for i in issues}
        self.assertTrue({"font", "size", "weight", "role_weight", "palette"} <= by_code.keys())
        self.assertEqual(by_code["font"]["objects"], ["Pair role=label"])
        self.assertEqual(by_code["palette"]["level"], "review")
        self.cli()  # Without --strict the JSON still contains the findings.

    def test_geometry_density_and_explicit_profile(self):
        self.write(group(group(label("<r><t>" + "x" * 450 + "</t></r>", x=400000)), scale=2))
        codes = {i["code"] for i in self.cli("--strict", expected=1)[0]["issues"]}
        self.assertTrue({"overflow", "margin", "density"} <= codes)
        self.write(label('<r><rPr><latin typeface="Other"/></rPr><t>Layer</t></r>'))
        config = json.loads((SKILL / "assets/style.json").read_text(encoding="utf-8"))
        config["font"] = "Other"
        custom = self.root / "custom.json"
        custom.write_text(json.dumps(config), encoding="utf-8")
        self.cli("--style", custom, "--strict")

    def test_density_alone_blocks_440_units_across_short_labels(self):
        # Twenty short labels with normal margins and print size. No single long paragraph.
        for text, units, severity in (
            ("x" * 14, 280, "review"),
            ("x" * 22, 440, "error"),
            ("格" * 11, 440, "error"),
        ):
            with self.subTest(text=text):
                cells = []
                for n in range(20):
                    cell = label(f"<r><t>{text}</t></r>", f"Label {n}", 100000 + n % 2 * 5000000)
                    cell = cell.replace('y="100000"', f'y="{100000 + n // 2 * 320000}"')
                    cells.append(cell.replace('cy="1500000"', 'cy="300000"'))
                self.write(group("".join(cells)))
                slide = self.cli("--strict", expected=int(severity == "error"))[0]
                self.assertEqual((slide["text_target"], slide["text_limit"]), (270, 360))
                self.assertEqual(slide["text_units"], units)
                levels = {i["code"]: i["level"] for i in slide["issues"]}
                self.assertEqual(levels["density"], severity)
                self.assertNotIn("long_label", levels)
                self.assertNotIn("error", [level for code, level in levels.items() if code != "density"])

    def test_many_numbers_can_dominate_without_exceeding_text_limit(self):
        for count, total, expected in [(30, 50, True), (29, 48, False), (30, 51, False)]:
            with self.subTest(count=count, total=total):
                cells = []
                for i in range(total):
                    # Different runs within one number count once. Indexed variables aren't bare values.
                    value = "<r><t>−1.</t></r><r><t>5%</t></r>" if i < count else "<r><t>x2</t></r>"
                    cell = label(value, f"Sample {i}", 100000 + (i % 6) * 1660000)
                    cell = cell.replace('y="100000"', f'y="{100000 + i // 6 * 360000}"')
                    cells.append(cell.replace('cx="4800000" cy="1500000"', 'cx="1500000" cy="340000"'))
                self.write(group("".join(cells)))
                result = self.cli("--strict")[0]
                self.assertEqual(result["numeric_labels"], count)
                self.assertLess(result["text_units"], result["text_target"])
                levels = {v["code"]: v["level"] for v in result["issues"]}
                self.assertEqual(levels.get("numeric_detail"), "review" if expected else None)

    def test_scripts_and_unresolved_properties(self):
        chinese = "<r><t>矩阵</t></r>"
        variable = '<r><rPr i="1"/><t>x</t></r><r><rPr baseline="-23000" sz="800"/><t>i</t></r>'
        self.write(group(label(chinese) + label(variable, "Parameter role=variable"), 2))
        self.assertEqual(self.cli("--strict")[0]["issues"], [])
        self.write(label("<r><t>Text</t></r>").replace('typeface="+mn-lt"', 'typeface=""'))
        self.assertIn("unset_font", {i["code"] for i in self.cli("--strict", expected=1)[0]["issues"]})
        before = self.deck.read_bytes()
        self.cli("--json", self.deck, expected=2)
        self.assertEqual(before, self.deck.read_bytes())

    def test_numeric_faces_and_secondary_matrix_entries(self):
        self.write(group(label('<r><rPr><latin typeface="Other"/></rPr><t>12.8</t></r>')))
        result = self.cli("--strict", expected=1)[0]
        self.assertIn("font", {i["code"] for i in result["issues"]})
        self.write(group(label('<r><rPr><latin typeface="Other"/></rPr><t>θ</t></r>')))
        self.assertIn("math_font", {i["code"] for i in self.cli("--strict")[0]["issues"]})
        cells = label('<r><rPr b="0"/><t>000000000000</t></r>', name="Background role=cell")
        self.write(group(label("<r><t>Score</t></r>", name="Axis role=label") + cells))
        result = self.cli("--strict")[0]
        self.assertLess(result["bold_ratio"], 0.5)
        self.assertIn("weight", {i["code"] for i in result["issues"] if i["level"] == "review"})

    def test_single_accent_is_not_sufficient_for_unrelated_fills(self):
        colors = ["A2D6DC"] * 3 + ["03ACDA", "F26FBB", "F44812"]
        self.write(
            group(
                "".join(
                    label("<r><t>Layer</t></r>", f"Block {i}", fill=color)
                    for i, color in enumerate(colors)
                ),
                2,
            )
        )
        result = self.cli("--strict")[0]
        self.assertEqual(result["off_palette_ratio"], 0.5)
        self.assertEqual([i["code"] for i in result["issues"]], ["palette"])

    @unittest.skipUnless(importlib.util.find_spec("pymupdf"), "optional PyMuPDF")
    def test_overlapping_headings_in_pdf(self):
        import pymupdf

        pdf = self.root / "overlap.pdf"
        self.write(group(label("<r><t>Signals</t></r>"), 2))
        with pymupdf.open() as doc:
            page = doc.new_page(width=396, height=132)
            page.insert_text((10, 18), "Signals", fontsize=9)
            page.insert_text((31, 18), "Features", fontsize=9)
            page.insert_text((90, 18), "Output", fontsize=9)
            doc.save(str(pdf))
        issues = self.cli("--pdf", pdf)[0]["issues"]
        hit = next(i for i in issues if i["code"] == "pdf_overlap")
        self.assertEqual(hit["objects"], ["Signals / Features"])

    @unittest.skipUnless(importlib.util.find_spec("pymupdf"), "optional PyMuPDF")
    def test_pdf_font_substitution_on_selected_page(self):
        import pymupdf

        pdf = self.root / "second.pdf"
        self.write("<pic/>", label("<r><t>Label</t></r>"))
        with pymupdf.open() as doc:
            doc.new_page(width=396, height=132).insert_text((12, 12), "Label", fontsize=7)
            doc.save(str(pdf))
        result = self.cli("--pdf", pdf, "--page", "2", "--strict", expected=1)[0]
        self.assertIn("pdf_font", {i["code"] for i in result["issues"]})
        self.assertEqual(result["pdf"]["min_pt"], 7)


if __name__ == "__main__":
    unittest.main()
