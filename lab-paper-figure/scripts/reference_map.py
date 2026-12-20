"""Build a self-contained comparison of source regions and actual PPTX groups.

Uses Python 3.10+ and its standard library. Images are embedded in the HTML.
"""

import argparse
import base64
import json
import posixpath
import re
import xml.etree.ElementTree as ET
from pathlib import Path, PureWindowsPath
from zipfile import BadZipFile, ZipFile


def nonempty(s, key):
    if not isinstance(s, str) or not s.strip():
        raise ValueError(f"Expected nonempty text in {key}.")
    return s.strip()


def number(n, total, label):
    if type(n) is not int or not 1 <= n <= total:
        raise ValueError(f"Check {label} {n!r}. Expected an integer in 1..{total}.")
    return n


def image(folder, filename):
    """Only read local pictures below the mapping plan or gallery cache."""
    name = nonempty(filename, "preview")
    if Path(name).anchor or PureWindowsPath(name).anchor or ":" in name:
        raise ValueError("Use a relative preview path inside the plan directory.")
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()) or not path.is_file():
        raise ValueError(f"Expected a local image under {folder}: {name}")
    if path.stat().st_size > 32_000_000:
        raise ValueError(f"Reduce the preview to under 32 MB: {name}")
    data = path.read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "jpeg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        mime = "webp"
    else:
        raise ValueError(f"Expected a PNG, JPEG or WebP preview: {name}")
    return f"data:image/{mime};base64," + base64.b64encode(data).decode("ascii")


def read_xml(archive, part):
    if archive.getinfo(part).file_size > 32_000_000:
        raise ValueError(f"XML part exceeds 32 MB: {part}")
    data = archive.read(part)
    if b"<!DOCTYPE" in data or b"\0" in data:
        raise ValueError(f"Expected UTF-8 XML without a DTD: {part}")
    return ET.fromstring(data)


def groups(deck):
    """Read top-level group bounds in slide order, independent of slide filenames."""
    pages = []
    with ZipFile(deck) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("Duplicate files in PPTX.")
        pres = read_xml(z, "ppt/presentation.xml")
        rels = {
            r.get("Id"): r.get("Target")
            for r in read_xml(z, "ppt/_rels/presentation.xml.rels")
            if r.get("Type", "").endswith("/slide") and r.get("TargetMode", "Internal") == "Internal"
        }
        w, h = (int(pres.find("{*}sldSz").get(k)) for k in ("cx", "cy"))
        if w <= 0 or h <= 0:
            raise ValueError("Invalid slide dimensions.")
        seen = set()
        for slide in pres.find("{*}sldIdLst"):
            rid = next((v for k, v in slide.attrib.items() if k.endswith("}id")), None)
            part = posixpath.normpath(posixpath.join("ppt", rels[rid])).lstrip("/")
            if part in seen:
                raise ValueError("Duplicate slide in PPTX.")
            seen.add(part)
            root = read_xml(z, part)
            found = {}
            for obj in root.findall("./{*}cSld/{*}spTree/{*}grpSp"):
                name = obj.find("./{*}nvGrpSpPr/{*}cNvPr").get("name", "")
                tr = obj.find("./{*}grpSpPr/{*}xfrm")
                if not name or tr is None:
                    continue
                key = name.partition("|")[0].strip()
                if int(tr.get("rot", "0")) % 21600000:
                    found.setdefault(key, []).append((name, None))
                    continue
                origin, size = tr.find("{*}off"), tr.find("{*}ext")
                x, y = int(origin.get("x")), int(origin.get("y"))
                dx, dy = int(size.get("cx")), int(size.get("cy"))
                box = [round(100 * n, 3) for n in (x / w, y / h, dx / w, dy / h)]
                found.setdefault(key, []).append((name, box))
            pages.append(found)
    return pages


