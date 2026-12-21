"""Two print-size examples for a synthetic eight-bin cycle. Geometry is calibrated to this example."""

import math

from labdraw import Figure

A = [0, 1, 5, 2, 0, 0, 2, 1]
B = [2, 1, 0, 1, 5, 3, 0, 4]


def rot(k):
    return B[k:] + B[:k]


E = [sum(abs(a - b) for a, b in zip(A, rot(k))) for k in range(8)]
K = E.index(min(E))
C = rot(K)
D = [abs(a - b) for a, b in zip(A, C)]
FUSED = [f"{(a + b) / 2:g}" if d <= 1 else "NA" for a, b, d in zip(A, C, D)]
assert E == [21, 15, 5, 17, 19, 11, 13, 19] and FUSED == ["0", "1", "5", "2.5", "0", "NA", "2", "1"]


def label(f, s, x, y, w=18, r="label", c="ink", **kw):
    f.text(s, x - w / 2, y - 5, w, 10, r, c, **kw)


def diamond(f, x, y, r=2.4, fill="gold", edge="goldInk", lw=0.72, name="B sample"):
    f.path([(x - r, y), (x, y - r), (x + r, y), (x, y + r)], edge, lw, fill=fill, closed=True, name=name)


def arc(x, y, r, a, b, n=24):
    return [
        (
            x + r * math.sin(math.radians(a + (b - a) * i / n)),
            y - r * math.cos(math.radians(a + (b - a) * i / n)),
        )
        for i in range(n + 1)
    ]


def polar(x, y, r, a):
    return arc(x, y, r, a, a, 1)[0]


def sector(f, x, y, r, R, a, b, col, ink="navy", lw=0.55, name="Sector"):
    f.path(arc(x, y, r, a, b, 12) + arc(x, y, R, b, a, 12), ink, lw, fill=col, closed=True, name=name)


def steps(vals, x, dx, y, dy):
    return [(x + (i + j) * dx, y - v * dy) for i, v in enumerate(vals) for j in (0, 1)]


def guide(f, x, y, X):
    f.line(x, y, X, y, "line", "guide", dash=True)


def shift_chart(f):
    with f.group("F1", "One offset for the entire cycle"):
        label(f, "Find the phase offset", 57, 6, 108, "heading")
        for j, (seq, col, edge) in enumerate([(A, "cyan", "cyanInk"), (B, "gold", "goldInk")]):
            y = 29 + 18 * j
            label(f, "AB"[j], 8, y - 6, 11, "variable", edge)
            for i, v in enumerate(seq):
                x = 21 + i * 12
                f.rect(
                    x - 5.5,
                    y - max(0.65, v * 2.9),
                    11,
                    max(0.65, v * 2.9),
                    col,
                    edge,
                    0.55,
                    name=f"{'AB'[j]}[{i}] = {v}",
                )
            f.line(15, y, 111, y, edge, "axis")
            if j:
                f.rect(15, y - 7.5, 24, 8.2, None, "violetInk", 0.82, name="Two bins to wrap")
        for j in (2, 4):
            x = 21 + j * 12
            f.line(x, 13, x, 48, "violetInk", 0.48, dash=True)
        label(f, "E(k) = ∑_{i} | A[i] − B′[i,k] |", 57, 56, 108, "variable")
        for v in (0, 10, 20):
            y = 107 - v * 1.75
            label(f, v, 8, y, 12, "detail", "muted")
            if v:
                guide(f, 15, y, 111)
        for i, e in enumerate(E):
            x = 21 + 12 * i
            win = i == K
            col = "violetInk" if win else "muted"
            f.rect(
                x - 4.3,
                107 - e * 1.75,
                8.6,
                e * 1.75,
                "violet" if win else "light",
                col,
                1 if win else 0.5,
                name=f"E({i}) = {e}",
            )
            if win:
                label(f, e, x, 107 - e * 1.75 - 4.9, 11, "label", col)
            label(f, i, x, 114, 10, "detail", col, bold=win)
        f.line(15, 107, 111, 107, "navy", "axis")
        label(f, "k", 8, 114, 10, "variable")
        label(f, "k^{*} = arg min_{k} E(k) = 2", 60, 127, 104, "label", "violetInk", italic=True)


