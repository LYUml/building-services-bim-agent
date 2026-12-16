"""Read-only comparison of transit-room work against the first native issue."""

import math
from collections import defaultdict

from hvac_junction import classify
from parity import require


def tee(circuit, root, elements):
    """Use physical neighbours and API normals to distinguish a tee from a wye."""
    links = circuit["ducts"]
    supply = circuit["system"] == "S"
    head, tail = ("a", "b") if supply else ("b", "a")
    trunks = [k for k, e in links.items() if e[head] == root]
    require(len(links) == 3 and len(trunks) == 1, "Expected one direct feed at " + root)
    trunk = trunks[0]
    joint = links[trunk][tail]
    arms = [k for k, e in links.items() if e[head] == joint]
    require(
        len(arms) == 2 and len({links[k][tail] for k in arms}) == 2,
        "Direct tee arms " + joint,
    )
    for mark in arms:
        end = elements[links[mark][tail]]
        require(
            len(end["connectors"]) == 1
            and end["connectors"][0]["domain"] == "DomainHvac",
            "Unexpected tee destination " + mark,
        )
    row = elements[joint]
    ports = row["connectors"]
    require(row["role"] == "DuctFitting" and len(ports) == 3, "Reopened tee " + joint)
    owners = {elements[k]["unique_id"]: k for k in links}
    neighbours = []
    rates = []
    for port in ports:
        refs = [
            r
            for r in port["references"]
            if r["api_connected_to"] and r["reciprocal_reference"]
        ]
        require(
            len(refs) == 1 and refs[0]["owner_unique_id"] in owners,
            "Physical tee connection " + joint,
        )
        mark = owners[refs[0]["owner_unique_id"]]
        neighbours.append(mark)
        p, q = sorted(
            elements[mark]["axis_m"], key=lambda p: math.dist(port["origin_m"], p)
        )
        length = math.dist(p, q)
        require(
            length > 1e-5
            and math.dist(p, port["origin_m"]) < 1e-5
            and math.dist(
                port["normal"], [(j - i) / length for i, j in zip(p, q, strict=True)]
            )
            < 1e-5,
            "Tee normal vs physical spool " + mark,
        )
        rate = port["flow_m3h"]
        direction = "In" if (mark == trunk) == supply else "Out"
        require(
            rate > 0
            and port["direction"] == direction
            and abs(rate - elements[mark]["flow_m3h"]) < 0.01,
            "Reopened tee duty " + mark,
        )
        rates.append(rate if mark == trunk else -rate)
    family, branch = classify([port["normal"] for port in ports])
    require(
        set(neighbours) == links.keys()
        and family == "tee"
        and neighbours[branch] == trunk
        and abs(sum(rates)) < 0.01,
        "Cross-feed geometry or balance " + joint,
    )
    return joint


def review(old, new, requested, study, inventory, numbers, printed):
    """Recover protected runs from both sets of native axes, including gravity lines."""
    groups = [
        (kind, g)
        for entries in old.get("services", {}).values()
        for kind, g in entries.items()
    ]
    through = defaultdict(set)
    lengths = {}
    retained = study.get("retained_service_runs", {})
    if not retained and not any(
        g.get("passage", {}).get("room") not in requested
        and any(v["room"] in requested for v in g.get("passage", {}).get("via", []))
        for _, g in groups
    ):
        return {}
    for kind, g in groups:
        path = g["passage"]
        if path["room"] in requested:
            continue
        target = g["target"]
        marks = [g[k]["mark"] for k in (("C",) if kind == "drain" else ("L", "G"))]
        for mark in marks:
            for snapshot in inventory:
                a, b = snapshot[mark]["axis_m"]
                length = math.dist(a[:2], b[:2])
                require(
                    length > 0 and abs(retained.get(target, -1) - length) < 1e-5,
                    "Protected native run " + mark,
                )
                lengths.setdefault(mark, length)
        for step in path.get("via", []):
            if step["room"] in requested:
                through[step["room"]].update([target, *marks])
    require(
        set(retained)
        == {g["target"] for _, g in groups if g["passage"]["room"] not in requested},
        "Protected run inventory",
    )
    result = {}
    for key in sorted(requested):
        room = study["rooms"][key]
        audit = room.get("retention")
        if key not in through:
            require(audit is None, "Spurious retention " + key)
            continue
        marks = sorted(through[key])
        require(
            audit and sorted(audit["fixed"]) == ["Held-" + k for k in marks],
            "Protected bay list " + key,
        )
        root = study["issued"][key]["unit"]
        a, b = [v[root]["origin_m"] for v in inventory]
        require(
            math.dist(a, audit["before_xyz"]) < 1e-5
            and math.dist(b, audit["after_xyz"]) < 1e-5
            and (not audit["anchored"] or math.dist(a[:2], b[:2]) < 1e-5),
            "Reopened cabinet displacement " + root,
        )
        (row,) = [r for r in room["options"] if r["candidate"] == room["selected"]]
        cross = row.get("cross_feed", False)
        joints = []
        if cross:
            circuits = [v for v in new["circuits"].values() if v["unit"] == root]
            require(
                sorted(c["system"] for c in circuits) == ["E", "S"],
                "Missing return or supply at " + root,
            )
            joints = [tee(c, root, inventory[1]) for c in circuits]
        shift = 1000 * math.dist(a, b)
        for mark in marks:
            printed(
                [
                    numbers[key],
                    root,
                    "Tee to outlets" if cross else "Local tree",
                    f"{shift:.1f}",
                    mark,
                ]
            )
        result[key] = dict(
            unit=root, move_mm=shift, protected=marks, tees=sorted(joints)
        )
    return dict(runs_m=lengths, rooms=result)
