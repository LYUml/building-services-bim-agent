"""Place the cooling traverse and bind the empty form to issued equipment IDs."""

import shapely as sh

from bsa.field import spaces
from .field_checks import HEIGHTS_M


def traverse(room):
    # Four separated interior quadrant points, three heights above the room floor.
    poly = spaces.polygon(room).buffer(-0.6)
    if poly.is_empty:
        return []
    x, y, u, v = poly.bounds
    points = []
    for a in range(2):
        for b in range(2):
            sub = sh.box(
                x + a * (u - x) / 2,
                y + b * (v - y) / 2,
                x + (a + 1) * (u - x) / 2,
                y + (b + 1) * (v - y) / 2,
            ).intersection(poly)
            if sub.area < 0.1:
                continue
            p = sh.maximum_inscribed_circle(sub, tolerance=0.01).coords[0]
            for z in HEIGHTS_M:
                points.append(
                    dict(
                        xyz_m=[round(p[0], 4), round(p[1], 4), z],
                        temperature_c=None,
                        speed_ms=None,
                    )
                )
    return points


def template(rooms, receipt, service, hashes):
    result = {}
    for z in rooms:
        k = z["key"]
        j = k[1:]
        obj = receipt["items"]
        result[k] = dict(
            supply_uid=obj["S" + j]["uid"],
            return_uid=obj["R" + j]["uid"],
            unit_uid=obj["U" + j]["uid"],
            outdoor_uid=receipt["services"]["items"]["O" + j]["uid"],
            supply_lps=None,
            return_lps=None,
            static_pa=None,
            control_c=None,
            drain_test_ok=None,
            receptor_verified=None,
            traverse=traverse(z),
        )
    return dict(
        schema="bsa.split-traverse/1",
        basis={
            k: hashes[k] for k in ("Model", "Brief", "Revit", "Readback", "Services")
        },
        conditions="Clean filter, H tap, all circuits cooling. XY survey metres, Z above finished floor. Total dBA including background at each listed window.",
        measured=False,
        date=None,
        instruments=None,
        calibration_due=None,
        record_sha256=None,
        rooms=result,
        windows={
            w["id"]: dict(xyz_m=w["xyz"], dba=None)
            for n in service["noise"].values()
            for w in n["receivers"]
        },
    )
