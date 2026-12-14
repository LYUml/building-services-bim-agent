"""Trace explicitly named gravity runs in an independent Revit port inventory."""

import math
import re
from collections import defaultdict


# The same design screen as split_system.performance.drainage. The name locates
# candidates, not the design duty or the presence of a sanitary connection.
MIN_GRADE = 0.01
_NAME = re.compile(
    r"(?:(?:SS|CD)\s+)?(?:"
    r"(?:Gravity\s+)?Condensate(?:\s+Drain)?|(?:重力)?冷凝水"
    r")(?:\s*\d+)?",
    re.IGNORECASE,
)
_ABBREVIATION = re.compile(r"CD(?:\s*\d+)?", re.IGNORECASE)


def half_full_lph(bore_m, slope, manning_n):
    """Uniform half-full circular run, SI Manning coefficient. Excludes fittings."""
    if not all(
        type(x) in (int, float) and math.isfinite(x) and x > 0
        for x in (bore_m, slope, manning_n)
    ):
        raise ValueError("Invalid bore, slope or roughness")
    return (
        math.pi
        * bore_m**2
        / 8
        * (bore_m / 4) ** (2 / 3)
        * math.sqrt(slope)
        / manning_n
        * 3600000
    )


def inspect(owners, ports, pairs, warnings):
    """Use only reciprocal physical pairs already verified by continuity.inspect."""
    links = {}
    for a, b in pairs:
        links[a], links[b] = b, a
    ends = defaultdict(list)
    targets = set()
    ambiguous = defaultdict(list)
    for key, port in ports.items():
        if port["domain"] != "DomainPiping":
            continue
        ends[key[0]].append(key)
        name = (port.get("system") or "").strip()
        if _NAME.fullmatch(name):
            targets.add(key)
        elif _ABBREVIATION.fullmatch(name):
            ambiguous[port["system"]].append(key)

    def label(key):
        e = owners[key[0]]
        return dict(element=e["id"], mark=e["mark"], port=key[1])

    faults, pending, routes = [], [], []
    seen = set()

    def record(key, reason, *, fault=False, **info):
        (faults if fault else pending).append(dict(**label(key), reason=reason, **info))

    def follow(start):
        system = ports[start]["system"]
        at = start
        parts = []
        route_keys = {start}
        while True:
            other = links.get(at)
            if not other:
                record(at, "no verified physical pair")
                return
            if other in seen or other in route_keys:
                record(other, "loop or repeated passage")
                return
            route_keys.add(other)
            if ports[other].get("system") != system:
                record(other, "pipe system differs or is missing")
                return
            if math.dist(ports[at]["origin_m"], ports[other]["origin_m"]) > 1e-6:
                record(at, "offset at joint", peer=label(other))
            e = owners[other[0]]
            if e["role"] in ("MechanicalEquipment", "PlumbingFixtures"):
                if other[0] == start[0] or not any(
                    r["role"] == "PipeCurves" for r in parts
                ):
                    record(other, "no distinct endpoints joined by pipe")
                    return
                if ports[other].get("assigned_direction") != "In":
                    record(other, "unverified receiving direction")
                    return
                if ports[other].get("direction") != "In":
                    record(
                        other,
                        "receiving direction differs",
                        fault=ports[other].get("direction") is not None,
                    )
                break
            if (
                e["role"] not in ("PipeFitting", "PipeCurves")
                or len(ends[other[0]]) != 2
            ):
                record(other, "branch or unknown passage")
                return
            at = next(k for k in ends[other[0]] if k != other)
            if ports[at].get("system") != system:
                record(at, "service changes within passage")
                return
            route_keys.add(at)
            a, b = ports[other], ports[at]
            direction = [a.get("direction"), b.get("direction")]
            if None in direction:
                record(other, "unavailable passage direction")
            elif direction not in (["In", "Out"], ["Bidirectional", "Bidirectional"]):
                record(
                    other, "reversed or mixed direction", fault=True, observed=direction
                )
            x, y = a["origin_m"], b["origin_m"]
            run = math.dist(x[:2], y[:2])
            drop = x[2] - y[2]
            grade = drop / run if run > 1e-8 else None
            if e["role"] == "PipeCurves":
                axis = e.get("axis_m") or []
                if (
                    len(axis) != 2
                    or e.get("native_class") != "Pipe"
                    or not any(
                        math.dist(x, u) <= 1e-6 and math.dist(y, v) <= 1e-6
                        for u, v in (axis, axis[::-1])
                    )
                ):
                    record(other, "straight pipe axis unverified")
            if drop <= 0 or (grade is not None and grade < MIN_GRADE - 1e-8):
                record(
                    other,
                    "reverse or insufficient fall",
                    fault=True,
                    drop_m=drop,
                    horizontal_m=run,
                    gradient=grade,
                )
            parts.append(
                dict(
                    **label(other),
                    role=e["role"],
                    exit_port=at[1],
                    inlet_m=x,
                    outlet_m=y,
                    direction=direction,
                    horizontal_m=run,
                    drop_m=drop,
                    gradient=grade,
                    nominal_mm=e.get("diameter_mm"),
                )
            )
        seen.update(route_keys)
        grades = [p["gradient"] for p in parts if p["gradient"] is not None]
        routes.append(
            dict(
                system=system,
                source=label(start),
                receiver=label(other),
                segments=parts,
                minimum_gradient=min(grades, default=None),
                net_drop_m=ports[start]["origin_m"][2] - ports[other]["origin_m"][2],
            )
        )

    for key in sorted(targets):
        if owners[key[0]]["role"] != "MechanicalEquipment":
            continue
        p = ports[key]
        if p.get("assigned_direction") == "Out":
            if p.get("direction") != "Out":
                record(
                    key,
                    "source direction differs",
                    fault=p.get("direction") is not None,
                )
            follow(key)
    missed = defaultdict(list)
    for uid, port_id in sorted(targets - seen):
        missed[uid].append(port_id)
    for uid, numbers in missed.items():
        record((uid, numbers[0]), "untraced named ports", port_ids=numbers)

    # A short system name and even a Sanitary classification cannot distinguish
    # a gravity drain from a pumped discharge. Retain its ports for review.
    for name, keys in sorted(ambiguous.items()):
        record(
            min(keys),
            "confirm abbreviated service and drainage method",
            system=name,
            candidates=[
                dict(**label(k), classification=ports[k].get("classification"))
                for k in sorted(keys)
            ],
        )

    # Preserve all warning associations independently of geometric fall.
    system_ids = defaultdict(set)
    for k in sorted(targets):
        system_ids[ports[k]["system"]].add(owners[k[0]]["id"])
    for name, keys in sorted(ambiguous.items()):
        system_ids[name].update(owners[k[0]]["id"] for k in keys)
    leads = []
    for i, warning in enumerate(warnings):
        ids = {e["id"] for e in warning["failing"]}
        refs = {e["id"] for e in warning["references"]}
        for name, elements in system_ids.items():
            if ids & elements or refs & elements or warning["system_name_hint"] == name:
                leads.append(
                    dict(
                        system=name,
                        ambiguous_service=name in ambiguous,
                        warning_index=i,
                        failing=sorted(ids & elements),
                        references=sorted(refs & elements),
                        name_hint=warning["system_name_hint"] == name,
                    )
                )
    return dict(
        scope="Named condensate lines including explicit gravity labels and 冷凝水. "
        "Bare CD names are review leads only and excluded from named and untraced counts. "
        "Gravity screen at BSA study slope. Fitting chords only. Review every host warning. "
        "No certification of receiver, invert, pump, hydraulic capacity, code or field operation.",
        minimum_design_gradient=MIN_GRADE,
        named_ports=len(targets),
        ambiguous_ports=sum(map(len, ambiguous.values())),
        untraced_ports=len(targets - seen),
        routes=routes,
        faults=faults,
        pending=pending,
        warning_leads=leads,
    )
