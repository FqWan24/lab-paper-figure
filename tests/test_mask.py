"""Review copies keep geometry and tolerate arbitrary DrawingML namespace prefixes."""

import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.parsers.expat import ExpatError
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab-paper-figure/scripts"))
from labdraw import Figure
from mask_labels import mask, without_labels

sys.path.pop(0)


class MaskTest(unittest.TestCase):
    def test_nested_labels_and_other_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.pptx"
            out = Path(tmp) / "review" / "preview.pptx"
            f = Figure()
            with f.group("F1", "Matrix"):
                f.matrix(2, 2, 15, 13, [["a", "b"], ["c", "d"]])
                f.arrow([(35, 10), (54, 10)])
            f.page()
            f.text("q_{i}", 20, 30, 40, 20)
            f.save(source)
            original = source.read_bytes()
            self.assertEqual(mask(source, out), (2, 6))
            with ZipFile(out) as copy, ZipFile(source) as src:
                self.assertEqual(src.namelist(), copy.namelist())
                for name in src.namelist():
                    if name.startswith("ppt/slides/slide"):
                        before = ET.fromstring(src.read(name))
                        for label in before.findall(".//{*}t"):
                            label.text = None
                        self.assertEqual(
                            ET.tostring(before), ET.tostring(ET.fromstring(copy.read(name)))
                        )
                    else:
                        self.assertEqual(src.read(name), copy.read(name))
            for path in (source, out):
                with self.assertRaises(FileExistsError):
                    mask(source, path)
            self.assertEqual(original, source.read_bytes())

    def test_only_native_payloads_are_spliced(self):
        raw = (
            b'<root xmlns:g="http://schemas.openxmlformats.org/drawingml/2006/main" '
            b'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
            b'<t>unchanged</t><g:t a=">">X&amp;Y</g:t><g:t/><m:t><![CDATA[q]]></m:t></root>'
        )
        expected = raw.replace(b"X&amp;Y", b"").replace(b"<![CDATA[q]]>", b"")
        self.assertEqual(without_labels(raw), (expected, 2))
        for bad in (b"<!DOCTYPE x><x/>", b"<x>", b"\x00"):
            with self.assertRaises((ValueError, ExpatError)):
                without_labels(bad)


if __name__ == "__main__":
    unittest.main()
