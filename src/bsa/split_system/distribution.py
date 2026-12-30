"""Filter and fan reach checks on measured supply coordinates, in survey metres."""

import math
import shapely as sh

from bsa.field import spaces
from bsa import air_coverage
from . import layout

TITLE = "Coverage by fan setting and filter state"


def assess(rooms, rows, b):
    limit = b["limits"]["minimum_coverage"]
    offset = b["split"].get("setout_tolerance_m", 0.0)
    result = {}
    for room, t in zip(rooms, rows, strict=True):
        key = room["key"]
        if key != t["key"] or key in result:
            raise ValueError("Mismatched distribution room")
        air = t["services"]["air"]
        p = spaces.polygon(room)
        grid = air_coverage.SightGrid(p)
        x, y, u, v = t["coords"]
        span = math.hypot(x - u, y - v)
        if not math.isfinite(span) or span <= 0 or len(grid.points) == 0:
            raise ValueError("No measurable supply grid or axis " + key)
        delta = offset / span
        trial = (
            [(x + s * (y - v) * delta, y - s * (x - u) * delta) for s in (-1, 0, 1)]
            if offset
            else [(x, y)]
        )
        low = air["low_fan"]
        modes = dict(high=air["t50_m"], filter=air["dirty_t50_m"])
        for k in ("clean", "loaded"):
            if point := low[k]:
                modes[k] = point["t50_m"]
        counts = {k: [] for k in modes}
        if any(not math.isfinite(r) or r <= 0 for r in modes.values()):
            raise ValueError("Invalid modelled air throw " + key)
        maximum = []
        for at in trial:
            if not p.covers(sh.Point(at)):
                raise ValueError("Supply outside room " + key)
            maximum.append(max(math.dist(at, pt) for pt in sh.get_coordinates(p)))
            for name, fraction in zip(
                modes,
                layout.coverage(
                    p, grid.points, at, list(modes.values()), stable=True, sight=grid
                ),
                strict=True,
            ):
                counts[name].append(round(fraction * len(grid.points)))
        required = math.ceil(limit * len(grid.points))
        failed = [
            k
            for k in ("high", "filter", "clean", "loaded")
            if k not in counts or min(counts[k]) < required
        ]
        if (
            any(
                not b["limits"]["min_t50_ratio"]
                <= modes["high"] / far
                <= b["limits"]["max_t50_ratio"]
                for far in maximum
            )
            and "high" not in failed
        ):
            failed.append("high")
        result[key] = dict(
            grid=len(grid.points),
            required=required,
            offset_m=offset,
            counts=counts,
            review=failed,
            field_verified=False,
            **(dict(zone_key=room["zone_key"]) if "zone_key" in room else {}),
        )
    return result


def summary(data):
    def affected(names):
        return sum(bool(names.intersection(d["review"])) for d in data.values())

    unit = "Circuits" if any("zone_key" in t for t in data.values()) else "Rooms"
    return (
        f"{unit} to review / {len(data)} total / High clean {affected({'high'})}"
        f" / High loaded {affected({'filter'})} / Low clean or loaded {affected({'clean', 'loaded'})}"
    )


def fraction(record, key):
    if key not in record["counts"]:
        return "-"
    return f"{100 * min(record['counts'][key]) / record['grid']:.1f}%"


def fields(key, t):
    return [
        key,
        str(t["grid"]),
        str(t["required"]),
        f"{1000 * t['offset_m']:g}",
        *[fraction(t, name) for name in ("high", "filter", "clean", "loaded")],
        "Check" if t["review"] else "Model",
    ]


def pages(data, page, row, txt, ink):
    ordered = list(data.items())
    for first in range(0, len(data), 12):
        page(
            TITLE,
            "Each percentage is the lowest visible T50 grid coverage at the installed position and both set-out limits. No interpolation between positions.",
        )
        xs = [41, 110, 185, 274, 358, 456, 554, 649, 744]
        row(
            119,
            xs,
            [
                "Circuit" if "zone_key" in ordered[0][1] else "Room",
                "Points",
                "Required",
                "Shift mm",
                "H clean",
                "H loaded",
                "L clean",
                "L loaded",
                "Review",
            ],
            True,
        )
        for i, (key, record) in enumerate(ordered[first : first + 12]):
            row(145 + i * 22, xs, fields(key, record))
        txt(
            37,
            445,
            "H uses the high setting. L uses the low curve with the same balancing resistance. Both settings include a filter loading check.",
            10,
            ink,
        )
        txt(
            37,
            464,
            "Required is the minimum covered point count. High clean also checks throw against the farthest vertex. A dash requires fan data.",
            10,
            ink,
        )
        txt(
            37,
            483,
            "Review poor coverage before accepting changes. Check other fixed fan flows separately and measure local air speeds after installation.",
            10,
            ink,
        )


def verify(text, data):
    body = " ".join(text.split())
    if body.count(TITLE) != 1 + (len(data) - 1) // 12 or body.count(summary(data)) != 1:
        raise ValueError("Missing distribution summary")
    for key, t in data.items():
        if body.count(" ".join(fields(key, t))) != 1:
            raise ValueError("Stale filter or low fan coverage " + key)


def line(key, record):
    def percent(keys):
        if any(k not in record["counts"] for k in keys):
            return "-"
        return (
            f"{min(min(record['counts'][k]) for k in keys) * 100 / record['grid']:.1f}%"
        )

    return f"{key}  {percent(['filter'])} / {percent(['clean', 'loaded'])}"


def cells(rooms, data):
    yield (
        524,
        219,
        "Worst T50 coverage    /    H loaded filter and L worst filter    /    Dash requires fan data",
    )
    for i, room in enumerate(rooms):
        key = room["key"]
        yield 524 + 49 * i, 207, line(key, data[key])


def verify_sheet(file, sheet, level, data):
    import ezdxf

    s = sheet["scale"]
    x, y = sheet["window"][:2]
    texts = [
        (
            (t.dxf.insert.x - x) / s,
            (t.dxf.insert.y - y) / s,
            " ".join(t.dxf.text.split()),
        )
        for t in ezdxf.readfile(file).modelspace().query("TEXT")
    ]
    for u, v, value in cells(level["rooms"], data):
        if [
            label for a, b, label in texts if abs(a - u) < 0.05 and abs(b - v) < 0.05
        ] != [" ".join(value.split())]:
            raise ValueError("Changed fan coverage on " + sheet["number"])
