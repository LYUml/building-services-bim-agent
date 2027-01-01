"""Mechanical families and independent native circuits in a measured room context."""

import math
from bsa.field import spaces
from .architecture import context as context, loops as loops
from .survey import flatten
from bsa.unit_selection.capacity import choose
from . import air_path, thermal_loads
from .air_receipt import check_diffuser as check_diffuser, verify_air as verify_air


def checked(rooms, rows, b, *, circuits=None):
    if len(rows) != len(rooms) or len({r["key"] for r in rows}) != len(rows):
        raise ValueError("Duplicate or missing room")
    by = {t["key"]: t for t in rows}
    result = []
    for i, r in enumerate(rooms):
        t = by[r["key"]]
        enclosure = None
        if circuits is not None:
            from bsa.split_system import service_zones

            part = circuits[i]
            scene = {}
            service_zones.bind(scene, r, part, b)
            loads = scene["circuit_duty"]
            enclosure = scene["route_boundary"]
            loads.update(zone_key=part["parent"]["key"], circuit_count=part["count"])
            if "room_program" in b and part["index"] == 0:
                loads["program"] = thermal_loads.duty(part["parent"], b)["program"]
            if any(
                t.get(k) != loads.get(k)
                for k in ("zone_key", "circuit_count", "program")
            ):
                raise ValueError("Circuit or room program mismatch " + r["key"])
        else:
            loads = thermal_loads.duty(r, b)
        row = choose(loads, b, r)
        if (r["id"], row[0], row[1]) != (t["room"], t["indoor"], t["outdoor"]):
            raise ValueError("Equipment or source mismatch " + r["key"])
        coords = t["coords"]
        if len(coords) != 4 or not all(
            type(v) in (int, float) and math.isfinite(v) for v in coords
        ):
            raise ValueError("Invalid location")
        expected = dict(
            q_lps=row[5],
            diameter_mm=row[8],
            **loads,
            **air_path.performance(
                r,
                b,
                row,
                coords,
                terminal=t.get("terminal", "TMRA"),
                enclosure=enclosure,
            ),
        )
        for name, tol in dict(
            q_lps=0.01,
            diameter_mm=0.01,
            cooling_w=1,
            sensible_w=1,
            latent_w=1,
            heating_w=1,
            t50_m=0.01,
            external_pa=0.1,
            coverage=0.005,
            throw_ratio=0.005,
        ).items():
            if not math.isclose(t[name], expected[name], abs_tol=tol):
                raise ValueError("Check " + r["key"] + " " + name)
        result.append(
            dict(
                key=r["key"],
                room=r["id"],
                indoor=row[0],
                outdoor=row[1],
                coords=coords,
                **expected,
            )
        )
    return result


def system(m, levels, rows, b, *, service_rooms=None):
    from .circuits import layout

    rooms = flatten(levels) if service_rooms is None else service_rooms
    nodes, ducts = layout(rooms, rows, b)
    floors = spaces.parse(m)
    return dict(
        nodes=nodes,
        ducts=ducts,
        levels=[context(lv, floors[lv["id"]]) for lv in levels],
    )


def audit(a, rooms, rows, b, receipt):
    direct = "balanced_ventilation" in a
    items, survey = verify_air(a, rooms, receipt, shared=direct)
    measured = []
    labels = []
    for r in rooms:
        if abs(survey["areas"][r["key"]] / r["net_area_m2"] - 1) > 0.01:
            raise ValueError("Room area " + r["key"])
    if "circuit_map" in a:
        rooms = [c["zone"] for c in a["circuit_map"]]
    for r, t in zip(rooms, rows, strict=True):
        k = r["key"]
        j = k[1:]
        s = items["S" + j]
        ret = items["R" + j]
        actual = dict(
            t,
            coords=s["xyz"][:2] + ret["xyz"][:2],
            q_lps=s["airflow"] / 3.6,
            diameter_mm=items["BS" + j]["mm"],
        )
        measured.append(actual)
        labels.append(f"{k}   D{actual['diameter_mm']:g}\r{s['airflow']:g} m3/h")
    if direct:
        from bsa.plant.service_topology import terminal_branches

        expect = [
            f"{k} D{items[branch]['mm']:g} {items[k]['airflow']:g} m3/h"
            for k, branch in terminal_branches(a).items()
        ]
        if sorted(expect) != sorted(" ".join(t.split()) for t in receipt["labels"]):
            raise ValueError("RVT ventilation or recirculation tags")
    elif sorted(labels) != sorted(receipt["labels"]):
        raise ValueError("RVT tags")
    return checked(rooms, measured, b, circuits=a.get("circuit_map"))
