"""Keep architectural source IDs through each wall cut. Opening boxes are references only."""

from collections import Counter

from shapely import Polygon, orient_polygons

from bsa.readback import ArchitecturalPart

from ..architecture import sections

CONTEXT = {
    "WALL": "wall",
    "COLUMN": "column",
    "DOOR": "door_opening",
    "WINDOW": "window_opening",
    "STAIRS": "stair_zone",
    "RAILING": "railing",
}


def parts(elements):
    ids = [e["id"] for e in elements]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate survey object ID")
    counts = Counter()
    for source, name, item in sections(elements, reference=True):
        rings = item["rings"]
        geometry = orient_polygons(Polygon(rings[0], rings[1:]))
        if not geometry.is_valid or geometry.area <= 0:
            raise ValueError("Invalid survey part polygon: " + source["id"])
        loops = tuple(
            tuple((x, y, item["z"]) for x, y in list(loop.coords)[:-1])
            for loop in (geometry.exterior, *geometry.interiors)
        )
        uid = source["id"]
        counts[uid] += 1
        yield ArchitecturalPart(
            uid=f"A-{uid}-{counts[uid]:02d}",
            source_uid=uid,
            kind=CONTEXT[name],
            loops_m=loops,
            height_m=item["h"],
        )
