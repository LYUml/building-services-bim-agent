"""Check reopened ducts, diffuser solids, terminal duties and reciprocal port geometry."""

import math


def check_diffuser(node, record):
    """Read face and neck dimensions from native solids, not type comments."""
    detail = node["diffuser"]
    top = node["size"][2] * 500
    bottom = -top - detail.get("extension_mm", 0)
    collar = bottom + detail["above_mm"]
    base = collar - detail["neck_length_mm"]
    solids = record["diffuser_solids_mm"]
    for width, z0, z1, factor in (
        (detail["face_mm"], bottom - detail["projection_mm"], base, 1),
        (detail["neck_mm"], base, collar, math.pi / 4),
        (node["size"][0] * 1000 - 24, collar, top - 12, 1),
    ):
        if (
            sum(
                math.dist(row[:4], (width, width, z0, z1)) < 0.1
                and (row[5] >= 2 if factor != 1 else row[5] == 0)
                # Solid.Volume approximates some curved bodies. The rim
                # diameters above are independently measured at both ends.
                and math.isclose(row[4], width**2 * (z1 - z0) * factor, rel_tol=1e-4)
                for row in solids
            )
            != 1
        ):
            raise ValueError("Reopened diffuser envelope " + record["mark"])
    plate = detail.get("inlet_mm", 254) + 20
    if (
        len(solids) != 4
        or sum(
            math.dist(v[:4], (18, plate, collar + detail["plate_gap_mm"], plate / 2))
            < 0.1
            for v in solids
        )
        != 1
    ):
        raise ValueError("Reopened inlet clearance " + record["mark"])


def verify_air(a, rooms, receipt, *, shared=False):
    from bsa.plant.service_topology import terminal_branches

    branches = terminal_branches(a)
    items = receipt["items"]
    if (
        set(items) != set(a["nodes"]) | set(a["ducts"])
        or len(items) != receipt["editable"]
        or len({o["uid"] for o in items.values()}) != len(items)
    ):
        raise ValueError("Inventory or editability")
    if len(receipt["views"]) != len(a["levels"]) + 1 or set(receipt["fields"]) != {
        "Mark",
        "System Name",
        "Diameter",
        "Flow",
        "Length",
    }:
        raise ValueError("Duct schedule")
    survey = receipt["survey"]
    if set(survey["areas"]) != {r["key"] for r in rooms}:
        raise ValueError("Native room inventory")
    context = {
        f"AT Floor {i + 1} {name}"
        for i, lv in enumerate(a["levels"])
        for name, v in lv["objects"].items()
        if v
    }
    if set(survey["context"]) != context:
        raise ValueError("Missing building context")
    for k, o in items.items():
        if o["mark"] != k or o["pinned"]:
            raise ValueError("Locked or changed " + k)
        if k in a["nodes"]:
            node = a["nodes"][k]
            if (
                math.dist(o["xyz"], node["xyz"]) > 0.0002
                or math.cos(o["rotation"] - node["angle"]) < 0.999999
                or o["selection"] != node["selection"]
            ):
                raise ValueError("Position or equipment " + k)
            if node["kind"] == "terminal":
                if "diffuser" in node:
                    check_diffuser(node, o)
                if (
                    not o["writable_flow"]
                    or abs(o["airflow"] - a["ducts"][branches[k]]["q"]) > 0.01
                    or len(o["ports"]) != 1
                ):
                    raise ValueError("Terminal " + k)
            elif len(o["ports"]) != (
                sum(k in (d["a"], d["b"]) for d in a["ducts"].values()) if shared else 2
            ):
                raise ValueError("Unit " + k)
    for name, d in a["ducts"].items():
        row = items[name]
        if (
            len(row["ports"]) != 2
            or row["system"] != "AT-" + d["circuit"]
            or abs(row["m"] - math.dist(d["start"], d["end"])) > 0.0002
            or abs(row["mm"] - d["mm"]) > 0.01
            or abs(row["q"] - d["q"]) > 0.01
        ):
            raise ValueError("Duct " + name)
        for key, loc, forward in [
            (d["a"], d["start"], True),
            (d["b"], d["end"], False),
        ]:
            for x, y, sign in [(name, key, forward), (key, name, not forward)]:
                ok = [
                    p
                    for p in items[x]["ports"]
                    if p["connected"]
                    and p["owners"] == [y]
                    and p["direction"] == ("In" if sign else "Out")
                    and abs(p["flow"] - d["q"]) < 0.01
                    and abs(p["mm"] - d["mm"]) < 0.01
                    and math.dist(p["xyz"], loc) < 0.0002
                ]
                if len(ok) != 1:
                    raise ValueError("Physical port " + x + " to " + y)
    return items, survey
