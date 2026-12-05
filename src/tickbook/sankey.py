"""Sankey diagram of one month, laid out as plain SVG geometry.

Four columns: income entries -> total -> categories (+ free) -> entries. The
structure is a tree, so a stacked layout per column is enough.
"""

from dataclasses import dataclass, field

from .domain import Entry

FLOW_HEIGHT = 360   # px for the whole month's money
MIN_SLOT = 18       # px a node takes at least, so labels don't collide
GAPS = (14, 0, 16, 10)
COLUMN_X = (150, 370, 580, 780)  # column 0 is labelled on its left
NODE_WIDTH = 14
LABEL_SPACE = 200
PAD = 20


@dataclass
class Node:
    key: str
    label: str
    value: int
    column: int
    css: str
    children: list["Node"] = field(default_factory=list)
    x: float = 0
    y: float = 0
    h: float = 0


@dataclass(frozen=True)
class Link:
    path: str
    css: str
    title: str
    value: int


@dataclass(frozen=True)
class Diagram:
    width: int
    height: int
    nodes: list[Node]
    links: list[Link]
    total: int


def build(entries: list[Entry], category_names: dict[int, str], labels: dict[str, str],
          actual: bool) -> Diagram | None:
    """labels: 'total', 'free', 'deficit', 'uncategorized', 'saving' in the user's language."""
    def amount(e: Entry) -> int:
        return e.effective_amount if actual else e.amount

    active = [e for e in entries if not e.removed and (e.booked or not actual) and amount(e) > 0]
    incomes = [e for e in active if e.kind == "income"]
    outflows = [e for e in active if e.kind != "income"]
    income_total = sum(amount(e) for e in incomes)
    out_total = sum(amount(e) for e in outflows)
    total = max(income_total, out_total)
    if total == 0:
        return None

    sources = [Node(f"i{e.key}", e.name, amount(e), 0, "n-income") for e in incomes]
    if out_total > income_total:
        sources.append(Node("deficit", labels["deficit"], out_total - income_total, 0, "n-deficit"))
    hub = Node("total", labels["total"], total, 1, "n-total")

    groups: dict[str, Node] = {}
    for e in outflows:
        if e.category_id in category_names:
            key, label, css = f"c{e.category_id}", category_names[e.category_id], f"n-cat c-{e.category_id}"
        elif e.kind == "saving":
            key, label, css = "saving", labels["saving"], "n-saving"
        else:
            key, label, css = "none", labels["uncategorized"], "n-none"
        group = groups.setdefault(key, Node(key, label, 0, 2, css))
        group.value += amount(e)
        group.children.append(Node(f"e{e.key}", e.name, amount(e), 3, css))
    categories = sorted(groups.values(), key=lambda n: -n.value)
    for g in categories:
        g.children.sort(key=lambda n: -n.value)
        # A lone entry named like its category adds nothing as a fourth column.
        if len(g.children) == 1 and g.children[0].label == g.label:
            g.children = []
    if income_total > out_total:
        categories.append(Node("free", labels["free"], income_total - out_total, 2, "n-free"))
    leaves = [c for g in categories for c in g.children]

    columns = [sources, [hub], categories, leaves]
    scale = FLOW_HEIGHT / total
    heights = []
    for i, column in enumerate(columns):
        for n in column:
            n.h = max(n.value * scale, 1.5)
        heights.append(sum(max(n.h, MIN_SLOT) for n in column) + GAPS[i] * max(len(column) - 1, 0))
    height = max(max(heights), FLOW_HEIGHT) + 2 * PAD
    for i, column in enumerate(columns):
        y = (height - heights[i]) / 2
        for n in column:
            slot = max(n.h, MIN_SLOT)
            n.x, n.y = COLUMN_X[i], y + (slot - n.h) / 2
            y += slot + GAPS[i]

    links: list[Link] = []
    out_offset: dict[str, float] = {}
    in_offset: dict[str, float] = {}

    def connect(src: Node, dst: Node, value: int, css: str) -> None:
        w = value * scale
        y0 = src.y + out_offset.get(src.key, 0)
        y1 = dst.y + in_offset.get(dst.key, 0)
        out_offset[src.key] = out_offset.get(src.key, 0) + w
        in_offset[dst.key] = in_offset.get(dst.key, 0) + w
        x0, x1 = src.x + NODE_WIDTH, dst.x
        xm = (x0 + x1) / 2
        path = (f"M{x0:.1f},{y0:.1f} C{xm:.1f},{y0:.1f} {xm:.1f},{y1:.1f} {x1:.1f},{y1:.1f} "
                f"L{x1:.1f},{y1 + w:.1f} C{xm:.1f},{y1 + w:.1f} {xm:.1f},{y0 + w:.1f} {x0:.1f},{y0 + w:.1f} Z")
        links.append(Link(path, css, f"{src.label} → {dst.label}", value))

    for s in sources:
        connect(s, hub, s.value, s.css)
    for g in categories:
        connect(hub, g, g.value, g.css)
        for c in g.children:
            connect(g, c, c.value, g.css)

    nodes = [n for column in columns for n in column]
    return Diagram(COLUMN_X[3] + NODE_WIDTH + LABEL_SPACE, round(height), nodes, links, total)
