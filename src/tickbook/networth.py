"""Net worth over time from dated balance snapshots, and its chart geometry.

An account's balance at a date is its latest snapshot on or before that date;
before its first snapshot it counts as 0.
"""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, timedelta


def balance_at(snapshots: list[tuple[str, int]], day: str) -> int:
    """snapshots sorted by date."""
    i = bisect_right([d for d, _ in snapshots], day)
    return snapshots[i - 1][1] if i else 0


def total_series(by_account: dict[int, list[tuple[str, int]]], since: str | None = None) -> list[tuple[str, int]]:
    """(date, total) at every snapshot date, from `since` on (with a point at `since`)."""
    days = sorted({d for snaps in by_account.values() for d, _ in snaps})
    if since:
        days = [d for d in days if d > since]
        if any(s[0][0] <= since for s in by_account.values() if s):
            days.insert(0, since)
    return [(d, sum(balance_at(s, d) for s in by_account.values())) for d in days]


@dataclass(frozen=True)
class Point:
    x: float
    y: float
    day: str
    value: int


@dataclass(frozen=True)
class Chart:
    width: int
    height: int
    line: str
    area: str
    points: list[Point]
    grid: list[tuple[float, int]]   # (y, value)
    xlabels: list[tuple[float, str]]  # (x, iso date)
    zero_y: float | None


def _nice_step(span: int, ticks: int = 4) -> int:
    raw = max(span / ticks, 1)
    magnitude = 10 ** (len(str(int(raw))) - 1)
    for m in (1, 2, 2.5, 5, 10):
        if m * magnitude >= raw:
            return int(m * magnitude)
    return int(10 * magnitude)


def chart(series: list[tuple[str, int]], width: int = 800, height: int = 240,
          left: int = 100, right: int = 16, top: int = 16, bottom: int = 30) -> Chart | None:
    if not series:
        return None
    if len(series) == 1:
        # A single snapshot still deserves a flat line.
        d0 = date.fromisoformat(series[0][0])
        series = [((d0 - timedelta(days=30)).isoformat(), series[0][1]), series[0]]
    values = [v for _, v in series]
    lo, hi = min(min(values), 0), max(max(values), 0)
    step = _nice_step(hi - lo or abs(hi) or 100_00)
    lo = (lo // step) * step
    hi = -((-hi) // step) * step
    if hi == lo:
        hi = lo + step
    t0 = date.fromisoformat(series[0][0]).toordinal()
    t1 = date.fromisoformat(series[-1][0]).toordinal()
    span_t = max(t1 - t0, 1)
    plot_w, plot_h = width - left - right, height - top - bottom

    def px(day: str) -> float:
        return left + (date.fromisoformat(day).toordinal() - t0) / span_t * plot_w

    def py(value: int) -> float:
        return top + (hi - value) / (hi - lo) * plot_h

    points = [Point(round(px(d), 1), round(py(v), 1), d, v) for d, v in series]
    line = "M" + " L".join(f"{p.x},{p.y}" for p in points)
    base = py(max(lo, 0)) if lo < 0 < hi else py(lo)
    area = f"{line} L{points[-1].x},{base:.1f} L{points[0].x},{base:.1f} Z"
    grid = [(round(py(v), 1), v) for v in range(lo, hi + 1, step)]
    first, last = series[0][0], series[-1][0]
    mid = date.fromordinal((t0 + t1) // 2).isoformat()
    xlabels = [(round(px(d), 1), d) for d in dict.fromkeys([first, mid, last])]
    return Chart(width, height, line, area, points, grid, xlabels,
                 round(py(0), 1) if lo < 0 < hi else None)


def sparkline(snapshots: list[tuple[str, int]], width: int = 90, height: int = 28) -> str | None:
    if len(snapshots) < 2:
        return None
    values = [v for _, v in snapshots]
    lo, hi = min(values), max(values)
    t0 = date.fromisoformat(snapshots[0][0]).toordinal()
    span_t = max(date.fromisoformat(snapshots[-1][0]).toordinal() - t0, 1)
    pts = []
    for d, v in snapshots:
        x = (date.fromisoformat(d).toordinal() - t0) / span_t * (width - 4) + 2
        y = height / 2 if hi == lo else 2 + (hi - v) / (hi - lo) * (height - 4)
        pts.append(f"{x:.1f},{y:.1f}")
    return "M" + " L".join(pts)
