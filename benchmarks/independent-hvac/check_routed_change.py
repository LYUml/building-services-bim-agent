"""Read-only comparison of two separately reopened routed air issues and a retained order."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

from pypdf import PdfReader

import check_routed_air
from parity import require, read, sha


def difference(a, b):
    return [x - y for x, y in zip(a, b, strict=True)]


def spools(source, elements):
    """Read the two actual end points by physical neighbour, independent of API order."""
    result = {}
    for circuit in source["circuits"].values():
        for mark, link in circuit["ducts"].items():
            row = elements[mark]
            require(len(row["connectors"]) == 2, "Spool ends " + mark)
            pair = []
            for side in ("a", "b"):
                owner = elements[link[side]]
                ends = [
                    p["origin_m"]
                    for p in row["connectors"]
                    if any(
                        r["owner_unique_id"] == owner["unique_id"]
                        and r["api_connected_to"]
                        and r["reciprocal_reference"]
                        for r in p["references"]
                    )
                ]
                require(
                    len(ends) == 1, "Physical connection " + mark + " to " + link[side]
                )
                pair.append(ends[0])
            require(math.dist(*pair) > 0, "Zero length " + mark)
            result[mark] = pair
    return result


def check_axes(source, pairs, steps):
    checked = 0
    for circuit in source["circuits"].values():
        for key, link in circuit["ducts"].items():
            a, b = pairs[0][key]
            u, v = pairs[1][key]
            for face, step in (("a", difference(u, a)), ("b", difference(v, b))):
                require(
                    math.dist(step, steps[link[face]]) < 1e-5,
                    "Changed connector offset " + key,
                )
            old = [q / math.dist(b, a) for q in difference(b, a)]
            new = [q / math.dist(v, u) for q in difference(v, u)]
            require(math.dist(old, new) < 1e-5, "Reversed or tilted spool " + key)
            checked += 1
    return checked


def immutable(source):
    def omit(row, *names):
        return {k: v for k, v in row.items() if k not in names}

    return dict(
        conditions=omit(source, "nodes", "circuits"),
        devices={
            k: omit(
                n,
                "xyz",
                "duty_m3h",
                "label",
                *(["loss_pa"] if "loss_curve" in n else []),
            )
            if n["kind"] == "terminal"
            else omit(n, "xyz")
            if n["kind"] == "joint"
            else n
            for k, n in source["nodes"].items()
        },
        circuits={
            k: dict(
                omit(c, "ducts"),
                ducts={mark: omit(d, "start", "end") for mark, d in c["ducts"].items()},
            )
            for k, c in source["circuits"].items()
        },
    )


def compare_values(old, new, order, comparison, inventory, fields):
    require(
        immutable(old) == immutable(new),
        "Changed device, circuit or project conditions",
    )
    requests = order["terminals"]
    locked = order.get("fixed_joints", [])
    terminal_ids = {k for k, n in old["nodes"].items() if n["kind"] == "terminal"}
    require(
        requests
        and requests.keys() <= terminal_ids
        and order["preserve_room_balance"] is True,
        "Change scope",
    )
    require(all(old["nodes"][k]["kind"] == "joint" for k in locked), "Protected joints")
    require(
        comparison["requested"] == requests
        and comparison.get("fixed_joints", []) == locked,
        "Change record",
    )
    devices = {}
    for c in old["circuits"].values():
        for d in c["ducts"].values():
            for name in (d["a"], d["b"]):
                if name in terminal_ids:
                    devices[name] = (c["unit"], c["system"])
    moves = comparison.get("moved_joints", {})
    automatic = comparison["automatic_returns"]
    steps = {}
    travel = {}
    balanced = set()
    rooms = defaultdict(float)
    for name, n in old["nodes"].items():
        a, b = [v[name]["origin_m"] for v in inventory]
        steps[name] = step = difference(b, a)
        nxt = new["nodes"][name]
        if n["kind"] == "terminal":
            edit = requests.get(name, {})
            require(
                math.dist(b, edit.get("xyz", n["xyz"])) < 1e-5
                and math.dist(step, difference(nxt["label"], n["label"])) < 1e-5,
                "Terminal motion " + name,
            )
            unit, system = devices[name]
            q0, q1 = n["duty_m3h"], nxt["duty_m3h"]
            if "duty_m3h" in edit:
                require(q1 == edit["duty_m3h"], "Changed flow " + name)
            elif abs(q1 - q0) > 1e-7:
                require(
                    system == "E"
                    and name in automatic
                    and automatic[name]["before_m3h"] == q0
                    and automatic[name]["after_m3h"] == q1,
                    "Undeclared flow change " + name,
                )
                balanced.add(name)
            if system == "X":
                require(q1 == q0, "Extract flow " + name)
            else:
                rooms[unit, n["room"]] += (q1 - q0) * (1 if system == "S" else -1)
        elif n["kind"] == "joint" and name not in locked and math.hypot(*step) > 1e-6:
            row = moves.get(name)
            links = sorted(
                k
                for c in old["circuits"].values()
                for k, r in c["ducts"].items()
                if name in (r["a"], r["b"])
            )
            require(
                row
                and row["ducts"] == links
                and math.dist(a, row["before"]) < 1e-5
                and math.dist(b, row["after"]) < 1e-5
                and abs(step[2]) < 1e-6,
                "Joint record " + name,
            )
            dx, dy = [1000 * x for x in step[:2]]
            length = 1000 * math.hypot(*step)
            travel[name] = length
            matches = [
                fields[i + 2 : i + 5]
                for i in range(len(fields) - 4)
                if fields[i : i + 2] == [name, str(len(links))]
            ]
            require(
                len(matches) == 1
                and all(
                    abs(float(cell) - val) <= 0.051
                    for cell, val in zip(matches[0], (dx, dy, length), strict=True)
                ),
                "Printed displacement " + name,
            )
        else:
            require(math.hypot(*step) < 1e-6, "Moved locked device " + name)
    require(
        travel.keys() == moves.keys() and balanced == automatic.keys(),
        "Movement register",
    )
    require(all(abs(x) < 1e-6 for x in rooms.values()), "Zone transfer changed")
    count = check_axes(old, [spools(old, v) for v in inventory], steps)
    return dict(
        duct_axes=count,
        travel_mm=travel,
        automatic_returns=sorted(balanced),
        room_balances=len(rooms),
    )


def verify(model, order, previous, first_capture, changed, last_capture):
    ref = read(order)
    token = sha(previous / "routed-issue.json")
    link = read(changed / "routed-issue.json")["revision"]
    require(
        ref["previous_sha256"] == token == link["previous_sha256"]
        and sha(order) == sha(changed / "change.json") == link["order_sha256"]
        and sha(changed / "revision.json") == link["comparison_sha256"],
        "Order and prior issue binding",
    )
    designs = []
    inventory = []
    reports = []
    for folder, capture in ((previous, first_capture), (changed, last_capture)):
        design = folder / "design.json"
        reports.append(check_routed_air.verify(model, design, folder, capture))
        designs.append(read(design))
        inventory.append(
            {v["mark"]: v for v in read(capture / "services.json")["elements"]}
        )
    fields = [
        " ".join(row.split())
        for page in PdfReader(changed / "Air performance.pdf").pages
        for row in page.extract_text().splitlines()
    ]
    result = compare_values(
        *designs, ref, read(changed / "revision.json"), inventory, fields
    )
    return dict(
        **result,
        flows=[r["flows"] for r in reports],
        losses_pa=[r["losses_pa"] for r in reports],
        **(
            dict(filter_response=[r.get("filter_response") for r in reports])
            if any("filter_response" in r for r in reports)
            else {}
        ),
        field_verified=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "model",
        "order",
        "previous",
        "first_capture",
        "changed",
        "last_capture",
    ):
        parser.add_argument(name, type=Path)
    print(json.dumps(verify(**vars(parser.parse_args())), indent=2, allow_nan=False))
