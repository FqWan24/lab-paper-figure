"""Validate a local paper-figure review and compare revisions. Never sends files online."""

import argparse
import hashlib
import json
import re
import sys
import zlib
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import style_check as style
finally:
    sys.path.pop(0)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def note(obj, field):
    text = obj.get(field)
    require(
        isinstance(text, str)
        and text.strip()
        and text.strip().lower()
        not in {"...", "待填", "todo", "tbd", "n/a", "ok", "pass", "通过", "无"},
        f"Fill in {field}.",
    )
    return text.strip()


def local(base, name):
    require(isinstance(name, str) and name, "Supply a local path.")
    path = (base / name).resolve()
    require(
        path.is_relative_to(base) and path.is_file(), f"Missing file inside the review folder: {name}"
    )
    return path


def digest(image, *, gray=False):
    """Check PNG integrity and ignore metadata, compression and chunk boundaries."""
    require(0 < image.stat().st_size <= 32_000_000, "Use previews smaller than 32 MB.")
    data = image.read_bytes()
    require(data.startswith(b"\x89PNG\r\n\x1a\n"), f"Expected PNG: {image.name}")
    at, pixels, zipped = 8, hashlib.sha256(), bytearray()
    seen = set()
    header = b""
    while at + 12 <= len(data):
        size = int.from_bytes(data[at : at + 4], "big")
        tag = data[at + 4 : at + 8]
        require(at + 12 + size <= len(data), f"Incomplete PNG: {image.name}")
        block = data[at + 8 : at + 8 + size]
        require(
            zlib.crc32(tag + block) == int.from_bytes(data[at + 8 + size : at + 12 + size], "big"),
            f"Damaged PNG: {image.name}",
        )
        if tag == b"IHDR":
            require(not seen and len(block) == 13, "Invalid PNG header.")
            header = block
        if tag == b"IDAT":
            zipped.extend(block)
        if tag in (b"IHDR", b"PLTE", b"tRNS"):
            pixels.update(block)
        seen.add(tag)
        at += 12 + size
        if tag == b"IEND":
            break
    require({b"IHDR", b"IDAT", b"IEND"} <= seen, "Render a complete PNG first.")
    w, h = int.from_bytes(header[:4], "big"), int.from_bytes(header[4:8], "big")
    require(0 < w * h <= 24_000_000, "Use previews up to 24 megapixels.")
    try:
        from PIL import Image
    except ImportError:
        channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(header[9])
        require(
            channels and header[8] in (1, 2, 4, 8, 16) and header[10:] == bytes(3),
            "Export a non-interlaced PNG or install Pillow.",
        )
        stride = (w * header[8] * channels + 7) // 8 + 1
        require(stride * h <= 120_000_000, "Use a smaller preview.")
        try:
            reader = zlib.decompressobj()
            raw = reader.decompress(zipped, stride * h + 1)
        except zlib.error as exc:
            raise ValueError("Corrupt PNG pixels.") from exc
        require(
            reader.eof and len(raw) == stride * h and max(raw[::stride]) <= 4, "Invalid PNG scanlines."
        )
        pixels.update(raw)
    else:
        with Image.open(image, formats=("PNG",)) as source:
            rgba = source.convert("RGBA")
            if gray:
                from PIL import ImageChops

                r, g, b, _ = rgba.split()
                require(
                    max(ImageChops.difference(r, c).getextrema()[1] for c in (g, b)) <= 2,
                    "Render the grayscale proof with color removed.",
                )
            pixels = hashlib.sha256(str(rgba.size).encode())
            pixels.update(rgba.tobytes())
    return pixels.hexdigest()


def signature(path, page):
    """Track the selected slide, not a ZIP timestamp, comments or a change on another slide."""
    with ZipFile(path) as deck:
        pres = style.xml(deck, style.PRES)
        refs = style.links(deck, style.PRES, "slide")
        item = pres.findall("{*}sldIdLst/{*}sldId")[page - 1]
        target = refs[next(v for k, v in item.items() if k.endswith("}id"))]
        tree = style.xml(deck, target).find("{*}cSld/{*}spTree")
        for nv in tree.findall(".//{*}cNvPr"):
            for key in ("id", "name", "descr", "title"):
                nv.attrib.pop(key, None)
        return hashlib.sha256(ET.tostring(tree)).hexdigest()


