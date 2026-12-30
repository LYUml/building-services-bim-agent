"""Limited placement checks against the saved geometry. No assumed overhead volume."""

from shapely import Point

from . import catalogue


def obstructs(part, shape, low, high):
    """Positive height overlap and more than 0.01 square mm in plan."""
    return high > part.bottom and low < part.top and shape.intersection(part.footprint).area > 1e-8


def overlaps(scene, shape, low, high, exclude):
    rows = []
    for part in (*scene.fabric, *scene.allocations.values()):
        if part.uid not in exclude and obstructs(part, shape, low, high):
            rows.append(part.uid)
    return sorted(rows)


def indoor(plane, scene, room, unit, record):
    case = catalogue.casing(unit.box.reference)
    if not case:
        return None
    x = case["depth_mm"] / 2000
    y = case["width_mm"] / 2000
    service = case["side_service_mm"] / 1000
    z = unit.origin_m[2]
    dz = case["height_mm"] / 2000
    sides = {}
    for sign, label in ((1, "left"), (-1, "right")):
        area = plane.rect(-x, x, sign * y, sign * (y + service))
        conflicts = overlaps(scene, area, z - dz, z + dz, {unit.uid})
        sides[label] = dict(inside_room=bool(room.covers(area)), overlaps=conflicts)
    axis = record["axis_mm"]
    base = record["centred_base_mm"]
    ceiling = record["room_height_mm"]
    required = case["minimum_base_mm"]
    lift = max(0, required - base)
    head = axis + case["height_mm"] / 2
    return dict(
        catalogue=case,
        centred_base_margin_mm=round(base - required, 4),
        centred_casing_top_mm=round(head, 4),
        casing_top_gap_mm=round(ceiling - head, 4),
        ideal_base_at_room_top_mm=round(ceiling - case["height_mm"], 4),
        minimum_soffit_mm=required + case["height_mm"] + case["above_mm"],
        minimum_soffit_excess_mm=max(0, round(required + case["height_mm"] + case["above_mm"] - ceiling, 4)),
        centred_lift_mm=round(lift, 4),
        translated_box_above_room_mm=max(0, round(axis + unit.box.size_m[2] * 500 + lift - ceiling, 4)),
        transition_space_each_mm=round(unit.box.size_m[0] * 500 - case["depth_mm"] / 2, 4),
        lateral_space_each_mm=round(unit.box.size_m[1] * 500 - case["width_mm"] / 2, 4),
        assumed_service_sides=sides,
        service_hand_confirmed=False,
        overhead_verified=False,
        centred_assumption=True,
    )


def outlet(scene, room, floor, supply, branch, free_m):
    plate = catalogue.plate(supply.box.reference, branch["diameter_mm"])
    if not plate:
        return None
    width = min(supply.box.size_m[:2]) * 1000
    centre = supply.origin_m
    nominal_plane = centre[2] - supply.box.size_m[2] / 2
    open_low = nominal_plane - plate["open_mm"] / 1000
    actual_height = round((open_low - floor) * 1000, 4)
    # The full plate is tested at the assumed ceiling. The round opening
    # at the side of the allocation is for a separate field-built plenum.
    radius = plate["outside_mm"] / 2000
    centre_xy = Point(centre[:2])
    face = centre_xy.buffer(radius, quad_segs=64)
    conflicts = overlaps(scene, face, open_low, nominal_plane + plate["above_mm"] / 1000, {supply.uid})
    bore_gap = (centre[2] - nominal_plane) * 1000 - branch["diameter_mm"] / 2 - plate["above_mm"]
    return dict(
        catalogue=plate,
        allocation_mm=round(width, 4),
        ceiling_mm=round(1000 * (nominal_plane - floor), 4),
        face_overhang_each_mm=round((plate["outside_mm"] - width) / 2, 4),
        opening_margin_each_mm=round((width - plate["opening_mm"]) / 2, 4),
        inside_room=bool(room.covers(centre_xy) and room.boundary.distance(centre_xy) >= radius),
        overlaps=conflicts,
        neck_to_inlet_invert_mm=round(bore_gap, 4),
        open_clear_mm=actual_height,
        open_free_margin_mm=round(actual_height - free_m * 1000, 4),
        closed_clear_mm=round((nominal_plane - floor) * 1000 - plate["closed_mm"], 4),
        ceiling_assumed=True,
        plenum_verified=False,
    )


def findings(height, unit, outlet, fan):
    holds = []
    review = []
    if height["status"] == "fail":
        holds.append("below_minimum_unit_height")
    if unit is None:
        review.append("unknown_casing_data")
    else:
        if unit["transition_space_each_mm"] < 0 or unit["lateral_space_each_mm"] < 0:
            holds.append("casing_exceeds_allocation")
        if unit["minimum_soffit_excess_mm"] > 0:
            holds.append("no_fit_within_modelled_height")
        if not any(v["inside_room"] and not v["overlaps"] for v in unit["assumed_service_sides"].values()):
            holds.append("both_service_sides_obstructed")
        review.append("verify_access_side_and_overhead_space")
    if outlet is None:
        review.append("unknown_diffuser_dimensions")
    else:
        if outlet["face_overhang_each_mm"] > 0:
            review.append("face_extends_beyond_allocation")
        if outlet["opening_margin_each_mm"] < 0:
            holds.append("opening_exceeds_allocation")
        if outlet["open_free_margin_mm"] < 0:
            holds.append("insufficient_height_below_open_diffuser")
        if outlet["overlaps"] or not outlet["inside_room"]:
            holds.append("diffuser_interference")
        if outlet["neck_to_inlet_invert_mm"] <= 0:
            review.append("check_side_entry_and_diffuser_neck")
        review.append("confirm_ceiling_and_side_entry_plenum")
    if fan is None:
        review.append("no_bound_fan_curve")
    elif fan["unallocated_pa"] < 0:
        holds.append("fan_below_modelled_path_loss")
    review.append("check_transitions_filter_and_fan_duty")
    return dict(status="hold" if holds else "review", holds=holds, review=review)
