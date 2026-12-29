"""Service openings at the assumed ceiling, recomputed from each host projection."""

from .fit import overlaps


def _panel(shape, room, scene, bottom, top, skip):
    clash = overlaps(scene, shape, bottom, top, skip)
    inside = bool(room.covers(shape))
    return dict(
        xy_m=[[x, y] for x, y in shape.exterior.coords[:-1]],
        area_m2=round(shape.area, 6),
        minimum_edge_mm=round(1000 * room.boundary.distance(shape), 3) if inside else None,
        inside_room=inside,
        overlaps=clash,
        clear_in_model=inside and not clash,
    )


def panels(profile, plane, room, scene, unit):
    """Both scenarios start at the box underside. Neither assigns the equipment hand."""
    bottom = unit.origin_m[2] - unit.box.size_m[2] / 2
    top = unit.origin_m[2] + profile.casing()["height_mm"] / 2000
    areas = {}
    for sign, hand in ((1, "left"), (-1, "right")):
        areas[hand] = {
            name: _panel(shape, room, scene, bottom, top, {unit.uid})
            for name, shape in profile.hatches(plane, sign).items()
        }
    return dict(
        scenarios=areas,
        both_hands_clear=all(v["clear_in_model"] for row in areas.values() for v in row.values()),
        bottom_m=bottom,
        top_m=top,
        hand_confirmed=False,
        ceiling_verified=False,
    )


def assess(profile, plane, room, scene, unit, circuit, brief, result):
    profile.validate(brief)
    sa, ra = circuit["supply"], circuit["return_air"]
    check = profile.limits(result["mounting"], sa["length_m"] * 1000, ra["length_m"] * 1000)
    hatches = panels(profile, plane, room, scene, unit)
    budget = profile.budget(circuit["pressure"], brief)
    result.update(guard=check, access=hatches, pressure_budget=budget)
    holds = result["holds"]
    holds.extend(h for h in check["holds"] if h not in holds)
    if not hatches["both_hands_clear"]:
        holds.append("unresolved_access_hand")
    if budget["spare_pa"] < 0:
        holds.append("above_standard_pressure")
    result["review"].extend(
        [
            "verify_guard_and_independent_duct_lengths",
            "confirm_plasterboard_openings_and_panel_removal",
            "reconcile_flange_dimensions_before_transition_design",
            "low_speed_below_bound_throw_table",
            "check_refrigerant_charge_room_area_and_local_requirements",
            "confirm_insulation_drain_supports_and_power",
        ]
    )
    result["status"] = "hold" if holds else "review"