def wheel(f):
    x, y = 172, 70
    # Each spoke pairs two indices. Index zero is at the top, increasing clockwise.
    with f.group("F2", "Rotate the outer clock two positions"):
        label(f, "Shift B left by 2 bins", x, 6, 110, "heading")
        for i in range(8):
            a = i * 45
            j = (i + K) % 8
            with f.group(str(i), "A and B indices"):
                sector(f, x, y, 17, 31, a - 22.5, a + 22.5, "cyan", name=f"A index {i}")
                sector(
                    f,
                    x,
                    y,
                    31,
                    46,
                    a - 22.5,
                    a + 22.5,
                    "gold" if j > 1 else "goldPale",
                    name=f"B index {j}",
                )
                for v, r in ((i, 24), (j, 38.5)):
                    X, yy = polar(x, y, r, a)
                    label(f, v, X, yy, 11, "label", "violetInk" if j < 2 else "ink")
        sector(f, x, y, 31, 46, 247.5, 337.5, None, "violetInk", 1.1, "Wrapped bins")
        f.arrow(arc(x, y, 51, 0, -90, 14), "violetInk", 1.35, head=3.8, name="Move B counterclockwise")
        label(f, "k^{*}", 133, 26, 13, "loss", "violetInk")
        label(f, "i in A", x, y + 5.5, 27, "variable", "cyanInk")
        label(f, "j in B", x, y - 5.5, 27, "variable", "goldInk")
        f.arrow([(220, 70), (228, 70)], "ink", 1, head=3)
        label(f, "j = (i + 2) mod 8", x, 127, 103, "variable", "violetInk")


def gate(f):
    x = 260
    dx = 23.9
    bottom = 82
    dy = 8.4
    with f.group("F3", "Compare with the local tolerance band"):
        label(f, "Fuse only agreeing pairs", 338, 6, 213, "heading")
        f.rect(235, 15, 11, 7, "cyanPale", "cyanInk", 0.4)
        f.line(235, 18.5, 246, 18.5, "cyanInk", 1.2)
        label(f, "A ± δ", 260, 18, 27, "label", "cyanInk")
        label(f, "δ = 1", 289, 18, 25, "variable", "ink")
        diamond(f, 315, 18)
        label(f, "B′[i] = B[j]", 341, 18, 45, "variable", "goldInk")
        label(f, "d = | A − B′ |", 414, 18, 62, "variable")
        for v in (0, 2, 4, 6):
            label(f, v, 239, bottom - dy * v, 11, "detail", "muted")
            guide(f, x - dx / 2, bottom - dy * v, x + 7.5 * dx)
        start = x - dx / 2
        # Bands are defined by A. The aligned observations use the same horizontal grid.
        upper = steps([a + 1 for a in A], start, dx, bottom, dy)
        lower = steps([a - 1 for a in A], start, dx, bottom, dy)
        f.path(
            upper + lower[::-1], "cyanInk", 0.5, closed=True, fill="cyanPale", name="±1 around sensor A"
        )
        f.path(steps(A, start, dx, bottom, dy), "cyanInk", 1.08, name="Sensor A")
        for i, (a, b, d) in enumerate(zip(A, C, D)):
            X = x + i * dx
            Z = bottom - b * dy
            if d > 1:
                f.line(X, Z, X, bottom - a * dy, "red", 1.35)
                f.dot(X, bottom - a * dy, 2.25, "cyan", "red", 0.8)
            diamond(f, X, Z, 2.85, "gold", "red" if d > 1 else "goldInk", 0.95)
            if d:
                col = "mintInk" if d <= 1 else "red"
                if d == 1:
                    f.rect(X - 10.8, Z - 10.55, 21.6, 7.25, "paper", None)
                label(f, "d = " + str(d), X, Z - 6.5 if d == 1 else Z - 7, 24, "detail", col)
            label(f, i, X, 96, 11, "detail", "muted", bold=bool(d))
        label(f, "i", 239, 96, 12, "variable")
    with f.group("F4", "Mean, or withhold and retain the pair"):
        label(f, "Fused", 235, 108, 24, "detail")
        for i, val in enumerate(FUSED):
            X = x + i * dx
            col = "red" if val == "NA" else "mintInk"
            f.rect(
                X - dx / 2,
                102,
                dx,
                13,
                "redPale" if val == "NA" else "mintPale",
                col,
                0.95 if D[i] else 0.4,
                name="Output " + str(i),
            )
            label(f, val, X, 108.5, 19, "label", col, bold=True)
        label(f, "d ≤ δ", 254, 126.5, 26, "variable", "mintInk")
        f.arrow([(269, 126.5), (278, 126.5)], "mintInk", 0.85)
        label(f, "Mean", 296, 126.5, 32, "label", "mintInk")
        label(f, "d > δ", 329, 126.5, 25, "variable", "red")
        f.arrow([(343, 126.5), (354, 126.5)], "red", 0.85)
        label(f, "Keep raw pair", 385, 126.5, 60, "label", "red")
        for i, v in enumerate((0, 4)):
            f.cell(v, 415 + 13 * i, 120, 13, 12, ["cyan", "gold"][i])


def framework():
    f = Figure(450, 135)
    shift_chart(f)
    wheel(f)
    gate(f)
    return f


