"""Recalculate window exposure and simultaneous wind screens from raw evidence."""

import csv
from datetime import datetime, timedelta
import math

import ifcopenshell
import ifcopenshell.geom as geom
import ifcopenshell.util.shape as shape
import numpy as np
import shapely as sh
from shapely.affinity import rotate

from parity import read, require, sha


def windows(path):
    model = ifcopenshell.open(str(path))
    (azimuth,) = {
        round(math.degrees(math.atan2(*x.TrueNorth.DirectionRatios[:2])), 9)
        for x in model.by_type(
            "IfcGeometricRepresentationContext", include_subtypes=False
        )
        if x.TrueNorth
    }
    settings = geom.settings()
    settings.set("use-world-coords", True)
    results = {}
    for w in model.by_type("IfcWindow"):
        (fill,) = w.FillsVoids
        obj = fill.RelatingOpeningElement
        solid = geom.create_shape(settings, obj)
        vertices = shape.get_vertices(solid.geometry)
        xy = sh.MultiPoint(vertices[:, :2]).convex_hull
        low, high = map(float, (min(vertices[:, 2]), max(vertices[:, 2])))
        require(
            xy.area > 0
            and high > low
            and abs(xy.area * (high - low) - shape.get_volume(solid.geometry)) < 1e-6,
            "Non-prismatic window " + w.GlobalId,
        )
        results["o" + str(w.id())] = (rotate(xy, azimuth, origin=(0, 0)), low, high)
    require(results, "Missing window evidence")
    return results


def station(epw, cfg):
    require(epw and sha(epw) == cfg["epw_sha256"], "Station fingerprint")
    with epw.open(encoding="latin1", newline="") as f:
        records = list(csv.reader(f))
    require(len(records) == 8768 and records[0][0] == "LOCATION", "Incomplete station")
    bearings = []
    for i, row in enumerate(records[8:]):
        at = datetime(2025, 1, 1) + timedelta(hours=i)
        d, s = map(float, row[20:22])
        require(
            [at.month, at.day, at.hour + 1] == list(map(int, row[1:4]))
            and 0 <= s <= 40
            and 0 <= d <= 360,
            "Station hours",
        )
        if s > 0:
            bearings.append(d)
    require(bearings, "All hours calm")
    return np.asarray(bearings), dict(
        city=records[0][1], country=records[0][3], station_id=records[0][5]
    )


def close(a, b):
    return math.isclose(a, b, abs_tol=1e-6)


def inventory(source, items):
    roles = {}
    for k, n in source["nodes"].items():
        if n["kind"] != "hood":
            continue
        (system,) = [
            c["system"]
            for c in source["circuits"].values()
            for d in c["ducts"].values()
            if k in (d["a"], d["b"])
            and (
                (c["system"] == "OA" and k == d["a"])
                or (c["system"] == "EA" and k == d["b"])
            )
        ]
        roles[k] = (system, n)
    for group in source["services"].values():
        if "dx" in group:
            dx = group["dx"]
            roles[dx["target"]] = ("outdoor", dx)
    require(
        {v[0] for v in roles.values()} == {"OA", "EA", "outdoor"},
        "Exterior role coverage",
    )
    sources = {}
    for k, (role, n) in roles.items():
        obj = items[k]
        name = n["selection"]
        require(obj["comment"] == name and not obj["pinned"], "Exterior selection " + k)
        size = n["size"]
        xyz = obj["origin_m"]
        verts = obj["service_body"]["vertices_m"]
        # Verify full outdoor casing and hood body inside the coordination envelope.
        inset = 0 if role == "outdoor" else 0.012
        radii = [v / 2 - inset for v in size]
        theta = (
            n["angle"]
            if role != "outdoor"
            else next(
                source["nodes"][key]["angle"]
                for key, s in source["services"].items()
                if s.get("dx", {}).get("target") == k
            )
        )
        c, s = math.cos(theta), math.sin(theta)
        for i in (-1, 1):
            for j in (-1, 1):
                for h in (-1, 1):
                    x, y, z = xyz
                    u, v = i * radii[0], j * radii[1]
                    target = [x + u * c - v * s, y + u * s + v * c, z + h * radii[2]]
                    require(
                        any(math.dist(p, target) < 1e-5 for p in verts),
                        "Outdoor envelope " + k,
                    )
        sources[k] = dict(
            role=role,
            selection=name,
            xyz=xyz,
            size=size,
            lwa=source["exterior"]["powers_dba"][role][name],
        )
    return sources


