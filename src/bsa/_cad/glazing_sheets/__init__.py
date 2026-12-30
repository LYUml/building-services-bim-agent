"""A3 coordination set. Views consume a schedule and optional checked study only."""

from .common import LAYERS as LAYERS
from .common import DrawingSet, View


def _parts(key, title, room, rows, wall=None):
    # Continue long registers on a fresh drawing without losing a wall reference.
    keys = [key if i == 0 else key + "-" + str(i + 1) for i in range((len(rows) + 3) // 4)]
    for i, number in enumerate(keys):
        yield View(
            number,
            title,
            room,
            tuple(rows[4 * i : 4 * (i + 1)]),
            wall,
            keys[i - 1] if i else None,
            keys[i + 1] if i + 1 < len(keys) else None,
        )


def _views(schedule, analysis):
    for room in schedule["rooms"]:
        yield from _parts(room["plan"], "NET GLASS PLAN", room, room["walls"])
        for wall in room["walls"]:
            yield from _parts(wall["view"], "GLAZING ELEVATION", room, wall["panes"], wall)
        if analysis and room["uid"] == analysis["room"]:
            yield from _parts("D01", "DAYLIGHT AND AIRFLOW", room, analysis["paths"])
            if analysis.get("monthly"):
                yield View("A01", "ANNUAL ENERGY", room)
            if analysis.get("envelope"):
                from .thermal import pages

                yield from pages(room, analysis["envelope"])


def layout(schedule, register, identity, register_hash, analysis=None):
    views = tuple(_views(schedule, analysis))
    if analysis and not any(v.key == "D01" for v in views):
        raise ValueError("Study does not reference a scheduled room")
    return DrawingSet(views, register, identity, register_hash, analysis)


def compose(book, view):
    if view.key.startswith("P"):
        from .plan import draw
    elif view.key.startswith("E"):
        from .elevation import draw
    elif view.key.startswith("D"):
        from .daylight import draw
    elif view.key.startswith("T"):
        from .thermal import draw
    else:
        from .energy import draw
    return draw(book, view)
