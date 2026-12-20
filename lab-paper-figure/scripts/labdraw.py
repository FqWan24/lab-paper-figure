"""Editable paper figure primitives. All style sizes refer to the printed page."""

import json
import math
import re
from contextlib import contextmanager
from pathlib import Path

from drawingml import write_pptx

STYLE = Path(__file__).resolve().parents[1] / "assets" / "style.json"


class Figure:
    """A set of pages of one physical size. Coordinates use paper pt unless grid is set."""

    def __init__(self, width=396, height=133, *, grid=None, style=STYLE):
        self.style = json.loads(Path(style).read_text(encoding="utf-8-sig"))
        if min(width, height) <= 0 or (grid is not None and grid <= 0):
            raise ValueError("Use a positive canvas size.")
        self.width, self.height = width, height
        self.scale = width / (grid or width)
        self.w, self.h = grid or width, height / self.scale
        self.pages = [[]]
        self._current = self.pages[0]
        self._keys = set()

    def page(self):
        if self._current is not self.pages[-1]:
            raise ValueError("Close groups before starting a new page.")
        self.pages.append([])
        self._current = self.pages[-1]
        self._keys.clear()

    @contextmanager
    def group(self, key, label=""):
        """Top-level keys such as F1 are also used by reference_map.py."""
        parent = self._current
        if parent is self.pages[-1]:
            if not key or key in self._keys or "|" in key:
                raise ValueError("Use a unique, nonempty group key without a pipe.")
            self._keys.add(key)
        items = []
        self._current = items
        try:
            yield self
        finally:
            self._current = parent
            if items:
                self._add("group", f"{key} | {label}" if label else key, children=items)

    def _add(self, kind, name, **kwargs):
        shape = dict(kind=kind, name=name, **kwargs)
        self._current.append(shape)
        return shape

    def color(self, role):
        if role is None or re.fullmatch(r"#[0-9a-fA-F]{6}", role):
            return role
        return self.style["colors"][role]

    def _paint(self, fill, edge, lw, dash):
        if isinstance(lw, str):
            lw = self.style["lines"][lw]
        return dict(fill=self.color(fill), stroke=self.color(edge), lw=lw, dash=dash)

    def _box(self, x, y, w, h):
        return dict(zip(("x", "y", "w", "h"), (i * self.scale for i in (x, y, w, h))))

    def rect(self, x, y, w, h, fill="paper", edge="ink", lw="outline", *, dash=False, name="Box"):
        return self._add("rect", name, **self._box(x, y, w, h), **self._paint(fill, edge, lw, dash))

    def dot(self, x, y, r, fill="ink", edge=None, lw="outline", *, name="Point"):
        return self._add(
            "ellipse",
            name,
            **self._box(x - r, y - r, 2 * r, 2 * r),
            **self._paint(fill, edge, lw, False),
        )

    def path(
        self, points, edge="ink", lw="outline", *, fill=None, closed=False, dash=False, name="Path"
    ):
        pts = [(x * self.scale, y * self.scale) for x, y in points]
        if len(pts) < 2:
            raise ValueError("A path requires two points.")
        return self._add("path", name, points=pts, closed=closed, **self._paint(fill, edge, lw, dash))

    def line(self, x, y, X, Y, edge="ink", lw="outline", *, dash=False, name="Line"):
        return self.path([(x, y), (X, Y)], edge, lw, dash=dash, name=name)

    def arrow(self, points, edge="ink", lw="flow", *, head=3.1, dash=False, name="Flow"):
        """Polyline with an editable, solid head. Head length is in print pt."""
        pts = list(points)
        if len(pts) < 2 or head <= 0:
            raise ValueError("Use at least two points and a positive head length.")
        (x, y), (X, Y) = pts[-2:]
        length = math.hypot(X - x, Y - y)
        if not length:
            raise ValueError("The final arrow segment must have a direction.")
        d = min(head / self.scale, 0.8 * length)
        u, v = d * (X - x) / length, d * (Y - y) / length
        key = name
        if self._current is self.pages[-1]:
            i = 1
            while key in self._keys:
                key = f"{name} {i}"
                i += 1
        with self.group(key):
            self.path(pts[:-1] + [(X - 0.83 * u, Y - 0.83 * v)], edge, lw, dash=dash, name="Shaft")
            self.path(
                [(X, Y), (X - u + 0.45 * v, Y - v - 0.45 * u), (X - u - 0.45 * v, Y - v + 0.45 * u)],
                None,
                fill=edge,
                closed=True,
                name="Head",
            )

    def text(
        self,
        value,
        x,
        y,
        w,
        h,
        role="label",
        color="ink",
        *,
        bold=None,
        italic=None,
        align="center",
        size=None,
        name=None,
    ):
        """Text box, top-left x/y. Use x_{i}, U^{T} or θ^{*}(α_{t}). No TeX engine."""
        value = str(value)
        if not value.strip() or "\n" in value:
            raise ValueError("Use one short label per text box.")
        base_size = self.style["roles"][role]
        runs = []
        for part in re.split(r"([_^]\{[^{}]+\})", value):
            if not part:
                continue
            if part.startswith(("_{", "^{")) and part.endswith("}"):
                runs.append(
                    dict(text=part[2:-1], baseline=-23000 if part[0] == "_" else 33000, italic=False)
                )
            else:
                runs.append(dict(text=part, baseline=0))
        label = (name or value)[:62] + " role=" + role
        return self._add(
            "text",
            label,
            **self._box(x, y, w, h),
            runs=runs,
            font=self.style["font"],
            cjk_font=self.style["cjk_font"],
            size=size if size is not None else base_size,
            color=self.color(color),
            bold=role != "small" if bold is None else bold,
            italic=role in {"variable", "loss"} if italic is None else italic,
            align=align,
        )

    def cell(
        self, value, x, y, w, h, fill, color="ink", *, edge="navy", lw="grid", role="cell", **kwargs
    ):
        self.rect(x, y, w, h, fill, edge, lw, name="Cell")
        if value is not None:
            self.text(value, x, y, w, h, role, color, **kwargs)

    def strip(self, x, y, w, h, fills, labels=None, *, vertical=False, **kwargs):
        """Feature vector or aligned row of tokens with optional labels."""
        count = len(fills)
        if not count or (labels is not None and len(labels) != count):
            raise ValueError("Each cell must have a fill and a corresponding label.")
        cw, ch = (w, h / count) if vertical else (w / count, h)
        for i, color in enumerate(fills):
            self.cell(
                labels[i] if labels is not None else None,
                x if vertical else x + i * cw,
                y + i * ch if vertical else y,
                cw,
                ch,
                color,
                **kwargs,
            )

    def matrix(
        self,
        x,
        y,
        cw,
        ch,
        values,
        *,
        highlights=(),
        fill="light",
        selected="mint",
        italic=True,
        **kwargs,
    ):
        """Rows of labels. Highlight coordinates use zero-based (row, column) pairs."""
        if not values or not values[0] or any(len(row) != len(values[0]) for row in values):
            raise ValueError("A matrix must have rectangular, nonempty rows.")
        marks = set(highlights)
        for i, row in enumerate(values):
            for j, val in enumerate(row):
                active = (i, j) in marks
                self.cell(
                    val,
                    x + j * cw,
                    y + i * ch,
                    cw,
                    ch,
                    selected if active else fill,
                    color="ink" if active else "muted",
                    bold=active,
                    italic=italic,
                    **kwargs,
                )

    def encoder(self, x, y, w, h, fill, label):
        self.path(
            [(x, y), (x + w, y + 0.17 * h), (x + w, y + 0.83 * h), (x, y + h)],
            fill=fill,
            closed=True,
            name="Encoder",
        )
        self.text(label, x, y + 0.17 * h, w, 0.66 * h)

    def split(self, x, y, w, h, fraction, *, next_fraction=None, fills=("violetPale", "mint")):
        """Two complementary shares. Mark the next boundary when a weight changes."""
        if not 0 <= fraction <= 1 or (next_fraction is not None and not 0 <= next_fraction <= 1):
            raise ValueError("Use shares in [0, 1].")
        if fraction:
            self.rect(x, y, w * fraction, h, fills[0], None)
        if fraction < 1:
            self.rect(x + w * fraction, y, w * (1 - fraction), h, fills[1], None)
        self.rect(x, y, w, h, None)
        self.line(x + w * fraction, y, x + w * fraction, y + h, "ink", name="Current boundary")
        if next_fraction is not None:
            z = x + w * next_fraction
            self.line(z, y, z, y + h, "feedback", "focus", dash=True, name="Next boundary")
        return x + w * fraction

    def save(self, path):
        if self._current is not self.pages[-1]:
            raise ValueError("Close groups before saving.")
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        write_pptx(target, self.width, self.height, self.pages, style=self.style)