def references(base, doc, keys):
    rows = []
    if doc.get("gallery"):
        data = json.loads(local(base, doc["gallery"]).read_text(encoding="utf-8-sig"))
        rows = data["rows"]
        for field in ("title", "id"):
            values = {note(obj, field).casefold() for obj in rows}
            require(len(values) == len(rows), "Duplicate gallery reference.")
        for row in rows:
            for field in ("seen", "adapt", "omit"):
                note(row, field)
    limits = []
    if len(rows) < 20:
        limits.append(f"Gallery ({len(rows)}/20) " + note(doc, "gallery_limit"))
    pins = doc["pinterest"]
    ids = set()
    for pin in pins:
        url = urlsplit(note(pin, "url"))
        ref = re.fullmatch(r"/pin/([0-9]+)/?", url.path)
        require(
            url.scheme == "https"
            and re.fullmatch(r"(?:[a-z0-9-]+\.)*pinterest\.com", url.netloc.lower())
            and ref,
            "Use the actual Pinterest Pin URL, not a search page.",
        )
        require(ref[1] not in ids, "Duplicate Pin.")
        ids.add(ref[1])
        require(pin["purpose"] in ("layout", "mechanism"), "Choose layout or mechanism for the Pin.")
        for field in ("query", "seen", "use", "omit"):
            note(pin, field)
        require(pin["figure"] in keys, "Specify where each Pinterest observation was considered.")
    if len(ids) < 2:
        limits.append(f"Pinterest ({len(ids)}/2) " + note(doc, "pinterest_limit"))
    else:
        require(
            len({pin["purpose"] for pin in pins}) == 2, "Review both layout and mechanism on Pinterest."
        )
    return rows, limits


DESTINATIONS = {"caption": "图注", "body": "正文", "other_figure": "另一幅图", "omit": "省去"}


def identity(value):
    return re.sub(r"\s+", "", value).casefold().rstrip("。.!！?？")


def selection(doc, *, planning=False):
    """Decide what belongs on each page independently of the list of report sections."""
    figures = doc["figures"]
    require(isinstance(figures, list) and figures, "Supply the figures to design.")
    keys = {note(fig, "name") for fig in figures}
    require(len(keys) == len(figures), "Give every figure a unique name.")
    legacy = "core_points" in doc and all("focus" not in fig for fig in figures) and not planning
    claims = {}
    for fig in figures:
        key, kind = fig["name"], fig["kind"]
        require(kind in ("framework", "intro"), "Choose intro or framework for each figure.")
        concepts = fig["concepts"]
        require(
            isinstance(concepts, list) and concepts, key + ": choose a visible mechanism or contrast."
        )
        names = [note(p, "name") for p in concepts]
        visible = {identity(name) for name in names}
        require(len(visible) == len(names), key + ": duplicate visible concept.")
        if legacy:
            continue
        focus = fig.get("focus")
        require(isinstance(focus, dict), key + ": choose one focus before drawing.")
        primary = note(focus, "primary")
        require(primary in names, key + ": primary must name one visible concept.")
        claim = identity(note(focus, "takeaway"))
        require(
            claim and claims.setdefault(claim, kind) == kind,
            "Give Intro and Framework different takeaways.",
        )
        for point in concepts:
            if note(point, "name") != primary:
                note(point, "needed")
        cuts = focus.get("cuts")
        require(isinstance(cuts, list), key + ": record which details stay off this page in cuts.")
        if not cuts:
            note(focus, "minimal")
        excluded = set()
        for cut in cuts:
            item = identity(note(cut, "item"))
            require(
                item and item not in visible and item not in excluded,
                key + ": name the specific detail removed, separate from retained concepts.",
            )
            excluded.add(item)
            require(cut.get("to") in DESTINATIONS, "Choose caption, body, other_figure or omit.")
            note(cut, "why")
        # Older reviews remain readable. A new plan always names the visual evidence.
        depth = planning or "expand" in focus or "second_read" in focus
        if depth:
            expand = identity(note(focus, "expand"))
            require(
                expand and expand not in {claim, identity(primary), *excluded},
                key + ": specify the visual evidence to develop within the main relationship.",
            )
        if not planning:
            read = identity(note(focus, "first_read"))
            require(
                read and read not in (claim, identity(primary)),
                key + ": describe what actually stands out in the thumbnail.",
            )
            if depth:
                detail = identity(note(focus, "second_read"))
                require(
                    detail and detail not in {claim, identity(primary), expand, read, *excluded},
                    key + ": identify what the reader can verify at print width.",
                )
    return keys, legacy


