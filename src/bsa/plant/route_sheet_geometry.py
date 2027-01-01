"""Common survey-coordinate labels, outlines and dimension checks for routed sheets."""

import math

import shapely as sh


def elevation(value):
    """Remove floating point noise from feet conversion before printing mm precision."""
    return f"{round(value, 9):+.3f}"


def cover(plan, register=False):
    return dict(
        source="Air distribution"
        + ("    /    IFC    " + plan["ifc_sha256"][:16] if register else ""),
        ifc_sha256=plan["ifc_sha256"],
        credit=(
            "Paired wall cuts marked X on plan. Keep clear. Confirm fire separation. No air transfer assumed."
            if plan.get("reserved_openings")
            else "Rooms from wall sections. Check assumed uses, access, soffits and openings."
            if plan.get("room_cells")
            else "Proposed air circuits. Confirm plant, service access, openings and structural approval."
        ),
        label="HVAC    /    DUCTWORK",
        building="Air distribution",
        **(
            dict(
                plan_note="For room soffits, restricted zones and governing service clearances see ceiling schedule M-801 onwards."
            )
            if plan.get("ceiling_reserves")
            else {}
        ),
        ifc_scope=dict(storey="Branch coordination"),
        units="Air in m3/h    /    Diameter in mm",
    )


def envelope(page, shape, layer):
    for p in sh.get_parts(shape):
        if not isinstance(p, sh.Polygon) or p.area < 1e-6:
            continue
        for loop in (p.exterior, *p.interiors):
            page.poly([page.world(x, y) for x, y in list(loop.coords)[:-1]], layer)


def check_pairs(doc, ducts, items, *, projected=False):
    dims = doc.modelspace().query("DIMENSION")
    if doc.units != 4 or not dims:
        raise ValueError("Expected a dimensioned floor in millimetres")
    result = {}
    for dim in dims:
        if (
            dim.dimtype not in (0, 1)
            or dim.dxf.text not in (None, "", "<>")
            or dim.override().get("dimlfac", 1) != 1
        ):
            raise ValueError("Expected an automatic full-scale service dimension")
        ends = [dim.dxf.defpoint2.vec2, dim.dxf.defpoint3.vec2]
        length = dim.get_measurement()
        matches = []
        for mark in ducts:
            run = items[mark]
            a, b = (p["xyz"] for p in run["ports"])
            if not projected and abs(a[2] - b[2]) > 1e-6:
                continue
            expected = math.dist(a[:2], b[:2]) if projected else run["m"]
            if abs(1000 * expected - length) > 0.01:
                continue
            millimetres = [(1000 * x, 1000 * y) for x, y, _ in (a, b)]
            if any(
                all(math.dist(p, q) <= 0.01 for p, q in zip(order, ends))
                for order in (millimetres, millimetres[::-1])
            ):
                matches.append(mark)
        if len(matches) != 1 or matches[0] in result:
            raise ValueError("Check dimension endpoints against reopened service ports")
        result[matches[0]] = length
    return result
