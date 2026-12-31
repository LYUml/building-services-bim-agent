"""Show the survey wall, door envelopes and each new clear opening in elevation."""

from bsa.field import spaces
from bsa.plant.sheet_template import Page


def rect(p, x, y, w, h, layer):
    p.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], layer)


def panel(page, idx, item, scene, others):
    cut, wall, room, register = item
    axis = 1 - cut["axis"]
    start = wall["p"].bounds[axis]
    length = wall["p"].bounds[axis + 2] - start
    factor = 1000 / page.scale
    bottom = wall["z"]
    x0 = 17 + idx % 2 * 410
    y = 408 - 155 * (idx // 2)
    x = x0 + 37
    direction = "XY"[axis]
    page.text(
        x0,
        y + 102,
        f"{cut['probe']}    /    WC {room}    /    {cut['wall']}    /    +{direction} to right    /    {cut['opening_m'] * 1000:g} square    /    {register}",
        4.2,
        True,
    )
    rect(page, x, y, length * factor, wall["h"] * factor, "A-WALL")
    for obj in scene:
        if (
            obj["kind"] not in ("DOOR", "WINDOW")
            or obj["p"].intersection(wall["p"]).area < 1e-6
        ):
            continue
        left = max(start, obj["p"].bounds[axis])
        right = min(start + length, obj["p"].bounds[axis + 2])
        z = max(bottom, obj["z"])
        top = min(bottom + wall["h"], obj["z"] + obj["h"])
        if right > left and top > z:
            rect(
                page,
                x + (left - start) * factor,
                y + (z - bottom) * factor,
                (right - left) * factor,
                (top - z) * factor,
                "A-OPEN",
            )
    for q, *_ in others:
        if q["guid"] != cut["guid"]:
            continue
        u = x + (q["centre_m"][axis] - start) * factor
        v = y + (q["centre_m"][2] - bottom) * factor
        side = q["opening_m"] * factor
        a = side / 2
        current = q["probe"] == cut["probe"]
        rect(page, u - a, v - a, side, side, "H-UNIT" if current else "H-GRID")
        if current:
            for sign in (-1, 1):
                page.line(u - a, v - sign * a, u + a, v + sign * a, "H-EXTRACT")
            page.line(u, v - a, u, y - 3, "H-GRID")
            page.line(u - a, v, x - 3, v, "H-GRID")
            page.dim(x, y, u, y, -15)
            page.dim(x, y, x, v, 16)


def sheets(m, vent, start):
    from .sanitary_sheets import groups, NOTE

    scene = spaces.parse(m)[m["zones"][0]["floor"]]
    by = {obj["guid"]: obj for obj in scene}
    items = []
    for name, subset in groups(vent):
        for r in subset:
            c = vent["circuits"][r["terminal"]]
            for cut in [c["entry"]["transfer"], c.get("partition")]:
                if not cut:
                    continue
                wall = by[cut["guid"]]
                if cut["wall"] != wall["id"]:
                    raise ValueError("Wrong elevation host " + cut["probe"])
                items.append((cut, wall, r["room"], name))
    result = {}
    for i in range(0, len(items), 6):
        index = start + i // 6
        if index > 399:
            raise ValueError("Insufficient sheet numbers for wall elevations")
        subset = items[i : i + 6]
        scale = next(
            (
                s
                for s in (15, 20, 25, 30, 40, 50, 60, 75, 100, 125, 150)
                if all(
                    max(w["p"].bounds[j + 2] - w["p"].bounds[j] for j in (0, 1)) * 1000
                    <= 338 * s
                    and w["h"] * 1000 <= 92 * s
                    for _, w, _, _ in subset
                )
            ),
            None,
        )
        if not scale:
            raise ValueError("Review elevation extent")
        tag = f"M-{index}"
        p = Page(
            dict(
                m,
                plan_note=NOTE,
                plan_units="Setting out in mm    /    Wall base datum",
            ),
            tag,
            "Internal openings    /    Wall elevations",
            scale,
            (0, 0),
        )
        p.text(
            14,
            539,
            "Cross marks the proposed cut. Dimensions to centre from the low coordinate end and base. Grey openings show other cuts and surveyed door or window envelopes.",
            3.65,
        )
        p.line(419, 534, 419, 68)
        for y in (379, 224, 69):
            p.line(6, y, 830, y)
        for j, item in enumerate(subset):
            panel(p, j, item, scene, items)
        p.text(
            14,
            56,
            "TG    Transfer grille     /     IP    Exhaust duct through partition     /     Check lintel clearance, frame and structural requirements on site.",
            3.8,
            True,
        )
        result[tag] = p.doc
    return result
