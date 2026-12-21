"""Rebuild the calibration figures. All inputs are synthetic and fully specified."""

import argparse
from math import hypot
from pathlib import Path

import phase_example
from labdraw import Figure

# The first coordinate is a known unit nuisance direction. Pair 2 is the target.
QUERY = (4, 3, 0)
GALLERY = ((4, 0, 3), (-4, 3, 0), (4, -3, 0))
NAMES = ["q", "v_{1}", "v_{2}", "v_{3}"]


def project(v):
    return (0, *v[1:])


def scores(filtered):
    transform = project if filtered else tuple
    q = transform(QUERY)
    result = []
    for v in map(transform, GALLERY):
        result.append(sum(a * b for a, b in zip(q, v)) / (hypot(*q) * hypot(*v)))
    return result


def fmt(x):
    return f"{x:g}".replace("-", "−")


def inputs(f, x, y, w, h):
    step = w / 4
    row = h / 5
    for j, label in enumerate(["", "u", "s_{1}", "s_{2}"]):
        if label:
            f.text(label, x + j * step, y, step, row, "variable", "violetInk" if j == 1 else "ink")
    for i, vec in enumerate((QUERY, *GALLERY)):
        top = y + row * (i + 1)
        f.cell(NAMES[i], x, top, step - 2, row, "cyan" if not i else "gold", role="variable")
        for j, a in enumerate(vec):
            bg = "violetPale" if j == 0 else ("mintPale" if i in (0, 2) else "light")
            f.cell(
                fmt(a),
                x + (j + 1) * step,
                top,
                step,
                row,
                bg,
                role="label" if a else "cell",
                bold=bool(a),
                color="ink" if a else "muted",
            )
    f.rect(x + step, y + row, step, 4 * row, None, "violetInk", "outline", name="Nuisance axis")
    f.rect(x + 2 * step, y + row * 3, 2 * step, row, None, "mintInk", "focus", name="Target residual")


def ranks(f, x, y, w, h, filtered):
    """Signed toy cosine scores. Both plots use the same zero and endpoint positions."""
    vals = scores(filtered)
    best = vals.index(max(vals))
    start, end = x + 19, x + w - 2
    mid, unit = (start + end) / 2, (end - start) / 2
    row = (h - 12) / 3
    for val in [-1, 0, 1]:
        t = mid + val * unit
        f.text(fmt(val), t - 6, y, 12, 11, "detail", "muted")
        f.line(
            t,
            y + 12,
            t,
            y + h,
            "navy" if not val else "muted",
            "axis" if not val else "grid",
            dash=bool(val),
        )
    for j, val in enumerate(vals):
        cy = y + 12 + (j + 0.5) * row
        f.cell(NAMES[j + 1], x, cy - row * 0.34, 14, row * 0.68, "gold", role="variable")
        length = abs(val) * unit
        if length:
            col = "mint" if j == 1 else "violetPale"
            f.rect(min(mid, mid + val * unit), cy - row * 0.29, length, row * 0.58, col, "navy", "grid")
        else:
            f.dot(mid, cy, 1.25)
        if j == best:
            f.rect(
                mid,
                cy - row * 0.29,
                length,
                row * 0.58,
                None,
                "mintInk" if j == 1 else "red",
                "focus",
                name="Top score",
            )
        # Print the value on the unoccupied side, including the zero case.
        f.text(
            fmt(val),
            mid + 3.5 if val <= 0 else mid - 27,
            cy - 6,
            25,
            12,
            "label",
            "ink",
            align="left" if val <= 0 else "right",
        )


def intro(narrow=False):
    f = Figure(216, 279) if narrow else Figure(396, 133)
    headings = ["(a) Toy features", "(b) Raw cosine", "(c) Projected cosine"]
    captions = ["Target pair  (q, v_{2})", "v_{1} ranks first", "v_{2} ranks first"]
    for k in range(3):
        with f.group(f"I{k + 1}", headings[k]):
            if narrow:
                x, y, w, h = 5, k * 93, 206, 93
                if k:
                    f.line(5, y, 211, y, "muted", "grid", dash=True)
            else:
                x, y, w, h = k * 132 + 5, 0, 122, 133
                if k:
                    f.line(x - 5, 4, x - 5, 129, "muted", "grid", dash=True)
            f.text(headings[k], x, y + 1, w, 14, "heading")
            if k == 0:
                inputs(f, x, y + 15, w, h - 34)
            else:
                ranks(f, x, y + 16, w - 2, h - 35, k == 2)
            f.text(captions[k], x, y + h - 16, w, 15, "section", ["ink", "red", "mintInk"][k])
    return f


