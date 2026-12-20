"""Self-contained checks for skill links, figure annotations and the README example."""

import json
import re
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "lab-paper-figure"


class PackageTest(unittest.TestCase):
    def test_local_links(self):
        pages = [ROOT / "README.md", SKILL / "SKILL.md", *SKILL.glob("references/*.md")]
        for page in pages:
            body = page.read_text(encoding="utf-8")
            for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", body):
                if target.startswith("https://"):
                    continue
                name, _, anchor = target.partition("#")
                dest = (page.parent / name).resolve() if name else page
                with self.subTest(page=page.name, target=target):
                    self.assertTrue(dest.is_file() and dest.is_relative_to(ROOT))
                    if page.is_relative_to(SKILL):
                        self.assertTrue(dest.is_relative_to(SKILL))
                    if anchor:
                        self.assertIn("# " + anchor, dest.read_text(encoding="utf-8"))

    def test_annotations(self):
        data = json.loads((SKILL / "assets/concepts.json").read_text(encoding="utf-8"))
        demo = (SKILL / "assets/concept-lab.html").read_text(encoding="utf-8")
        self.assertTrue(data)
        for item, info in data.items():
            with self.subTest(item=item):
                x, y, w, h = info["box"]
                self.assertTrue(min(x, y) >= 0 and min(w, h) > 0)
                self.assertTrue(x + w <= 100 and y + h <= 100)
                self.assertTrue(all(info[k].strip() for k in ("tags", "seen", "limit")))
                self.assertIn("#f=" + item, demo)
        self.assertNotRegex(demo, r"(?i)<(?:img|iframe|script|link)\b[^>]*\b(?:src|href)\s*=")

    def test_readme_figure(self):
        root = ET.parse(ROOT / "docs/selection.svg").getroot()
        self.assertTrue(root.tag.endswith("}svg"))
        for node in root.iter():
            self.assertNotIn(node.tag.split("}")[-1], {"image", "script", "foreignObject"})
        svg = "{http://www.w3.org/2000/svg}"
        kept = root.find(f"{svg}g[@id='Surviving-tokens']")
        self.assertIsNotNone(kept)
        self.assertEqual([s.text for s in kept.iter(svg + "text")], ["x₂", "x₅", "x₆", "x₈"])

    def test_offline_visuals_follow_the_default_palette(self):
        style = json.loads((SKILL / "assets/style.json").read_text(encoding="utf-8"))
        for file in (ROOT / "docs/selection.svg", SKILL / "assets/concept-lab.html"):
            content = file.read_text(encoding="utf-8")
            self.assertIn(style["font"], content)
            for token in ("cyan", "ink", "mint", "red"):
                self.assertIn(style["colors"][token], content)


if __name__ == "__main__":
    unittest.main()