def evaluate(base, obj, rows, style_path, chosen_pages, chosen_images):
    key = note(obj, "name")
    page = obj.get("page", 1)
    require(type(page) is int and page > 0, "Use a positive page number.")
    width = float(obj["width_pt"])
    rounds = obj["rounds"]
    require(len(rounds) >= 3, key + ": compare an initial rendering and two revisions.")
    choice = obj.get("chosen", len(rounds))
    require(type(choice) is int and 1 <= choice <= len(rounds), "chosen is one-based.")
    pngs, versions, notes, stats = set(), set(), set(), []
    for i, draft in enumerate(rounds, 1):
        deck = local(base, draft["pptx"])
        preview = local(base, draft["png"])
        png = digest(preview)
        version = signature(deck, page)
        if i == choice:
            require(
                png not in chosen_images and version not in chosen_pages,
                key + ": different figures must have distinct selected pages and previews.",
            )
            chosen_pages.add(version)
            chosen_images.add(png)
        pngs.add(png)
        versions.add(version)
        notes.add(note(draft, "observation"))
        if i > 1:
            note(draft, "change")
        pdf = local(base, obj["pdf"]) if i == choice and obj.get("pdf") else None
        args = argparse.Namespace(style=style_path, deck=deck, pdf=pdf, page=page, width_pt=width)
        report = style.audit(args)["slides"][0]
        stats.append(report)
    for values, kind in ((pngs, "PNG"), (versions, "PPTX page"), (notes, "observations")):
        require(
            len(values) == len(rounds), f"{key}: duplicate {kind}. Inspect genuinely different versions."
        )
    for field in ("sketch_a", "sketch_b", "masked_png", "gray_png"):
        proof = digest(local(base, obj[field]), gray=field == "gray_png")
        require(proof not in pngs, key + ": provide a distinct proof for " + field + ".")
        pngs.add(proof)
    picked = stats[choice - 1]
    for field in ("read_order", "whitespace", "partitions", "masked_read", "print_read", "decision"):
        note(obj, field)
    issues = [v["code"] for v in picked["issues"] if v["level"] == "error"]
    require(not issues, key + ": resolve style errors: " + ", ".join(issues))
    if picked["issues"]:
        note(obj, "review_notes")
    for point in obj["concepts"]:
        title = note(point, "name")
        for field in ("source", "operation", "why", "visible"):
            note(point, field)
        require(
            picked["groups"].count(note(point, "group")) == 1,
            title + ": use one unambiguous visible group on the selected page.",
        )
        a, b = note(point, "a"), note(point, "b")
        require(
            re.sub(r"\s", "", a).lower() != re.sub(r"\s", "", b).lower(),
            title + ": give two distinct drawings.",
        )
        require(point["chosen"] in ("a", "b"), title + ": choose a or b.")
        ranks = point["ranks"]
        require(
            isinstance(ranks, list) and all(type(n) is int and 1 <= n <= len(rows) for n in ranks),
            title + ": check the gallery ranks.",
        )
        if not ranks:
            note(point, "alternative")
    result = {"name": key, "chosen": choice, "rounds": stats, "concepts": len(obj["concepts"])}
    if "focus" in obj:
        focus = obj["focus"]
        result["primary"] = note(focus, "primary")
        result["focus_group"] = next(
            p["group"] for p in obj["concepts"] if note(p, "name") == result["primary"]
        )
        result["off_page"] = len(focus["cuts"])
    return result


def review(plan):
    base = plan.resolve().parent
    doc = json.loads(plan.read_text(encoding="utf-8-sig"))
    figures = doc["figures"]
    keys, legacy = selection(doc)
    rows, limits = references(base, doc, keys)
    if legacy:
        limits.append("旧版记录缺少每幅图的主旨和取舍。按新模板补齐 focus 并重新复核。")
    else:
        for fig in figures:
            if "expand" not in fig["focus"]:
                limits.append(
                    fig["name"] + " 缺少展开方案和纸面细读结果。请补齐 expand 和 second_read。"
                )
    profile = style.DEFAULT
    if doc.get("style"):
        profile = local(base, doc["style"])
        note(doc, "style_reason")
    chosen_pages, chosen_images = set(), set()
    results = [evaluate(base, fig, rows, profile, chosen_pages, chosen_images) for fig in figures]
    return doc, {
        "status": "limited" if limits else "complete",
        "limits": limits,
        "gallery_count": len(rows),
        "pin_count": len(doc["pinterest"]),
        "figures": results,
    }


