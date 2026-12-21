"""Audit editable slide text and geometry at print size. No network or renderer required."""

import argparse
import json
import posixpath
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

# Also support Python's isolated mode without importing from the project directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import layout_metrics
finally:
    sys.path.pop(0)

DEFAULT = Path(__file__).resolve().parents[1] / "assets" / "style.json"
PRES = "ppt/presentation.xml"
LATIN = re.compile(r"[A-Za-z0-9À-ÖØ-öø-ÿ]")
GREEK = re.compile(r"[Α-ω]")
CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")


def xml(z, part):
    if z.getinfo(part).file_size > 32_000_000:
        raise ValueError(f"Oversized XML part {part}")
    data = z.read(part)
    if b"<!DOCTYPE" in data or b"\x00" in data:
        raise ValueError(f"Unsupported XML in {part}")
    return ET.fromstring(data)


def links(z, part, kind):
    folder, name = posixpath.split(part)
    rels = posixpath.join(folder, "_rels", name + ".rels")
    try:
        root = xml(z, rels)
    except KeyError:
        return {}
    return {
        r.get("Id"): posixpath.normpath(posixpath.join(folder, r.attrib["Target"])).lstrip("/")
        for r in root
        if r.get("Type", "").endswith("/" + kind) and r.get("TargetMode", "Internal") == "Internal"
    }


def inheritance(z, part):
    """Resolve the current slide's theme. Never assume the first master is active."""
    layout = master = None
    for kind in ("slideLayout", "slideMaster"):
        target = next(iter(links(z, part, kind).values()), None)
        if not target:
            break
        part = target
        if kind == "slideLayout":
            layout = xml(z, part)
        else:
            master = xml(z, part)
    theme = next(iter((links(z, part, "theme") or links(z, PRES, "theme")).values()), None)
    fonts = {}
    if theme:
        root = xml(z, theme)
        for code, tag in [("mj", "majorFont"), ("mn", "minorFont")]:
            face = root.find(".//{*}fontScheme/{*}" + tag + "/{*}latin")
            if face is not None:
                fonts[f"+{code}-lt"] = face.get("typeface")
    return layout, master, fonts


def defaults(shape, layout, master, pres):
    """Paragraph defaults, placeholder lists and master styles in precedence order."""
    ph = shape.find("*/{*}nvPr/{*}ph")
    kind = ph.get("type") if ph is not None else None
    if ph is not None:
        for doc in (layout, master):
            if doc is None:
                continue
            for candidate in doc.findall(".//{*}sp"):
                slot = candidate.find("*/{*}nvPr/{*}ph")
                if slot is None:
                    continue
                match = slot.get("idx", "0") == ph.get("idx", "0")
                if doc is master and kind:
                    match = slot.get("type") == kind
                if match:
                    kind = kind or slot.get("type")
                    yield candidate.find("{*}txBody/{*}lstStyle")
                    break
    if master is not None:
        style = "otherStyle"
        if kind in ("title", "ctrTitle"):
            style = "titleStyle"
        elif kind in ("body", "obj", "subTitle"):
            style = "bodyStyle"
        yield master.find("{*}txStyles/{*}" + style)
    yield pres.find("{*}defaultTextStyle")


def runs(body, styles, fonts):
    """Yield visible runs. Inherit individual properties, not whole rPr elements."""
    fit = body.find("{*}bodyPr/{*}normAutofit")
    scale = int(fit.get("fontScale", "100000")) / 100000 if fit is not None else 1
    for para in body.findall("{*}p"):
        pp = para.find("{*}pPr")
        level = 1 + (int(pp.get("lvl", "0")) if pp is not None else 0)
        inherited = [para.find("{*}pPr/{*}defRPr")]
        for node in [body.find("{*}lstStyle"), *styles]:
            if node is not None:
                for key in (f"lvl{level}pPr", "defPPr"):
                    inherited.append(node.find("{*}" + key + "/{*}defRPr"))
        for run in para:
            text = re.sub(r"\s+", "", run.findtext("{*}t", ""))
            if not text:
                continue
            props = {}
            for node in [run.find("{*}rPr"), *inherited]:
                if node is None:
                    continue
                for key, value in node.items():
                    props.setdefault(key, value)
                for key in ("latin", "ea"):
                    face = node.find("{*}" + key)
                    if face is not None and face.get("typeface"):
                        props.setdefault(key, face.get("typeface"))
            font = props.get("latin")
            props["latin"] = fonts.get(font, font)
            props["pt"] = int(props.get("sz", "0")) * scale / 100
            yield text, props


