"""Conditional ceiling and duct checks for the AC026 study, independent of CAD."""

from math import isfinite

from . import samsung_data as data
from . import study

INDOOR = data.INDOOR
# The project allocation places the unit in the middle of two identical
# runs. Start at 310 mm for each run to avoid sitting on the 300 mm limit.
SPANS_M = (2.04, 2.12, 2.20, 2.30)
MIN_BASE_MM = 2200
GUARD_THROUGH_MM = 2500
MIN_RUN_MM = 300
BODY_MM = 199
GAP_MM = 20


def referenced(brief):
    return brief["references"].get("units_sha256") == data.UK["sha256"] or any(
        row[0] == INDOOR or row[1] == data.OUTDOOR for row in brief["devices"]
    )


def validate(brief):
    if (
        brief["devices"] != [list(data.PAIR)]
        or brief.get("cooling_speeds_lps") != {INDOOR: list(data.SPEEDS)}
        or brief["tmra"].get("254") != [list(q) for q in data.TMRA]
        or any(brief["references"].get(k) != v for k, v in data.references().items())
    ):
        raise ValueError("AC026 study requires the published pair, project collar, source records and speeds")


def casing():
    return dict(
        drawing="DB68-08131A-03 p.10",
        depth_mm=440,
        width_mm=900,
        height_mm=BODY_MM,
        side_service_mm=500,
        above_mm=GAP_MM,
        below_mm=GAP_MM,
        minimum_void_mm=BODY_MM + 2 * GAP_MM,
        minimum_base_mm=MIN_BASE_MM,
    )


def hatches(plane, sign):
    """A and B on the conservative plasterboard assumption. Test either service hand."""
    if sign not in (1, -1):
        raise ValueError("Specify the service side")
    return dict(
        A=plane.rect(-0.22, 0.22, -0.55 * sign, 0.45 * sign),
        B=plane.rect(-0.22, 0.22, 0.45 * sign, 0.95 * sign),
    )


def access(free, coords):
    from bsa.readback.section_plane import Plane

    sx, sy, rx, ry = coords
    plane = Plane.through(((sx + rx) / 2, (sy + ry) / 2), (sx, sy))
    return all(free.covers(area) for side in (1, -1) for area in hatches(plane, side).values())


def height(record):
    axis, top = record["axis_mm"], record["room_height_mm"]
    upper = min(axis, top - BODY_MM - GAP_MM)
    base = round(axis - BODY_MM / 2, 4)
    return dict(
        record,
        centred_base_mm=base,
        upper_bound_mm=round(upper, 4),
        margin_mm=round(upper - MIN_BASE_MM, 4),
        status="fail" if base < MIN_BASE_MM else "review",
        centred_assumption=True,
        field_verified=False,
    )


def limits(record, supply_mm, return_mm):
    """Measure each straight length. Never count the unit, plenum or a transition."""
    base = record["centred_base_mm"]
    gap_top = record["room_height_mm"] - base - BODY_MM
    gap_bottom = base - record["envelope_mm"]
    runs = dict(supply=supply_mm, return_air=return_mm)
    if not all(isfinite(t) and t > 0 for t in (base, *runs.values())) or not all(
        isfinite(t) for t in (gap_top, gap_bottom)
    ):
        raise ValueError("Invalid casing datum or clear duct length")
    require = base <= GUARD_THROUGH_MM
    holds = []
    if base < MIN_BASE_MM:
        holds.append("below_minimum_unit_height")
    if min(gap_top, gap_bottom) < GAP_MM:
        holds.append("insufficient_casing_clearance")
    if require:
        for leg, length in runs.items():
            if length < MIN_RUN_MM:
                holds.append(leg + "_below_guard_length")
    return dict(
        centred_base_margin_mm=round(base - MIN_BASE_MM, 4),
        top_gap_mm=round(gap_top, 4),
        bottom_gap_mm=round(gap_bottom, 4),
        gap_required_mm=GAP_MM,
        conditional_through_mm=GUARD_THROUGH_MM,
        run_requirement_applied=require,
        minimum_each_mm=MIN_RUN_MM if require else None,
        length_mm={k: round(v, 4) for k, v in runs.items()},
        minimum_run_margin_mm=round(min(runs.values()) - MIN_RUN_MM, 4) if require else None,
        holds=holds,
    )


def budget(path, brief):
    result = study.pressure(path, brief["loads"]["rho"], data.PAIR[6])
    # TDB PDF p.118. The middle operating range is 1.5 < ESP <= 2.5 mmAq.
    # These are external pressure ranges only. They are not H/M/L duty curves.
    value = result["duty_pa"] / 9.80665
    result.update(
        pressure_mm_aq=value,
        in_middle_band=1.5 < value <= 2.5,
        middle_band_upper_margin_pa=2.5 * 9.80665 - result["duty_pa"],
        commissioned=False,
    )
    return result


def proposal(room, brief, row, required):
    """The layout has equal straight runs. Readback later measures them separately."""
    top = room["h"] * 1000
    record = height(dict(axis_mm=top - 220, room_height_mm=top, envelope_mm=top - 440))
    each = row["duct_m"] * 500
    check = limits(record, each, each)
    holds = list(check["holds"])
    if not row["access_both_hands"]:
        holds.append("unresolved_access_hand")
    return dict(
        mounting=check,
        access_both_hands=row["access_both_hands"],
        pressure=budget(row, brief),
        sample_check=study.margins(required, data.COOLING, data.HEATING),
        holds=holds,
        review=[
            "Confirm installed refrigerant, supports, drain, access, humidity and flange dimensions",
            "Confirm fan selection, transition losses and filter loading at the selected flow",
            "Check low speed below the bound TMRA subset and verify seasonal performance separately",
        ],
        field_verified=False,
        installation_verified=False,
    )