def source_boxes(boxes):
    if not isinstance(boxes, list) or not boxes:
        raise ValueError("Each mapping requires at least one source rectangle.")
    for box in boxes:
        if not (isinstance(box, list) and len(box) == 4 and all(type(v) in (int, float) for v in box)):
            raise ValueError("Source rectangles need four numbers [x, y, width, height].")
        x, y, w, h = box
        if not (0 <= x < x + w <= 100 and 0 <= y < y + h <= 100):
            raise ValueError(f"Source area must lie within 0..100 percent: {box}")
    return boxes


def targets(areas, index, slide):
    if not isinstance(areas, list) or not areas:
        raise ValueError("Each mapping requires at least one target group.")
    regions = []
    for area in areas:
        tags = [area] if isinstance(area, str) else area
        if not isinstance(tags, list) or not tags:
            raise ValueError("Use a group name or nonempty list of group names.")
        names, boxes = [], []
        for tag in tags:
            matches = index.get(nonempty(tag, "groups"), [])
            if len(matches) != 1:
                raise ValueError(
                    f"Slide {slide}: group {tag!r} missing or ambiguous. Found {list(index)}"
                )
            name, box = matches[0]
            if box is None:
                raise ValueError(f"Slide {slide}: select an unrotated group instead of {name}.")
            x, y, w, h = box
            names.append(name)
            boxes.append((x, y, x + w, y + h))
        left, top, right, bottom = zip(*boxes)
        x, y = max(0, min(left)), max(0, min(top))
        w, h = min(100, max(right)) - x, min(100, max(bottom)) - y
        if w <= 0 or h <= 0:
            raise ValueError(f"Slide {slide}: no visible area for {names}.")
        regions.append((" + ".join(names), [x, y, w, h]))
    return regions


