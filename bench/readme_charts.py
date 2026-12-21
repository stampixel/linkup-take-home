"""The README's charts, as SVG files GitHub can show. Written by `python -m bench.charts`, from the same data as the page.

Each chart has a light and a dark version. Every bar carries its value, so the images need no axis labels.
"""

from __future__ import annotations

import pathlib
from html import escape

LIGHT = {"ink": "#191919", "ink2": "#59636e", "axis": "#c2c2c2", "linkup": "#257de0", "exa": "#f47230", "v1": "#84b9f3"}
DARK = {"ink": "#efefef", "ink2": "#9198a1", "axis": "#474747", "linkup": "#338ced", "exa": "#e76624", "v1": "#1757ac"}
EFFORTS = ("Low", "Medium", "High")
W = 800


def pct(v: float) -> str:
    return "99.5%" if 0.995 <= v < 1 else f"{100 * v:.0f}%"


def two(v: float) -> str:
    return f"{v:.2f}"


def usd(v: float) -> str:
    return f"${v:.3f}" if v < 0.1 else f"${v:.2f}"


def sec(v: float) -> str:
    return f"{v:.0f} s"


class Chart:
    def __init__(self, height: int, colors: dict, title: str) -> None:
        self.h, self.c, self.title, self.out = height, colors, title, []

    def text(self, x, y, s, *, bold=False, muted=False, anchor="start", size=14) -> None:
        self.out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{self.c["ink2" if muted else "ink"]}"'
                        f'{" font-weight=\"600\"" if bold else ""}>{escape(s)}</text>')

    def line(self, x1, y1, x2, y2) -> None:
        self.out.append(f'<path d="M{x1:.1f},{y1:.1f}L{x2:.1f},{y2:.1f}" stroke="{self.c["axis"]}" fill="none"/>')

    def legend(self, ours="Linkup Agent (ours)", exa="Exa Agent") -> None:
        x = 0
        for key, name in (("linkup", ours), ("exa", exa)):
            self.out.append(f'<rect x="{x}" y="3" width="12" height="12" rx="3" fill="{self.c[key]}"/>')
            self.text(x + 19, 14, name)
            x += 19 + 7.6 * len(name) + 24

    def columns(self, x, y, w, title, ours, exa, top, fmt, height=150) -> None:
        self.text(x, y, title, bold=True, size=15)
        base, band = y + 34 + height, w / 3
        for i, effort in enumerate(EFFORTS):
            cx = x + band * (i + 0.5)
            for key, v, left in (("linkup", ours[i], cx - 27), ("exa", exa[i], cx + 1)):
                h = max(height * v / top, 1)
                r = min(4, h)
                self.out.append(f'<path d="M{left:.1f},{base}V{base - h + r:.1f}q0,-{r} {r},-{r}h{26 - 2 * r}q{r},0 {r},{r}V{base}Z" fill="{self.c[key]}"/>')
                ours_side = key == "linkup"
                self.text(left + (24 if ours_side else 2), base - h - 6, fmt(v), bold=True, anchor="end" if ours_side else "start")
            self.text(cx, base + 20, effort, muted=True, anchor="middle")
        self.line(x, base, x + w, base)

    def triples(self, x, y, w, title, rows, height=150) -> None:
        """Three columns per effort level: version 1, version 2, Exa Agent."""
        self.text(x, y, title, bold=True, size=15)
        base, band = y + 34 + height, w / len(rows)
        for i, (name, values) in enumerate(rows):
            cx = x + band * (i + 0.5)
            for j, key in enumerate(("v1", "linkup", "exa")):
                left, h = cx - 58 + j * 40, height * values[j]
                self.out.append(f'<path d="M{left:.1f},{base}V{base - h + 4:.1f}q0,-4 4,-4h28q4,0 4,4V{base}Z" fill="{self.c[key]}"/>')
                self.text(left + 18, base - h - 6, two(values[j]), bold=True, anchor="middle")
            self.text(cx, base + 20, name, muted=True, anchor="middle")
        self.line(x, base, x + w, base)

    def bars(self, x, y, w, title, names, series, fmt, label=150, top=1.0) -> None:
        if title:
            self.text(x, y, title, bold=True, size=15)
        thick, row = (14, 42) if len(series) == 2 else (18, 32)
        y0, room = y + 14, w - label - 52
        for i, name in enumerate(names):
            mid = y0 + row * (i + 0.5)
            parts = name.split("\n")
            for k, part in enumerate(parts):
                self.text(x + label - 10, mid + 5 + (k - (len(parts) - 1) / 2) * 16, part, anchor="end")
            for j, (key, values) in enumerate(series):
                top_y = mid + (1 if j else -thick - 1) if len(series) == 2 else mid - thick / 2
                b = max(room * values[i] / top, 1)
                r = min(4, b)
                self.out.append(f'<path d="M{x + label},{top_y}h{b - r:.1f}q{r},0 {r},{r}v{thick - 2 * r}q0,{r} -{r},{r}H{x + label}Z" fill="{self.c[key]}"/>')
                self.text(x + label + b + 7, top_y + thick / 2 + 5, fmt(values[i]), bold=True)
        self.line(x + label, y0, x + label, y0 + row * len(names))

    def svg(self) -> str:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {self.h}" width="{W}" height="{self.h}" role="img" '
                f'font-family="system-ui, -apple-system, \'Segoe UI\', Helvetica, Arial, sans-serif"><title>{escape(self.title)}</title>' + "".join(self.out) + "</svg>\n")