def energy_at(geometry, source, cfg):
    area, low, high = geometry
    x, y, z = source["xyz"]
    radius = math.hypot(area.distance(sh.Point(x, y)), max(0, low - z, z - high))
    require(radius >= cfg["near_m"] - 1e-7, "Point source near field")
    return radius, 10 ** (source["lwa"] / 10) * cfg["directivity"] / (
        4 * math.pi * radius**2
    )


def downwind(a, b, bearings, shift):
    x, y, z = [v - u for u, v in zip(a["xyz"], b["xyz"], strict=True)]
    width = sum(math.hypot(*e["size"][:2]) / 2 for e in (a, b))
    length = math.hypot(x, y)
    require(length > width, "Unresolved intake intersection")
    bearing = math.degrees(math.atan2(-x, -y))
    angle = math.degrees(math.asin(min(1, (width + 1e-9) / length)))
    hours = [
        int(
            np.count_nonzero(
                np.abs((bearings + s - bearing + 180) % 360 - 180) <= angle
            )
        )
        for s in shift
    ]
    return length - width, z, hours


def check_route(source, items, sources, rec, bearings, study, trial):
    cfg = source["exterior"]
    groups = {
        e["dx"]["target"]: e["dx"] for e in source["services"].values() if "dx" in e
    }
    runs = trial["runs_m"]
    require(runs.keys() == groups.keys(), "Option plant inventory")
    changed = dict(sources)
    for name, g in groups.items():
        length = runs[name]
        require(
            any(close(length, m) for m in g["runs_m"])
            and g["minimum_m"] - 1e-6 <= length <= g["maximum_m"] + 1e-6,
            "Unexpected run length",
        )
        centres = []
        for code in ("L", "G"):
            a, b = items[g[code]["mark"]]["axis_m"]
            actual = math.dist(a, b)
            if trial["selected"]:
                require(close(actual, length), "Option differs from issued pipe")
            centres.append(
                [
                    p + (v - u) * (length / actual - 1)
                    for p, u, v in zip(sources[name]["xyz"], a, b, strict=True)
                ]
            )
        require(math.dist(*centres) < 1e-5, "Inconsistent alternative position")
        changed[name] = dict(sources[name], xyz=centres[0])
    levels = {
        w: 10
        * math.log10(math.fsum(energy_at(geom, v, cfg)[1] for v in changed.values()))
        for w, geom in rec.items()
    }
    align = [
        downwind(a, b, bearings, study["shifts_deg"])
        for a in changed.values()
        if a["role"] != "OA"
        for b in changed.values()
        if b["role"] == "OA"
    ]
    peak = max(levels.values())
    gap = min(a[0] for a in align)
    maximum = max(max(a[2]) for a in align)
    ok = (
        peak <= cfg["limit_dba"] - cfg["reserve_db"] + 1e-7
        and gap >= cfg["intake_gap_m"] - 1e-7
        and maximum <= cfg["max_aligned_h"]
    )
    require(
        close(peak, trial["peak_dba"])
        and close(peak, levels[trial["critical"]])
        and close(gap, trial["minimum_gap_m"])
        and maximum == trial["maximum_h"]
        and ok is trial["selected"],
        "Incorrect alternative",
    )
    return changed, peak, gap, maximum, ok


