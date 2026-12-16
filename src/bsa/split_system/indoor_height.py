"""Check FDXM installation constraints independently of circulation headroom."""

import math

from . import ifc_ceiling, performance

TITLE = "Indoor unit installation height"
GUIDE = "Daikin FDXM-F9   /   4P550955-1D   /   p. 21"
PRODUCTS = {"FDXM25F9", "FDXM35F9", "FDXM50F9", "FDXM60F9"}
BASE_MM = 2500
BODY_MM = 200
VOID_MM = 240
LIMIT = "Heights above room floor in mm. The unit underside must be at least 2500 mm above the floor."
DATUM = "Axis and envelope base use reopened model coordinates. Centred assumes a 200 mm casing about the air axis."
BOUND = "The upper limit uses the lower of the air axis and the ceiling less 200 mm. A negative margin rules out this position."
SENSITIVITY = "The overhead study tests an alternative above the ceiling. The model retains its original room volume and equipment elevations."
NOTE = "Hold installation. Verify the actual casing, access, supports, drain and clear space on site."
SCOPE = "The layer test assumes a clear continuous space across the room. It grants no permission to cut or occupy the slab."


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
        source_sha256=performance.DATA["sources"]["da1"]["sha256"],
        page=21,
        field_verified=False,
    )


def _alternative(m, spec, room, screen):
    if spec is None:
        return dict(reason="No overhead study")
    guid = m["ifc_rooms"][room["id"]]["guid"]
    item = screen["rooms"].get(guid)
    reserve = _mm(spec["reserved_m"].get(guid, 0))
    result = dict(space=guid, reserve_mm=reserve)
    if item is None or "reason" in item:
        return dict(result, reason=(item or screen).get("reason", "No layer evidence"))
    common = _mm(item["high_m"] - item["low_m"])
    available = max(0, round(common - reserve, 4))
    return dict(
        result,
        common_mm=common,
        remaining_mm=available,
        gap_margin_mm=round(available - VOID_MM, 4),
        slabs=[x["slab"] for x in item["pieces"]],
    )


def study(m, b, rooms, rows, *, system=None, receipt=None):
    spec = ifc_ceiling.request(m, b)
    screen = m.get("ceiling_screen")
    if (screen is not None and spec is None) or (
        spec is not None
        and (
            not screen
            or screen.get("ifc_sha256") != m.get("ifc_sha256")
            or screen.get("study") != spec
            or screen.get("field_verified") is not False
        )
    ):
        raise ValueError("Rebuild overhead screening from the IFC and brief")
    by_key = {v["key"]: v for v in rows}
    if (
        len(by_key) != len(rows)
        or set(by_key) != {r["key"] for r in rooms}
        or len(rows) != len(rooms)
    ):
        raise ValueError("Changed indoor unit inventory")
    records = {}
    for room in rooms:
        key = room["key"]
        unit = "U" + key[1:]
        name = by_key[key]["indoor"]
        floor = room["z"]
        axis = floor + room["h"] - 0.22
        depth = 0.44
        if system is not None:
            node = system["nodes"][unit]
            depth = node["size"][2]
            axis = node["xyz"][2]
        if receipt is not None:
            item = receipt["items"][unit]
            level = item["xyz"][2]
            if (
                not item["uid"]
                or item["mark"] != unit
                or item["selection"].split(" / ")[0] != name
                or abs(level - axis) > 0.0002
            ):
                raise ValueError("Changed reopened indoor unit " + unit)
            axis = level
        circuit = dict(
            unit=unit,
            indoor=name,
            zone=room.get("zone_key", key),
            source_room=room["id"],
            floor_m=round(floor, 7),
            axis_mm=_mm(axis - floor),
            envelope_mm=_mm(axis - depth / 2 - floor),
            room_height_mm=_mm(room["h"]),
            status="review",
        )
        if name in PRODUCTS:
            # The axis is a generous upper bound on the bottom of a centred coil.
            # Even placing the casing against the ceiling consumes its full depth.
            bound = maximum_base(circuit["axis_mm"], circuit["room_height_mm"])
            circuit.update(
                centred_base_mm=round(circuit["axis_mm"] - BODY_MM / 2, 4),
                upper_bound_mm=bound,
                margin_mm=round(bound - BASE_MM, 4),
                alternative=_alternative(m, spec, room, screen),
            )
            if bound < BASE_MM:
                circuit["status"] = "fail"
            elif circuit["centred_base_mm"] < BASE_MM:
                circuit["review_reason"] = (
                    "Casing datum must be confirmed before release"
                )
        records[key] = circuit
    return dict(
        status="fail"
        if any(c["status"] == "fail" for c in records.values())
        else "review",
        circuits=records,
        source=dict(
            guide=GUIDE,
            page=21,
            **{k: performance.DATA["sources"]["da1"][k] for k in ("sha256", "url")},
        ),
        minimum_base_mm=BASE_MM,
        body_mm=BODY_MM,
        minimum_void_mm=VOID_MM,
        study=spec,
        field_verified=False,
        construction_approved=False,
    )


def validate(plan, m, b, rooms, rows, system, receipt=None):
    value = study(m, b, rooms, rows, system=system, receipt=receipt)
    if "indoor_height" in plan:
        design = study(m, b, rooms, rows, system=system)
        if plan["indoor_height"] != design or any(
            circuit["status"] != design["circuits"][key]["status"]
            for key, circuit in value["circuits"].items()
        ):
            raise ValueError("Changed indoor height assessment")
    return value


