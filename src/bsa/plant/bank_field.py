"""Create the shared-system measurement plan from actual issued air terminals."""

import math
import shapely as sh
from bsa.field import spaces
from bsa.split_system.field_checks import CRITERIA, HEIGHTS_M, STATIONS
from bsa.split_system.field_stations import traverse

SCHEMA = "bsa.shared-measurements/1"
FILE = "air-test.json"


def stations(room, scene):
    free = spaces.polygon(room)
    columns = [
        e["p"]
        for e in scene
        if e["kind"] == "COLUMN"
        and e["z"] < room["z"] + max(HEIGHTS_M)
        and e["z"] + e["h"] > room["z"]
    ]
    if columns:
        free = free.difference(sh.union_all(columns))
        if free.is_empty or free.area < 1e-5:
            return []
    return traverse(dict(room, wkt=free.wkt))


def takeoffs(net, service, side):
    """Order terminal taps by upstream mains, ignoring in-line accessories."""
    paths = service["paths"]
    ducts = net["ducts"]
    result = []
    for mark, path in paths.items():
        current = service["root"]
        mains = []
        branches = []
        heaters = []
        for i, k in enumerate(path):
            d = ducts[k]
            entry, exit_node = (d["a"], d["b"]) if side == "S" else (d["b"], d["a"])
            if entry != current:
                raise ValueError("Discontinuous test path " + mark)
            current = exit_node
            if net["nodes"][current]["kind"] == "heater":
                heaters.append(current)
            if d["role"] == "main" and not branches:
                mains.append(k)
            elif d["role"] == "runout" and mains:
                branches.append(k)
            elif i != 0 or d["role"] != "weather":
                raise ValueError("Unsupported tap sequence at " + mark)
        if not branches or current != mark:
            raise ValueError("Missing branch to " + mark)
        result.append((tuple(mains), mark, branches, heaters))
    ordered = sorted(result, key=lambda r: (len(r[0]), r[0], r[1]))
    prior = ()
    for mains, mark, branches, heaters in ordered:
        if mains[:-1] != prior:
            raise ValueError(
                "Shared schematic requires successive air main taps at " + mark
            )
        prior = mains
        expected = math.fsum(
            ducts[e[-1]]["q"] for e in paths.values() if mains[-1] in e
        )
        if not abs(expected - ducts[mains[-1]]["q"]) < 0.05:
            raise ValueError("Inconsistent main volume at " + mains[-1])
        yield mark, mains[-1], branches, heaters