def charts(data: dict, colors: dict) -> dict[str, str]:
    k = data["keys"]["frozen"]
    ours, exa = k["linkup"], k["exa"]

    score = Chart(256, colors, "Score and cost per task, by effort")
    score.legend()
    score.columns(0, 46, 380, "Score (1.00 is perfect)", ours["score"], exa["score"], 1.0, two)
    score.columns(420, 46, 380, "Cost per task", data["cost"]["linkup"], data["cost"]["exa"], 0.5, usd)

    names = [g.replace("French and German registers", "French and German\nregisters") for g in data["groups"]]
    types = Chart(330, colors, "Score by type of task")
    types.legend()
    for x, effort in ((0, "low"), (420, "medium")):
        types.bars(x, 46, 380, f"{effort.capitalize()} effort", names, [("linkup", ours["groups"][effort]), ("exa", exa["groups"][effort])], two, label=148)

    index = data["index"]
    share = {e: [a / b for a, b in index[e]] for e in ("linkup", "exa")}
    search = Chart(250, colors, "How often each search API's top 10 results held the answer")
    search.legend("Linkup search", "Exa search")
    search.bars(0, 18, 800, "", index["rows"], [("linkup", share["linkup"]), ("exa", share["exa"])], pct, label=230)

    causes = ("retrieval", "reading", "reasoning")
    lost = Chart(148, colors, "Why our agent lost points to Exa Agent")
    for x, effort in ((0, "low"), (420, "medium")):
        lost.bars(x, 20, 380, f"{effort.capitalize()} effort", ["Search never found it", "A page had it, we missed it", "We had it, didn't use it"],
                  [("linkup", [data["loss"][effort].get(c, 0.0) for c in causes])], pct, label=196)

    v2 = Chart(256, colors, "Version 1, version 2 and Exa Agent")
    x = 0
    for key, name in (("v1", "Our version 1"), ("linkup", "Our version 2"), ("exa", "Exa Agent")):
        v2.out.append(f'<rect x="{x}" y="3" width="12" height="12" rx="3" fill="{colors[key]}"/>')
        v2.text(x + 19, 14, name)
        x += 19 + 7.6 * len(name) + 24
    for left, test, title in ((0, "same_48_original_key", "The same 48 tasks"), (420, "new_12", "12 new tasks")):
        v2.triples(left, 46, 380, title, [(e.capitalize(), [data["v2"][test][e][s]["score"] for s in ("v1", "v2", "exa")]) for e in ("low", "medium")])

    trust = Chart(256, colors, "Citations that hold up, and time per task")
    trust.legend()
    trust.columns(0, 46, 380, "Cited page states the answer", ours["cited"], exa["cited"], 1.0, pct)
    trust.columns(420, 46, 380, "Time per task (median)", data["seconds"]["linkup"], data["seconds"]["exa"], 50, sec)
    return {"score-and-cost": score.svg(), "task-types": types.svg(), "search": search.svg(), "why-we-lost": lost.svg(), "citations-and-time": trust.svg(), "version-2": v2.svg()}


def write(data: dict, folder: pathlib.Path) -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    names = []
    for mode, colors in (("light", LIGHT), ("dark", DARK)):
        for name, svg in charts(data, colors).items():
            (folder / f"{name}-{mode}.svg").write_text(svg)
            names.append(f"{name}-{mode}.svg")
    return names
