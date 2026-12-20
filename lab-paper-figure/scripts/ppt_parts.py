"""Inspect static gallery PowerPoints and isolate selected OOXML objects offline."""

import argparse
import base64
import json
import posixpath
import re
from collections import Counter
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PRES = "ppt/presentation.xml"
TYPES = "[Content_Types].xml"
for prefix, uri in [
    ("r", R[1:-1]),
    ("a", "http://schemas.openxmlformats.org/drawingml/2006/main"),
    ("p", "http://schemas.openxmlformats.org/presentationml/2006/main"),
    ("p14", "http://schemas.microsoft.com/office/powerpoint/2010/main"),
    ("mc", "http://schemas.openxmlformats.org/markup-compatibility/2006"),
]:
    ET.register_namespace(prefix, uri)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def relname(part):
    folder, filename = posixpath.split(part)
    return posixpath.join(folder, "_rels", filename + ".rels")


def resolve(part, target):
    name = posixpath.normpath(posixpath.join(posixpath.dirname(part), target)).lstrip("/")
    require(name and not name.startswith("../") and name != "..", "对象引用超出包内路径")
    return name


def load(path):
    with ZipFile(path) as z:
        require(
            len(z.namelist()) == len(set(z.namelist())) < 10000
            and sum(i.file_size for i in z.infolist()) < 160_000_000,
            "压缩包过大或条目重复",
        )
        files = {}
        for name in z.namelist():
            if name.endswith("/"):
                continue
            # Some gallery exports contain optional legacy printer data. Neither
            # the slide nor its layout needs it. Do not copy binary settings.
            if re.fullmatch(r"ppt/printerSettings/printerSettings[0-9]+\.bin", name):
                continue
            require(
                not re.search(r"[:\\%]|^/", name)
                and posixpath.normpath(name) == name
                and ".." not in name
                and name.lower().endswith((".xml", ".rels", ".jpg", ".jpeg", ".png")),
                "仅支持静态图库文件",
            )
            data = z.read(name)
            if name.lower().endswith((".xml", ".rels")):
                require(b"<!DOCTYPE" not in data and b"\0" not in data, "XML 编码或类型不支持")
            if name.lower().endswith(".rels"):
                for link in ET.fromstring(data):
                    require(
                        link.get("TargetMode", "Internal") == "Internal"
                        and link.get("Target")
                        and not re.search(r"[:\\#%?]|^//", link.get("Target", ""))
                        and link.get("Type", "").split("/")[-1]
                        in {
                            "officeDocument",
                            "slideLayout",
                            "slideMaster",
                            "slide",
                            "theme",
                            "core-properties",
                            "extended-properties",
                            "image",
                            "presProps",
                            "viewProps",
                            "tableStyles",
                            "thumbnail",
                            "printerSettings",
                        },
                        "存在外链或非静态内容",
                    )
            files[name] = data
    for entry in ET.fromstring(files[TYPES]):
        kind = entry.get("ContentType", "").lower()
        require(
            not any(t in kind for t in ("macroenabled", "activex", "vba", "oleobject")),
            "不支持宏、控件或嵌入对象",
        )
    return files


def relations(files, part):
    return {link.get("Id"): resolve(part, link.get("Target")) for link in ET.fromstring(files[relname(part)])}


def xy(node, x="x", y="y"):
    return int(node.get(x)), int(node.get(y))


def inspect(tree, parents=(), affine=(0, 0, 1, 1)):
    """Map an unrotated group child to slide EMUs while retaining editable parent groups."""
    ox, oy, sx, sy = affine
    require(len(parents) < 100, "嵌套层数过多")
    for obj in tree:
        tag = obj.tag.split("}")[-1]
        if tag in ("nvGrpSpPr", "grpSpPr", "extLst"):
            continue
        require(tag in ("sp", "grpSp", "pic", "cxnSp"), "存在不支持的对象 " + tag)
        meta = obj.find("*/{*}cNvPr")
        ident = int(meta.get("id"))
        text = "\n".join(
            "".join(t.text or "" for t in p.iterfind(".//{*}t"))
            for p in obj.iterfind("./{*}txBody/{*}p")
        ).strip()
        xfrm = obj.find("*/{*}xfrm")
        if xfrm is None and not text and obj.find(".//{*}ph") is not None:
            continue
        require(xfrm is not None, "存在缺少坐标的对象")
        x, y = xy(xfrm.find("{*}off"))
        w, h = xy(xfrm.find("{*}ext"), "cx", "cy")
        box = ox + sx * x, oy + sy * y, sx * w, sy * h
        kind = {"grpSp": "组合", "pic": "图片", "cxnSp": "连接线"}.get(tag, "形状")
        if text:
            kind = "文字"
        elif tag == "sp" and obj.find(".//{*}custGeom") is not None:
            kind = "自由路径"
        shape = obj.find(".//{*}prstGeom") if tag != "grpSp" else None
        yield {
            "id": ident,
            "parents": parents,
            "kind": kind,
            "text": text,
            "name": meta.get("name", ""),
            "geom": shape.get("prst") if shape is not None else None,
            "box_pt": [round(n / 12700, 3) for n in box],
            "rotation": int(xfrm.get("rot", 0)) / 60000,
        }
        if tag == "grpSp":
            require(
                not int(xfrm.get("rot", "0"))
                and all(xfrm.get(k, "0") in ("0", "false") for k in ("flipH", "flipV")),
                "不支持旋转或翻转的组合",
            )
            cx, cy = xy(xfrm.find("{*}chOff"))
            cw, ch = xy(xfrm.find("{*}chExt"), "cx", "cy")
            require(cw and ch, "组合坐标无效")
            ax, ay = box[2] / cw, box[3] / ch
            yield from inspect(obj, parents + (ident,), (box[0] - ax * cx, box[1] - ay * cy, ax, ay))


