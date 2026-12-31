"""FDXM mounting limits and shared-system eligibility before IFC dispatch."""

import math

from .product_data import DATA

GUIDE = "Daikin FDXM-F9   /   4P550955-1D   /   p. 21"
PRODUCTS = {"FDXM25F9", "FDXM35F9", "FDXM50F9", "FDXM60F9"}
BASE_MM = 2500
BODY_MM = 200
VOID_MM = 240


def _mm(metres):
    if not math.isfinite(metres):
        raise ValueError("Invalid indoor elevation")
    return round(metres * 1000, 4)


def maximum_base(axis_mm, height_mm):
    return min(axis_mm, height_mm - BODY_MM)


def limit(room_height):
    """Necessary condition for every supported FDXM on the current indoor axis."""
    axis = _mm(room_height - 0.22)
    bound = maximum_base(axis, _mm(room_height))
    return dict(
        room_height_mm=_mm(room_height),
        axis_mm=axis,
        upper_bound_mm=bound,
        minimum_base_mm=BASE_MM,
        margin_mm=round(bound - BASE_MM, 4),
        source_sha256=DATA["sources"]["da1"]["sha256"],
        page=21,
        field_verified=False,
    )


def screen_height(model, brief, report):
    """Test the occupied-side mounting only after the route and duty screens."""
    devices = {d[0] for d in brief["devices"]}
    if not devices or not devices <= PRODUCTS:
        return
    blocked = []
    for room in model["zones"]:
        guid = model["ifc_rooms"][room["id"]]["guid"]
        evidence = limit(room["h"])
        if evidence["margin_mm"] < 0:
            blocked.append(
                dict(
                    code="indoor_mounting_height",
                    guid=guid,
                    key=room["key"],
                    products=sorted(devices),
                    **evidence,
                )
            )
    if not blocked:
        return
    report["issues"].extend(blocked)
    report["next_review"] = (
        "The indoor unit cannot meet its floor clearance on this axis. "
        "Check the authorised shared alternative for the same occupied scope."
    )


def allowed(report):
    """A drafting limit alone never justifies changing the engineering system."""
    if not report:
        return False
    reasons = {i["code"] for i in report["issues"]}
    physical = {"no_direct_split_axis", "indoor_mounting_height"}
    return bool(physical & reasons) and reasons <= physical | {"service_sheet_capacity"}
