"""Preview a single, tightly cropped PDF page at its intended publication width.

Rendering and PDF text extraction need PyMuPDF >= 1.24.3.
"""

import argparse
import csv
import math
import re
from collections import Counter
from pathlib import Path


def field(value):
    """Normalize whitespace and prevent text being interpreted as a formula."""
    text = re.sub(r"\s+", " ", value).strip()
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text


def make_proof(source, number, width, out, dpi):
    try:
        import pymupdf as pdf
    except ImportError as exc:
        raise RuntimeError("Install PyMuPDF >= 1.24.3 to generate print proofs.") from exc

    if not math.isfinite(width) or not 10 <= width <= 2000 or not 48 <= dpi <= 600:
        raise ValueError("Choose 10–2000 pt and 48–600 dpi.")
    targets = [out.with_suffix(ext) for ext in (".pdf", ".png", ".tsv")]
    for target in targets:
        if target.is_symlink() or (target.exists() and target.samefile(source)):
            raise ValueError("Use a different name for the proof.")
    proof, raster, tsv = targets
    out.parent.mkdir(parents=True, exist_ok=True)
    with pdf.open(str(source)) as doc, pdf.open() as dst:
        if not doc.is_pdf or doc.needs_pass:
            raise ValueError("Use a PDF that opens without a password.")
        if not 1 <= number <= len(doc):
            raise ValueError(f"{source} has {len(doc)} pages.")
        page = doc[number - 1]
        if page.rect.is_empty or page.rect.is_infinite:
            raise ValueError("Invalid PDF page dimensions.")
        height = width * page.rect.height / page.rect.width
        if math.ceil(width * dpi / 72) * math.ceil(height * dpi / 72) > 60_000_000:
            raise ValueError("Reduce preview DPI or crop the source figure first.")
        sheet = dst.new_page(width=width, height=height)
        sheet.show_pdf_page(sheet.rect, doc, number - 1)
        dst.save(str(proof), garbage=4, deflate=True)

    with pdf.open(str(proof)) as doc:
        page = doc[0]
        page.get_pixmap(dpi=dpi, alpha=False).save(str(raster))
        spans = []
        for block in page.get_text("dict", flags=0)["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    text = field(span["text"])
                    if text:
                        spans.append((round(span["size"], 2), field(span["font"]), text))
        counts = Counter(round(sz, 1) for sz, _, txt in spans if len(txt) > 1)
        print(out.name, f"{page.rect.width:.1f} × {page.rect.height:.1f} pt", counts.most_common(6))
        if not spans:
            print("No extractable text. Inspect the rendering manually.")
        with tsv.open("w", encoding="utf-8-sig", newline="") as f:
            rows = csv.writer(f, delimiter="\t")
            rows.writerow(("字号 pt", "字体", "片段"))
            for sz, font, txt in sorted(spans):
                rows.writerow((f"{sz:.2f}", font, txt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--width-pt", type=float, required=True)
    parser.add_argument("--out", type=Path, required=True, help="Output prefix for PDF, PNG and TSV.")
    parser.add_argument("--dpi", type=int, default=160)
    args = parser.parse_args()
    try:
        make_proof(args.source, args.page, args.width_pt, args.out, args.dpi)
    except (OSError, ValueError, RuntimeError, OverflowError) as exc:
        parser.error(str(exc))
