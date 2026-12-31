"""Spacing, service openings and wall solids for independent ventilation routes."""

import math

import shapely as sh


def point(circuit, kind):
    return circuit["network"]["nodes"][circuit["entry"][kind]]["xyz"]


def separate(a, b, air):
    if (
        math.dist(point(a, "terminal")[:2], point(b, "terminal")[:2])
        < air["terminal_spacing_m"]
    ):
        return False
    if (
        a["entry"]["code"] != b["entry"]["code"]
        and math.dist(point(a, "hood")[:2], point(b, "hood")[:2])
        < air["minimum_weather_spacing_m"]
    ):
        return False
    return True


def opening(cut):
    x, y, z = cut["centre_m"]
    half = cut["opening_m"] / 2
    # Carry the cutter 1 mm past each wall face. At a coincident face the
    # rounded IFC origin can otherwise leave a zero-thickness return in Revit.
    # The clear width, height and surveyed wall depth remain unchanged.
    t = cut["depth_m"] / 2 + 0.001
    w, d = (half, t) if cut["axis"] else (t, half)
    return z - half, z + half, sh.box(x - w, y - d, x + w, y + d)


def openings(c):
    yield c["cut"]
    if "partition" in c:
        yield c["partition"]
    if c["entry"].get("sanitary"):
        yield c["entry"]["transfer"]


def verify_cuts(cuts, measured):
    if {c.get("probe", c["duct"]) for c in cuts} != measured.keys() or len(cuts) != len(
        measured
    ):
        raise ValueError("Missing or repeated ventilation penetration")
    for c in cuts:
        w, d = c["opening_m"], c["depth_m"]
        expected = [w, w, 0, d, d, d, d, 0, 0, 0, 0]
        r = measured[c.get("probe", c["duct"])]
        if len(r) != 11 or not math.dist(r, expected) < 0.0002:
            raise ValueError("Ventilation opening probes " + c["duct"])


def wall_parts(objects, cuts):
    """Remove only the measured clear spans from their identified host walls."""
    for obj in objects:
        openings = [
            opening(c)
            for c in cuts
            if obj["kind"] == "WALL"
            and c["wall"] == obj["id"]
            and c["guid"] == obj.get("guid")
        ]
        if not openings:
            yield obj
            continue
        start = obj["z"]
        end = start + obj["h"]
        heights = sorted(
            {
                start,
                end,
                *(
                    h
                    for bottom, top, _ in openings
                    for h in (bottom, top)
                    if start < h < end
                ),
            }
        )
        for low, high in zip(heights, heights[1:]):
            middle = (low + high) / 2
            solid = obj["p"]
            for z0, z1, cut in openings:
                if z0 < middle < z1:
                    solid = solid.difference(cut)
            for part in sh.get_parts(solid):
                if part.area > 1e-9:
                    yield dict(obj, p=part, z=low, h=high - low)
