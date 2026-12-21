"""Estimate ink distribution and repeated panels on native PowerPoint figures."""

import math
import re
from itertools import accumulate, groupby, pairwise


def walk(tree, notify, affine=(0, 0, 1, 1), depth=0):
    """Map child boxes to page coordinates. Skip uncertain geometry, keep its text."""
    if depth > 80:
        raise ValueError("Too many nested groups")
    for obj in tree:
        kind = obj.tag.split("}")[-1]
        if kind not in ("sp", "grpSp", "cxnSp", "pic", "graphicFrame"):
            continue
        meta = obj.find("*/{*}cNvPr")
        if meta is None or meta.get("hidden") in ("true", "1"):
            continue
        name = meta.get("name") or "#" + meta.get("id", "?")
        tr = obj.find("{*}xfrm") if kind == "graphicFrame" else obj.find("*/{*}xfrm")
        box = child = None
        if affine is not None:
            unsupported = (
                tr is None
                or tr.find("{*}off") is None
                or tr.find("{*}ext") is None
                or int(tr.get("rot", "0")) % 21600000
            )
            if kind == "grpSp" and tr is not None:
                unsupported |= any(tr.get(k) in ("true", "1") for k in ("flipH", "flipV"))
            if unsupported:
                notify("geometry", "Check missing or transformed bounds in the rendering.", name)
            else:
                off, ext = tr.find("{*}off"), tr.find("{*}ext")
                ox, oy, sx, sy = affine
                x = ox + sx * int(off.attrib["x"])
                y = oy + sy * int(off.attrib["y"])
                w, h = sx * int(ext.attrib["cx"]), sy * int(ext.attrib["cy"])
                box = x, y, x + w, y + h
                if kind == "grpSp":
                    co, ce = tr.find("{*}chOff"), tr.find("{*}chExt")
                    if co is not None and ce is not None and int(ce.get("cx")) and int(ce.get("cy")):
                        dx, dy = w / int(ce.get("cx")), h / int(ce.get("cy"))
                        child = x - dx * int(co.get("x")), y - dy * int(co.get("y")), dx, dy
                    else:
                        notify("geometry", "Check missing or transformed bounds in the rendering.", name)
        if kind == "grpSp":
            yield from walk(obj, notify, child, depth + 1)
        else:
            yield obj, name, box, meta.get("descr", "")


class _Mask:
    """Bounded screen-space occupancy. Never count an entire line or group bounding box."""

    def __init__(self, w, h):
        self.cols = max(32, round(112 * w / max(w, h)))
        self.rows = max(32, round(112 * h / max(w, h)))
        self.grid = [bytearray(self.cols) for _ in range(self.rows)]

    def rect(self, x, y, right, bottom):
        left = max(0, int(x * self.cols))
        end = min(self.cols, math.ceil(right * self.cols))
        if end > left:
            for j in range(max(0, int(y * self.rows)), min(self.rows, math.ceil(bottom * self.rows))):
                self.grid[j][left:end] = b"\x01" * (end - left)

    def trace(self, pts, fill=False):
        segments = list(pairwise(pts))
        for (x, y), (u, v) in segments:
            dx, dy = (u - x) * self.cols, (v - y) * self.rows
            n = min(400, 1 + int(max(abs(dx), abs(dy)) * 1.5))
            for t in range(n + 1):
                a, b = int(x * self.cols + dx * t / n), int(y * self.rows + dy * t / n)
                if 0 <= a < self.cols and 0 <= b < self.rows:
                    self.grid[b][a] = 1
        if fill and len(pts) > 2:
            for j in range(self.rows):
                row = (j + 0.5) / self.rows
                ends = sorted(
                    x + (u - x) * (row - y) / (v - y)
                    for (x, y), (u, v) in segments
                    if min(y, v) <= row < max(y, v)
                )
                for left, right in zip(ends[::2], ends[1::2]):
                    self.rect(left, row, right, row)

    def stats(self):
        # Largest axis-aligned empty rectangle by a histogram sweep, O(rows * cols).
        heights = [0] * self.cols
        best, gap = 0, [0] * 4
        for j, row in enumerate(self.grid):
            heights = [0 if v else h + 1 for h, v in zip(heights, row)]
            stack = []
            for i, height in enumerate(heights + [0]):
                start = i
                while stack and stack[-1][1] > height:
                    start, depth = stack.pop()
                    if (i - start) * depth > best:
                        best = (i - start) * depth
                        gap = [
                            start / self.cols,
                            (j + 1 - depth) / self.rows,
                            (i - start) / self.cols,
                            depth / self.rows,
                        ]
                stack.append((start, height))
        total = self.cols * self.rows
        return sum(map(sum, self.grid)) / total, best / total, gap

    def sparse_region(self):
        """Locate one broad internal gap, even if a thin connector bisects it."""
        best, region, density = 0, [], None
        for vertical, grid in ((False, self.grid), (True, zip(*self.grid))):
            for x, y, w, h, local in _sparse_bands(grid):
                empty = w * h * (1 - local)
                if empty > best:
                    best, density = empty, local
                    region = [y, x, h, w] if vertical else [x, y, w, h]
        return region, density