def normalize(face):
    return re.sub("[^a-z0-9]", "", face.lower())


def inspect_page(z, part, pres, style, width, size, number):
    root = xml(z, part)
    tree = root.find("{*}cSld/{*}spTree")
    layout, master, theme = inheritance(z, part)
    w, h = size
    factor = width * 12700 / w
    config = style["check"]
    target = style["font"]
    family = {normalize(s) for s in style["fallbacks"]}
    colors = style["colors"]
    neutral = {colors[k].upper() for k in ("paper", "light", "line", "ink", "navy", "muted")}
    palette = {s.upper() for s in colors.values()} - neutral
    issues = {}

    def notify(code, message, name=None, error=False):
        entry = issues.setdefault(
            code,
            {"level": "error" if error else "review", "code": code, "message": message, "objects": []},
        )
        if name and name not in entry["objects"]:
            entry["objects"].append(name)

    fonts, fills, strokes = Counter(), Counter(), Counter()
    sizes, boxes, accents = [], [], {}
    chars = bold = full = texts = chinese = numeric = 0
    primary = primary_bold = 0
    for shape, name, box, descr in layout_metrics.walk(tree, notify):
        if box:
            x, y, r, b = box
            if min(x, y, w - r, h - b) < -0.25 * 12700 / factor:
                notify("overflow", "Object extends beyond the page.", name, True)
            # A full-page background must not hide excess padding.
            if r - x < 0.99 * w or b - y < 0.99 * h:
                boxes.append(box)
        line = shape.find("{*}spPr/{*}ln")
        if line is not None and line.get("w") and line.find("{*}noFill") is None:
            pt = round(int(line.get("w")) * factor / 12700, 2)
            if pt > 0:
                strokes[pt] += 1
                if pt < 0.55 * style["lines"]["grid"] or pt > 1.7 * style["lines"]["focus"]:
                    notify("stroke", "Review hairlines or oversized outlines at print size.", name)
        color = shape.find("{*}spPr/{*}solidFill/{*}srgbClr")
        if color is not None:
            rgb = color.attrib["val"].upper()
            fills["#" + rgb] += 1
            channels = bytes.fromhex(rgb)
            if max(channels) - min(channels) >= 18 and "#" + rgb not in neutral:
                accents["#" + rgb] = name
        role = re.search(r"\brole=(\w+)", name + " " + descr)
        role = role.group(1) if role else None
        styles = list(defaults(shape, layout, master, pres))
        for body in shape.findall(".//{*}txBody"):
            weights = []
            units = 0
            fragments = []
            for text, props in runs(body, styles, theme):
                fragments.append(text)
                chars += len(text)
                cjk = len(CJK.findall(text))
                chinese += cjk
                units += len(text) + cjk
                is_bold = props.get("b") in ("1", "true")
                bold += len(text) * is_bold
                if role not in ("cell", "small", "detail"):
                    primary += len(text)
                    primary_bold += len(text) * is_bold
                weights.append(is_bold)
                font = props["latin"]
                if LATIN.search(text):
                    fonts[font or "(unset)"] += 1
                    if not font or font.startswith("+"):
                        notify("unset_font", "Set the Latin typeface explicitly.", name, True)
                    elif normalize(font) != normalize(target):
                        if normalize(font) in family:
                            notify("fallback", "Confirm the fallback font and line breaks.", name)
                        else:
                            notify("font", f"Use {target} for Latin text.", name, True)
                elif GREEK.search(text) and normalize(font or "") != normalize(target):
                    notify("math_font", "Check Greek glyphs against the math style.", name)
                if cjk and props.get("ea") != style["cjk_font"]:
                    notify("cjk", "Check CJK face and glyph coverage in the PDF.", name)
                if props.get("baseline", "0") != "0":
                    continue  # PDF proof reveals the rendered superscript/subscript size.
                if (
                    role in ("heading", "section", "label", "variable", "loss")
                    and not is_bold
                    and any(c.isalpha() for c in text)
                ):
                    notify("role_weight", "A primary label lacks bold weight.", name, True)
                if role in ("variable", "loss") and props.get("i") not in ("1", "true"):
                    notify("italic", "Review upright variables or loss symbols.", name)
                pt = round(props["pt"] * factor, 2)
                if not pt:
                    notify("unset_size", "Set text size explicitly.", name)
                    continue
                sizes.append(pt)
                if pt < config["min_text_pt"] - 0.05:
                    notify("small", "Inspect small labels at final width.", name)
                if pt > config["max_text_pt"] and any(c.isalpha() for c in text):
                    notify("large", "Check oversized labels.", name)
                if role in style["roles"] and abs(pt - style["roles"][role]) > 0.65:
                    notify("role_size", "Compare this role with its target size.", name)
            if weights:
                texts += 1
                if re.fullmatch(r"[+−-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)%?", "".join(fragments)):
                    numeric += 1
                full += all(weights)
                if units > config.get("max_label", 32):
                    notify("long_label", "Shorten the label or move prose to the caption.", name)
    ratio = bold / chars if chars else 0
    if not texts:
        notify("no_text", "No editable slide labels. Check for a flattened figure.", error=True)
    elif ratio < config["min_bold"]:
        # Background entries of a large matrix must not force every cell to be bold.
        adequate = primary and primary_bold / primary >= config["min_bold"]
        notify(
            "weight",
            "Review primary labels and variables separately from secondary values.",
            error=not adequate,
        )
    elif texts >= 12 and full == texts:
        notify("hierarchy", "Check whether secondary values compete with primary labels.")
    # Several full rows of short scores can obscure a result even below the character budget.
    # A real data table may need them all. This is a prompt for comparison, never a rejection.
    if (
        texts
        and numeric >= config.get("numeric_review_count", 30)
        and numeric / texts >= config.get("numeric_review_share", 0.6)
    ):
        notify(
            "numeric_detail",
            f"{numeric}/{texts} labels are numbers. Compare a version with only decisive labels, preserving the data and scale.",
        )
    if not tree.findall("{*}grpSp"):
        notify("groups", "Group related labels and geometry for joint editing.")
    if texts and (not sizes or median(sizes) < config["min_text_pt"] - 0.05):
        notify("size", "Main text is too small or lacks explicit sizing.", error=True)
    # Compare with a 396 x 132 pt figure. A taller canvas should not buy unlimited prose.
    area = (width / style["width_pt"]) ** 2 * 3 * h / w
    scale = min(area, area**0.75) if area >= 1 else max(0.35, area**0.85)
    budget = round(config["max_chars"] * scale)
    target_chars = round(config.get("target_chars", 270) * scale)
    if chars + chinese > target_chars:
        notify(
            "density",
            "Move explanations to the caption. Keep the decision and result visible.",
            error=chars + chinese > budget,
        )
    # Count placements, not unique shades. A single matching swatch should not
    # excuse unrelated colors on most objects. Native gradients are excluded.
    other = set(accents) - palette
    total = sum(fills[c] for c in accents)
    off = sum(fills[c] for c in other)
    if total and (
        off > 0.70 * total or (len(other) >= 3 and len(accents) - len(other) == 1 and off > 0.40 * total)
    ):
        for key in sorted(other, key=lambda c: (-fills[c], c)):
            notify("palette", "Check object colors against the profile.", accents[key])
    margins = None
    if boxes:
        xs, ys, rs, bs = zip(*boxes)
        margins = [round(v, 4) for v in (min(xs) / w, min(ys) / h, 1 - max(rs) / w, 1 - max(bs) / h)]
        if max(margins) > config["margin"]:
            notify(
                "margin",
                "Check excess outer space in the preview.",
                error=texts >= 4 and max(margins) > 2.5 * config["margin"],
            )
    layout = layout_metrics.analyze(tree, w, h, style.get("layout", {}))
    groups = []
    for group in tree.findall("{*}grpSp"):
        meta = group.find("{*}nvGrpSpPr/{*}cNvPr")
        if meta is None or meta.get("hidden") in ("true", "1"):
            continue
        if next(layout_metrics.walk(group, lambda *args: None), None) is not None:
            groups.append(meta.get("name", "").split("|", 1)[0].strip())
    return {
        "page": number,
        "text_boxes": texts,
        "numeric_labels": numeric,
        "fully_bold_boxes": full,
        "characters": chars,
        "text_units": chars + chinese,
        "text_target": target_chars,
        "text_limit": budget,
        "groups": groups,
        "layout": layout["metrics"],
        "bold_ratio": round(ratio, 4),
        "latin_runs": fonts,
        "median_pt": round(median(sizes), 2) if sizes else None,
        "fills": fills,
        "off_palette_ratio": round(off / total, 4) if total else None,
        "stroke_pt": dict(sorted(strokes.items())),
        "margins_ltrb": margins,
        "issues": list(issues.values()) + layout["issues"],
    }