def relocation(source, items, sources, rec, bearings, plan, printed):
    record = plan["facade_recovery"]
    original = record["before"]
    results = record["trials"]
    require(
        results
        and results[-1].get("selected") is True
        and all(t.get("reason") and not t.get("selected") for t in results[:-1]),
        "Incomplete relocation log",
    )
    row = results[-1]
    room = row["room"]
    allowed = plan["room_layout"]["issued"][room]["ventilation"]
    moved = row["moved"]
    require(
        moved
        and moved.keys() <= {allowed[k]["hood"] for k in ("intake", "extract")}
        and original["selected"] is False
        and original["reason"]
        and original["sources"].keys() == sources.keys(),
        "Unbound facade change",
    )
    issued = plan["exterior"]
    initial = dict(sources)
    for mark, xyz in moved.items():
        old = original["sources"][mark]["xyz"]
        require(
            math.dist(xyz, sources[mark]["xyz"]) < 1e-5
            and math.dist(xyz, old) > 1e-5
            and close(xyz[2], old[2]),
            "Hood coordinate " + mark,
        )
        initial[mark] = dict(initial[mark], xyz=old)
    air = allowed["intake"]
    if air["hood"] in moved and "dx" in source.get("services", {}).get(
        air.get("unit"), {}
    ):
        target = source["services"][air["unit"]]["dx"]["target"]
        origin = sources[target]["xyz"]
        earlier = initial[air["hood"]]["xyz"]
        initial[target] = dict(
            initial[target],
            xyz=[
                a + b - c
                for a, b, c in zip(origin, earlier, moved[air["hood"]], strict=True)
            ],
        )
    revised, peak, gap, maximum, ok = check_route(
        source, items, initial, rec, bearings, issued, original
    )
    require(not ok, "Accepted position recorded as a hold")
    for name, obj in revised.items():
        earlier = original["sources"][name]
        if obj["selection"] != earlier["selection"]:
            layout = plan["room_layout"]
            require(
                any(
                    "reselection" in group
                    and layout["issued"][key]["plant"]["targets"]["dx"] == name
                    and group["dx"]["selection"] == earlier["selection"]
                    and layout["rooms"][key]["plant_choice"].get("upgrade")
                    == obj["selection"]
                    for key, group in layout["brief"]["plant"].items()
                ),
                "Unexpected product substitution on facade " + name,
            )
            obj = dict(obj, selection=earlier["selection"])
        require(
            dict(obj, xyz=earlier["xyz"]) == earlier
            and math.dist(earlier["xyz"], obj["xyz"]) < 1e-5,
            "Original geometry or sound power changed " + name,
        )
    printed(["Facade relocation"])
    for mark in sorted(moved):
        for label, case, runs in (
            ("Rejected", original, original["runs_m"]),
            ("Issued", issued, issued["options"][-1]["runs_m"]),
        ):
            printed(
                [
                    label,
                    mark,
                    *[f"{v:.3f}" for v in case["sources"][mark]["xyz"][:2]],
                    f"{2 * sum(runs.values()):.3f}",
                    f"{case['peak_dba']:.3f}",
                    str(case["maximum_h"]),
                ]
            )
    return dict(
        room=room,
        moved=sorted(moved),
        rejected_dba=peak,
        rejected_h=maximum,
        minimum_gap_m=gap,
    )


def alternatives(source, items, sources, rec, bearings, study, printed):
    """Translate the reopened outdoor casing along both measured pipe axes."""
    options = study["options"]
    require(
        options
        and sum(row["selected"] for row in options) == 1
        and options[-1]["selected"] is True,
        "Outdoor decision",
    )
    checked = []
    seen = set()
    for i, trial in enumerate(options, 1):
        runs = trial["runs_m"]
        key = tuple(sorted(runs.items()))
        require(key not in seen, "Repeated option")
        seen.add(key)
        _, peak, gap, maximum, ok = check_route(
            source, items, sources, rec, bearings, study, trial
        )
        copper = 2 * sum(runs.values())
        printed(
            [
                str(i),
                f"{copper:.3f}",
                trial["critical"],
                f"{peak:.3f}",
                f"{gap:.3f}",
                str(maximum),
                "Selected" if ok else "Rejected",
            ]
        )
        checked.append(
            dict(
                copper_m=copper,
                peak_dba=peak,
                maximum_h=maximum,
                minimum_gap_m=gap,
                selected=ok,
            )
        )
    return checked