def _sparse_bands(grid):
    """Scan widths in 5% steps on the bounded mask. Require content on both sides."""
    rows = [list(accumulate(row, initial=0)) for row in grid]
    h, w = len(rows), len(rows[0]) - 1
    flank = round(0.10 * h)
    for pct in range(15, 101, 5):
        width = round(w * pct / 100)
        for x in range(w - width + 1):
            profile = [(row[x + width] - row[x]) / width for row in rows]
            low = [v <= 0.16 for v in profile]
            # Bridge a single scanline, but include its ink in the local mean.
            bridged = low.copy()
            for j in range(1, h - 1):
                if low[j - 1] and low[j + 1]:
                    bridged[j] = True
            for sparse, run in groupby(range(h), bridged.__getitem__):
                if not sparse:
                    continue
                indices = list(run)
                start, end = indices[0], indices[-1] + 1
                if start < flank or end + flank > h:
                    continue
                dx, dy = width / w, (end - start) / h
                # Ignore gutters and compact pockets of negative space.
                if dy < 0.13 or max(dx, dy) < 0.45 or dx * dy < 0.07:
                    continue
                density = sum(profile[start:end]) / (end - start)
                if density > 0.085:
                    continue
                # A title over an open plot often has only one dense flank.
                before = sum(profile[start - flank : start]) / flank
                after = sum(profile[end : end + flank]) / flank
                if min(before, after) >= max(0.40, 0.5 * max(before, after)):
                    yield x / w, start / h, dx, dy, density


def _visible(style):
    if style is None or style.find("{*}noFill") is not None:
        return False
    alpha = style.find("{*}solidFill/*/{*}alpha")
    return alpha is None or int(alpha.get("val", "100000")) > 0


def _text(body, box, w, h):
    """Estimate the label's printed extent, independently of oversized containers."""
    x, y, r, b = box
    props = body.find("{*}bodyPr")
    anchor = props.get("anchor", "t") if props is not None else "t"
    lines, pts = [], []
    for p in body.findall("{*}p"):
        content = []
        for run in p:
            fmt = run.find("{*}rPr")
            if fmt is None or _visible(fmt):
                value = run.findtext("{*}t", "")
                content.append(value)
                if value.strip() and fmt is not None and fmt.get("sz"):
                    pts.append(float(fmt.get("sz")) * 127)
        if "".join(content).strip():
            lines.append("".join(content))
    if not lines:
        return None
    em = max(pts, default=min((b - y) * h * 0.7, w * 0.025))
    units = max(sum(1 if ord(c) >= 0x2E80 else 0.56 for c in line) for line in lines)
    tw, th = min(r - x, em * units / w), min(b - y, em * len(lines) / h)
    para = body.find("{*}p/{*}pPr")
    align = para.get("algn") if para is not None else "l"
    l0 = {"ctr": 0.5, "r": 1}.get(align, 0)
    t0 = {"ctr": 0.5, "b": 1}.get(anchor, 0)
    x, y = x + l0 * (r - x - tw), y + t0 * (b - y - th)
    return (x, y, x + tw, y + th), " ".join(lines)