def plot_pair(f, q):
    bseq = B if q == 0 else C
    y = 66 + 92 * q
    h = 7.55
    x0 = 26
    w = 24.95
    with f.group(
        "I1" if q == 0 else "I2", "Unaligned readings" if q == 0 else "Shifted and screened readings"
    ):
        label(
            f,
            "(a) Averaging misaligned peaks" if not q else "(b) Shift B left by 2, then screen pairs",
            108,
            y - 47.8,
            210,
            "heading",
        )
        for v in (0, 2.5, 5):
            label(f, v, 8, y - h * v, 14, "detail", "muted")
            guide(f, x0 - w / 2, y - h * v, x0 + 7.5 * w)
        for i, (a, b) in enumerate(zip(A, bseq)):
            X = x0 + w * i
            m = (a + b) / 2
            with f.group(str(i), "Phase " + str(i)):
                for j, (v, col, ed) in enumerate(((a, "cyan", "cyanInk"), (b, "gold", "goldInk"))):
                    left = X - 9 + j * 9
                    height = max(0.6, v * h)
                    f.rect(left, y - height, 9, height, col, ed, 0.5, name=f"{'AB'[j]} = {v}")
                if q and i == 5:
                    f.line(X - 5, y - 2, X - 5, y - h * b, "red", 0.88)
                    for dv in (2, h * b):
                        f.line(X - 7, y - dv, X - 3, y - dv, "red", 0.83)
                    f.rect(X - 15.3, y - 41.5, 34, 8.6, "redPale", "red", 0.65, name="Missing output")
                    label(f, "Out = NA", X + 1.7, y - 37.45, 33, "detail", "red")
                else:
                    hi = i == 2 or (i == 4 and not q)
                    color = ("mintInk" if q else "red") if hi else "ink"
                    f.line(
                        X - 10.4,
                        y - h * m,
                        X + 10.4,
                        y - h * m,
                        color,
                        1.55 if hi else 1.04,
                        name="Mean " + str(m),
                    )
                    if hi:
                        label(
                            f,
                            "5" if q else "2.5",
                            X + (-5 if q else (6.6 if i == 2 else -6.6)),
                            y - h * m + (5.5 if q else -5.7),
                            12,
                            "label",
                            color,
                        )
                label(f, i, X, y + 7.2, 10, "detail", "muted", bold=False)
        label(f, "Bin", 8.4, y + 7.2, 16, "detail")
        if q:
            label(f, "4 > δ", x0 + 5 * w - 18, y - 12.5, 21, "detail", "red")


def weave(f):
    x0 = 26
    w = 24.95
    with f.group("I3", "Rotate the signal by two bins"):
        label(f, "B", 8, 81, 10, "variable", "goldInk")
        label(f, "B′", 8, 100, 10, "variable", "goldInk")
        for j in range(8):
            x = x0 + j * w
            u = x0 + ((j - 2) % 8) * w
            wrap = j < 2
            a = 7.4 if j == 4 else 5.1
            track = [
                (x + (u - x) * (3 * t * t - 2 * t * t * t), 82 + 17 * t)
                for t in [q / 22 for q in range(23)]
            ]
            # Draw only the visible ends of paths that leave through the left edge.
            if wrap:
                for offset in [0, 8 * w]:
                    pts = [
                        (x - 2 * w * (3 * t * t - 2 * t * t * t) + offset, 82 + 17 * t)
                        for t in [q / 40 for q in range(41)]
                    ]
                    pts = [(xx, yy) for xx, yy in pts if 12.8 <= xx <= 213.5]
                    f.path(pts, "violetInk", 1, dash=True, name="Wrap across boundary")
            else:
                f.path(
                    [(p - a, q) for p, q in track] + [(p + a, q) for p, q in track[::-1]],
                    "goldInk" if j == 4 else "muted",
                    0.88 if j == 4 else 0.38,
                    fill="gold" if j == 4 else "light",
                    closed=True,
                    name="Shift track",
                )
        for j in range(8):
            x = x0 + j * w
            u = x0 + ((j - 2) % 8) * w
            col = "violetInk" if j < 2 else "goldInk"
            for a, b in [(x, 81), (u, 100)]:
                f.rect(
                    a - 9,
                    b - 2.3,
                    18,
                    4.6,
                    "goldPale" if j < 2 else "gold",
                    col,
                    0.95 if j in [0, 1, 4] else 0.5,
                )


def intro():
    f = Figure(216, 170)
    with f.group("I0", "Shared legend"):
        for j in range(2):
            f.rect(5 + 26 * j, 3.5, 9, 6.3, ["cyan", "gold"][j], "navy", 0.55)
            label(f, "AB"[j], 21 + 26 * j, 6.6, 10, "variable")
        f.line(60, 6.6, 74, 6.6, "ink", 1.2)
        label(f, "Mean", 90, 6.6, 28)
        label(f, "δ = 1", 122, 6.6, 24, "variable", "muted")
        label(f, "NA = no fused value", 177.5, 6.6, 76, "detail", "red")
    plot_pair(f, 0)
    plot_pair(f, 1)
    weave(f)
    return f