def verify(model, source, folder, issue, items, fields, epw):
    plan_path = folder / "plan.json"
    require(sha(plan_path) == issue["plan_sha256"], "Exterior plan binding")
    plan = read(plan_path)
    cfg = source["exterior"]
    if "room_layout" in plan:
        require(
            cfg
            == read(folder / "layout.json")["exterior"]
            == plan["room_layout"]["brief"]["exterior"],
            "Exterior specification",
        )
    r = plan["exterior"]
    checks = issue["checks"]["exterior"]
    require(
        r["criteria"] == cfg
        and r["target_dba"] == cfg["limit_dba"]
        and r["reserved_db"] == cfg["reserve_db"]
        and all(
            z[k] is False
            for z in (r, checks)
            for k in ("field_verified", "reentry_verified")
        ),
        "Exterior limits and scope",
    )

    def printed(row):
        require(
            any(fields[i : i + len(row)] == row for i in range(len(fields))),
            "Missing exterior report row " + " ".join(row),
        )

    bearings, station_info = station(epw, cfg)
    require(station_info == r["station"], "Station identity")
    ident = (
        " ".join(" ".join(station_info.values()).split())
        .encode("ascii", "replace")
        .decode()[:60]
        or "See EPW"
    )
    printed(["Outdoor routes / " + ident])
    sources = inventory(source, items)
    require(sources.keys() == r["sources"].keys(), "Missing exterior emitters")
    for k, v in sources.items():
        prior = r["sources"][k]
        require(
            dict(v, xyz=prior["xyz"]) == prior
            and math.dist(v["xyz"], prior["xyz"]) < 1e-6,
            "Changed exterior source " + k,
        )
    rec = windows(model)
    observed = {v["id"]: v for v in r["windows"]}
    require(
        observed.keys() == rec.keys() and len(observed) == len(r["windows"]),
        "Window coverage",
    )
    levels = {}
    for key, (area, low, high) in rec.items():
        row = observed[key]
        prism = row["prism"]
        require(
            area.symmetric_difference(sh.from_wkt(prism["wkt"])).area < 1e-6
            and close(prism["low"], low)
            and close(prism["high"], high)
            and row["contributions_dba"].keys()
            == row["distances_m"].keys()
            == sources.keys(),
            "Window prism or source inventory " + key,
        )
        watts = {}
        ranges = {}
        for k, v in sources.items():
            radius, watts[k] = energy_at((area, low, high), v, cfg)
            ranges[k] = radius
            require(
                radius >= cfg["near_m"] - 1e-7 and close(row["distances_m"][k], radius),
                "Near field " + k,
            )

            require(
                close(10 * math.log10(watts[k]), row["contributions_dba"][k]),
                "Window contribution " + key,
            )
        combined = 10 * math.log10(math.fsum(watts.values()))
        budget = cfg["limit_dba"] - cfg["reserve_db"]
        levels[key] = combined
        require(
            close(combined, row["total_dba"]) and combined <= budget + 1e-7,
            "Window budget " + key,
        )
        printed(
            [
                key,
                f"{min(ranges.values()):.3f}",
                max(watts, key=watts.get),
                f"{10 * math.log10(max(watts.values())):.3f}",
                f"{combined:.3f}",
                f"{budget - combined:.3f}",
            ]
        )
    peak = max(levels.values())
    critical = r["critical"]
    require(
        close(levels[critical], peak)
        and all(
            z["critical"] == critical
            and close(z["peak_dba"], peak)
            and close(z["headroom_db"], budget - peak)
            for z in (checks, r)
        ),
        "Critical window",
    )
    printed([f"Window {critical} / {peak:.3f} dBA / {budget - peak:.3f} dB remaining"])
    for k, v in sources.items():
        row = observed[critical]
        printed(
            [
                k,
                v["role"],
                f"{v['lwa']:g}",
                f"{row['distances_m'][k]:.3f}",
                f"{row['contributions_dba'][k]:.3f}",
                critical,
            ]
        )
    printed(["EPW SHA256 " + cfg["epw_sha256"]])
    shift = [-10, -5, 0, 5, 10]
    require(r["shifts_deg"] == shift, "Wind shift angles")
    paths = {(p["source"], p["intake"]): p for p in r["paths"]}
    expect = {
        (k, j)
        for k, v in sources.items()
        for j, t in sources.items()
        if v["role"] != "OA" and t["role"] == "OA"
    }
    require(
        paths.keys() == expect and len(paths) == len(r["paths"]), "Intake pair coverage"
    )
    counts = []
    clearances = []
    for (k, j), row in paths.items():
        a, b = sources[k], sources[j]
        gap, z, hours = downwind(a, b, bearings, shift)
        require(
            gap > 0
            and gap >= cfg["intake_gap_m"] - 1e-7
            and close(row["gap_m"], gap)
            and close(row["rise_m"], z),
            "Intake gap " + j,
        )

        require(
            hours == row["hours"]
            and max(hours) == row["worst_h"] <= cfg["max_aligned_h"],
            "Intake station hours " + k + " " + j,
        )
        printed([k, j, f"{gap:.3f}", f"{z:.3f}", *map(str, hours), str(max(hours))])
        counts.extend(hours)
        clearances.append(gap)
    maximum = max(counts)
    calm = 8760 - len(bearings)
    require(
        all(
            z["maximum_h"] == maximum
            and z["calm_h"] == calm
            and close(z["minimum_gap_m"], min(clearances))
            for z in (r, checks)
        ),
        "Exposure summary",
    )
    printed(
        [
            f"Maximum alignment {maximum} h / Project ceiling {cfg['max_aligned_h']} h per pair"
        ]
    )
    return dict(
        options=alternatives(source, items, sources, rec, bearings, r, printed),
        **(
            dict(
                relocation=relocation(
                    source, items, sources, rec, bearings, plan, printed
                )
            )
            if "facade_recovery" in plan
            else {}
        ),
        windows=len(rec),
        sources=len(sources),
        critical=critical,
        peak_dba=peak,
        maximum_h=maximum,
        calm_h=calm,
        minimum_gap_m=min(clearances),
        pairs=len(paths),
        site_verified=False,
    )