def plane(f):
    """Oblique projection with both input tips vertically above/below a common foot."""
    f.text("Orthogonal projection", 93, 0, 147, 14, "heading")
    origin, foot = (130, 66), (195, 66)
    high, low = (195, 23), (195, 109)
    f.path(
        [(94, 87), (138, 45), (240, 45), (196, 87)],
        "mintInk",
        fill="mintPale",
        closed=True,
        name="Retained plane",
    )
    for k in range(1, 5):
        f.line(94 + 20.4 * k, 87, 138 + 20.4 * k, 45, "mint", "grid")
        f.line(94 + 8.8 * k, 87 - 8.4 * k, 196 + 8.8 * k, 87 - 8.4 * k, "mint", "grid")
    f.arrow([(130, 102), (130, 23)], "violetInk", name="Unit direction")
    f.text("u", 113, 15, 15, 13, "loss", "violetInk")
    f.line(*high, *low, "muted", "axis", dash=True, name="Both parallel components")
    f.path([(189, 66), (189, 60), (195, 60)], "ink", "axis", name="Right angle")
    for tip, label, color in [(high, "q", "cyanInk"), (low, "v_{2}", "goldInk")]:
        f.arrow([origin, tip], color, "focus", head=4, name=label)
        f.text(label, tip[0] + 1, tip[1] - 7, 16, 14, "loss", color)
    f.arrow([origin, foot], "mintInk", "focus", head=4, name="Common residual")
    f.dot(*origin, 1.5)
    f.dot(*foot, 2.3, "mintInk", "paper", "grid")
    f.text("Pq = Pv_{2}", 146, 68, 47, 14, "variable", "mintInk")
    f.text("P = I − uu^{T}", 126, 116, 81, 15, "loss", "violetInk")


def framework():
    f = Figure(396, 133)
    with f.group("F1", "Input features"):
        f.text("Feature vectors", 2, 0, 79, 14, "heading")
        for k, (name, vec, color) in enumerate([("q", QUERY, "cyan"), ("v_{2}", GALLERY[1], "gold")]):
            y = 17 + k * 83
            f.text(name, 1, y, 15, 16, "loss", "cyanInk" if not k else "goldInk")
            f.strip(17, y, 60, 16, [color] * 3, list(map(fmt, vec)), role="label")
            f.arrow(
                [(78, y + 8), (100, y + 8), (100, 39 if not k else 93), (121, 39 if not k else 93)],
                "cyanInk" if not k else "goldInk",
            )
        f.text("Nuisance axis", 2, 40, 76, 14, "label", "violetInk")
        f.text("u", 1, 57, 15, 16, "loss", "violetInk")
        f.strip(17, 57, 60, 16, ["violet", "light", "light"], ["1", "0", "0"], role="label")
        f.arrow([(78, 65), (110, 65)], "violetInk")
        f.text("Unit norm", 14, 75, 66, 13, "detail", "muted", bold=False)
    with f.group("F2", "Remove the nuisance component"):
        plane(f)
    with f.group("F3", "Compare projected vectors"):
        f.arrow([(224, 66), (251, 66)], "ink", name="Project the full gallery")
        f.text("Projected features", 250, 0, 90, 14, "heading")
        f.text("Cosine", 348, 0, 45, 14, "heading")
        for k, vec in enumerate((QUERY, *GALLERY)):
            y = [19, 49, 71, 93][k]
            f.text("P" + NAMES[k], 251, y, 23, 17, "variable")
            f.strip(
                275,
                y,
                60,
                17,
                ["cyan" if k == 0 else "gold"] * 3,
                list(map(fmt, project(vec))),
                role="label",
            )
            if k == 0:
                f.arrow([(336, y + 8.5), (371, y + 8.5), (371, 46)], "cyanInk")
                continue
            f.arrow([(336, y + 8.5), (354, y + 8.5)], "goldInk")
            f.cell(
                fmt(scores(True)[k - 1]),
                356,
                y,
                31,
                17,
                "mint" if k == 2 else "light",
                role="section" if k == 2 else "cell",
                bold=k == 2,
                edge="mintInk" if k == 2 else "navy",
            )
        f.rect(249, 69.6, 142, 20, None, "mintInk", "focus", name="Winning pair")
        f.text("Nearest match  v_{2}", 252, 115, 140, 15, "section", "mintInk")
    return f


