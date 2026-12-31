"""Check observed DX and condensate inventories, geometry and connector flow directions."""

import math

from .drain_hydraulics import MIN_GRADE
from .service_topology import PIPE_TYPES


def close(value, target, tolerance=0.0002):
    return math.isclose(value, target, rel_tol=0, abs_tol=tolerance)


def compare(a, b, tol=0.0002):
    return math.dist(a, b) <= tol and len(a) == len(b) == 3


def trace(system, receipt):
    sv = receipt["services"]
    n = sv["items"]
    need = system["services"]
    ids = set(need["equipment"]) | set(need["pipes"])
    indoor = {v["a"] for v in need["pipes"].values()}
    if (
        set(n) != ids | indoor
        or len(ids) != sv["editable"]
        or sv["fields"] != ["Mark", "System Type", "Diameter", "Length", "Comments"]
        or len({v["uid"] for v in n.values()}) != len(n)
    ):
        raise ValueError("Incomplete pipe inventory or schedule")
    for key in ids | indoor:
        e = n[key]
        if e["mark"] != key or not e["uid"]:
            raise ValueError("Stale equipment identity " + key)
        if key in need["pipes"]:
            continue
        expected = system["nodes"][key] if key in indoor else need["equipment"][key]
        if (
            not compare(e["xyz"], expected["xyz"])
            or not math.cos(e["angle"] - expected["angle"]) > 0.999999
            or e["comment"] != expected["selection"]
            or len(e["ports"]) != len(expected["pipe_ports"])
            or (key in indoor and receipt["items"][key]["uid"] != e["uid"])
        ):
            raise ValueError("Check pipe equipment " + key)
    for key, s in need["pipes"].items():
        e = n[key]
        if e["penetrations"] != 0:
            raise ValueError("Unresolved wall or opening crossing " + key)
        if s["service"] == "C":
            run = math.dist(e["start"][:2], e["end"][:2])
            if run <= 0 or (e["start"][2] - e["end"][2]) / run < MIN_GRADE - 1e-8:
                raise ValueError("Condensate requires continuous fall " + key)
        if (
            not compare(e["start"], s["start"])
            or not compare(e["end"], s["end"])
            or not close(e["m"], math.dist(s["start"], s["end"]))
            or not close(e["nominal_mm"], s["nominal_mm"], 0.01)
            or not close(e["od_mm"], s["od_mm"], 0.01)
            or not close(
                e["bore_mm"],
                s.get("bore_mm", 20 if s["service"] == "C" else s["od_mm"] - 1.6),
                0.01,
            )
            or len(e["ports"]) != 2
            or e["system"] != PIPE_TYPES[s["service"]]
        ):
            raise ValueError("Reopened pipe geometry or service " + key)
        for peer, p in ((s["a"], e["start"]), (s["b"], e["end"])):
            for obj, other in [(key, peer), (peer, key)]:
                matches = [
                    c
                    for c in n[obj]["ports"]
                    if c["owners"] == [other]
                    and c["connected"]
                    and close(c["mm"], s["nominal_mm"], 0.01)
                    and compare(c["xyz"], p)
                ]
                if len(matches) != 1:
                    raise ValueError(f"Broken pipe connection {obj} to {other}")
                if obj == peer:
                    check_flow_direction(s, peer, key, matches[0])
    return n


def check_flow_direction(pipe, equipment, mark, observed):
    """Equipment connector settings. An unforced pipe curve may be bidirectional."""
    if pipe["service"] not in ("G", "L", "C") or equipment not in (
        pipe["a"],
        pipe["b"],
    ):
        raise ValueError(f"Unknown pipe endpoint {equipment} on {mark}")
    expected = "Bidirectional"
    if pipe["service"] == "C":
        expected = "Out" if equipment == pipe["a"] else "In"
    if observed.get("assigned_direction") != expected or (
        pipe["service"] == "C" and observed.get("direction") != expected
    ):
        raise ValueError(
            f"Pipe direction {equipment} on {mark} requires {expected}, "
            f"assigned {observed.get('assigned_direction')}, instantaneous {observed.get('direction')}"
        )
