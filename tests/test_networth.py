from tickbook.networth import balance_at, chart, sparkline, total_series


def test_balance_at_uses_latest_snapshot_before():
    snaps = [("2026-01-31", 100), ("2026-03-31", 300)]
    assert balance_at(snaps, "2025-12-31") == 0
    assert balance_at(snaps, "2026-02-15") == 100
    assert balance_at(snaps, "2026-03-31") == 300


def test_total_series_steps_per_account():
    series = total_series({
        1: [("2026-01-01", 1000), ("2026-03-01", 1500)],
        2: [("2026-02-01", 500)],
    })
    assert series == [("2026-01-01", 1000), ("2026-02-01", 1500), ("2026-03-01", 2000)]


def test_total_series_since_adds_starting_point():
    series = total_series({1: [("2025-06-01", 1000), ("2026-03-01", 1500)]}, since="2025-12-01")
    assert series == [("2025-12-01", 1000), ("2026-03-01", 1500)]


def test_chart_with_negative_values_has_zero_line():
    c = chart([("2026-01-01", -50000), ("2026-06-01", 150000)])
    assert c.zero_y is not None and len(c.points) == 2
    values = [v for _, v in c.grid]
    assert max(values) >= 150000 and min(values) <= -50000


def test_chart_single_point_and_empty():
    assert len(chart([("2026-01-01", 1000)]).points) == 2
    assert chart([]) is None


def test_sparkline_needs_two_points():
    assert sparkline([("2026-01-01", 1)]) is None
    assert sparkline([("2026-01-01", 1), ("2026-02-01", 2)]).startswith("M")