def bilevel():
    """Synthetic inner objective (θ−1+α)² and outer objective (θ*(α)−0.6)²."""
    f = Figure(274, 144)
    start, span = 98, 165
    a0, a1 = 0.8, 0.45

    def x(a):
        return start + span * a

    def y(a):
        return 12 + 42 * a  # Parameter axis points up. Optimum is θ*(α)=1−α.

    def outer(a):
        return 115 - 112 * (a - 0.4) ** 2

    with f.group("F1", "One complementary weight"):
        f.text("Loss weights", 1, 0, 77, 15, "heading")
        for i, (weight, color) in enumerate([(a0, "goldInk"), (a1, "feedback")]):
            y0 = 31 + i * 66
            f.text(["α_{t}", "α_{t+1}"][i], 1, y0 - 14, 25, 13, "variable", color)
            f.split(4, y0, 69, 13, weight, fills=("mint", "violetPale"))
            f.line(4 + 69 * weight, y0 - 2, 4 + 69 * weight, y0 + 15, color, "focus", dash=bool(i))
        f.line(4 + 69 * a0, 48, 4 + 69 * a0, 65, "goldInk", "guide", dash=True)
        f.line(4 + 69 * a1, 65, 4 + 69 * a1, 93, "feedback", "guide", dash=True)
        f.arrow([(4 + 69 * a0, 65), (4 + 69 * a1, 65)], "feedback")
        f.arrow([(74, 37), (93, 37)])
        f.text("α", 2, 112, 35, 13, "variable", "mintInk")
        f.text("1−α", 37, 112, 36, 13, "variable", "violetInk")
    with f.group("F2", "Fixed-weight descent"):
        # Clip diagonal level bands to the unit square by walking both long edges.
        colors = [
            "violetPale",
            "cyanPale",
            "mintPale",
            "mint",
            "mint",
            "mintPale",
            "cyanPale",
            "violetPale",
        ]
        for i, fill in enumerate(colors):
            lo, hi = (i - 4) / 4, (i - 3) / 4

            def contour(s):
                return [(x(max(0, -s)), y(max(0, s))), (x(min(1, 1 - s)), y(min(1, 1 + s)))]

            f.path(contour(lo) + contour(hi)[::-1], None, fill=fill, closed=True)
        f.rect(start, 12, span, 42, None, "navy", "axis")
        f.text("Inner", 90, 0, 38, 11, "section")
        f.text("θ", 85, 10, 12, 12, "loss")
        f.text("θ^{*}(α) = 1 − α", 131, 0, 83, 11, "variable", "mintInk")
        f.line(x(0), y(0), x(1), y(1), "mintInk", "flow")
        for a, col, dashed in [(a0, "goldInk", False), (a1, "feedback", True)]:
            f.line(x(a), 12, x(a), 54, col, "focus", dash=dashed)
        for t in [14, 25, 36]:
            f.dot(x(a0), t, 1.6, "ink")
            f.arrow([(x(a0), t), (x(a0), t + 8)], head=2.5)
        f.text("θ", x(a0) + 2, 13, 13, 11, "variable")
    with f.group("F3", "Evaluate the conditional optimum"):
        f.text("Outer", 96, 57, 39, 13, "section")
        f.text("L(θ^{*}(α))", 97, 72, 43, 13, "variable", "violetInk")
        curve = [(x(i / 80), outer(i / 80)) for i in range(81)]
        f.path([(x(0), 121), *curve, (x(1), 121)], None, fill="violetPale", closed=True)
        f.path(curve, "violetInk", "focus")
        f.arrow([(x(0), 121), (x(0), 73)], "navy", "axis")
        f.arrow([(x(0), 121), (268, 121)], "navy", "axis")
        f.text("α", 260, 123, 13, 11, "loss")
        f.arrow([(x(a0), y(a0) + 3), (x(a0), outer(a0) - 3)])
        f.line(x(a1), y(a1), x(a1), outer(a1), "feedback", "axis", dash=True)
        for a, tag, col, fill in [(a0, "α_{t}", "goldInk", "ink"), (a1, "α_{t+1}", "feedback", "paper")]:
            f.line(x(a), outer(a), x(a), 121, col, "axis", dash=True)
            f.dot(x(a), y(a), 2.3, fill, col, "flow")
            f.dot(x(a), outer(a), 2.3, fill, col, "flow")
            f.text(tag, x(a) - 14, 122, 28, 12, "variable", col)
        f.arrow(
            [(x(0.77), outer(0.77) - 6), (x(0.62), outer(0.62) - 7), (x(a1) + 3, outer(a1) - 6)],
            "feedback",
        )
        f.text("−dL/dα", x(a1) + 5, 80, 44, 13, "variable", "feedback")
    with f.group("F4", "Feedback"):
        f.arrow(
            [(x(a1), 135), (x(a1), 140), (83, 140), (83, 104), (74, 104)],
            "feedback",
            dash=True,
            name="Next weight",
        )
    return f


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path, help="New or empty working folder")
    args = cli.parse_args()
    items = {
        "intro": intro,
        "framework": framework,
        "intro-column": lambda: intro(True),
        "bilevel": bilevel,
        "phase-intro": phase_example.intro,
        "phase-framework": phase_example.framework,
    }
    if any((args.out / (key + ".pptx")).exists() for key in items):
        cli.error("An example file already exists. Choose another output directory.")
    for key, draw in items.items():
        draw().save(args.out / (key + ".pptx"))


if __name__ == "__main__":
    main()