def failed(data):
    return [
        key
        for key, c in data.get("indoor_height", {}).get("circuits", {}).items()
        if c["status"] == "fail"
    ]


def notice(data, rooms):
    held = set(failed(data)).intersection(r["key"] for r in rooms)
    if held:
        label = "unit" if len(held) == 1 else "units"
        return f"HOLD    {len(held)} indoor {label} below the 2500 mm limit. See performance report."
    return (
        "Confirm actual access, fan pressure, ceiling depth and structural clearances."
    )


def reason(c):
    if c["status"] == "fail":
        return (
            f"{c['unit']} cannot reach a {BASE_MM} mm base height. "
            f"Upper bound {c['upper_bound_mm']:g} mm. Reconsider the location or equipment."
        )
    return f"{c['unit']} requires confirmation of casing height and service clearances."


def _fields(c):
    def number(k):
        return f"{c[k]:.1f}" if k in c else "-"

    return [
        c["unit"],
        c["zone"],
        c["indoor"],
        number("axis_mm"),
        number("envelope_mm"),
        number("centred_base_mm"),
        number("upper_bound_mm"),
        number("margin_mm"),
        c["status"].upper(),
    ]


def _line(c):
    trial = c.get("alternative", {})
    if "remaining_mm" not in trial:
        return f"{c['unit']}   Continuous overhead space remains unverified."
    return (
        f"{c['unit']}   Common layer {trial['common_mm']:.1f} mm"
        f"   /   Reserve {trial['reserve_mm']:.1f} mm"
        f"   /   Remaining {trial['remaining_mm']:.1f} mm"
        f"   /   Margin to 240 mm   {trial['gap_margin_mm']:+.1f} mm"
    )


def summary(study):
    n = len(failed(dict(indoor_height=study)))
    return (
        f"Hold indoor units. {n} of {len(study['circuits'])} fail the height check. "
        "Confirm casing, filter, access and fan duty before release."
    )


def pages(study, page, row, txt, ink, rust):
    records = sorted(study["circuits"].items())
    xs = [40, 94, 151, 250, 319, 401, 490, 585, 675]
    for i in range(0, len(records), 7):
        page(TITLE, GUIDE)
        txt(38, 112, LIMIT, 11, ink, True)
        row(
            137,
            xs,
            [
                "Unit",
                "Room",
                "Indoor",
                "Axis",
                "Envelope",
                "Centred",
                "Upper limit",
                "Margin",
                "Finding",
            ],
            True,
        )
        for j, (_, c) in enumerate(records[i : i + 7]):
            y = 159 + 39 * j
            row(y, xs, _fields(c))
            txt(
                40,
                y + 15,
                _line(c),
                9,
                rust if c.get("alternative", {}).get("gap_margin_mm", 0) < 0 else ink,
            )
        txt(38, 446, DATUM, 10)
        txt(38, 466, BOUND, 10)
        txt(38, 486, SENSITIVITY, 9.5)
        txt(38, 506, SCOPE, 9.5)
        txt(38, 531, NOTE, 10, rust, True)


def explain(heights, rooms, page, text, row, checks):
    order = sorted(heights, key=lambda guid: heights[guid]["key"])
    title = "Why the indoor units could not fit"
    cols = [40, 120, 218, 318, 408, 513, 622, 724]
    checks.append(title)
    for first in range(0, len(order), 12):
        page(title, GUIDE)
        text(
            36,
            125,
            "The proposed air axis is an upper bound on the unit underside. Every listed FDXM requires at least 2500 mm above the floor.",
            10,
        )
        row(
            155,
            cols,
            [
                "ZONE",
                "SOURCE",
                "AXES",
                "ROOM mm",
                "AXIS mm",
                "LIMIT mm",
                "NEED mm",
                "GAP mm",
            ],
            True,
        )
        for i, guid in enumerate(order[first : first + 12]):
            q = heights[guid]
            record = rooms[guid]
            row(
                177 + i * 20,
                cols,
                [
                    q["key"],
                    record["id"],
                    str(record["axes"]),
                    *[
                        f"{q[k]:.1f}"
                        for k in (
                            "room_height_mm",
                            "axis_mm",
                            "upper_bound_mm",
                            "minimum_base_mm",
                            "margin_mm",
                        )
                    ],
                ],
            )
        text(
            36,
            438,
            "The margin uses the most favourable base elevation, limited by a 200 mm casing under the room ceiling.",
            9.5,
        )
        text(
            36,
            459,
            "A negative value rules out this mounting even if a facade route is available. No space inside the overhead slab was assumed.",
            9.5,
        )
        text(
            36,
            480,
            "The replacement uses the same room programme. The shared unit capacities, installation and site approvals require separate checks.",
            9.5,
        )
        text(
            36,
            503,
            "Indoor options    /    " + ", ".join(heights[order[first]]["products"]),
            9.5,
        )
        text(
            36,
            524,
            "Guide SHA-256    /    " + heights[order[first]]["source_sha256"],
            9,
        )


def verify_report(text, study):
    body = " ".join(text.split())
    records = study["circuits"]
    if (
        any(
            body.count(" ".join(tag.split())) != math.ceil(len(records) / 7)
            for tag in (TITLE, GUIDE, LIMIT, DATUM, BOUND, SENSITIVITY, SCOPE, NOTE)
        )
        or any(
            body.count(" ".join(_fields(c))) != 1
            or body.count(" ".join(_line(c).split())) != 1
            for c in records.values()
        )
        or body.count(summary(study)) != 1
    ):
        raise ValueError(
            "Report differs from reopened indoor height or ceiling evidence"
        )
