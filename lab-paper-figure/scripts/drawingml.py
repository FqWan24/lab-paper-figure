"""Small, deterministic PPTX writer for native scientific figures.

All coordinates are absolute points, including the children of nested groups.
Groups use identity transforms so PowerPoint can ungroup without moving content.
"""

import json
import re
from itertools import count
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

_ROOT = "http://schemas.openxmlformats.org/"
_OFFICE = _ROOT + "officeDocument/2006/relationships"
_NS = {
    "xmlns:p": _ROOT + "presentationml/2006/main",
    "xmlns:a": _ROOT + "drawingml/2006/main",
    "xmlns:r": _OFFICE,
}
_ALIGN = {"left": "l", "center": "ctr", "right": "r"}
_add = ET.SubElement


def _emu(pt):
    return round(pt * 12700)


def _paint(node, color):
    if color is None:
        _add(node, "a:noFill")
    elif re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        _add(_add(node, "a:solidFill"), "a:srgbClr", val=color[1:].upper())
    else:
        raise ValueError(f"Expected #RRGGBB, got {color!r}")


def _fonts(node, latin, east_asian):
    for tag, face in (("latin", latin), ("ea", east_asian), ("cs", latin)):
        _add(node, "a:" + tag, typeface=face)


def _text(node, shape, font):
    body = _add(node, "p:txBody")
    pr = _add(body, "a:bodyPr", anchor="ctr", wrap="none", lIns="0", tIns="0", rIns="0", bIns="0")
    _add(pr, "a:noAutofit")
    _add(body, "a:lstStyle")
    para = _add(body, "a:p")
    ppr = _add(para, "a:pPr", algn=_ALIGN[shape.get("align", "center")])
    _add(ppr, "a:buNone")
    size = round(100 * shape["size"])
    if not 100 <= size <= 400000 or not shape["runs"]:
        raise ValueError("Expected text runs and a font size of 1 to 4000 pt")
    for run in shape["runs"]:
        r = _add(para, "a:r")
        fmt = _add(
            r,
            "a:rPr",
            sz=str(size),
            baseline=str(int(run.get("baseline", 0))),
            b="1" if run.get("bold", shape.get("bold", True)) else "0",
            i="1" if run.get("italic", shape.get("italic", False)) else "0",
        )
        _paint(fmt, run.get("color", shape.get("color", "#17191F")))
        _fonts(fmt, shape.get("font", font), shape.get("cjk_font", "SimSun"))
        _add(r, "a:t").text = run["text"]


def _bounds(boxes):
    if not boxes:
        raise ValueError("An editable group needs at least one child")
    left = min(b[0] for b in boxes)
    top = min(b[1] for b in boxes)
    right = max(b[0] + b[2] for b in boxes)
    bottom = max(b[1] + b[3] for b in boxes)
    return left, top, max(1, right - left), max(1, bottom - top)


def _transform(pr, box, group=False):
    x, y, w, h = map(str, box)
    tr = _add(pr, "a:xfrm")
    _add(tr, "a:off", x=x, y=y)
    _add(tr, "a:ext", cx=w, cy=h)
    if group:
        _add(tr, "a:chOff", x=x, y=y)
        _add(tr, "a:chExt", cx=w, cy=h)


def _path(pr, shape):
    pts = [(_emu(x), _emu(y)) for x, y in shape["points"]]
    if len(pts) < 2:
        raise ValueError("A path needs at least two points")
    box = _bounds([(x, y, 0, 0) for x, y in pts])
    _transform(pr, box)
    geom = _add(pr, "a:custGeom")
    for tag in ("avLst", "gdLst", "ahLst", "cxnLst"):
        _add(geom, "a:" + tag)
    _add(geom, "a:rect", l="l", t="t", r="r", b="b")
    path = _add(_add(geom, "a:pathLst"), "a:path", w=str(box[2]), h=str(box[3]))
    for i, (x, y) in enumerate(pts):
        op = _add(path, "a:lnTo" if i else "a:moveTo")
        _add(op, "a:pt", x=str(x - box[0]), y=str(y - box[1]))
    if shape.get("closed"):
        _add(path, "a:close")
    return box


