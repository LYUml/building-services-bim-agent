"""Build the split schematic register from reopened ports, schedules and services."""

from collections import defaultdict
from math import dist, fsum, isclose


def matching(actual, expected, mark, tolerance=0.0036):
    if not isclose(actual, expected, rel_tol=0, abs_tol=tolerance):
        raise ValueError("Schematic duty or size mismatch at " + mark)


def trace(items, start, end, via, lps):
    """Follow positive airflow, with reciprocal joints and one fan per path."""
    seen = []
    key = start
    expected = lps * 3.6
    if not expected > 0:
        raise ValueError("No design airflow at " + key)
    while True:
        if key in seen or key not in items:
            raise ValueError("Missing or repeated path component " + key)
        part = items[key]
        ports = part["ports"]
        if len(ports) != (1 if key in (start, end) else 2) or part["mark"] != key:
            raise ValueError("Branch or ambiguous air component " + key)
        if part["category"] in ("Ducts", "Air Terminals"):
            matching(part["displayed_flow"]["m3h"], expected, key)
        seen.append(key)
        if key == end:
            break
        outgoing = [p for p in ports if p["direction"] == "Out"]
        if (
            len(outgoing) != 1
            or not outgoing[0]["connected"]
            or len(outgoing[0]["owners"]) != 1
        ):
            raise ValueError("Missing directed outlet " + key)
        port = outgoing[0]
        matching(port["flow"], expected, key)
        next_key = port["owners"][0]
        reverse = [
            q
            for q in items.get(next_key, {}).get("ports", [])
            if q["owners"] == [key] and q["connected"] and q["direction"] == "In"
        ]
        if len(reverse) != 1 or not dist(port["xyz"], reverse[0]["xyz"]) < 0.0002:
            raise ValueError("Missing reciprocal inlet " + key + " to " + next_key)
        matching(reverse[0]["flow"], expected, next_key)
        matching(reverse[0]["mm"], port["mm"], next_key, 0.01)
        key = next_key
    if [k for k in seen[1:-1] if items[k]["category"] == "Mechanical Equipment"] != [
        via
    ]:
        raise ValueError("Path misses the designated equipment " + via)
    cut = seen.index(via)

    def segment(keys):
        runs = [k for k in keys if items[k]["category"] == "Ducts"]
        if not runs:
            raise ValueError("No connecting duct at " + via)
        diameter = items[runs[0]]["mm"]
        for k in runs:
            matching(items[k]["mm"], diameter, k, 0.01)
            if not diameter > 0:
                raise ValueError("Missing duct diameter " + k)
            for port in items[k]["ports"]:
                matching(port["mm"], diameter, k, 0.01)
        return dict(marks=runs, diameter_mm=diameter)

    return dict(
        path=seen,
        fan=via,
        lps=items[start if items[start]["category"] == "Air Terminals" else end][
            "displayed_flow"
        ]["m3h"]
        / 3.6,
        entering=segment(seen[1:cut]),
        leaving=segment(seen[cut + 1 : -1]),
    )


def outside(vent, annual, items):
    from . import sanitary

    sanitary.balance(vent)
    zones = defaultdict(dict)
    for mark, c in vent.get("circuits", {}).items():
        entry = c["entry"]
        k = entry["zone"]
        side = entry["code"]
        label = mark if entry.get("sanitary") else side
        if side not in ("S", "X") or mark != entry["terminal"] or label in zones[k]:
            raise ValueError("Ambiguous room ventilation register " + k)
        q = c["read_lps"]
        start, end = (entry["hood"], mark) if side == "S" else (mark, entry["hood"])
        zones[k][label] = dict(
            **trace(items, start, end, entry["fan"], q),
            clean_pa=c["duty"]["required_pa"],
            loaded_pa=c["duty"]["loaded_pa"],
        )
        if entry.get("sanitary"):
            zones[k][label].update(
                transfer=entry["transfer"]["probe"], room=entry["room"]
            )
    expected = set(annual["base"]["zones"]) if vent else set()
    if set(zones) != expected or any(
        not {"S", "X"}.issubset(paths) for paths in zones.values()
    ):
        raise ValueError("Unpaired outdoor air paths")
    for zone, paths in zones.items():
        target = annual["base"]["zones"][zone]["program"]["min_on_lps"]
        matching(paths["S"]["lps"], target, zone, 0.001)
        matching(
            fsum(v["lps"] for k, v in paths.items() if k != "S"), target, zone, 0.001
        )
    return zones


def register(m, plotted, service, receipt, annual):
    air = receipt["items"]
    pipes = receipt["services"]["items"]
    pairs = outside(service.get("balanced_ventilation", {}), annual, air)
    zones = defaultdict(list)
    panels = {}
    ids = {}
    for i, level in enumerate(plotted, 1):
        for r in level["rooms"]:
            key = r["key"]
            zone = r.get("zone_key", key)
            if (
                zone != service["rooms"][key].get("zone_key", key)
                or key in panels
                or ids.setdefault(zone, r["id"]) != r["id"]
            ):
                raise ValueError("Inconsistent thermal room on schematic " + key)
            panels[key] = i
            zones[zone].append(key)
    if set(panels) != set(service["rooms"]) or set(zones) != set(
        annual["base"]["zones"]
    ):
        raise ValueError("Unmapped space or circuit on schematic")
    used = []
    rows = []
    for zone, keys in sorted(zones.items()):
        keys = sorted(keys)
        vents = pairs.get(zone, {})
        for branch in vents.values():
            used.extend(branch["path"])
        total = fsum(service["rooms"][k]["air"]["balanced_lps"] for k in keys)
        for i, k in enumerate(keys):
            j = k[1:]
            data = service["rooms"][k]
            fan = data["air"]
            unit = "U" + j
            loop = trace(air, "R" + j, "S" + j, unit, fan["balanced_lps"])
            used.extend(loop["path"])
            if air[unit]["uid"] != pipes[unit]["uid"]:
                raise ValueError("Different pipe and air unit " + unit)
            # audit.trace has verified assigned pipe directions and every joint.
            links = {}
            for kind in "LGC":
                mark = kind + j
                pipe = pipes[mark]
                other = ("T" if kind == "C" else "O") + j
                if sorted(
                    p["owners"] for p in pipe["ports"] if p["connected"]
                ) != sorted([[unit], [other]]):
                    raise ValueError("Wrong service endpoint " + mark)
                links[kind] = dict(
                    pipe=mark,
                    end=other,
                    od_mm=pipe["od_mm"],
                    dn=pipe["nominal_mm"],
                    length_m=pipe["m"],
                )
            rows.append(
                dict(
                    key=k,
                    zone=zone,
                    identifier=ids[zone],
                    room=m.get("ifc_rooms", {})
                    .get(ids[zone], {})
                    .get("number", ids[zone]),
                    plan=f"M-{panels[k]:03d}",
                    section=f"M-{500 + panels[k]:03d}",
                    position=i + 1,
                    count=len(keys),
                    total_lps=total,
                    air=loop,
                    ventilation=vents if i == 0 else {},
                    fan_pa=fan["fan_pa"],
                    trim_pa=fan["trim_pa"],
                    dirty_lps=fan["dirty_lps"],
                    unit_type=air[unit]["selection"],
                    pipes=links,
                    fall_mm=data["condensate"]["fall_mm"],
                    slope=data["condensate"]["slope"],
                )
            )
    if len(used) != len(set(used)) or set(air) != set(used):
        raise ValueError("Duplicate or missing air path on schematic")
    return rows
