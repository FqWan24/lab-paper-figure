"""Search the Top-Conf Figure Gallery locally and prepare a reviewed shortlist."""

import argparse
import concurrent.futures as cf
import csv
import gzip
import hashlib
import html
import io
import itertools
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from collections import Counter
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urljoin, urlparse

BASE = "https://topconf-paper-figure-gallery.cn/"
DETAILS = Path(__file__).resolve().parents[1] / "assets" / "concepts.json"
EDIT = {
    "n": "部分文字和图形",
    "t": "部分文字",
    "v": "图形或字形轮廓",
    "b": "分图可移动",
    "i": "整图",
    "?": "未标明",
}
ID = re.compile(r"[A-Za-z0-9._-]+")
LABEL = {
    "iclr": "ICLR",
    "icml": "ICML",
    "neurips": "NeurIPS",
    "cvpr": "CVPR",
    "aaai": "AAAI",
    "acl": "ACL",
}
FIELDS = [
    "id",
    "title",
    "venue",
    "year",
    "pattern",
    "w",
    "h",
    "paper",
    "image",
    "figure_number",
    "pdf_page",
]


class SiteRedirects(urllib.request.HTTPRedirectHandler):
    """Follow redirects only within the gallery, including for PPT downloads."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith(BASE):
            raise ValueError("Unexpected redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read_site(url, limit=6_000_000):
    if not url.startswith(BASE):
        raise ValueError("Unexpected address")
    req = urllib.request.Request(
        url, headers={"User-Agent": "LabPaperFigure/1.0 (figure reference research)"}
    )
    with urllib.request.build_opener(SiteRedirects).open(req, timeout=25) as r:
        if not r.url.startswith(BASE):
            raise ValueError("Unexpected redirect")
        data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError("File size limit exceeded")
        return data


def catalog():
    page = read_site(BASE).decode("utf-8")

    def script(path):
        m = re.search(r"""src=["'](?:\./|/)?(""" + re.escape(path) + r"""(?:\?[^'"]*)?)["']""", page)
        return read_site(BASE + (m[1] if m else path), 18_000_000).decode("utf-8-sig")

    source = script("assets/figures.js")
    # Read literal JSON only. Never evaluate remote JavaScript.
    rows = json.JSONDecoder().raw_decode(re.split(r"window\.FIGURES\s*=\s*", source, maxsplit=1)[1])[0]
    button = script("ppt-download-v1/button.js")
    codes = json.JSONDecoder().raw_decode(re.split(r"const\s+available\s*=\s*", button, maxsplit=1)[1])[
        0
    ]
    rev = re.search(r'revision\s*=.*?\?\s*"(\?v=[\w-]+)"', button)
    items = []
    for row in rows:
        f = {k: row[k] for k in FIELDS if k in row}
        if (
            not ID.fullmatch(f["id"])
            or not re.fullmatch(r"images/[\w./-]+", f["image"])
            or ".." in f["image"]
        ):
            continue
        if urlparse(f["paper"]).scheme not in {"http", "https"}:
            continue
        f["edit"] = codes.get(f["id"], "?")
        if f["id"] in codes:
            f["ppt"] = BASE + "ppt-download-v1/" + f["id"] + ".pptx"
            if rev and re.search(r"-fig[1-6]$", f["id"]):
                f["ppt"] += rev[1]
        items.append(f)
    if not items or not any("ppt" in f for f in items):
        raise ValueError("No gallery rows or PPT links parsed")
    return {
        "source": BASE,
        "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "items": items,
    }


def read_index(path):
    opener = gzip.open if path.suffix == ".gz" else open
    try:
        with opener(path, "rt", encoding="utf-8-sig") as stream:
            data = json.load(stream)
    except (OSError, EOFError, ValueError) as exc:
        raise ValueError(f"无法读取图库索引 {path}。请用 --index 指定有效索引或新的缓存路径。") from exc
    if (
        not isinstance(data, dict)
        or data.get("source") != BASE
        or not isinstance(data.get("utc"), str)
        or not data.get("items")
        or not isinstance(data["items"], list)
    ):
        raise ValueError(f"无效的图库索引 {path}，请提供 search 生成的 catalog.json.gz。")
    return data


