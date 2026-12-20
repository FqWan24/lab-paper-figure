"""Create a local visual review copy of your own PPTX. This is NOT a redaction tool."""

import argparse
import re
from pathlib import Path, PurePosixPath
from xml.parsers import expat
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

TEXT = {
    "http://schemas.openxmlformats.org/drawingml/2006/main t",
    "http://schemas.openxmlformats.org/officeDocument/2006/math t",
    "http://purl.oclc.org/ooxml/drawingml/main t",
    "http://purl.oclc.org/ooxml/officeDocument/math t",
}
OPEN_TAG = re.compile(rb"""<(?:[^"'<>]|"[^"]*"|'[^']*')+>""")


def without_labels(data):
    """Splice only text payloads. Preserve prefixes, shape geometry and group transforms."""
    if b"<!DOCTYPE" in data or b"\0" in data:
        raise ValueError("Unsupported slide XML.")
    parser = expat.ParserCreate(namespace_separator=" ")
    result = bytearray()
    start = None
    pos = count = 0

    def begin(tag, attrs):
        nonlocal start
        if start is not None:
            raise ValueError("Unexpected nested text.")
        if tag in TEXT:
            match = OPEN_TAG.match(data, parser.CurrentByteIndex)
            if not match:
                raise ValueError("Unsupported text element.")
            start = match.end()

    def end(tag):
        nonlocal start, pos, count
        if tag in TEXT:
            stop = parser.CurrentByteIndex
            if stop > start:
                result.extend(data[pos:start])
                pos = stop
                count += 1
            start = None

    parser.StartElementHandler = begin
    parser.EndElementHandler = end
    parser.Parse(data, True)
    result.extend(data[pos:])
    return bytes(result), count


def mask(source, out):
    if source.suffix.lower() != ".pptx" or out.suffix.lower() != ".pptx":
        raise ValueError("Use .pptx files.")
    if out.exists() or out.is_symlink():
        raise FileExistsError("Choose a new path for the review copy.")
    with ZipFile(source) as deck:
        names = deck.namelist()
        if (
            not (0 < len(names) == len(set(names)) < 10000)
            or sum(item.file_size for item in deck.infolist()) > 160_000_000
        ):
            raise ValueError("Oversized or duplicate package members.")
        if any(re.search(r"^/|[:\\]", n) or ".." in PurePosixPath(n).parts for n in names):
            raise ValueError("Invalid package paths.")
        types = deck.read("[Content_Types].xml").lower()
        if b"presentationml.presentation.main+xml" not in types or "ppt/presentation.xml" not in names:
            raise ValueError("Expected a standard PowerPoint presentation.")
        if any(kind in types for kind in (b"macroenabled", b"vba", b"activex", b"oleobject")):
            raise ValueError("Active content is unsupported.")
        slides = {}
        total = 0
        for name in names:
            if re.fullmatch(r"ppt/slides/[^/]+\.xml", name):
                slides[name], n = without_labels(deck.read(name))
                total += n
        if not total:
            raise ValueError("No native slide text was found.")
        out.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(out, "x", compression=ZIP_DEFLATED) as target:
            for name in names:
                target.writestr(name, slides[name] if name in slides else deck.read(name))
    return len(slides), total


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("--out", type=Path, required=True, help="New review PPTX, never an existing file")
    args = cli.parse_args()
    try:
        pages, runs = mask(args.source, args.out)
    except (BadZipFile, OSError, ValueError, RuntimeError, KeyError, expat.ExpatError) as exc:
        cli.error(str(exc))
    print(f"Masked {runs} native text runs on {pages} slides.")
    print("Review only. Images, charts, masters, fields, object names and notes may retain text.")