def neighboring_labels(spans):
    """Flag likely same-row collisions. Ignore inline superscripts and narrow kerning."""
    row = []
    for span in sorted(spans, key=lambda s: s["origin"][1]):
        x0, _, x1, _ = span["bbox"]
        y = span["origin"][1]
        size = span["size"]
        row = [old for old in row if y - old["origin"][1] <= 0.24 * old["size"]]
        for previous in row:
            em = min(size, previous["size"])
            if em < 0.8 * max(size, previous["size"]) or y - previous["origin"][1] > 0.24 * em:
                continue
            left, _, right, _ = previous["bbox"]
            if min(right, x1) - max(left, x0) > 0.14 * em:
                yield previous["text"][:32] + " / " + span["text"][:32]
        row.append(span)


def proof(path, reports, count, style, width):
    try:
        import pymupdf
    except ImportError as exc:
        raise ValueError("Install PyMuPDF >=1.24.3 for --pdf.") from exc
    prefixes = [normalize(s) for s in [style["font"], *style["fallbacks"]]]
    with pymupdf.open(str(path)) as doc:
        if not doc.is_pdf or doc.needs_pass or len(doc) not in (count, len(reports)):
            raise ValueError("Use an unencrypted PDF of this deck, or --page N with a one-page export.")
        for result in reports:
            page = doc[result["page"] - 1 if len(doc) == count else 0]
            spans = [
                s
                for b in page.get_text("dict", flags=0)["blocks"]
                for line in b.get("lines", [])
                for s in line["spans"]
                if s["text"].strip()
            ]
            sizes = [s["size"] * width / page.rect.width for s in spans]
            latin = Counter(
                s["font"] for s in spans if LATIN.search(s["text"]) and not CJK.search(s["text"])
            )
            result["pdf"] = {
                "latin_spans": latin,
                "min_pt": round(min(sizes), 2) if sizes else None,
                "median_pt": round(median(sizes), 2) if sizes else None,
            }
            issues = result["issues"]
            overlaps = list(neighboring_labels(spans))
            if overlaps:
                issues.append(
                    dict(
                        level="review",
                        code="pdf_overlap",
                        objects=overlaps[:10],
                        message="Check adjacent text on the same baseline.",
                    )
                )
            if any(
                x0 < -0.6 or y0 < -0.6 or x1 > page.rect.width + 0.6 or y1 > page.rect.height + 0.6
                for x0, y0, x1, y1 in (s["bbox"] for s in spans)
            ):
                issues.append(
                    dict(
                        level="review",
                        code="pdf_bounds",
                        message="Inspect labels near the cropped PDF page edges.",
                    )
                )
            if not sizes or (result["latin_runs"] and not latin):
                issues.append(
                    dict(
                        level="review", code="pdf_text", message="Check outlined or missing PDF labels."
                    )
                )
            elif min(sizes) < style["check"]["min_text_pt"] - 0.05:
                issues.append(
                    dict(
                        level="review", code="pdf_small", message="Inspect small PDF spans and indices."
                    )
                )
            for font in latin:
                key = normalize(re.sub(r"^[A-Z]{6}\+", "", font))
                if not key.startswith(prefixes[0]):
                    known = key.startswith(tuple(prefixes[1:]))
                    issues.append(
                        dict(
                            level="review" if known else "error",
                            code="pdf_font",
                            message=f"Check Latin font substitution in PDF ({font}).",
                        )
                    )