def load_index(path, offline=False, refresh=False):
    # Index files contain only public metadata. Queries stay in the project output.
    cached = read_index(path) if path.is_file() else None
    if cached and not refresh:
        return cached, "本地索引"
    if offline:
        raise ValueError(
            f"找不到离线索引 {path}。请联网时去掉 --offline 运行一次 search，"
            "或用 --index 指定已有的 catalog.json.gz。"
        )
    try:
        data = catalog()
    except (OSError, HTTPException, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        if cached:
            print(f"索引刷新失败，沿用本地索引 {path}。{exc}", file=sys.stderr)
            return cached, "本地索引"
        raise ValueError(
            "图库索引未能下载或解析。请检查网络与站点格式，"
            f"或用 --index 指定已有的 catalog.json.gz。{exc}"
        ) from exc
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if path.suffix == ".gz":
        payload = gzip.compress(payload)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        temp.write_bytes(payload)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return data, "在线更新"


def validate_rows(rows):
    """Keep cached paths and HTML links within the same limits as freshly downloaded data."""
    for f in rows:
        key = f.get("key", "")
        if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{14}", key):
            raise ValueError("无效的图库文件编号。")
        url = urlparse(f["paper"])
        if url.scheme not in {"http", "https"} or not url.hostname:
            raise ValueError("无效的论文地址。")
        for name in ("gallery", "image_url", "ppt"):
            if name in f and not f[name].startswith(BASE):
                raise ValueError("无效的图库地址。")


ALIASES = {
    "多模态": "multimodal modality",
    "模态缺失": "missing incomplete",
    "缺失模态": "missing incomplete",
    "不完整": "incomplete missing",
    "多视图": "multiview",
    "分布外": "ood",
    "开放集": "openset",
    "半监督": "semisupervised",
    "测试时": "testtime",
    "适应": "adaptation",
    "类增量": "incremental continual",
    "对比学习": "contrastive",
    "多头": "head",
    "无标签": "unlabeled",
    "分歧": "disagreement",
    "一致性": "consistency",
    "梯度": "gradient",
    "检索": "retrieval",
    "蒸馏": "distillation",
    "双分支": "dual branch",
    "融合": "fusion",
    "对齐": "alignment",
    "提示": "prompt",
    "视觉语言": "visionlanguage",
    "锚点": "anchor",
    "记忆": "memory",
    "熵": "entropy",
    "分类": "classification",
    "筛选": "filter",
    "重建": "reconstruction",
    "掩码": "mask",
    "平衡": "balance",
    "教师": "teacher",
    "学生": "student",
    "反馈": "feedback",
    "并行": "parallel",
    "剪枝": "pruning",
    "校准": "calibration",
    "解耦": "disentangled",
    "正交": "orthogonal",
    "投影": "projection",
    "子空间": "subspace",
    "分解": "decomposition",
    "残差": "residual",
    "原型": "prototype",
    "漂移": "drift",
    "边界": "boundary",
    "注意力": "attention",
    "路由": "routing",
    "入库": "storage",
    "召回": "retrieval",
    "权重": "weight",
    "失配": "mismatch",
    "低秩": "lora",
    "阈值": "threshold",
    "选择": "selection",
    "相似度": "similarity",
    "矩阵": "matrix",
    "加权": "weight",
    "聚合": "aggregation",
    "共享": "shared",
    "专属": "private",
    "约束": "constraint",
    "查询": "query",
    "词元": "token",
    "决策": "decision",
    "分配": "assignment",
    "稀疏": "sparse",
}
PHRASES = {
    "out of distribution": "ood",
    "open set": "openset",
    "test time": "testtime",
    "multi modal": "multimodal",
    "semi supervised": "semisupervised",
    "multi view": "multiview",
    "vision language": "visionlanguage",
    "cross modal": "crossmodal",
    "modalities": "modality",
    "prompting": "prompt",
    "gradients": "gradient",
    "heads": "head",
    "multihead": "head",
    "branches": "branch",
    "anchors": "anchor",
    "aligned": "alignment",
    "retriever": "retrieval",
    "adapting": "adaptation",
    "aligning": "alignment",
    "filtering": "filter",
    "masking": "mask",
    "balancing": "balance",
    "tta": "testtime adaptation",
    "weighted": "weight",
    "weighting": "weight",
    "weights": "weight",
    "prototypes": "prototype",
    "orthogonality": "orthogonal",
    "orthogonalization": "orthogonal",
    "projections": "projection",
    "projecting": "projection",
    "subspaces": "subspace",
    "residuals": "residual",
    "tokens": "token",
}
STOP = {
    "and",
    "from",
    "the",
    "with",
    "for",
    "towards",
    "via",
    "using",
    "of",
    "an",
    "as",
    "by",
    "on",
    "in",
    "to",
    "a",
    "is",
    "or",
    "at",
    "are",
    "multi",
    "based",
    "learning",
    "learn",
    "model",
    "models",
    "method",
    "approach",
}


def words(s):
    for key, value in ALIASES.items():
        if key in s:
            s += " " + value
    s = " ".join(re.findall(r"[a-z0-9]+", s.lower()))
    for key, value in PHRASES.items():
        s = (" " + s + " ").replace(" " + key + " ", " " + value + " ").strip()
    return set(s.split()) - STOP


def rank(items, args):
    topic, struct, focus = words(args.topic), words(args.structure), words(args.focus)
    if not topic and not struct and not focus:
        raise ValueError("请补充英文检索词，用任务、机制与分支关系描述。")
    concept = args.role == "concept"
    examples = json.loads(DETAILS.read_text(encoding="utf8")) if concept else {}
    token_sets = [words(f["title"]) for f in items]
    df = Counter(t for tokens in token_sets for t in tokens)

    def weight(t):
        return min(6, math.log((len(items) + 1) / (df[t] + 1)))

    def overlap(tokens, query):
        return 1 - math.exp(-sum(weight(t) for t in tokens & query) / 6)

    role = (
        {"framework": 1, "architecture": 0.97, "pipeline": 0.96, "conceptual": 0.24, "teaser": 0.16}
        if args.role == "framework"
        else {"conceptual": 1, "teaser": 1, "framework": 0.67, "pipeline": 0.55, "architecture": 0.42}
    )
    result = []
    for f, tokens in zip(items, token_sets):
        if f["pattern"] not in role or any(
            x.casefold() in f["title"].casefold() or x == f["id"] for x in args.exclude
        ):
            continue
        w, h = f.get("w") or 1, f.get("h") or 1
        shape = math.exp(-abs(math.log(w / h / args.aspect))) if args.aspect else 0.5
        edit = {"n": 1, "v": 0.67, "t": 0.55, "b": 0.3, "i": 0}.get(f["edit"], 0.15)
        # Keep geometry or a local operation searchable even if the title omits it.
        detail = examples.get(f["id"])
        matches = (words(detail["tags"]) & (topic | struct | focus)) if detail else set()
        if concept and not (matches or tokens & (topic | struct | focus)):
            continue
        score = (
            31 * overlap(tokens, topic)
            + 29 * overlap(tokens, struct)
            + 28 * role[f["pattern"]]
            + 7 * shape
            + 5 * edit
            + 21 * overlap(tokens, focus)
        )
        if concept:
            score = (
                10 * overlap(tokens, topic)
                + 30 * overlap(tokens, struct)
                + 28 * overlap(tokens, focus)
                + 6 * role[f["pattern"]]
                + 3 * edit
                + 48 * overlap(matches, matches)
                + 14 * overlap(matches, focus)
            )
            if detail and matches:
                f = dict(f, detail=detail, visual_hits=sorted(matches))
        f = dict(
            f,
            score=round(score, 2),
            topic_hits=sorted(tokens & topic),
            structure_hits=sorted(tokens & (struct | focus)),
        )
        f["gallery"] = BASE + "#f=" + f["id"]
        f["image_url"] = urljoin(BASE, f["image"])
        f["key"] = hashlib.sha256(f["id"].encode()).hexdigest()[:14]
        result.append(f)
    result.sort(key=lambda x: (-x["score"], x["id"]))
    seen_titles, seen_urls = set(), set()
    for f in result:
        title = re.sub(r"\W+", "", f["title"].lower())
        paper = f["paper"].rstrip("/").lower()
        if title in seen_titles or paper in seen_urls:
            continue
        seen_titles.add(title)
        seen_urls.add(paper)
        yield f


def save_json(file, data):
    file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def download(out, f, kind, offline=False):
    is_img = kind == "img"
    dest = out / kind / (f["key"] + (".jpg" if is_img else ".pptx"))
    dest.parent.mkdir(exist_ok=True)
    if dest.is_file():
        return dest
    if offline:
        return None
    try:
        url = f["image_url" if is_img else "ppt"]
        limit = 12_000_000 if is_img else 50_000_000
        try:
            data = read_site(url, limit)
        except TimeoutError:
            data = read_site(url, limit)
        if is_img:
            if not data.startswith((b"\xff\xd8\xff", b"\x89PNG", b"RIFF")):
                raise ValueError("Invalid preview")
        else:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "ppt/presentation.xml" not in z.namelist():
                    raise ValueError("Invalid PPTX")
        dest.write_bytes(data)
        return dest
    except (OSError, HTTPException, ValueError, zipfile.BadZipFile, EOFError) as e:
        print(f["id"], kind, e, file=sys.stderr)
        return None


def sheets(out, rows):
    try:
        from PIL import Image, ImageDraw, ImageOps
    except ImportError:
        print("未安装 Pillow，可直接查看 pool.html 或 img 中原图。")
        return
    for start in range(0, len(rows), 9):
        sheet = Image.new("RGB", (1560, 1050), "white")
        draw = ImageDraw.Draw(sheet)
        for i, f in enumerate(rows[start : start + 9]):
            x, y = i % 3 * 520, i // 3 * 350
            draw.rectangle((x, y, x + 519, y + 30), fill="#e7f1f1")
            draw.text(
                (x + 10, y + 5),
                f"{start + i + 1:02d}   {f['venue'].upper()} {f['year']}   {f['pattern']}   PPT {f['edit']}",
                fill="#0e383b",
                font_size=17,
            )
            try:
                with Image.open(out / "img" / (f["key"] + ".jpg")) as orig:
                    im = ImageOps.contain(orig.convert("RGB"), (505, 304))
                    sheet.paste(im, (x + (520 - im.width) // 2, y + 34 + (310 - im.height) // 2))
            except (OSError, ValueError):
                draw.text((x + 12, y + 70), "Preview missing", fill="#9a3c20")
        sheet.save(out / f"sheet-{start // 9 + 1:02d}.jpg", quality=91)


def page(out, data, reviewed=False):
    rows = data["rows"]
    validate_rows(rows)

    def esc(x):
        return html.escape(str(x), quote=True)

    cards = []
    for i, f in enumerate(rows, 1):
        label = LABEL.get(f["venue"], f["venue"].upper()) + " " + str(f["year"])
        fig = f" · Fig. {f['figure_number']}" if f.get("figure_number") else ""
        img = "img/" + f["key"] + ".jpg"
        markup = (
            f'<a href="{img}"><img loading="lazy" src="{img}" alt="{esc(f["title"])}"></a>'
            if (out / img).exists()
            else f'<a href="{esc(f["image_url"])}">查看图库原图 ↗</a>'
        )
        loc = "ppt/" + f["key"] + ".pptx"
        links = [(f["paper"], "论文"), (f["gallery"], "图库"), (f["image_url"], "原图")]
        if f.get("ppt"):
            links.append((f["ppt"], "下载 PPT"))
        if (out / loc).exists():
            links.append((loc, "本地 PPT"))
        folder = "inspect/" + f["key"] + "/"
        verified = ""
        if (out / folder / "index.html").is_file() and (out / folder / "objects.json").is_file():
            report = json.loads((out / folder / "objects.json").read_text(encoding="utf8"))
            if report["source"] == Path(loc).name:
                links.append((folder + "index.html", "定位对象"))
                verified = (
                    "<br>实查第 "
                    + esc(report["slide"])
                    + " 页　"
                    + " · ".join(esc(k) + " " + str(int(v)) for k, v in report["counts"].items())
                )
                if (out / folder / "parts.pptx").is_file():
                    links.append((folder + "parts.pptx", "已提取的模块"))
        detail = ""
        if reviewed:
            detail = "".join(
                f"<p><b>{k}</b>{esc(f[v])}</p>"
                for k, v in (("图中可见", "seen"), ("借到本稿", "adapt"), ("舍弃或改画", "omit"))
            )
        else:
            detail = f"<p>标题命中　{esc(', '.join(f['topic_hits'] + f['structure_hits']) or '无')}　·　粗排 {esc(f['score'])}</p>"
        if f.get("detail"):
            item = f["detail"]
            if (out / img).exists():
                x, y, w, h = map(float, item["box"])
                markup = (
                    f'<a href="{img}" style="position:relative;display:block;width:100%"><img style="display:block;width:100%;max-height:none" src="{img}" alt="{esc(f["title"])}">'
                    f'<span style="position:absolute;inset:{y}% auto auto {x}%;width:{w}%;height:{h}%;border:2px solid #c3214e;box-shadow:0 0 0 1px white"></span></a>'
                )
            detail += f"<p><b>已看过的局部</b>{esc(item['seen'])}</p><p><b>迁移边界</b>{esc(item['limit'])}</p>"
        linktext = "".join(f'<a href="{esc(url)}">{esc(name)} ↗</a>' for url, name in links)
        cards.append(
            f'<article id="r{i}"><header><strong>{i:02d}</strong> {esc(label + fig)}　·　{esc(f["pattern"])}</header>'
            f"<h2>{esc(f['title'])}</h2><div>{markup}</div>{detail}"
            f"<footer>站点标注　{EDIT.get(f['edit'], '未知')}{verified}<nav>{linktext}</nav></footer></article>"
        )
    title = "看图复核后的 " + str(len(rows)) + " 篇参考" if reviewed else f"{len(rows)} 篇待复核候选"
    note = (
        "按对本稿的借鉴价值排序。点图放大，PPT 的对象类型以下载后的实际文件为准。"
        if reviewed
        else "按题名、图库类型、版型和可编辑提示初筛。看过原图才能判断真实结构。"
    )
    q = data["query"]
    if q.get("role") == "concept" and not reviewed:
        title = f"{len(rows)} 篇局部画法候选"
        note = "红框标记已记录的局部，其余按题名扩查。请放大核对原图，判断是否适合当前操作。此页单列，不占整图参考名额。"
    body = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><style>
*{{box-sizing:border-box}}body{{margin:auto;padding:35px 4%;max-width:1520px;background:#f5f5f0;color:#163039;font:16px/1.65 system-ui,'Microsoft YaHei',sans-serif}}
h1{{font-size:clamp(26px,4vw,40px);margin:.2em 0;letter-spacing:-.02em}}h2{{font-size:18px;line-height:1.35;min-height:2.7em;margin:10px 0;overflow-wrap:anywhere}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(470px,100%),1fr));gap:20px;margin-top:25px}}
article{{background:white;padding:22px;border-top:3px solid #126e70;display:flex;flex-direction:column;min-width:0;break-inside:avoid}}
header,footer,small{{font-size:14px;color:#4e646a}}strong{{color:#126e70;font-size:22px;margin-right:8px}}div{{display:grid;place-items:center;margin:10px 0 15px}}
img{{width:100%;max-height:365px;object-fit:contain}}p{{margin:4px 0 8px}}b{{color:#116a67;display:inline-block;margin-right:12px}}
footer{{margin-top:auto;border-top:1px solid #e4e7e4;padding-top:12px}}a{{color:#0f666a;text-underline-offset:4px;display:inline-block}}nav a{{margin:6px 18px 0 0}}
</style><small>LAB PAPER FIGURE　/　<a href="{BASE}">Top-Conf Figure Gallery</a>　·　{esc(data["mode"])} {esc(data["utc"][:10])} UTC</small>
<h1>{title}</h1><p>{esc(data.get("brief", ""))}</p><p>{note}</p><small>{esc(q["topic"])}　·　{esc(q["structure"])}　·　{esc(q.get("focus", ""))}</small>
<main>{"".join(cards)}</main><p>原图归原作者及出版方所有。图号仅在元数据提供时显示。站点标签未必等于图中实际用途。</p></html>"""
    (out / ("top20.html" if reviewed else "pool.html")).write_text(body, encoding="utf-8")


def search(a):
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    if (out / "top20.json").exists():
        raise ValueError("此目录已有复核结果。请把新检索放在另一个目录。")
    d, mode = load_index(a.index or out / "catalog.json.gz", a.offline, a.refresh)
    rows = list(itertools.islice(rank(d["items"], a), a.pool))
    if not rows:
        raise ValueError("无候选，请检查条件。")
    query = {k: getattr(a, k) for k in ("topic", "structure", "role", "aspect", "focus", "exclude")}
    data = {"source": BASE, "utc": d["utc"], "mode": mode, "query": query, "rows": rows}
    save_json(out / "pool.json", data)
    page(out, data)
    print(mode, d["utc"], len(d["items"]), "→", len(rows), out / "pool.html", flush=True)
    for n, f in enumerate(rows, 1):
        print(f"{n:02} {f['edit']} {f['pattern']:12} {f['title']}")
    if a.previews:
        for f in rows:
            rel = Path("img") / (f["key"] + ".jpg")
            if (out / rel).exists():
                continue
            for old in a.cache:
                if (old / rel).is_file():
                    (out / "img").mkdir(exist_ok=True)
                    shutil.copyfile(old / rel, out / rel)
                    break
        with cf.ThreadPoolExecutor(4) as pool:
            got = list(pool.map(lambda f: download(out, f, "img", a.offline), rows))
        print("本地已有预览", sum(bool(p) for p in got), "/", len(rows))
        if not all(got):
            print("缺图序号", [i for i, p in enumerate(got, 1) if not p])
        page(out, data)
        sheets(out, rows)


def pick(a):
    out = a.out
    data = json.loads((out / "pool.json").read_text(encoding="utf8"))
    rows = data["rows"]
    validate_rows(rows)
    selected = []
    used = set()
    for rec in csv.reader(
        a.notes.read_text(encoding="utf-8-sig").splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE
    ):
        if not rec or rec[0].startswith("#"):
            continue
        if len(rec) != 4 or not all(v.strip() for v in rec):
            raise ValueError(f"需要四个非空 TSV 字段。{rec}")
        n, seen, adapt, omit = rec
        n = int(n)
        if n in used or n < 1 or n > len(rows):
            raise ValueError(f"候选序号重复或超出范围 {n}")
        used.add(n)
        f = rows[n - 1]
        selected.append(dict(f, pool_rank=n, seen=seen, adapt=adapt, omit=omit))
    if len(selected) != a.count:
        raise ValueError(
            f"复核了 {len(selected)} 篇，预期 {a.count} 篇。请补选或明确以 --count 指定实际数量。"
        )
    data["rows"] = selected
    if a.brief:
        data["brief"] = a.brief
    save_json(out / "top20.json", data)
    page(out, data, True)
    print(len(selected), out / "top20.html")


def fetch(a):
    out = a.out
    data = json.loads((out / "top20.json").read_text(encoding="utf8"))
    validate_rows(data["rows"])
    ranks = (
        range(1, len(data["rows"]) + 1)
        if a.ranks == "all"
        else list(dict.fromkeys(int(s) for s in a.ranks.split(",")))
    )
    if not all(1 <= n <= len(data["rows"]) for n in ranks):
        raise ValueError("请用复核后的排名。")
    failed, unreadable = [], []
    for n in ranks:
        f = data["rows"][n - 1]
        path = download(out, f, "ppt", a.offline) if f.get("ppt") else None
        print(n, f["id"], EDIT.get(f["edit"]), str(path or "未取得"), flush=True)
        if not path:
            failed.append(n)
        elif a.inspect:
            result = subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).with_name("ppt_parts.py")),
                    str(path),
                    "--out",
                    str(out / "inspect" / f["key"]),
                ],
                check=False,
            )
            if result.returncode:
                unreadable.append(n)
    page(out, data, True)
    if unreadable:
        print("以下排名的 PPT 已取得，未能自动验证对象，需对照原图。", unreadable, file=sys.stderr)
    if failed:
        raise ValueError(f"未取得以下 PPT，请检查图库按钮或改选。{failed}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True)

    def command(name, fn):
        parser = sub.add_parser(name)
        parser.set_defaults(func=fn)
        parser.add_argument("--out", type=Path, required=True)
        return parser

    s = command("search", search)
    s.add_argument("--topic", default="")
    s.add_argument("--structure", default="")
    s.add_argument(
        "--focus", default="", help="Rare mechanism terms that should also be searched across domains"
    )
    s.add_argument("--aspect", type=float, help="Target width / height")
    s.add_argument("--role", choices=("framework", "intro", "concept"), default="framework")
    s.add_argument(
        "--cache",
        type=Path,
        action="append",
        default=[],
        help="Reuse previews from another gallery output directory. Repeat for more directories.",
    )
    s.add_argument("--pool", type=int, default=45)
    s.add_argument(
        "--exclude", action="append", default=[], help="Exclude a title substring or exact gallery ID"
    )
    s.add_argument("--previews", action="store_true")
    s.add_argument(
        "--index", type=Path, help="Reusable JSON or .json.gz index. Default: OUT/catalog.json.gz"
    )
    policy = s.add_mutually_exclusive_group()
    policy.add_argument(
        "--offline", action="store_true", help="Require a local index and use cached previews only"
    )
    policy.add_argument(
        "--refresh",
        action="store_true",
        help="Refresh the public index, falling back to the existing copy",
    )
    x = command("pick", pick)
    x.add_argument("--notes", type=Path, required=True)
    x.add_argument("--brief", help="Context for the local review page")
    x.add_argument("--count", type=int, default=20)
    x = command("fetch", fetch)
    x.add_argument("--ranks", default="1,2,3")
    x.add_argument(
        "--offline",
        action="store_true",
        help="Use only PPT files already present in the output directory",
    )
    x.add_argument(
        "--inspect",
        action="store_true",
        help="Index first-slide editable objects and link them from the review page",
    )
    args = p.parse_args()
    if getattr(args, "aspect", None) is not None and (
        not math.isfinite(args.aspect) or args.aspect <= 0
    ):
        p.error("--aspect must be positive")
    if min(getattr(args, "count", 1), getattr(args, "pool", 1)) < 1:
        p.error("Require a positive number of papers")
    args.func(args)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        main()
    except (ValueError, OSError, KeyError, EOFError) as e:
        sys.exit(str(e))