def _draw(mask, shape, box, frame, fill):
    x, y, r, b = box
    dx, dy = r - x, b - y
    props = shape.find("{*}spPr")
    preset = props.find("{*}prstGeom")
    kind = preset.get("prst") if preset is not None else "rect"
    paths = props.findall("{*}custGeom/{*}pathLst/{*}path")
    if paths:
        for path in paths:
            sx, sy = dx / max(1, int(path.get("w", "1"))), dy / max(1, int(path.get("h", "1")))
            pts = []
            for cmd in path:
                tag = cmd.tag.split("}")[-1]
                if tag == "moveTo" and pts:
                    mask.trace(pts)
                    pts = []
                if tag == "close" and pts:
                    mask.trace(pts + [pts[0]], fill)
                    pts = []
                for point in cmd.findall("{*}pt"):
                    try:
                        pts.append((x + int(point.get("x")) * sx, y + int(point.get("y")) * sy))
                    except (TypeError, ValueError):
                        return False  # Unresolved DrawingML guide.
            if pts:
                mask.trace(pts)
    elif kind in {"line", "straightConnector1"} or shape.tag.endswith("cxnSp"):
        tr = props.find("{*}xfrm")
        reverse = (tr.get("flipV") in ("true", "1")) != (tr.get("flipH") in ("true", "1"))
        mask.trace([(x, b), (r, y)] if reverse else [(x, y), (r, b)])
    elif kind == "ellipse":
        pts = [
            (
                (x + r + dx * math.cos(i * math.pi / 16)) / 2,
                (y + b + dy * math.sin(i * math.pi / 16)) / 2,
            )
            for i in range(32)
        ]
        mask.trace(pts + [pts[0]], fill)
    else:
        if frame:
            mask.trace([(x, y), (r, y), (r, b), (x, b), (x, y)])
        if fill:
            mask.rect(*box)
    return True


def _panels(candidates, labels):
    """Count separated outer containers with a title, excluding cells and nested borders."""
    titled = []
    for (x, y, r, b), name in candidates:
        # A lone centered label is common on tokens, bars and nodes. For untagged
        # exports, infer a title from its position near the top or bottom edge.
        if any(
            x < u < r and y < v < b and (heading or min(v - y, b - v) <= (b - y) / 3)
            for u, v, heading in labels
        ):
            titled.append(((x, y, r, b), name))
    panels = []
    for frame, name in titled:
        x, y, r, b = frame
        # A contained rectangle is part of this panel. Suppress the child only.
        # Touching or partially overlapping peers still do not count as separate.
        if any(
            min(r, u) >= max(x, left) - 0.002 and min(b, v) >= max(y, top) - 0.002
            for (left, top, u, v), _ in titled
            if not (x <= left and y <= top and u <= r and v <= b)
        ):
            continue
        panels.append(f"{name} ({x:.0%}, {y:.0%})")
    return panels


