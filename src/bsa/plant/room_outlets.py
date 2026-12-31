"""Screen interchangeable radial supply outlets on passive and controlled branches.

This is a geometric isothermal throw test. NC bounds apply to one device
at the supplied test conditions. Neither result measures room conditions.
"""

import math

import shapely as sh

from . import air_circuit, design_fields, room_trees, wenta


def validate(spec):
    if "supply_outlets" not in spec:
        return
    rule = spec["supply_outlets"]
    design_fields.fields(
        rule,
        "source min_reach_fraction max_overrun_m max_nc options",
        "extra_m3h_per_outlet plan_limits",
    )
    if "plan_limits" in rule:
        limits = rule["plan_limits"]
        design_fields.fields(limits, "min_wall_m min_coverage")
        wenta.number(limits["min_wall_m"], "supply outlet setback")
        if wenta.number(limits["min_coverage"], "plan coverage", positive=True) > 1:
            raise ValueError("Plan coverage must be a fraction")
    if "fan_control" not in spec:
        raise ValueError("Supply outlet screening requires a fan and filter duty")
    for key in ("min_reach_fraction", "max_overrun_m", "max_nc"):
        wenta.number(rule[key], key, positive=key != "max_overrun_m")
    steps = rule.get("extra_m3h_per_outlet", [])
    if (
        not isinstance(steps, list)
        or len(steps) > 6
        or any(
            round(wenta.number(v, "extra supply volume", positive=True), 1) != v
            for v in steps
        )
        or steps != sorted(set(steps))
    ):
        raise ValueError(
            "Give up to six increasing extra flows in tenths of m3/h per outlet"
        )
    options = rule["options"]
    if (
        not isinstance(rule["source"], str)
        or not rule["source"].strip()
        or not isinstance(options, dict)
        or not 1 <= len(options) <= 16
        or any(len(name) > 20 for name in options if isinstance(name, str))
        or len({design_fields.identity(name) for name in options}) != len(options)
    ):
        raise ValueError("Give project limits and distinct supply outlet options")
    for name, product in options.items():
        design_fields.fields(product, "basis source size points")
        points = product["points"]
        if (
            product["basis"] not in ("brief", "catalogue", "assumption")
            or not isinstance(product["source"], str)
            or not product["source"].strip()
            or name.casefold() == spec["terminal"]["selection"].casefold()
            or product["size"] != spec["terminal"]["size"]
            or not isinstance(points, list)
            or len(points) < 2
        ):
            raise ValueError(
                "Check compatible assembly, source and performance at " + name
            )
        design_fields.vector(product["size"], True)
        previous = None
        for row in points:
            if not isinstance(row, list) or len(row) != 4:
                raise ValueError(
                    "Give flow, pressure, T50 and NC upper bound for " + name
                )
            for i, value in enumerate(row):
                wenta.number(value, name + " rating", positive=i != 1)
            if previous and (
                previous[0] >= row[0]
                or any(x > y for x, y in zip(previous[1:], row[1:]))
            ):
                raise ValueError(
                    "Require increasing flow and nondecreasing ratings at " + name
                )
            previous = row


def duty(product, q):
    rows = product["points"]
    if not rows[0][0] <= q <= rows[-1][0]:
        raise ValueError("Flow outside supply outlet data")
    # Never manufacture a fractional or missing NC rating.
    nc = next(row[3] for row in rows if q <= row[0])
    pa, t50 = (wenta.interpolate([[r[0], r[col]] for r in rows], q) for col in (1, 2))
    return dict(m3h=q, pa=pa, t50_m=t50, nc_bound=nc)


def eligible(spec, q, rejects):
    if "supply_outlets" not in spec:
        yield None
        return
    rule = spec["supply_outlets"]
    for name, option in sorted(rule["options"].items()):
        try:
            rating = duty(option, q)
        except ValueError as exc:
            rejects[str(exc) + " / " + name] += 1
            continue
        if rating["nc_bound"] > rule["max_nc"]:
            rejects["NC bound at scheduled flow / " + name] += 1
            continue
        yield name


def curve(product):
    return dict(
        source=product["source"],
        basis=product["basis"],
        points=[row[:2] for row in product["points"]],
    )


def apply(spec, partial, name):
    if name is None:
        return
    product = spec["supply_outlets"]["options"][name]
    for group in partial["circuits"].values():
        if group["system"] != "S":
            continue
        for r in group["ducts"].values():
            tag = r["b"]
            node = partial["nodes"][tag]
            if node["kind"] == "terminal":
                node.update(selection=name, loss_curve=curve(product))
                node["loss_pa"] = air_circuit.end_loss(tag, node)