def run(args):
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    links, styles = plan.get("links", []), plan.get("styles", [])
    if not all(isinstance(items, list) for items in (plan["slides"], links, styles)):
        raise ValueError("slides, links and styles must be arrays.")
    if not links and not styles:
        raise ValueError("Provide gallery links or local styles in the mapping plan.")
    if links and not args.top:
        raise ValueError("--top is required for gallery links.")
    rows = json.loads(args.top.read_text(encoding="utf-8-sig"))["rows"] if args.top else []
    papers = []
    for r in rows:
        if not re.fullmatch(
            r"https://topconf-paper-figure-gallery\.cn/#f=[A-Za-z0-9._-]+", r["gallery"]
        ):
            raise ValueError("Expected a Top-Conf link from gallery.py pick.")
        papers.append([r["title"], r["gallery"], r["venue"].upper() + " " + str(r["year"])])
    slides, index = [], []
    for deck in args.pptx:
        for n, entry in enumerate(groups(deck), 1):
            index.append(entry)
            slides.append({"page": f"{deck.name} 第 {n} 页"})
    if len(slides) != len(plan["slides"]):
        raise ValueError(f"Expected one preview entry per slide, {len(slides)} total.")
    for item, obj in zip(slides, plan["slides"]):
        item["name"] = nonempty(obj["name"], "slides.name")
        nonempty(obj["preview"], "slides.preview")

    refs, images, used = {}, {}, set()
    payload = {
        "title": nonempty(plan["title"], "title"),
        "slides": slides,
        "papers": papers,
        "links": [],
        "styles": [],
        "refs": refs,
        "images": images,
    }
    # Include only fields needed in the page, never the whole plan or paths.
    for category, items in (("links", links), ("styles", styles)):
        for obj in items:
            slide = number(obj["slide"], len(index), "slide")
            item = {k: nonempty(obj[k], k) for k in ("label", "heading", "why")}
            item.update(
                slide=slide,
                source=source_boxes(obj["source"]),
                targets=targets(obj["groups"], index[slide - 1], slide),
            )
            if category == "links":
                rank = number(obj["rank"], len(rows), "rank")
                key = rows[rank - 1]["key"]
                if not re.fullmatch(r"[a-fA-F0-9]{14}", key):
                    raise ValueError("Expected a cache key from gallery.py pick.")
                item.update(
                    rank=rank, ref=str(rank), role=nonempty(obj.get("role", "借鉴位置"), "role")
                )
                if item["ref"] not in refs:
                    refs[item["ref"]] = image(args.top.parent, f"img/{key}.jpg")
                used.add(rank)
            else:
                ref = "S" + str(1 + len(payload["styles"]))
                item.update(
                    ref=ref,
                    name=nonempty(obj["name"], "styles.name"),
                    role=nonempty(obj.get("role", "风格对照"), "role"),
                )
                refs[ref] = image(args.plan.parent, obj["preview"])
            if slide not in images:
                images[slide] = image(args.plan.parent, plan["slides"][slide - 1]["preview"])
            payload[category].append(item)

    data = json.dumps(payload, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    if args.out.suffix.lower() != ".html" or args.out.is_symlink():
        raise ValueError("Choose a regular .html output file.")
    if args.out.exists() and any(args.out.samefile(p) for p in [args.plan, args.top, *args.pptx] if p):
        raise ValueError("Do not overwrite a source file.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(PAGE.replace("__DATA__", data), encoding="utf-8")
    print(
        f"{len(used)}/{len(rows)} gallery papers, {len(links)} mappings and "
        f"{len(styles)} style comparisons matched to slide groups."
    )


PAGE = r"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><title>论文图借鉴对照</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;max-width:1680px;padding:22px 2.8vw 42px;background:#f5f6f3;color:#1b2928;font:16px/1.55 system-ui,"Microsoft YaHei",sans-serif}
h1{font-size:25px;margin:0 0 5px}p{margin:5px 0 12px}header{display:flex;justify-content:space-between;gap:6px;align-items:baseline;flex-wrap:wrap}
nav{display:flex;flex-wrap:wrap;gap:7px;margin:10px 0}button{color:#314648;background:white;border:1px solid #ccd4d1;cursor:pointer;padding:8px 13px;border-radius:6px;font:600 15px system-ui}
button[aria-pressed=true]{background:#164f4b;border-color:#164f4b;color:white}button:hover{border-color:#164f4b}button:focus-visible{outline:3px solid #d67d37}
.grid{display:grid;grid-template-columns:43fr 57fr;gap:16px;margin:14px 0}
figure{min-width:0;margin:0;background:white;border:1px solid #d6dbd8;display:flex;flex-direction:column}
figcaption{font-size:15px;padding:9px 14px;font-weight:700;border-bottom:1px solid #d6dbd8}
.viewport{display:grid;place-items:center;padding:12px;flex:1;min-height:230px}
.frame{position:relative;width:100%}img{display:block;width:100%}
.mark{position:absolute;outline:3px solid #d23429;border-radius:5px;pointer-events:none;box-shadow:0 0 0 5px #ffffffaa}
.hide .mark{display:none}.meta,small{font-size:14px;color:#52675e}
a{color:#185d56;overflow-wrap:anywhere}section{border-top:1px solid #bccbc7;padding:12px 0}
h2{font-size:20px;margin:0 0 7px}details{padding-top:12px;border-top:1px solid #bccbc7}summary{cursor:pointer;font-weight:600}li{margin-top:6px}
#paper{font:600 16px/1.42 system-ui}#desc{max-width:1050px}#groups{overflow-wrap:anywhere}
@media(max-width:900px){.grid{grid-template-columns:1fr}.viewport{min-height:120px}button{font-size:14px;padding:7px}h1{font-size:21px}}
</style><header><h1 id="name"></h1><span class="meta" id="count"></span></header>
<nav id="tabs"></nav><nav id="options"></nav>
<header><a id="paper" target="_blank" rel="noopener"></a><label><input id="marks" type="checkbox" checked> 显示对应位置</label></header>
<div class="grid">
<figure><figcaption id="info"></figcaption><div class="viewport"><div class="frame" id="src"></div></div></figure>
<figure><figcaption id="where"></figcaption><div class="viewport"><div class="frame" id="dst"></div></div></figure></div>
<section aria-live="polite"><h2 id="title"></h2><p id="desc"></p><p class="meta" id="groups"></p></section>
<details id="all"><summary>查看本次复核的全部论文</summary><ol id="index"></ol></details>
<script id="payload" type="application/json">__DATA__</script>
<script>
const el=id=>document.getElementById(id);
const data=JSON.parse(el('payload').textContent), used=new Set(data.links.map(m=>m.rank));
el('name').textContent=data.title;
const summary=[];
if(data.styles.length) summary.push('自备参照 '+data.styles.length+' 处');
if(data.papers.length) summary.push('外部复核 '+data.papers.length+' 篇，借鉴 '+used.size+' 篇');
el('count').textContent=summary.join('　');
el('all').hidden=!data.papers.length;
function button(host,label,cb){
 const node=document.createElement('button');
 node.textContent=label;
 node.onclick=cb;
 host.append(node);
 return node;
}
function select(id,node){
 for(const child of el(id).children) child.setAttribute('aria-pressed',String(child===node));
}
function figure(id,url,rects){
 const view=el(id),img=document.createElement('img');
 img.src=url;
 img.alt=id==='src'?'参考图':'本稿成图';
 view.replaceChildren(img);
 for(const [x,y,w,h] of rects){
  const r=document.createElement('div');
  r.className='mark';
  Object.assign(r.style,{left:x+'%',top:y+'%',width:w+'%',height:h+'%'});
  view.append(r);
 }
}
function draw(m,a){
 select('options',a);
 const [title,link,venue]=m.rank?data.papers[m.rank-1]:[m.name,null,'自备参照'];
 el('paper').textContent=m.rank?'#'+m.rank+'　'+title+' ↗':title;
 if(link) el('paper').href=link;
 else el('paper').removeAttribute('href');
 const slide=data.slides[m.slide-1];
 el('info').textContent=venue+'　'+m.role;
 el('where').textContent=slide.name+'　'+m.label;
 figure('src',data.refs[m.ref],m.source);
 figure('dst',data.images[m.slide],m.targets.map(t=>t[1]));
 el('title').textContent=m.heading;
 el('desc').textContent=m.why;
 el('groups').textContent=slide.page+'的选择窗格　'+m.targets.map(t=>t[0]).join(' ／ ');
}
for(const [i,page] of data.slides.entries()){
 for(const [all,category] of [[data.styles,'风格对照'],[data.links,'外部参考']]){
  const items=all.filter(m=>m.slide===i+1);
  if(!items.length) continue;
  const tab=button(el('tabs'),page.name+' · '+category,()=>{
   select('tabs',tab);
   el('options').replaceChildren();
   for(const m of items){
    const a=button(el('options'),(m.rank?'#'+m.rank:m.ref)+' '+m.label,()=>draw(m,a));
   }
   el('options').firstChild.click();
  });
 }
}
for(const [i,[title,href]] of data.papers.entries()){
 const li=document.createElement('li'),a=document.createElement('a');
 a.href=href;
 a.textContent=title;
 a.target='_blank';
 a.rel='noopener';
 li.append(used.has(i+1)?'已借鉴　':'仅候选　',a);
 el('index').append(li);
}
el('tabs').firstChild.click();
el('marks').onchange=()=>document.body.classList.toggle('hide',!el('marks').checked);
</script></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pptx",
        action="append",
        required=True,
        type=Path,
        help="Repeat for separate decks. Slides follow the supplied file order.",
    )
    parser.add_argument("--top", type=Path, help="Reviewed top20.json with an adjacent img/ directory.")
    parser.add_argument(
        "--plan", type=Path, required=True, help="Local JSON plan with slides and links or styles."
    )
    parser.add_argument("--out", type=Path, required=True, help="HTML output path.")
    try:
        run(parser.parse_args())
    except (
        ValueError,
        TypeError,
        OSError,
        AttributeError,
        KeyError,
        BadZipFile,
        ET.ParseError,
        OverflowError,
        RuntimeError,
    ) as exc:
        parser.error(f"Check the plan, slide groups and source files. {exc}")