def preview(files, pages, size):
    """Use a gallery's full-slide reference picture, never a live URL."""
    for page in reversed(pages):
        tree = ET.fromstring(files[page]).find(".//{*}spTree")
        pics = tree.findall("{*}pic")
        if len(pics) != 1 or tree.find(".//{*}t") is not None:
            continue
        transform = pics[0].find("*/{*}xfrm")
        if transform is None or xy(transform.find("{*}off")) != (0, 0):
            continue
        if xy(transform.find("{*}ext"), "cx", "cy") != size:
            continue
        path = relations(files, page)[pics[0].find(".//{*}blip").get(R + "embed")]
        kind = "png" if path.lower().endswith(".png") else "jpeg"
        return f"data:image/{kind};base64," + base64.b64encode(files[path]).decode()
    return None


def index(report, picture):
    w, h = report["size_pt"]
    boxes, lines = [], []
    for obj in report["objects"]:
        i, kind = obj["id"], obj["kind"]
        x, y, width, height = obj["box_pt"]
        label = escape(f"#{i}  {kind}  {obj['text'] or obj['name']}")
        parent = " › ".join(str(j) for j in obj["parents"])
        boxes.append(
            f'<rect id="b{i}" data-id="{i}" x="{x}" y="{y}" width="{max(1, width)}" height="{max(1, height)}"><title>{label}</title></rect>'
        )
        lines.append(
            f'<label id="i{i}" data-id="{i}"><input type="checkbox" value="{i}">{label}<small>{parent}</small></label>'
        )
    bg = f'<image width="{w}" height="{h}" href="{picture}"/>' if picture else ""
    note = "底图仅为原图参照。" if bg else "该文件无独立整图参照。"
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>对象定位</title>
<style>body{{font:15px/1.6 system-ui;margin:2vw;color:#143449}}h1{{font-size:20px;overflow-wrap:anywhere}}
main{{display:grid;grid-template-columns:2fr 1fr;gap:2vw}}svg{{width:100%;max-height:68vh;border:1px solid #ccd7dc}}
rect{{stroke:#007785;stroke-width:.6;fill:transparent;opacity:.18;cursor:pointer}} rect.on,rect:hover{{opacity:1;stroke:#ba4800;stroke-width:2;fill:#ff910033}}
aside{{height:72vh;overflow:auto}}label{{display:block;padding:5px;cursor:pointer;border-bottom:1px solid #eee;overflow-wrap:anywhere}}label.on,label:hover{{background:#ffeedf}}
section input,#find{{width:95%;padding:6px}}small{{float:right;color:#62727d}}@media(max-width:700px){{main{{display:block}}aside{{height:40vh}}}}</style>
<h1>{escape(report["source"])} · 第 {report["slide"]} 页</h1>
<p>{escape("　".join(f"{k} {v}" for k, v in report["counts"].items()))}　{note}框线表示位置，点击选取，右栏末尾为父组编号。旋转对象按旋转前位置显示。</p>
<main><section><svg viewBox="0 0 {w} {h}">{bg}{"".join(boxes)}</svg>
<p>勾选对象后复制下方命令参数。整组和组内对象可独立选择。</p><input id="ids" readonly onclick="this.select()"></section>
<div><input id="find" placeholder="按文字、类型、#编号筛选"><aside>{"".join(lines)}</aside></div></main>
<script>
const by=id=>document.getElementById(id), labels=[...document.querySelectorAll('label')];
for (const label of labels) {{
 const box=by('b'+label.dataset.id), input=label.querySelector('input');
 label.onmouseenter=()=>box.classList.add('on');
 label.onmouseleave=()=>box.classList.toggle('on',input.checked);
 input.onchange=()=>{{
  for(const e of [label,box])e.classList.toggle('on',input.checked);
  const ids=[...document.querySelectorAll(':checked')].map(e=>e.value);
  by('ids').value=ids.length?'--slide {report["slide"]} --keep '+ids.join(','):'';
 }};
 box.onclick=()=>{{by('find').value='';by('find').oninput();input.click();label.scrollIntoView({{block:'nearest'}})}};
}}
by('find').oninput=()=>labels.forEach(l=>l.style.display=l.textContent.toLowerCase().includes(by('find').value.toLowerCase())?'':'none');
</script></html>"""


def dump(root):
    # Package parts conventionally use a default namespace, unlike slide markup.
    if root.tag.startswith("{http://schemas.openxmlformats.org/package/"):
        ET.register_namespace("", root.tag[1:].split("}")[0])
    return ET.tostring(root, encoding="UTF-8", xml_declaration=True)


def subset(files, pres, page, slide, objects, selected, path):
    keep = set()
    for obj in objects:
        if obj["id"] in selected or selected.intersection(obj["parents"]):
            keep.update((*obj["parents"], obj["id"]))
    require(selected <= keep, "找不到对象 " + str(selected - keep))
    for tree in [slide.find(".//{*}spTree"), *slide.findall(".//{*}grpSp")]:
        for obj in list(tree):
            meta = obj.find("*/{*}cNvPr")
            if meta is not None and int(meta.get("id")) not in keep:
                tree.remove(obj)
    for tag in ("stCxn", "endCxn"):
        for parent in slide.findall(f".//{{*}}{tag}/.."):
            node = parent.find("{*}" + tag)
            if int(node.get("id")) not in keep:
                parent.remove(node)
    ids = pres.find("{*}sldIdLst")
    pages = relations(files, PRES)
    for node in list(ids):
        if pages[node.get(R + "id")] != page:
            ids.remove(node)
    files[PRES], files[page] = dump(pres), dump(slide)
    # Traverse only relationships still needed by this page or its layout/master.
    needed, stack = set(), [""]
    used = {a for node in slide.iter() for k, a in node.attrib.items() if k.startswith(R)}
    while stack:
        part = stack.pop()
        if part in needed:
            continue
        needed.add(part)
        key = relname(part)
        if key not in files:
            continue
        needed.add(key)
        rels = ET.fromstring(files[key])
        for link in list(rels):
            target = resolve(part, link.get("Target"))
            kind = link.get("Type").split("/")[-1]
            if (
                (kind == "slide" and target != page)
                or kind in ("thumbnail", "printerSettings")
                or (part == page and kind == "image" and link.get("Id") not in used)
            ):
                rels.remove(link)
            else:
                require(target in files, "对象引用缺失")
                stack.append(target)
        files[key] = dump(rels)
    types = ET.fromstring(files[TYPES])
    for item in list(types):
        if item.get("Extension", "").lower() == "bin":
            types.remove(item)
            continue
        if item.get("PartName") and item.get("PartName").lstrip("/") not in needed:
            types.remove(item)
    with ZipFile(path, "x", ZIP_DEFLATED) as z:
        z.writestr(TYPES, dump(types))
        for filename in sorted(needed - {""}):
            z.writestr(filename, files[filename])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pptx", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--slide", type=int, default=1)
    p.add_argument("--keep", help="comma-separated PowerPoint shape IDs to isolate")
    args = p.parse_args()
    files = load(args.pptx)
    pres = ET.fromstring(files[PRES])
    mapping = relations(files, PRES)
    pages = [mapping[x.get(R + "id")] for x in pres.find("{*}sldIdLst")]
    require(1 <= args.slide <= len(pages), "页号超出范围")
    page = pages[args.slide - 1]
    size = xy(pres.find("{*}sldSz"), "cx", "cy")
    require(min(size) > 0, "页面尺寸无效")
    slide = ET.fromstring(files[page])
    objects = list(inspect(slide.find(".//{*}spTree")))
    require(len({o["id"] for o in objects}) == len(objects), "对象 ID 重复")
    report = {
        "source": args.pptx.name,
        "slide": args.slide,
        "pages": len(pages),
        "size_pt": [v / 12700 for v in size],
        "counts": Counter(o["kind"] for o in objects),
    }
    print(json.dumps(report, ensure_ascii=False))
    report["objects"] = objects
    locator = index(report, preview(files, pages, size))
    args.out.mkdir(parents=True, exist_ok=True)
    if args.keep is not None:
        selected = {int(n) for n in args.keep.split(",")}
        subset(files, pres, page, slide, objects, selected, args.out / "parts.pptx")
    for name, content in [
        ("objects.json", json.dumps(report, ensure_ascii=False, indent=2)),
        ("index.html", locator),
    ]:
        output = args.out / name
        require(
            not output.is_symlink() and output.resolve() != args.pptx.resolve(),
            "禁止覆盖原稿或写入符号链接",
        )
        output.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        ValueError,
        BadZipFile,
        KeyError,
        ET.ParseError,
        AttributeError,
        TypeError,
        OverflowError,
        RuntimeError,
    ) as error:
        raise SystemExit(f"请检查文件、对象编号和输出目录，当前仅支持静态图库稿。{error}")
