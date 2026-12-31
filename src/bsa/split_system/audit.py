"""Reconstruct the outdoor, refrigerant and condensate checks from native documents."""

from bsa.field import spaces
from bsa.plant.pipe_receipt import (
    check_flow_direction as check_flow_direction,
    close as close,
    compare as compare,
    trace as trace,
)
from .performance import DATA
from .installation import check_room
from . import facade, sound, transit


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
