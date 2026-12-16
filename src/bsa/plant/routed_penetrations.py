"""Builders' work sections for service ducts. All coordinates use the survey frame."""

from collections import Counter

import ezdxf
import math
from . import bank_sheet


def groups(plan):
    # One page per set of shared details. A wall can have many different bores.
    sets = {}
    for i, lv in enumerate(plan["levels"]):
        for cut in lv.get("air_openings", []):
            tag = cut["duct"]
            size = cut["envelope_mm"] if "pipe" in cut else plan["ducts"][tag]["mm"]
            key = tuple(
                round(v, 5)
                for v in (size, 1000 * cut["opening_m"], 1000 * cut["depth_m"])
            )
            sets.setdefault(key, []).append((i, cut))
    block = []
    for key in sorted(sets):
        remaining = sorted(sets[key], key=lambda p: (p[0], p[1]["probe"]))
        while remaining:
            if len(block) == 3 or sum(len(v) for _, v in block) == 26:
                yield block
                block = []
            take = 26 - sum(len(v) for _, v in block)
            block.append((key, remaining[:take]))
            remaining = remaining[take:]
    if block:
        yield block


def detail(page, row, code, dimensions):
    diameter, width, depth = dimensions
    s = page.scale
    y = 448 - 149 * row
    r = width / (2 * s)
    w = depth / (2 * s)
    radius = diameter / (2 * s)
    x = 85
    z = 222

    def rect(a, b, c, d, layer):
        page.poly([(a, b), (c, b), (c, d), (a, d)], layer)

    page.text(
        15,
        y + 56,
        f"{code}    /    D{diameter:g}     +     {(width - diameter) / 2:g} mm per side at centre",
        4.3,
        True,
    )
    page.text(63, y + 40, "WALL FACE", 3.1, True)
    page.text(202, y + 40, "WALL SECTION", 3.1, True)
    rect(x - r, y - r, x + r, y + r, "H-CUT")
    page.put("circle", "H-UNIT", center=page.pt(x, y), radius=diameter / 2)
    page.line(x - r - 5, y, x + r + 5, y)
    page.line(x, y - r - 5, x, y + r + 5)
    page.dim(x - r, y - r, x + r, y - r, -13)
    page.dim(x - r, y - r, x - r, y + r, 14)
    for a, b in [(r, r + 9), (-r - 9, -r)]:
        rect(z - w, y + a, z + w, y + b, "A-WALL")
        page.line(z - w, y + a, z + w, y + b, "A-WALL")
    rect(z - w - 12, y - radius, z + w + 12, y + radius, "H-UNIT")
    page.line(z - w - 16, y, z + w + 16, y)
    page.dim(z - w, y - r - 9, z + w, y - r - 9, -13)
    page.line(14, y - 67, 286, y - 67)


def drawings(plan, cover):
    for i, batch in enumerate(groups(plan), 1):
        if i > 99:
            raise ValueError("Split the penetration schedule by storey")
        name = "M-" + str(400 + i)
        scale = next(
            (
                s
                for s in (5, 10, 20, 25, 40, 50)
                if all(max(key) / s <= 54 for key, _ in batch)
            ),
            None,
        )
        if not scale:
            raise ValueError("Review oversized duct opening")
        standard = dict(
            cover, plan_units="Opening dimensions and survey coordinates in mm"
        )
        page = bank_sheet.Page(
            standard,
            name,
            "Air distribution    /    Proposed wall openings",
            scale,
            [0, 0],
        )
        page.text(
            14,
            538,
            "Proposed square openings only. Confirm host, sleeves, reinforcement, insulation and fire stopping before cutting.",
            3.4,
        )
        page.line(294, 49, 294, 534)
        page.text(304, 508, "Opening register", 6, True)
        page.text(
            304,
            496,
            "Centres in the surveyed north frame    /    mm from the model origin    /    See H-PASS on plan",
            3.4,
        )
        rows = []
        for j, (dims, connections) in enumerate(batch):
            code = f"W{j + 1:02d}"
            detail(page, j, code, dims)
            for level, cut in connections:
                if len(cut["duct"]) > 26:
                    raise ValueError(
                        "Shorten duct mark for opening schedule " + cut["duct"]
                    )
                rows.append(
                    [
                        code,
                        "M-" + str(101 + level),
                        cut["duct"],
                        cut["wall"],
                        *[f"{v * 1000:.2f}" for v in cut["centre_m"]],
                        f"{dims[1]:.2f}",
                        f"{dims[2]:.2f}",
                    ]
                )
        page.table(
            304,
            477,
            511,
            [0, 39, 81, 179, 222, 282, 342, 400, 457],
            ["Detail", "Plan", "Run", "Wall", "X", "Y", "Z", "Square", "Depth"],
            rows,
            14,
        )
        if any("pipe" in cut for _, items in batch for _, cut in items):
            page.text(
                304,
                93,
                "D for pipes is the reserved diameter including insulation or collar. Allow for drain fall. See M-501 onwards.",
                3.3,
                True,
            )
        page.text(
            304,
            78,
            "Use section sizes for coordination only. No structural or fire approval is implied.",
            3.5,
            True,
        )
        page.text(
            304,
            65,
            "Confirm room-side and exterior clearances and all nearby openings on site.",
            3.4,
        )
        yield name, page.doc


def verify(doc, path):
    """Bind native dimensions to both witness points. Reject text overrides."""
    cad = ezdxf.readfile(path)

    def pair(a, b):
        return tuple(
            sorted(tuple(round(v, 4) for v in p[:2]) for p in (list(a), list(b)))
        )

    expected = Counter(
        pair(e["p1"], e["p2"]) for e in doc["entities"] if e["kind"] == "dimension"
    )
    actual = Counter()
    for dim in cad.modelspace().query("DIMENSION"):
        a, b = dim.dxf.defpoint2.vec2, dim.dxf.defpoint3.vec2
        if (
            dim.dimtype not in (0, 1)
            or dim.dxf.text not in ("<>", "", None)
            or dim.override().get("dimlfac", 1) != 1
            or abs(math.dist(a, b) - dim.get_measurement()) > 0.01
        ):
            raise ValueError("Invalid native wall detail dimension")
        actual[pair(a, b)] += 1
    if cad.units != 4 or not expected or actual != expected:
        raise ValueError("Recheck native wall opening dimensions")
    return sum(actual.values())