def sector(point, area):
    # All boundary segments must be visible. Otherwise a wall could
    # separate the outlet from part of the assigned footprint.
    if (
        area.geom_type != "Polygon"
        or area.interiors
        or not area.contains(sh.Point(point))
    ):
        raise ValueError("Split or obstructed supply footprint")
    vertices = list(area.exterior.coords)
    if not sh.is_ccw(area.exterior):
        vertices.reverse()
    x, y = point
    if any(
        (a - x) * (d - y) - (c - x) * (b - y) < -1e-7
        for (a, b), (c, d) in zip(vertices, vertices[1:])
    ):
        raise ValueError("Supply throw crosses the room boundary")
    return dict(
        far_m=max(math.dist(point, r) for r in vertices),
        near_m=area.exterior.distance(sh.Point(point)),
    )


def assess(spec, room, plan, fan, marks):
    rule = spec["supply_outlets"]
    response = plan["filter_response"][fan]
    ends = sorted(marks)
    nodes = plan["nodes"]
    locations = [nodes[m]["xyz"][:2] for m in ends]
    cells = room_trees.cells(room["p"], locations)
    results = {}
    for tag, point, cell in zip(ends, locations, cells, strict=True):
        node = nodes[tag]
        name = node["selection"]
        product = rule["options"].get(name)
        if (
            not product
            or node.get("loss_curve") != curve(product)
            or node["size"] != product["size"]
        ):
            raise ValueError("Unmatched supply outlet at " + tag)
        shape = sector(point, cell)
        if "plan_limits" in rule:
            from . import circular_area

            shape.update(
                wall_m=room["p"].boundary.distance(sh.Point(point)),
                assigned_m2=cell.area,
            )
            if shape["wall_m"] < rule["plan_limits"]["min_wall_m"] - 1e-7:
                raise ValueError("Supply centre setback / " + tag)
        states = {}
        for phase in ("clean", "unchanged_speed", "reset"):
            rating = duty(product, response[phase]["terminal_m3h"][tag])
            reach = rating["t50_m"] / shape["far_m"]
            excess = max(0.0, rating["t50_m"] - shape["near_m"])
            for fail, reason in (
                (rating["nc_bound"] > rule["max_nc"], "NC bound"),
                (reach < rule["min_reach_fraction"] - 1e-8, "Short throw"),
                (excess > rule["max_overrun_m"] + 1e-8, "Excess throw"),
            ):
                if fail:
                    raise ValueError(f"{reason} / {tag} / {name} / {phase}")
            states[phase] = dict(rating, reach_fraction=reach, overrun_m=excess)
            if "plan_limits" in rule:
                states[phase]["covered_m2"] = circular_area.covered(
                    cell, point, rating["t50_m"]
                )
        results[tag] = dict(
            shape,
            selection=name,
            basis=product["basis"],
            source=product["source"],
            states=states,
            field_verified=False,
        )
    if "plan_limits" in rule:
        if (
            abs(math.fsum(r["assigned_m2"] for r in results.values()) - room["p"].area)
            > 1e-6
        ):
            raise ValueError("Outlet areas disagree with room " + room["key"])
        for stage, fraction in coverage(results).items():
            if fraction < rule["plan_limits"]["min_coverage"] - 1e-8:
                raise ValueError(
                    "Insufficient supply area / " + room["key"] + " / " + stage
                )
    return results


def coverage(results):
    assigned = math.fsum(r["assigned_m2"] for r in results.values())
    return {
        stage: math.fsum(r["states"][stage]["covered_m2"] for r in results.values())
        / assigned
        for stage in ("clean", "unchanged_speed", "reset")
    }


def summary(study):
    all_ends = {
        k: v
        for item in study["issued"].values()
        for k, v in item.get("outlets", {}).items()
    }
    if not all_ends:
        return dict(scope="local_supply", status="no_ratings", field_verified=False)
    states = [s for end in all_ends.values() for s in end["states"].values()]
    detail = {}
    if "plan_limits" in study["brief"]["supply_outlets"]:
        detail = dict(
            minimum_wall_m=min(end["wall_m"] for end in all_ends.values()),
            minimum_room_coverage=min(
                min(coverage(s["outlets"]).values()) for s in study["issued"].values()
            ),
        )
    return dict(
        scope="local_supply",
        status="isothermal_screen_only",
        field_verified=False,
        devices=len(all_ends),
        assumed=sorted(k for k, v in all_ends.items() if v["basis"] == "assumption"),
        max_nc_bound=max(v["nc_bound"] for v in states),
        minimum_reach_fraction=min(v["reach_fraction"] for v in states),
        maximum_overrun_m=max(v["overrun_m"] for v in states),
        nearest_edge_m=min(v["near_m"] for v in all_ends.values()),
        **detail,
    )