def audit(args):
    profile = json.loads(args.style.read_text(encoding="utf-8-sig"))
    width = args.width_pt if args.width_pt is not None else profile["width_pt"]
    if not 10 <= width <= 2000:
        raise ValueError("Choose a paper width of 10–2000 pt.")
    with ZipFile(args.deck) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("Duplicate PPTX part.")
        pres = xml(z, PRES)
        size = tuple(int(pres.find("{*}sldSz").attrib[k]) for k in ("cx", "cy"))
        refs = links(z, PRES, "slide")
        pages = [
            refs[next(v for k, v in s.items() if k.endswith("}id"))]
            for s in pres.findall("{*}sldIdLst/{*}sldId")
        ]
        if not pages or min(size) <= 0 or (args.page is not None and not 1 <= args.page <= len(pages)):
            raise ValueError("Invalid slide number or page size.")
        reports = [
            inspect_page(z, p, pres, profile, width, size, n)
            for n, p in enumerate(pages, 1)
            if args.page in (None, n)
        ]
    if args.pdf:
        proof(args.pdf, reports, len(pages), profile, width)
    failed = any(i["level"] == "error" for s in reports for i in s["issues"])
    data = {
        "profile": profile.get("version"),
        "width_pt": width,
        "source_width_pt": size[0] / 12700,
        "slides": reports,
        "failed": failed,
    }
    return data


