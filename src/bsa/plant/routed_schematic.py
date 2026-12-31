"""Editable one-line diagrams for all sides of each routed air handler."""

from collections import defaultdict, deque

from . import duct_cluster
from .sheet_template import Page
from .bank_schematic import arrow

SIDES = {
    "S": "Supply",
    "E": "Return",
    "OA": "Intake",
    "X": "Extract",
    "EA": "Discharge",
}
FLOW_IN = {"E", "OA", "X"}
ROLE = {
    "AHU": "Unit",
    "terminal": "Terminal",
    "joint": "Fitting",
    "heater": "Heater",
    "hood": "Hood",
}
MAX_DEPTH = 4
LEAVES = 9
ROW = 35
TOP = 496
BOTTOM = 57


def branches(plan, code):
    """Orient only the layout away from the root. Preserve actual airflow."""
    study = plan["pressure"][code]["final"]
    root = study["root"]
    links = {}
    children = defaultdict(list)
    for tag, row in plan["ducts"].items():
        if row["circuit"] != code:
            continue
        forward = row["system"] not in FLOW_IN
        a, b = (row["a"], row["b"]) if forward else (row["b"], row["a"])
        if b in links or b == root:
            raise ValueError("Multiple parents on " + code)
        links[b] = tag
        children[a].append(b)
    if not links or links.keys() - children.keys() != study["paths"].keys():
        raise ValueError("Check terminal inventory for " + code)
    for marks in children.values():
        marks.sort()
    return root, children, links


def panels(plan, code):
    root, tree, links = branches(plan, code)
    pending = deque([(root, tree[root])])
    used = set()
    continuation = False
    while pending:
        start, queue = pending.popleft()
        # Limit both depth and actual leaf count. Continue at the same marked
        # fitting on the next panel without repeating any physical run.
        part = {}
        visiting = deque([(start, 0, queue)])
        leaves = 1
        while visiting:
            tag, depth, children = visiting.popleft()
            n = min(len(children), LEAVES - leaves + 1)
            if depth >= MAX_DEPTH:
                pending.append((tag, children))
                continue
            selected = part[tag] = children[:n]
            if len(children) > n:
                pending.append((tag, children[n:]))
            leaves += n - 1
            for mark in selected:
                if mark in used:
                    raise ValueError("Repeated schematic run at " + mark)
                used.add(mark)
                if mark in tree:
                    visiting.append((mark, depth + 1, tree[mark]))
        points = duct_cluster.cluster(start, part)
        distance = max(row for row, _ in points.values())
        yield dict(
            code=code,
            start=start,
            children=part,
            points=points,
            links=links,
            height=max(46, 32 + ROW * distance),
            continued=continuation,
        )
        continuation = True
    if used != links.keys():
        raise ValueError("Unreachable branch on " + code)


def sheets(plan):
    ordered = sorted(
        plan["pressure"], key=lambda k: (plan["pressure"][k]["final"]["root"], k)
    )
    batch = []
    remaining = TOP - BOTTOM
    for code in ordered:
        for part in panels(plan, code):
            if part["height"] > remaining and batch:
                yield batch
                batch = []
                remaining = TOP - BOTTOM
            if part["height"] > remaining:
                raise ValueError("Air diagram exceeds drawing area")
            batch.append(part)
            remaining -= part["height"]
    if batch:
        yield batch


def chunks(tag, columns=16):
    return [tag[i : i + columns] for i in range(0, len(tag), columns)]


def box(page, point, mark, item):
    x, y = point
    page.poly(
        [(x - 27, y - 12), (x + 27, y - 12), (x + 27, y + 12), (x - 27, y + 12)],
        "H-UNIT",
    )
    rows = chunks(mark)
    for i, line in enumerate(rows):
        page.text(x - 23, y + 2 + 2.5 * (len(rows) - 1) - i * 5, line, 3.2, True)
    page.text(x - 23, y - 9, ROLE[item["kind"]], 3)


