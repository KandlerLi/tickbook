from tickbook.domain import Entry
from tickbook.sankey import build

LABELS = {k: k for k in ("total", "free", "deficit", "uncategorized")}


def e(key, name, kind, amount, cat=None, booked=False, booked_amount=None):
    return Entry(key=key, default_id=None, name=name, kind=kind, category_id=cat, amount=amount,
                 booked=booked, booked_amount=booked_amount)


def by_key(diagram):
    return {n.key: n for n in diagram.nodes}


def test_flows_balance_with_free_remainder():
    d = build([
        e("d1", "Salary", "income", 300000),
        e("d2", "Rent", "expense", 100000, cat=1),
        e("d3", "Gas", "expense", 20000, cat=1),
        e("d4", "ETF", "expense", 50000, cat=2),
    ], {1: "Housing", 2: "Savings"}, LABELS, actual=False)
    n = by_key(d)
    assert n["total"].value == 300000
    assert n["c1"].value == 120000 and [c.label for c in n["c1"].children] == ["Rent", "Gas"]
    assert n["c2"].value == 50000
    assert n["free"].value == 130000
    assert "deficit" not in n


def test_deficit_when_spending_exceeds_income():
    d = build([e("d1", "Salary", "income", 1000), e("d2", "Rent", "expense", 1500)], {}, LABELS, False)
    n = by_key(d)
    assert n["deficit"].value == 500 and n["total"].value == 1500 and "free" not in n


def test_actual_uses_only_booked_entries_and_amounts():
    d = build([
        e("d1", "Salary", "income", 1000, booked=True, booked_amount=1100),
        e("d2", "Rent", "expense", 400, booked=False),
    ], {}, LABELS, actual=True)
    n = by_key(d)
    assert n["total"].value == 1100 and n["free"].value == 1100 and "none" not in n


def test_empty_month():
    assert build([], {}, LABELS, False) is None


def test_lone_entry_named_like_its_category_has_no_leaf():
    d = build([e("d1", "S", "income", 100), e("d2", "Rent", "expense", 50, cat=1)], {1: "Rent"}, LABELS, False)
    assert by_key(d)["c1"].children == []