def _properties(node, ident, name, group=False, text=False):
    kind = "GrpSp" if group else "Sp"
    nv = _add(node, "p:nv" + kind + "Pr")
    _add(nv, "p:cNvPr", id=str(ident), name=name)
    _add(nv, "p:cNv" + kind + "Pr", {"txBox": "1"} if text else {})
    _add(nv, "p:nvPr")
    return _add(node, "p:grpSpPr" if group else "p:spPr")


def _draw(parent, shape, ids, font):
    kind = shape["kind"]
    if kind == "group":
        group = _add(parent, "p:grpSp")
        pr = _properties(group, next(ids), shape["name"], group=True)
        box = _bounds([_draw(group, child, ids, font) for child in shape["children"]])
        _transform(pr, box, group=True)
        return box
    node = _add(parent, "p:sp")
    pr = _properties(node, next(ids), shape["name"], text=kind == "text")
    if kind == "path":
        box = _path(pr, shape)
    elif kind in ("rect", "ellipse", "text"):
        box = tuple(_emu(shape[k]) for k in ("x", "y", "w", "h"))
        if min(box[2:]) < 1:
            raise ValueError(f"Non-positive extent on {shape['name']!r}")
        _transform(pr, box)
        preset = "ellipse" if kind == "ellipse" else "rect"
        _add(_add(pr, "a:prstGeom", prst=preset), "a:avLst")
    else:
        raise ValueError(f"Unsupported shape kind {kind!r}")
    _paint(pr, shape.get("fill"))
    lw = _emu(shape.get("lw", 1)) if shape.get("stroke") else 0
    if lw < 0:
        raise ValueError("Negative line width")
    ln = _add(pr, "a:ln", w=str(lw))
    _paint(ln, shape.get("stroke") if lw else None)
    if lw:
        _add(ln, "a:prstDash", val="dash" if shape.get("dash") else "solid")
        _add(ln, "a:round")
    _add(pr, "a:effectLst")
    if kind == "text":
        _text(node, shape, font)
    return box


def _sheet(tag, shapes, font, **attributes):
    root = ET.Element("p:" + tag, _NS, **attributes)
    tree = _add(_add(root, "p:cSld"), "p:spTree")
    _properties(tree, 1, "", group=True)
    ids = count(2)
    for s in shapes:
        _draw(tree, s, ids, font)
    if tag != "sldMaster":
        _add(_add(root, "p:clrMapOvr"), "a:masterClrMapping")
    return root


def _theme(font, style):
    theme = ET.Element("a:theme", _NS, name="Paper")
    elements = _add(theme, "a:themeElements")
    colors = _add(elements, "a:clrScheme", name="Paper")
    for role, color in zip(
        "dk1 lt1 dk2 lt2 accent1 accent2 accent3 accent4 accent5 accent6 hlink folHlink".split(),
        "ink paper navy light cyan gold violet mint red muted cyanInk violetInk".split(),
    ):
        _paint_color = _add(colors, "a:" + role)
        _add(_paint_color, "a:srgbClr", val=style["colors"][color].lstrip("#"))
    fonts = _add(elements, "a:fontScheme", name="Paper")
    for part in ("majorFont", "minorFont"):
        _fonts(_add(fonts, "a:" + part), font, style["cjk_font"])
    fmt = _add(elements, "a:fmtScheme", name="Paper")
    # Office requires three entries per list, even with explicit shape styles.
    for tag in ("fillStyleLst", "lnStyleLst", "effectStyleLst", "bgFillStyleLst"):
        styles = _add(fmt, "a:" + tag)
        for i in range(3):
            if tag == "effectStyleLst":
                _add(_add(styles, "a:effectStyle"), "a:effectLst")
                continue
            parent = _add(styles, "a:ln", w=str(6350 * (i + 1))) if tag == "lnStyleLst" else styles
            _add(_add(parent, "a:solidFill"), "a:schemeClr", val="phClr")
    return theme


