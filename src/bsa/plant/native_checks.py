"""Compare the proposed layout and service graph with observations, without a host."""

import math

from . import air_tables, continuity, joint_check
from .service_topology import AIR_TYPES, PIPE_TYPES, confirmed_routes, intended


def room_controls(plan, data):
    expected = {
        room["key"]: room["control"]
        for level in plan.get("levels", [])
        for room in level.get("boundaries", [])
        if room.get("control")
    }
    # Plant-only models have no room schedule. Missing room settings must
    # still fail when the design specifies any.
    survey = data.get("survey")
    observed = {} if survey is None else survey.get("control", {})
    changed = sorted(
        key
        for key in expected.keys() | observed.keys()
        if expected.get(key) != observed.get(key)
    )
    if changed:
        raise ValueError("Reopened room controls differ at " + ", ".join(changed))


def duty(mark, actual, target):
    if (
        type(actual) not in (int, float)
        or not actual > 0
        or not target > 0
        or not abs(actual - target) <= continuity.DUTY_TOLERANCE
    ):
        raise ValueError(f"{mark} / model {actual} m3/h, design {target} m3/h")


def room_settings(plan, capture):
    """Read the whole native room field, including the programme and controls."""
    rooms = [r for level in plan.get("levels", []) for r in level.get("boundaries", [])]
    if not any(r.get("program") or r.get("control") for r in rooms):
        return {}
    expected = {
        r["key"]: " || ".join(
            r[k] for k in ("target", "program", "control") if r.get(k)
        )
        for r in rooms
    }
    actual = {}
    for row in capture.get("enclosures", []):
        if row.get("kind") != "Room":
            continue
        k = row["number"]
        if k in actual or "unavailable" in row:
            raise ValueError("Ambiguous native room " + k)
        actual[k] = row.get("remarks")
    if len(rooms) != len(expected) or expected.keys() != actual.keys():
        raise ValueError("Changed room setting inventory")
    for k, value in expected.items():
        if value != actual[k]:
            raise ValueError("Reopened room remarks differ at " + k)
    return dict(
        room_remarks=dict(
            rooms=len(rooms),
            programmes=sum(bool(r.get("program")) for r in rooms),
            controls=sum(bool(r.get("control")) for r in rooms),
        )
    )


