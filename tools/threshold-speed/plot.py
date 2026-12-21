"""Charts of matching speed against the Jaccard threshold, for QuickUMLS and Mantis Extractor.

Reads a CSV with one row per (series, threshold): the per-document time of each engine and
which statistic it is (mean or median). Writes two SVG files, using only the standard library:

- speedup.svg: QuickUMLS time divided by Mantis Extractor time, against the threshold;
- times.svg: each engine's time per document (log scale), against the threshold.

Optional columns ci_low and ci_high (the speedup's interval) are drawn as whiskers on
speedup.svg. With --length, a second CSV (columns threshold, bucket, bucket_index, speedup,
documents) gives length.svg: the speedup against document length bucket, one line per threshold.

Color identifies the series (the corpus and harness) in both charts; in times.svg a solid line
is Mantis Extractor and a dashed line is QuickUMLS. Only aggregate numbers are read or drawn.

    python tools/threshold-speed/plot.py tools/threshold-speed/existing.csv \
        --out tools/threshold-speed/results --title "Existing measurements"
    python tools/threshold-speed/plot.py results/x2/speedup.csv --length results/x2/length.csv \
        --out results/x2 --title "X2"
"""

from __future__ import annotations

import argparse
import csv
import itertools
import math
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

# The reference palette's first three categorical slots (light, dark); they pass the
# all-pairs checks in both modes. More series than this need small multiples instead.
COLORS = [("#257de0", "#338ced"), ("#f47230", "#e76624"), ("#00b894", "#00a888")]
WIDTH, HEIGHT = 760, 440
LEFT, RIGHT, TOP, BOTTOM = 64, 230, 64, 56
TIMES = "\u00d7"  # the multiplication sign
MIN_LINE_POINTS = 2
SMALL_SPEEDUP = 16  # up to this, y ticks every 2; above, every 5


@dataclass
class Point:
    threshold: float
    quickumls_ms: float
    mantis_ms: float
    statistic: str
    ci_low: float | None = None
    ci_high: float | None = None

    @property
    def speedup(self) -> float:
        return self.quickumls_ms / self.mantis_ms


def optional(row: dict[str, str], name: str) -> float | None:
    value = row.get(name)
    return float(value) if value else None


def read(path: Path) -> dict[str, list[Point]]:
    """Series name to its points, in file order of first appearance, sorted by threshold."""
    series: dict[str, list[Point]] = {}
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            point = Point(
                float(row["threshold"]),
                float(row["quickumls_ms"]),
                float(row["mantis_ms"]),
                row["statistic"],
                optional(row, "ci_low"),
                optional(row, "ci_high"),
            )
            series.setdefault(row["series"], []).append(point)
    if len(series) > len(COLORS):
        raise SystemExit(f"at most {len(COLORS)} series per chart; split the CSV")
    for points in series.values():
        points.sort(key=lambda p: p.threshold)
    return series


def style() -> str:
    light = "".join(f".s{i}{{stroke:{c[0]};fill:{c[0]}}}" for i, c in enumerate(COLORS))
    dark = "".join(f".s{i}{{stroke:{c[1]};fill:{c[1]}}}" for i, c in enumerate(COLORS))
    return (
        "<style>"
        "svg{font-family:system-ui,-apple-system,'Segoe UI',sans-serif}"
        ".bg{fill:#ffffff}.t1{fill:#191919}.t2{fill:#666666}.grid{stroke:#e6e6e6}"
        ".axis{stroke:#bdbdbd}.ring{stroke:#ffffff}.title{font-weight:600}"
        f"{light}"
        "line.s0,line.s1,line.s2,path.s0,path.s1,path.s2{fill:none}"
        "@media (prefers-color-scheme: dark){"
        ".bg{fill:#191919}.t1{fill:#efefef}.t2{fill:#9c9c9c}.grid{stroke:#2e2e2e}"
        ".axis{stroke:#555555}.ring{stroke:#191919}"
        f"{dark}"
        "line.s0,line.s1,line.s2,path.s0,path.s1,path.s2{fill:none}}"
        "</style>"
    )