def _rels(*pairs):
    rels = ET.Element("Relationships", xmlns=_ROOT + "package/2006/relationships")
    for i, (kind, path) in enumerate(pairs, 1):
        _add(rels, "Relationship", Id=f"rId{i}", Type=_OFFICE + "/" + kind, Target=path)
    return rels


def _package(width, height, pages, font, style):
    ct = ET.Element("Types", xmlns=_ROOT + "package/2006/content-types")
    _add(
        ct,
        "Default",
        Extension="rels",
        ContentType="application/vnd.openxmlformats-package.relationships+xml",
    )
    _add(ct, "Default", Extension="xml", ContentType="application/xml")
    parts = {
        "[Content_Types].xml": ct,
        "_rels/.rels": _rels(("officeDocument", "ppt/presentation.xml")),
    }

    def part(name, kind, root):
        parts["ppt/" + name] = root
        kind = "theme" if kind == "theme" else "presentationml." + kind
        mime = "application/vnd.openxmlformats-officedocument." + kind + "+xml"
        _add(ct, "Override", PartName="/ppt/" + name, ContentType=mime)

    part("theme/theme1.xml", "theme", _theme(font, style))
    layout = _sheet("sldLayout", [], font, type="blank", preserve="1")
    part("slideLayouts/slideLayout1.xml", "slideLayout", layout)
    parts["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = _rels(
        ("slideMaster", "../slideMasters/slideMaster1.xml")
    )
    master = _sheet("sldMaster", [], font)
    colors = {s: s for s in "accent1 accent2 accent3 accent4 accent5 accent6 hlink folHlink".split()}
    _add(master, "p:clrMap", bg1="lt1", tx1="dk1", bg2="lt2", tx2="dk2", **colors)
    _add(_add(master, "p:sldLayoutIdLst"), "p:sldLayoutId", id="2147483649", **{"r:id": "rId1"})
    part("slideMasters/slideMaster1.xml", "slideMaster", master)
    to_layout = ("slideLayout", "../slideLayouts/slideLayout1.xml")
    parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = _rels(
        to_layout, ("theme", "../theme/theme1.xml")
    )
    pres = ET.Element("p:presentation", _NS)
    _add(_add(pres, "p:sldMasterIdLst"), "p:sldMasterId", id="2147483648", **{"r:id": "rId1"})
    slides = _add(pres, "p:sldIdLst")
    targets = [("slideMaster", "slideMasters/slideMaster1.xml")]
    for i, shapes in enumerate(pages, 1):
        _add(slides, "p:sldId", id=str(i + 255), **{"r:id": f"rId{i + 1}"})
        targets.append(("slide", f"slides/slide{i}.xml"))
        part(f"slides/slide{i}.xml", "slide", _sheet("sld", shapes, font))
        parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = _rels(to_layout)
    _add(pres, "p:sldSz", cx=str(_emu(width)), cy=str(_emu(height)), type="custom")
    _add(pres, "p:notesSz", cx="6858000", cy="9144000")
    part("presentation.xml", "presentation.main", pres)
    parts["ppt/_rels/presentation.xml.rels"] = _rels(*targets)
    return parts


def write_pptx(path, width, height, pages, font=None, *, style=None):
    """Write rect, ellipse, path, text and group records as editable objects."""
    if not pages or not all(72 <= dim <= 4032 for dim in (width, height)):
        raise ValueError("Provide pages and a size between 72 and 4032 pt per side")
    if style is None:
        default = Path(__file__).resolve().parents[1] / "assets/style.json"
        style = json.loads(default.read_text(encoding="utf-8"))
    parts = _package(width, height, pages, font or style["font"], style)
    data = {}
    for name, root in parts.items():
        data[name] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        ET.fromstring(data[name])  # Reject invalid XML characters before touching the output.
    with ZipFile(path, "w") as archive:
        for name, content in data.items():
            archive.writestr(ZipInfo(name, (2000, 1, 1, 0, 0, 0)), content, ZIP_DEFLATED)