def verify(plan, capture, graph, *, legacy_remarks=False):
    """Require bijective face coverage, with no unrequested branches or owners."""
    expected = intended(plan["nodes"], plan["ducts"])
    services = plan.get("services", {})
    pipes = services.get("pipes", {})
    owners, ports = joint_check.index(capture)
    tags = {e["mark"]: e for e in owners.values()}
    identifiers = [
        *plan["nodes"],
        *plan["ducts"],
        *pipes,
        *services.get("equipment", {}),
    ]
    if (
        capture["link_instances"]
        or capture["frame"] != "shared"
        or len(tags) != len(owners)
        or len(identifiers) != len(tags)
        or set(identifiers) != set(tags)
        or any(
            e["pinned"] or e["grouped"] or not e["connectors"] for e in owners.values()
        )
    ):
        raise ValueError("Native inventory differs from the standalone service graph")
    for fan in plan.get("fans", {}).values():
        unit = fan["unit"]
        if tags[unit].get("comment") != plan["nodes"][unit]["selection"]:
            raise ValueError(
                "Changed native fan selection or control setting at " + unit
            )
    seen = set()
    for table, air in ((plan["ducts"], True), (pipes, False)):
        for mark, r in table.items():
            owner = tags[mark]
            section = r["mm"] if air else r["nominal_mm"]
            cls = AIR_TYPES[r["system"]] if air else "OtherPipe"
            if (
                owner["role"] != ("DuctCurves" if air else "PipeCurves")
                or len(owner["connectors"]) != 2
                or not abs(owner["length_m"] - math.dist(r["start"], r["end"])) <= 1e-5
            ):
                raise ValueError("Wrong run class, length or port count at " + mark)
            if air:
                duty(mark, owner.get("flow_m3h"), r["q"])
            for side, end, sense in (("a", "start", "In"), ("b", "end", "Out")):
                where = mark + " / " + side + " to " + r[side]
                candidates = [
                    p
                    for p in owner["connectors"]
                    if math.dist(r[end], p["origin_m"]) < 0.0001
                ]
                if len(candidates) != 1:
                    raise ValueError("Missing or ambiguous design position at " + where)
                p = candidates[0]
                key = owner["unique_id"], p["id"]
                if (
                    p["shape"] != "Round"
                    or not abs(p["diameter_mm"] - section) <= 0.01
                    or not p["system_id"]
                    or not p["system_type_id"]
                    or p["domain"] != ("DomainHvac" if air else "DomainPiping")
                    or not air
                    and p["system_type"] != PIPE_TYPES[r["service"]]
                ):
                    raise ValueError("Wrong duct or pipe service or size at " + where)
                try:
                    other = joint_check.face(
                        key,
                        ports,
                        dict(
                            ports=[p],
                            classification=cls,
                            type_id=p["system_type_id"],
                            system_type=p["system_type"],
                        ),
                    )
                except ValueError as error:
                    raise ValueError(f"{where} / {error}") from error
                q = ports[other]
                if (
                    key in seen
                    or other in seen
                    or owners[other[0]]["mark"] != r[side]
                    or q["system_id"] != p["system_id"]
                ):
                    raise ValueError("Wrong, repeated or split joint at " + where)
                seen.update([key, other])
                if air:
                    duty(where, p["flow_m3h"], r["q"])
                    duty(where, q["flow_m3h"], r["q"])
                    if p["direction"] != sense or q["direction"] != (
                        "Out" if sense == "In" else "In"
                    ):
                        raise ValueError("Air direction disagrees at " + where)
                    if r[side] in expected:
                        if (
                            owners[other[0]]["role"] != "DuctTerminal"
                            or q["flow_configuration"] != "Preset"
                        ):
                            raise ValueError("Missing terminal control on " + where)
                        duty(where, q["assigned_flow_m3h"], r["q"])
    if seen != ports.keys() or graph["reciprocal_pairs"] * 2 != len(ports):
        raise ValueError("Unaccounted or extra native service ports")
    drain_routes = confirmed_routes(graph)
    reached = {}
    for row in graph["paths"]:
        tag = row["terminal"]["mark"]
        route = [x["mark"] for x in row["steps"][::2]] + [row["equipment"]["mark"]]
        if tag in reached or tag not in expected or route != expected[tag]["owners"]:
            raise ValueError("Directed trace differs from design at " + tag)
        reached[tag] = route
    if reached.keys() != expected.keys():
        raise ValueError(
            "Missing equipment paths on "
            + str(sorted(expected.keys() - reached.keys()))
        )
    schedule = air_tables.verify_issue(
        plan, dict(items=tags, air_tables=capture["air_tables"])
    )
    if "service_design" in plan:
        from . import routed_piping

        routed_piping.schedule(plan, tags, capture["pipe_tables"])
    spatial = {} if legacy_remarks else room_settings(plan, capture)
    if "room_areas_m2" in plan:
        from bsa.roomair import room_boundaries
        from . import ceiling_reserve

        spatial["enclosures"] = room_boundaries.enclosures(
            plan["levels"], capture.get("enclosures", [])
        )
        if plan.get("ceiling_reserves") or capture.get("ceiling_reserves"):
            spatial["ceiling_reserves"] = ceiling_reserve.verify(
                plan, capture.get("ceiling_reserves", []), items=tags
            )
        if "room_layout" in plan:
            from . import maintenance_bays

            spatial["access_zones"] = maintenance_bays.verify_bays(
                plan, capture.get("access_zones", [])
            )
        if plan.get("soffit_edges") or capture.get("soffit_edges"):
            from . import soffit_edge

            spatial["soffit_edges"] = soffit_edge.verify(plan, capture, tags)
    return dict(
        **spatial,
        checked_ports=len(seen),
        terminal_routes=len(reached),
        terminals=expected,
        flow_cells=schedule,
        condensate_routes=len(drain_routes),
        scope="Reopened model duties and paths. Field delivery, performance and installation remain separate checks.",
    )