class Chart:
    """One SVG chart: a threshold x axis and a linear or log y axis."""

    def __init__(self, x_range: tuple[float, float], y_range: tuple[float, float], log: bool):
        self.x0, self.x1 = x_range
        self.y0, self.y1 = y_range
        self.log = log
        self.parts: list[str] = []

    def x(self, value: float) -> float:
        return LEFT + (value - self.x0) / (self.x1 - self.x0) * (WIDTH - LEFT - RIGHT)

    def y(self, value: float) -> float:
        if self.log:
            frac = (math.log10(value) - math.log10(self.y0)) / (
                math.log10(self.y1) - math.log10(self.y0)
            )
        else:
            frac = (value - self.y0) / (self.y1 - self.y0)
        return HEIGHT - BOTTOM - frac * (HEIGHT - TOP - BOTTOM)

    def text(
        self,
        at: tuple[float, float],
        s: str,
        *,
        cls: str = "t2",
        anchor: str = "start",
        size: int = 12,
    ) -> None:
        """Text at (x, y); class "title" is drawn bold in the primary text color."""
        x, y = at
        self.parts.append(
            f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" font-size="{size}" '
            f'text-anchor="{anchor}">{escape(s)}</text>'
        )

    def frame(  # noqa: PLR0913 - one chart frame, every part named
        self,
        title: str,
        subtitle: str,
        y_label: str,
        y_ticks: list[float],
        tick_format: str,
        *,
        x_ticks: list[tuple[float, str]] | None = None,
        x_label: str = "Jaccard threshold",
    ) -> None:
        self.text((LEFT, 26), title, cls="t1 title", size=16)
        self.text((LEFT, 46), subtitle, cls="t2", size=12)
        right = WIDTH - RIGHT
        for tick in y_ticks:
            y = self.y(tick)
            self.parts.append(
                f'<line x1="{LEFT}" x2="{right}" y1="{y:.1f}" y2="{y:.1f}" '
                'class="grid" stroke-width="1"/>'
            )
            self.text((LEFT - 8, y + 4), tick_format.format(tick), anchor="end", size=11)
        base = HEIGHT - BOTTOM
        self.parts.append(
            f'<line x1="{LEFT}" x2="{right}" y1="{base}" y2="{base}" '
            'class="axis" stroke-width="1"/>'
        )
        if x_ticks is None:
            x_ticks = []
            step = 0.05
            tick = math.ceil(self.x0 / step - 1e-9) * step
            while tick <= self.x1 + 1e-9:
                x_ticks.append((tick, f"{tick:.2f}"))
                tick += step
        for tick, name in x_ticks:
            x = self.x(tick)
            self.parts.append(
                f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{base}" y2="{base + 4}" '
                'class="axis" stroke-width="1"/>'
            )
            self.text((x, base + 18), name, anchor="middle", size=11)
        self.text(((LEFT + right) / 2, HEIGHT - 12), x_label, anchor="middle")
        self.parts.append(
            f'<text transform="translate(18 {(TOP + base) / 2:.0f}) rotate(-90)" class="t2" '
            f'font-size="12" text-anchor="middle">{escape(y_label)}</text>'
        )

    def line(self, cls: str, points: list[tuple[float, float]], dashed: bool = False) -> None:
        if len(points) < MIN_LINE_POINTS:
            return
        d = " ".join(
            f"{'M' if i == 0 else 'L'}{self.x(t):.1f},{self.y(v):.1f}"
            for i, (t, v) in enumerate(points)
        )
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        self.parts.append(
            f'<path d="{d}" class="{cls}" stroke-width="2" stroke-linejoin="round"{dash}/>'
        )

    def whisker(self, cls: str, t: float, low: float, high: float) -> None:
        """A vertical interval from low to high at t, with short caps."""
        x, y0, y1 = self.x(t), self.y(low), self.y(high)
        self.parts.append(
            f'<path d="M{x:.1f},{y0:.1f} L{x:.1f},{y1:.1f} M{x - 4:.1f},{y0:.1f} '
            f'L{x + 4:.1f},{y0:.1f} M{x - 4:.1f},{y1:.1f} L{x + 4:.1f},{y1:.1f}" '
            f'class="{cls}" stroke-width="1.5"/>'
        )

    def marker(self, cls: str, t: float, v: float, tooltip: str, hollow: bool = False) -> None:
        fill = ' fill-opacity="0"' if hollow else ""
        self.parts.append(
            f'<circle cx="{self.x(t):.1f}" cy="{self.y(v):.1f}" r="4.5" class="{cls}" '
            f'stroke-width="2"{fill}><title>{escape(tooltip)}</title></circle>'
            f'<circle cx="{self.x(t):.1f}" cy="{self.y(v):.1f}" r="6.5" class="ring" '
            'fill="none" stroke-width="2"/>'
        )

    def svg(self, label: str) -> str:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{escape(label)}">'
            f'{style()}<rect class="bg" width="{WIDTH}" height="{HEIGHT}"/>'
            + "".join(self.parts)
            + "</svg>\n"
        )