def analyze(tree, w, h, layout):
    """Return a heuristic composition estimate. Coordinates are fractions of the slide."""
    mask = _Mask(w, h)
    candidates, labels, centers = {}, [], set()
    uncertain = False
    for shape, name, bounds, descr in walk(tree, lambda *args: None):
        if not bounds:
            uncertain = True
            continue
        x, y, r, b = box = tuple(v / d for v, d in zip(bounds, (w, h, w, h)))
        area = (r - x) * (b - y)
        if shape.tag.split("}")[-1] in ("pic", "graphicFrame"):
            mask.rect(*box)
            continue
        body = shape.find("{*}txBody")
        text = _text(body, box, w, h) if body is not None else None
        if text:
            (left, top, u, v), content = text
            mask.rect(left, top, u, v)
            tag = re.search(r"\brole=(\w+)", name + " " + descr)
            role = tag.group(1) if tag else None
            if role != "cell" and sum(c.isalpha() for c in content) >= 2:
                labels.append(((left + u) / 2, (top + v) / 2, role == "heading"))
            centers.add((round((left + u) * 50), round((top + v) * 50)))
        props = shape.find("{*}spPr")
        if props is None:
            continue
        ln = props.find("{*}ln")
        frame = _visible(ln) and int(ln.get("w", "1")) > 0
        rgb = props.find("{*}solidFill/{*}srgbClr")
        fill = _visible(props) and any(
            props.find("{*}" + tag) is not None for tag in ("solidFill", "gradFill", "pattFill")
        )
        fill = fill and (rgb is None or rgb.get("val", "").upper() != "FFFFFF")
        if not (frame or fill):
            continue
        preset = props.find("{*}prstGeom")
        rect = (
            preset.get("prst") in ("rect", "roundRect")
            if preset is not None
            else (props.find("{*}custGeom") is None and not shape.tag.endswith("cxnSp"))
        )
        if rect and 0.025 <= area <= 0.32 and r - x > 0.08 and b - y > 0.12:
            candidates[box] = name
        # A large solid underlay is not evidence that its interior carries information.
        if area > 0.80 and rect:
            continue
        if area > 0.80 or (area > 0.14 and rect):
            fill = False
        if frame or fill:
            if not _draw(mask, shape, box, frame, fill):
                uncertain = True
            centers.add((round((x + r) * 50), round((y + b) * 50)))
    coverage, void, xywh = mask.stats()
    panels = _panels(list(candidates.items()), labels)
    metrics = {
        "coverage": round(coverage, 4),
        "largest_void": round(void, 4),
        "void_xywh": [round(x, 4) for x in xywh],
        "sparse_xywh": [],
        "sparse_coverage": None,
        "panels": len(panels),
    }
    issues = []
    low, high = layout.get("min_coverage", 0.18), layout.get("max_void", 0.25)
    sparse = coverage < low
    if len(centers) >= 4 and (sparse or void > high):
        severe = (sparse and void > high) or coverage < low * 0.5 or void > high * 1.8
        issues.append(
            {
                "level": "error" if severe and not uncertain else "review",
                "code": "whitespace",
                "message": f"Check sparse layout ({coverage:.0%} coverage, {void:.0%} empty block). Enlarge the main mechanism.",
                "objects": [],
            }
        )
    if len(panels) > layout.get("max_panels", 5):
        issues.append(
            {
                "level": "error",
                "code": "fragmentation",
                "message": f"Found {len(panels)} separated panels. Merge repeated frames and share an axis or intermediate state.",
                "objects": panels[:10],
            }
        )
    # Global problems already have actionable checks. Do not stack a local
    # recommendation on top of them or infer a gap from unresolved geometry.
    if not issues and not uncertain and len(centers) >= 4:
        region, local = mask.sparse_region()
        if region:
            metrics["sparse_xywh"] = [round(v, 4) for v in region]
            metrics["sparse_coverage"] = round(local, 4)
            x, y, dx, dy = region
            issues.append(
                {
                    "level": "review",
                    "code": "internal_gap",
                    "message": (
                        f"Inspect the area at ({x:.0%}, {y:.0%}), size {dx:.0%} × {dy:.0%} "
                        f"({local:.0%} local coverage). Keep meaningful plot or routing space. "
                        "Otherwise enlarge the key relation or move connected states closer."
                    ),
                    "objects": [],
                }
            )
    return {"metrics": metrics, "issues": issues}