def compare(doc, summary, base):
    """Local HTML, no external embeds and no unescaped markup from the plan."""
    parts = [
        '<!doctype html><html lang="zh"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        """<title>论文图逐轮校样</title><style>
        *{box-sizing:border-box}body{max-width:1152px;margin:auto;padding:24px;
        font:16px/1.65 system-ui,sans-serif;color:#17191f}h1{margin-bottom:.25em}
        h2{border-top:2px solid #135f72;padding-top:12px;margin:32px 0 12px}
        a,b{color:#135f72}b{margin-right:8px}p{margin:8px 0}
        .proof{position:relative;display:block;margin:16px auto;max-width:100%}
        img{width:100%;display:block}i{display:none;position:absolute;outline:2px dashed #bd171e;
        pointer-events:none;background:#bd171e18}#space:checked~article i{display:block}
        i.gap{outline:2px dotted #593781;background:#59378118}
        .pair{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:center}
        article{padding:16px 0;border-bottom:1px solid #ccd9da;margin:0 0 16px}
        small{color:#475159;display:block;font-variant-numeric:tabular-nums;font-size:14px}
        details{background:#f4f7f8;padding:10px 14px;margin:8px 0}summary,label{cursor:pointer}
        summary{color:#135f72;font-weight:600}input{accent-color:#135f72}
        @media(max-width:680px){.pair{grid-template-columns:1fr}body{padding:14px}}
        @media print{article,details{break-inside:avoid}label,input{display:none}}</style>""",
        "<h1>论文图逐轮校样</h1>",
        f"<p>{len(doc['figures'])} 张图　·　{summary['gallery_count']} 篇论文　·　{summary['pin_count']} 张 Pinterest 参考图</p>",
        "<p>点击图片看原尺寸。红框标出最大空区，紫框提示图内稀疏带。检查能否展开关键关系或缩短距离，保留读图所需的间隔。</p>",
        '<input type="checkbox" id="space"><label for="space">标出各稿最大空区与稀疏带</label>',
        '<input type="checkbox" id="tiny"><label for="tiny">缩至缩略图，先看最醒目的变化</label>',
        "<style>#tiny:checked~article .proof{max-width:320px}#tiny:checked~article p,"
        "#tiny:checked~article small,#tiny:checked~.decision{display:none}</style>",
    ]

    def picture(name, void=None, sparse=None):
        from urllib.parse import quote

        href = quote(local(base, name).relative_to(base).as_posix())
        overlay = ""
        for bounds, css in ((void, ""), (sparse, "gap")):
            if bounds:
                x, y, w, h = bounds
                overlay += f'<i class="{css}" style="left:{x:.2%};top:{y:.2%};width:{w:.2%};height:{h:.2%}"></i>'
        return f'<a class="proof" href="{href}"><img src="{href}" alt="图稿">{overlay}</a>'

    for limit in summary["limits"]:
        parts.append("<p>受限　" + escape(limit) + "</p>")
    for fig, result in zip(doc["figures"], summary["figures"]):
        parts.append("<h2>" + escape(result["name"]) + "</h2>")
        if "focus" in fig:
            focus = fig["focus"]
            parts.append("<details><summary>看完缩略图，再核对主旨与取舍</summary>")
            for label, value in (
                ("一句话", focus["takeaway"]),
                ("主角", focus["primary"] + " · " + result["focus_group"]),
                ("展开的证据", focus.get("expand", "未记录")),
                ("第一眼", focus["first_read"]),
                ("按栏宽细读", focus.get("second_read", "未记录")),
            ):
                parts.append("<p><b>" + label + "</b>" + escape(value) + "</p>")
            for cut in focus["cuts"]:
                parts.append(
                    "<p><b>"
                    + DESTINATIONS[cut["to"]]
                    + "</b>"
                    + escape(cut["item"])
                    + "　"
                    + escape(cut["why"])
                    + "</p>"
                )
            if not focus["cuts"]:
                parts.append("<p>" + escape(focus["minimal"]) + "</p>")
            parts.append("</details>")
        parts.append(
            '<p class="decision"><b>采用第 '
            + str(result["chosen"])
            + " 稿</b>"
            + escape(fig["decision"])
            + "</p>"
        )
        parts.append(
            '<details><summary>构图与技术画法 A / B</summary><div class="pair">'
            + picture(fig["sketch_a"])
            + picture(fig["sketch_b"])
            + "</div></details>"
        )
        for i, (draft, stats) in enumerate(zip(fig["rounds"], result["rounds"]), 1):
            box = stats["layout"]
            tag = " · 采用" if i == result["chosen"] else ""
            parts.append(
                f"<article><b>第 {i} 稿{tag}</b><small>文字 {stats['text_units']} / {stats['text_limit']}"
                f"　纯数字标签 {stats['numeric_labels']} / {stats['text_boxes']}"
                f"　粗体 {stats['bold_ratio']:.0%}　字号中位数 {stats['median_pt']} pt"
                f"　覆盖估计 {box['coverage']:.1%}　最大空区 {box['largest_void']:.1%}"
                f"　独立框估计 {box['panels']}</small>"
            )
            if box.get("sparse_xywh"):
                parts.append(
                    f"<small>紫框内估计覆盖 {box['sparse_coverage']:.1%}，请核对这段空间的用途。</small>"
                )
            parts.append(picture(draft["png"], box["void_xywh"], box.get("sparse_xywh")))
            if i > 1:
                parts.append("<p>改动　" + escape(draft["change"]) + "</p>")
            parts.append("<p>观察　" + escape(draft["observation"]) + "</p></article>")
        for field, label in [
            ("read_order", "读序"),
            ("whitespace", "留白"),
            ("partitions", "分区"),
            ("review_notes", "提示复核"),
        ]:
            if fig.get(field):
                parts.append(f"<p><b>{label}</b>　" + escape(fig[field]) + "</p>")
        parts.append(
            "<details><summary>遮字与灰度复核</summary>"
            + picture(fig["masked_png"])
            + escape(fig["masked_read"])
            + picture(fig["gray_png"])
            + escape(fig["print_read"])
            + "</details>"
        )
        for obj in fig["concepts"]:
            parts.append(
                "<details><summary>" + escape(obj["name"] + " · " + obj["group"]) + "</summary>"
            )
            for fld, label in (
                ("source", "依据"),
                ("operation", "操作"),
                ("a", "A"),
                ("b", "B"),
                ("chosen", "采用"),
                ("why", "取舍"),
                ("visible", "可见证据"),
                ("needed", "删掉会怎样"),
                ("ranks", "论文参考排名"),
                ("alternative", "补查"),
            ):
                if obj.get(fld):
                    parts.append("<p><b>" + label + "</b>　" + escape(str(obj[fld])) + "</p>")
            parts.append("</details>")
    parts.append("<h2>Pinterest 构图参考</h2>")
    for pin in doc["pinterest"]:
        parts.append(
            '<p><a rel="noreferrer" href="'
            + escape(pin["url"], quote=True)
            + '">'
            + escape(pin["figure"] + " · " + pin["query"])
            + "</a>　"
            + escape(" / ".join(pin[k] for k in ("seen", "use", "omit")))
            + "</p>"
        )
    parts.append("</html>")
    return "\n".join(parts)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path, help="Review JSON, all paths relative to this folder")
    cli.add_argument(
        "--plan-only",
        action="store_true",
        help="Check focus and omissions before drawing, without renders",
    )
    cli.add_argument(
        "--out", help="Base filename for the local .html and .json reports", default="comparison"
    )
    cli.add_argument(
        "--require-full", action="store_true", help="Return 1 when reference access is limited"
    )
    args = cli.parse_args()
    try:
        if args.plan_only:
            require(
                not args.require_full,
                "Choose --plan-only before drawing or --require-full after rendering.",
            )
            keys, _ = selection(json.loads(args.plan.read_text(encoding="utf-8-sig")), planning=True)
            print("planned", len(keys), "figures.")
            return 0
        require(re.fullmatch(r"[\w-]+", args.out), "Use a simple output name.")
        doc, result = review(args.plan)
        base = args.plan.resolve().parent
        html, data = (base / (args.out + ext) for ext in (".html", ".json"))
        require(
            not any(p.exists() or p.is_symlink() for p in (html, data)),
            "Output exists. Choose another name with --out.",
        )
        html.write_text(compare(doc, result, base), encoding="utf-8")
        data.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            result["status"],
            len(result["figures"]),
            "figures,",
            result["gallery_count"],
            "papers,",
            result["pin_count"],
            "Pins.",
            html,
        )
        for limit in result["limits"]:
            print("Limited:", limit)
        return int(args.require_full and bool(result["limits"]))
    except (
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        StopIteration,
        AttributeError,
        ET.ParseError,
        OSError,
        BadZipFile,
        RuntimeError,
        OverflowError,
    ) as exc:
        cli.error(str(exc) or "Invalid review inputs.")


if __name__ == "__main__":
    raise SystemExit(main())