def branch(page, elbow, child, mark, live, direction, layer):
    end, y = child
    x = end - 27
    page.line(elbow, y, x, y, layer)
    arrow(page, x - 1 if direction > 0 else elbow + 1, y, direction, 0, layer)
    label = elbow + 8
    for i, line in enumerate(reversed(chunks(mark))):
        page.text(label, y + 3 + 4.5 * i, line, 3.1, True)
    page.text(label, y - 7, f"D{live['mm']:g}   {live['q']:.1f}", 3.1)


def draw(page, top, plan, items, part, index):
    code = part["code"]
    study = plan["pressure"][code]["final"]
    links = part["links"]
    route = next(iter(part["children"][part["start"]]))
    kind = plan["ducts"][links[route]]["system"]
    flow = -1 if kind in FLOW_IN else 1
    layer = "H-EXTRACT" if kind in ("E", "EA", "X") else "H-SUPPLY"
    size = part["height"]
    base = top - size
    cy = (base + top) / 2
    space = part["points"]
    depth = space[part["start"]][1]
    first = cy + ROW * max(p[0] for p in space.values()) / 2
    positions = {
        m: (695 - 523 * height / depth, first - ROW * row)
        for m, (row, height) in space.items()
    }
    page.line(14, base, 822, base)
    page.text(
        16,
        cy + 11,
        f"{index:02}    {SIDES[kind]}" + ("    cont." if part["continued"] else ""),
        3.5,
        True,
    )
    for i, line in enumerate(chunks(code, 24)):
        page.text(16, cy + 3 - 5 * i, line, 3.2, True)
    page.text(
        16, cy - 12, f"{study['q_m3h']:.1f} m3/h    {study['required_pa']:.2f} Pa", 3.1
    )
    for key, point in positions.items():
        box(page, point, key, plan["nodes"][key])
        x, y = point
        if key not in part["children"]:
            if key not in study["paths"]:
                page.text(739, y - 1, "CONT. BY MARK", 3.2, True)
                continue
            node = plan["nodes"][key]
            if node["kind"] == "terminal":
                room = plan["room_numbers"][node["room"]]
                if len(room) > 19:
                    room = node["room"]
                for i, line in enumerate(chunks(room, 20)):
                    page.text(738, y + 9 - 4.5 * i, line, 3.2, True)
            else:
                page.text(738, y + 9, "OUTSIDE", 3.2, True)
            page.text(738, y - 6, f"Path {study['path_pa'][key]:.2f} Pa", 3.1)
            page.text(738, y - 12, f"Trim {study['balance_pa'][key]:.2f} Pa", 3.1)
            if key == study["critical"]:
                page.text(789, y - 6, "INDEX", 3.1, True)
            continue
        elbow = x + 39
        children = part["children"][key]
        levels = [positions[a][1] for a in children]
        page.line(x + 27, y, elbow, y, layer)
        if len(levels) > 1:
            page.line(elbow, min(levels), elbow, max(levels), layer)
        for child in children:
            tag = links[child]
            branch(page, elbow, positions[child], tag, items[tag], flow, layer)
    return base


def drawings(plan, receipt, cover):
    index = 1
    for num, batch in enumerate(sheets(plan), 1):
        if num > 99:
            raise ValueError("Split the air diagrams by building")
        name = f"M-{200 + num}"
        meta = dict(
            cover,
            label="HVAC    /    AIR SYSTEMS",
            credit="Path and balancing losses are design targets. Confirm damper authority and terminal measurements during balancing.",
            note="Follow the arrows for airflow. Repeated equipment marks refer to the same device. See M-601 onwards for straight runs.",
        )
        page = Page(
            meta,
            name,
            "Air distribution    /    System schematic",
            1,
            (0, 0),
            register=True,
        )
        page.text(
            14,
            538,
            "REOPENED DUTY    /    Duct mark above each line    /    Diameter and airflow below    /    INDEX marks the critical endpoint",
            3.4,
            True,
        )
        page.text(16, 507, "CIRCUIT", 3.6, True)
        page.text(145, 507, "EQUIPMENT AND FITTINGS", 3.6, True)
        page.text(668, 507, "ENDPOINT", 3.6, True)
        page.text(738, 507, "ROOM AND LOSS", 3.6, True)
        page.line(14, TOP, 822, TOP)
        y = TOP
        for part in batch:
            y = draw(page, y, plan, receipt["items"], part, index)
            index += 1
        yield name, page.doc