def spread(ys: list[float], gap: float = 15.0) -> list[float]:
    """Move end-label positions apart so no two are closer than gap pixels."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    out = list(ys)
    for a, b in itertools.pairwise(order):
        if out[b] - out[a] < gap:
            out[b] = out[a] + gap
    return out


def x_range(series: dict[str, list[Point]]) -> tuple[float, float]:
    thresholds = [p.threshold for points in series.values() for p in points]
    return min(thresholds) - 0.03, max(thresholds) + 0.03


def speedup_chart(series: dict[str, list[Point]], title: str) -> str:
    top = max(
        p.ci_high if p.ci_high is not None else p.speedup
        for points in series.values()
        for p in points
    )
    step = 2 if top <= SMALL_SPEEDUP else 5
    y_top = step * math.ceil(top * 1.1 / step)
    chart = Chart(x_range(series), (0, y_top), log=False)
    intervals = any(p.ci_low is not None for points in series.values() for p in points)
    chart.frame(
        f"{title}: QuickUMLS time ÷ Mantis Extractor time",
        "Higher is a larger Mantis Extractor advantage. One core."
        + (" Whiskers: 95% bootstrap interval." if intervals else ""),
        f"Speedup ({TIMES})",
        [float(v) for v in range(0, int(y_top) + 1, step)],
        "{:g}" + TIMES,
    )
    ends: list[tuple[int, str, float]] = []
    for i, (name, points) in enumerate(series.items()):
        cls = f"s{i}"
        chart.line(cls, [(p.threshold, p.speedup) for p in points])
        for p in points:
            if p.ci_low is not None and p.ci_high is not None:
                chart.whisker(cls, p.threshold, p.ci_low, p.ci_high)
        for p in points:
            interval = (
                f", 95% {p.ci_low:.2f}-{p.ci_high:.2f}{TIMES}"
                if p.ci_low is not None and p.ci_high is not None
                else ""
            )
            chart.marker(
                cls,
                p.threshold,
                p.speedup,
                f"{name}, {p.threshold:g}: {p.speedup:.2f}{TIMES} ({p.statistic}){interval}",
            )
        last = points[-1]
        ends.append((i, f"{name} {last.speedup:.1f}{TIMES}", chart.y(last.speedup)))
    for (i, label, _), y in zip(ends, spread([e[2] for e in ends]), strict=True):
        x = WIDTH - RIGHT + 16
        chart.parts.append(
            f'<rect x="{x:.1f}" y="{y - 5:.1f}" width="10" height="10" rx="2" class="s{i}"/>'
        )
        chart.text((x + 14, y + 4), label, cls="t1", size=11)
    return chart.svg(f"{title}: speedup against Jaccard threshold")


def times_chart(series: dict[str, list[Point]], title: str) -> str:
    values = [
        v for points in series.values() for p in points for v in (p.quickumls_ms, p.mantis_ms)
    ]
    lo = 10 ** math.floor(math.log10(min(values)))
    hi = 10 ** math.ceil(math.log10(max(values)))
    chart = Chart(x_range(series), (lo, hi), log=True)
    ticks = [
        m * 10**e
        for e in range(int(math.log10(lo)), int(math.log10(hi)) + 1)
        for m in (1, 2, 5)
        if lo <= m * 10**e <= hi
    ]
    chart.frame(
        f"{title}: time per document",
        "Solid: Mantis Extractor. Dashed: QuickUMLS. Log scale. One core.",
        "Milliseconds per document",
        ticks,
        "{:g}",
    )
    ends: list[tuple[int, str, float]] = []
    for i, (name, points) in enumerate(series.items()):
        cls = f"s{i}"
        for engine, dashed in (("mantis_ms", False), ("quickumls_ms", True)):
            chart.line(cls, [(p.threshold, getattr(p, engine)) for p in points], dashed=dashed)
            label = "QuickUMLS" if dashed else "Mantis Extractor"
            for p in points:
                chart.marker(
                    cls,
                    p.threshold,
                    getattr(p, engine),
                    f"{name}, {label}, {p.threshold:g}: {getattr(p, engine):.1f} ms "
                    f"({p.statistic})",
                    hollow=dashed,
                )
        ends.append((i, name, chart.y(points[-1].mantis_ms)))
    for (i, label, _), y in zip(ends, spread([e[2] for e in ends]), strict=True):
        x = WIDTH - RIGHT + 16
        chart.parts.append(
            f'<rect x="{x:.1f}" y="{y - 5:.1f}" width="10" height="10" rx="2" class="s{i}"/>'
        )
        chart.text((x + 14, y + 4), label, cls="t1", size=11)
    return chart.svg(f"{title}: time per document against Jaccard threshold")


@dataclass
class LengthPoint:
    bucket_index: int
    bucket: str
    speedup: float
    documents: int


def read_length(path: Path) -> dict[str, list[LengthPoint]]:
    """Threshold label ("Jaccard 0.70") to its points, sorted by length bucket."""
    series: dict[str, list[LengthPoint]] = {}
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            name = f"Jaccard {float(row['threshold']):.2f}"
            series.setdefault(name, []).append(
                LengthPoint(
                    int(row["bucket_index"]),
                    row["bucket"],
                    float(row["speedup"]),
                    int(row["documents"]),
                )
            )
    if len(series) > len(COLORS):
        raise SystemExit(f"at most {len(COLORS)} thresholds on the length chart")
    for points in series.values():
        points.sort(key=lambda p: p.bucket_index)
    return series


def length_chart(series: dict[str, list[LengthPoint]], title: str) -> str:
    buckets = {p.bucket_index: p.bucket for points in series.values() for p in points}
    first, last = min(buckets), max(buckets)
    top = max(p.speedup for points in series.values() for p in points)
    step = 2 if top <= SMALL_SPEEDUP else 5
    y_top = step * math.ceil(top * 1.1 / step)
    chart = Chart((first - 0.5, last + 0.5), (0, y_top), log=False)
    chart.frame(
        f"{title}: speedup by document length",
        "QuickUMLS time ÷ Mantis Extractor time, all three cells pooled. One core.",
        f"Speedup ({TIMES})",
        [float(v) for v in range(0, int(y_top) + 1, step)],
        "{:g}" + TIMES,
        x_ticks=[(float(i), buckets[i]) for i in sorted(buckets)],
        x_label="Document length, spaCy tokens",
    )
    ends: list[tuple[int, str, float]] = []
    for i, (name, points) in enumerate(series.items()):
        cls = f"s{i}"
        chart.line(cls, [(p.bucket_index, p.speedup) for p in points])
        for p in points:
            chart.marker(
                cls,
                p.bucket_index,
                p.speedup,
                f"{name}, {p.bucket} tokens: {p.speedup:.2f}{TIMES} ({p.documents} documents)",
            )
        end = points[-1]
        ends.append((i, f"{name} {end.speedup:.1f}{TIMES}", chart.y(end.speedup)))
    for (i, label, _), y in zip(ends, spread([e[2] for e in ends]), strict=True):
        x = WIDTH - RIGHT + 16
        chart.parts.append(
            f'<rect x="{x:.1f}" y="{y - 5:.1f}" width="10" height="10" rx="2" class="s{i}"/>'
        )
        chart.text((x + 14, y + 4), label, cls="t1", size=11)
    return chart.svg(f"{title}: speedup against document length")


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("csv", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="folder for the SVG files")
    parser.add_argument("--title", default="Speed against threshold")
    parser.add_argument("--length", type=Path, help="CSV of speedup by length bucket")
    parser.add_argument("--suffix", default="", help="added to the chart file names (-compat)")
    args = parser.parse_args()
    series = read(args.csv)
    args.out.mkdir(parents=True, exist_ok=True)
    speedup, times = f"speedup{args.suffix}.svg", f"times{args.suffix}.svg"
    (args.out / speedup).write_text(speedup_chart(series, args.title), encoding="utf-8")
    (args.out / times).write_text(times_chart(series, args.title), encoding="utf-8")
    for name, points in series.items():
        cells = ", ".join(f"{p.threshold:g}: {p.speedup:.2f}{TIMES}" for p in points)
        print(f"{name}: {cells}")
    if args.length:
        chart = length_chart(read_length(args.length), args.title)
        (args.out / "length.svg").write_text(chart, encoding="utf-8")


if __name__ == "__main__":
    main()
