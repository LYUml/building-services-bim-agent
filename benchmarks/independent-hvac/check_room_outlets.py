"""Read the installed selection and reconstruct the isothermal screen."""

import math
import shapely as sh

from parity import require


def rating(q, points):
    for a, b in zip(points, points[1:]):
        if a[0] <= q <= b[0]:
            low = (b[0] - q) / (b[0] - a[0])
            pa, t50 = (low * a[j] + (1 - low) * b[j] for j in (1, 2))
            return pa, t50, a[3] if q == a[0] else b[3]
    raise ValueError("Flow outside outlet rating table")


def verify(spec, choice, marks, regions, elements, devices, plan, sheet, printed):
    rule = spec["supply_outlets"]
    rows = choice["outlets"]
    require(
        len(marks) == len(rows) > 0 and set(marks) == rows.keys(), "Outlet inventory"
    )
    paths = plan["filter_response"][choice["fan"]["mark"]]
    require(paths["status"] in ("solved", "no_increment"), "Outlet flows unresolved")
    evidence = {}
    for tag, (pt, region) in zip(marks, regions, strict=True):
        element = elements[tag]
        node = devices[tag]
        r = rows[tag]
        require(
            region.geom_type == "Polygon"
            and not region.interiors
            and region.contains(sh.Point(pt)),
            "Outlet location " + tag,
        )
        # Test visibility by the actual triangular area swept to each edge.
        xy = list(region.exterior.coords)
        require(
            all(
                sh.Polygon([pt, a, b]).difference(region).area < 1e-7
                for a, b in zip(xy, xy[1:])
            ),
            "Throw through wall " + tag,
        )
        near = region.boundary.distance(sh.Point(pt))
        far = max(math.dist(pt, x) for x in xy)
        name = element["comment"]
        require(
            name in rule["options"] and name == node["selection"] == r["selection"],
            "Outlet product " + tag,
        )
        option = rule["options"][name]
        curve = option["points"]
        require(
            r["basis"] == option["basis"]
            and r["source"] == option["source"]
            and node["size"] == option["size"] == spec["terminal"]["size"]
            and node["loss_curve"]
            == dict(
                basis=r["basis"], source=r["source"], points=[row[:2] for row in curve]
            )
            and abs(near - r["near_m"]) < 1e-5
            and abs(far - r["far_m"]) < 1e-5
            and r["field_verified"] is False
            and set(r["states"]) == {"clean", "unchanged_speed", "reset"},
            "Outlet evidence " + tag,
        )
        (port,) = element["connectors"]
        for phase, label in (
            ("clean", "Controlled"),
            ("unchanged_speed", "Loaded"),
            ("reset", None),
        ):
            q = paths[phase]["terminal_m3h"][tag]
            pa, t50, nc = rating(q, curve)
            if label != "Loaded":
                require(
                    abs(q - port["flow_m3h"]) < 1e-5
                    and abs(pa - node["loss_pa"]) < 1e-6,
                    "Outlet duty " + tag,
                )
            distance = t50 / far
            run = max(0, t50 - near)
            values = r["states"][phase]
            require(
                distance >= rule["min_reach_fraction"] - 1e-5
                and run <= rule["max_overrun_m"] + 1e-5
                and nc <= rule["max_nc"]
                and nc == values["nc_bound"]
                and abs(values["m3h"] - q) < 1e-6
                and abs(values["t50_m"] - t50) < 1e-6
                and abs(values["pa"] - pa) < 1e-6
                and abs(values["reach_fraction"] - distance) < 1e-5
                and abs(values["overrun_m"] - run) < 1e-5,
                "Outlet screen " + tag + " " + phase,
            )
            if label:
                expected = [
                    tag,
                    name,
                    option["basis"],
                    label,
                    f"{q:.2f}",
                    f"{pa:.2f}",
                    f"{nc:g}",
                    f"{t50:.3f}",
                    f"{r['near_m']:.3f}",
                    f"{r['far_m']:.3f}",
                    f"{values['reach_fraction']:.1%}",
                    f"{values['overrun_m']:.3f}",
                ]
                require(
                    sheet.pop((tag, label), None) == expected, "Outlet drawing " + tag
                )
                printed(expected)
        evidence[tag] = dict(
            selection=name, near_m=near, far_m=far, field_verified=False
        )
    return evidence