def check(args):
    data = audit(args)
    reports, width, failed = data["slides"], data["width_pt"], data["failed"]
    if args.json:
        if args.json.is_symlink() or (
            args.json.exists()
            and any(args.json.samefile(p) for p in (args.deck, args.style, args.pdf) if p)
        ):
            raise ValueError("Choose a JSON output distinct from all inputs.")
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for s in reports:
        print(
            f"Page {s['page']} @ {width:g} pt | {s['characters']} chars, {s['bold_ratio']:.0%} bold, "
            f"median {s['median_pt']} pt | Latin: {', '.join(s['latin_runs']) or '—'}"
        )
        print(f"  Text {s['text_units']}/{s['text_limit']} units | Layout: {s['layout']}")
        for issue in s["issues"]:
            names = ", ".join(issue.get("objects", [])[:3])
            print(f"  [{issue['level']}] {issue['code']}  {issue['message']} {names}".rstrip())
    return int(args.strict and failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    parser.add_argument("--width-pt", type=float, help="Final printed width, in points")
    parser.add_argument("--page", type=int, help="One slide in presentation order, starting at 1")
    parser.add_argument("--style", type=Path, default=DEFAULT, help="A complete alternative style.json")
    parser.add_argument("--pdf", type=Path, help="Export of the same deck or selected slide")
    parser.add_argument("--json", type=Path, help="Write metrics and findings to this file")
    parser.add_argument(
        "--strict", action="store_true", help="Exit 1 for errors; review signals never block"
    )
    try:
        raise SystemExit(check(parser.parse_args()))
    except (
        OSError,
        ValueError,
        TypeError,
        RuntimeError,
        KeyError,
        AttributeError,
        ET.ParseError,
        BadZipFile,
        StopIteration,
        OverflowError,
    ) as exc:
        parser.error(str(exc) or "Invalid PPTX, profile or proof.")