def measurement_plan(model, live, receipt, hashes):
    scene = spaces.parse(model)
    by_zone = {r["key"]: r for r in model["zones"]}
    items = receipt["items"]
    rooms = {}
    units = {}
    seen = set()

    def identity(mark):
        element = items[mark]
        uid = element["uid"]
        if not uid or uid in seen or element["mark"] != mark:
            raise ValueError("Duplicate or inconsistent measurement reference " + mark)
        seen.add(uid)
        return uid

    for bank in live["banks"]:
        net = bank["network"]
        tag = bank["tag"]
        ah = "AH" + tag
        sides = bank["performance"]["sides"]
        systems = {}
        for key, row in bank["rooms"].items():
            if key in rooms:
                raise ValueError("Multiple air handlers assigned to " + key)
            zone = by_zone[key]
            if zone["id"] != row["id"]:
                raise ValueError("Zone identity differs " + key)
            rooms[key] = dict(
                id=row["id"],
                number=str(model["ifc_rooms"][row["id"]]["number"]),
                unit=ah,
                required_outdoor_lps=row["duty"]["program"]["outdoor_lps"],
                target_lps=row["flow_lps"],
                control_c=None,
                traverse=stations(zone, scene[zone["floor"]]),
            )
        for side in "SE":
            service = sides[side]
            hood = service["root"]
            outside = "D" + hood
            weather = net["ducts"][outside]
            marks = {}
            for k, main, branches, heaters in takeoffs(net, service, side):
                path = service["paths"][k]
                branch = path[-1]
                zone = net["roles"][k]
                duty = items[k]["airflow"]
                if (
                    not k.startswith(side)
                    or zone not in bank["rooms"]
                    or len(path) < 3
                    or path[0] != outside
                    or not duty > 0
                    or abs(net["ducts"][branch]["q"] - duty) > 0.05
                    or k not in (net["ducts"][branch]["a"], net["ducts"][branch]["b"])
                ):
                    raise ValueError("Terminal measurement path differs at " + k)
                marks[k] = dict(
                    uid=identity(k),
                    zone=zone,
                    xyz_m=items[k]["xyz"],
                    target_lps=duty / 3.6,
                    flow_lps=None,
                    main=main,
                    branch=branch,
                    main_mm=net["ducts"][main]["mm"],
                    branch_mm=net["ducts"][branch]["mm"],
                    main_lps=net["ducts"][main]["q"] / 3.6,
                    runouts=branches,
                    heaters={
                        name: dict(
                            uid=identity(name), watts=net["nodes"][name]["heater_w"]
                        )
                        for name in heaters
                    },
                    path_pa=service["path_pa"][k],
                    balance_pa=service["balance_pa"][k],
                    zeta=service["balance_zeta"][k],
                )
            for key, row in bank["rooms"].items():
                selected = [m["target_lps"] for m in marks.values() if m["zone"] == key]
                if (
                    len(selected) != row["count"]
                    or abs(math.fsum(selected) - row["flow_lps"]) > 0.01
                ):
                    raise ValueError(
                        "Check terminal distribution " + side + " / " + key
                    )
            if (
                not marks
                or abs(
                    math.fsum(v["target_lps"] for v in marks.values()) * 3.6
                    - service["q_m3h"]
                )
                > 0.05
            ):
                raise ValueError("Air handler volume mismatch " + ah)
            systems[side] = dict(
                target_lps=service["q_m3h"] / 3.6,
                required_pa=service["required_pa"],
                available_pa=bank["performance"]["limits_pa"][side],
                index_mark=service["critical"],
                flow_lps=None,
                static_pa=None,
                terminals=marks,
                weather=dict(
                    mark=hood,
                    uid=identity(hood),
                    target_lps=weather["q"] / 3.6,
                    flow_lps=None,
                    diameter_mm=weather["mm"],
                ),
            )
        if "loaded" in bank["performance"]:
            for code, test in bank["performance"]["loaded"]["sides"].items():
                systems[code]["loaded_pa"] = test["required_pa"]
                systems[code]["filter_pa"] = test["added_pa"]
        units[ah] = dict(uid=identity(ah), sides=systems)
    extra = {}
    if "separate_exhaust" in live:
        system = live["separate_exhaust"]
        for tag, circuit in system["circuits"].items():
            e = circuit["entry"]
            duty = circuit["duty"]
            record = dict(
                **e,
                uid=identity(tag),
                fan_uid=identity(e["fan"]),
                hood_uid=identity(e["hood"]),
                xyz_m=items[tag]["xyz"],
                selection=duty["fan"],
                required_pa=duty["required_pa"],
                loaded_pa=duty["loaded_pa"],
                available_pa=duty["available_pa"],
                reserve_pa=duty["reserve_pa"],
            )
            if e["code"] == "X":
                pair = system["transfers"][e["guid"]]
                record.update(
                    donor=pair["donor"],
                    door=pair["transfer"]["door"],
                    centre_m=pair["transfer"]["centre_m"],
                    transfer_pa=duty["transfer_pa"],
                )
            extra[tag] = record
    if (
        rooms.keys() != by_zone.keys()
        or not rooms
        or {k for k, t in items.items() if t["category"] == "Air Terminals"}
        != extra.keys()
        | {
            k
            for u in units.values()
            for s in u["sides"].values()
            for k in s["terminals"]
        }
    ):
        raise ValueError("Incomplete shared measurement plan")
    return dict(
        schema=SCHEMA,
        basis={k: hashes[k] for k in ("Model", "Brief", "Revit", "Readback", "Duties")},
        conditions=(
            "Steady cooling, constant volume. Use separate clean and loaded logs. Same timestamp for all channels. XY survey metres, Z of traverses above finished floor."
            if "loaded_pa" in systems["S"]
            else "Steady cooling, design fan settings, clean filters. Same timestamp for all channels. XY survey metres, Z of traverses above finished floor."
        ),
        criteria=CRITERIA,
        **({"separate_exhaust": extra} if extra else {}),
        units=units,
        rooms=rooms,
        measured=False,
        scope="Commissioning targets only. Check physical access, meter locations, calibration and mixing independently.",
    )


def summary(plan):
    separate = plan.get("separate_exhaust", {})
    return dict(
        **(
            dict(
                separate_fans=len(separate),
                transfers=sum(row["code"] == "X" for row in separate.values()),
            )
            if separate
            else {}
        ),
        handlers=len(plan["units"]),
        zones=len(plan["rooms"]),
        terminals=len(separate)
        + sum(
            len(s["terminals"])
            for u in plan["units"].values()
            for s in u["sides"].values()
        ),
        points=sum(len(r["traverse"]) for r in plan["rooms"].values()),
        incomplete=[
            key for key, r in plan["rooms"].items() if len(r["traverse"]) != STATIONS
        ],
        measured=False,
    )
