"""Reconstruct the outdoor, refrigerant and condensate checks from native documents."""

import math
from bsa.field import spaces
from .performance import DATA
from .installation import check_room
from . import facade, sound, transit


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
            if run <= 0 or (e["start"][2] - e["end"][2]) / run < 0.01 - 1e-8:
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
            or e["system"]
            != {"C": "SS Condensate", "L": "SS Liquid", "G": "SS Gas"}[s["service"]]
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


def review(model, b, levels, system, rows, receipt):
    n = trace(system, receipt)
    by = {r["key"]: r for r in rows}
    if set(system.get("service_routes", {})) != set(by):
        raise ValueError("Incomplete survey routes for reopened split services")
    measured = receipt["survey"].get("service_openings", {})
    if set(measured) != {
        k for k, route in system["service_routes"].items() if "transit" in route["slot"]
    }:
        raise ValueError("Reopened partition inventory")
    source = spaces.parse(model)
    survey = facade.Survey(source, model.get("facade_context"))
    acoustic = {}
    results = {}
    combined = b["split"].get("all_storeys") and len(levels) > 1
    active = {}
    for level in levels:
        units = {}
        rooms = level["rooms"]
        if "circuit_map" in system:
            rooms = [
                dict(c["parent"], key=c["zone"]["key"])
                for c in system["circuit_map"]
                if c["parent"]["floor"] == level["id"]
            ]
        for room in rooms:
            t = by[room["key"]]
            j = t["key"][1:]
            name = "O" + j
            product = DATA["devices"][t["indoor"]]
            device = next(d for d in b["devices"] if d[0] == t["indoor"])
            metrics = check_room(t, product, n, device, b)
            if "zone_key" in t:
                metrics["zone_key"] = t["zone_key"]
            metrics.update(
                outdoor_xyz=n[name]["xyz"],
                outdoor=product["outdoor"],
                mass_kg=product["mass_kg"],
                air_m3s=product["air_m3s"],
                cooling_lwa=product["cooling_lwa"],
            )
            route = system["service_routes"][t["key"]]
            slot = route["slot"]
            u, v = slot["along"]
            x, y = slot["anchor"]
            # Back face recovered from installed pipe endpoint, independent of shell width.
            q = n["L" + j]["end"]
            back = (q[0] - x) * v - (q[1] - y) * u
            if not close(
                back,
                slot.get("setback_m", b["split"]["back_from_inner_face_m"]),
                0.0002,
            ):
                raise ValueError("Reopened platform setback " + name)
            metrics["setback_m"] = back
            metrics["sleeve"] = survey.check(
                room,
                dict(slot, setback_m=back),
                b["split"],
                [v / 1000 for v in product["size_mm"]],
                n[name]["xyz"][2],
                n["C" + j]["end"][2],
                q[2] + 0.06,
            )
            if "transit" in slot:
                metrics["partition"] = transit.verify(
                    room, level["rooms"], slot, survey, b, n, measured[t["key"]]
                )
            if "stress" in route:
                metrics["stress"] = route["stress"]
            results[t["key"]] = metrics
            units[name] = dict(
                xyz=metrics["outdoor_xyz"], cooling_lwa=metrics["cooling_lwa"]
            )
        if combined:
            active.update(units)
        else:
            acoustic[level["id"]] = sound.review(
                units, sound.survey_windows(source, level["id"], b["split"]), b["split"]
            )
            if b["split"].get("whole_window") and not close(
                acoustic[level["id"]]["worst_dba"],
                system["outcome"][level["id"]]["worst_dba"],
                0.005,
            ):
                raise ValueError("Window bound differs after native reopening")
    if combined:
        windows = sound.survey_windows(source, levels[0]["id"], b["split"])
        total = sound.review(active, windows, b["split"])
        if not close(
            total["worst_dba"], system["outcome"]["combined"]["worst_dba"], 0.005
        ):
            raise ValueError("Combined noise differs after native reopening")
        total["source_levels"] = [lv["id"] for lv in levels]
        total["source_count"] = len(active)
        acoustic["combined"] = total
    return dict(
        rooms=results,
        noise=acoustic,
        field_verified=False,
        construction_approved=False,
        physical_pipe_edges=len(system["services"]["pipes"]) * 2,
        native_editable=receipt["editable"] + receipt["services"]["editable"],
        status="pass"
        if all(
            q["air"]["status"] == q["condensate"]["status"] == "pass"
            and q.get("stress", {}).get("passed", True)
            for q in results.values()
        )
        and all(s["status"] == "pass" for s in acoustic.values())
        else "review",
    )
