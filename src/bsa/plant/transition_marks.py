"""Recover missing duct transition marks from two independently verified connections."""

from collections import Counter
from math import dist

from . import continuity, joint_check, joints


def _link(owner, port, owners, pins, names):
    uid, number = joint_check.face(
        (owner["unique_id"], port["id"]),
        pins,
        dict(
            ports=[port],
            classification=port["classification"],
            type_id=port["system_type_id"],
            system_type=port["system_type"],
        ),
    )
    neighbour = owners[uid]
    mark = neighbour.get("mark")
    end = pins[uid, number]
    if (
        neighbour["role"] not in {"DuctCurves", "DuctFitting"}
        or not joints.name(mark)
        or names[mark.strip().casefold()] != 1
        or type(number) is not int
        or number < 0
        or any(end.get(k) != port[k] for k in ("system_id", "system"))
    ):
        raise ValueError("No unique marked adjacent duct or fitting on this system")
    return dict(
        uid=uid,
        mark=mark,
        role=neighbour["role"],
        port=number,
        transition_port=port["id"],
        shape=port["shape"],
        section_mm=joints.dimensions(port),
        xyz_m=port["origin_m"],
    )


def _identify(e, owners, pins, names, *, reopened=False):
    if (
        e.get("role") != "DuctFitting"
        or e.get("native_class") != "FamilyInstance"
        or e.get("part_type") != "Transition"
        or e.get("pinned") is not False
        or e.get("grouped") is not False
        or not reopened
        and e.get("mark") not in (None, "")
        or len(e["connectors"]) != 2
    ):
        raise ValueError("Need an unmarked independent two-port native transition")
    a, b = e["connectors"]
    service = ("system", "system_id", "system_type", "system_type_id", "classification")
    if (
        a["domain"] != continuity.AIR
        or b["domain"] != continuity.AIR
        or a.get("classification") not in continuity.SERVICES
        or not all(a.get(k) and a[k] == b.get(k) for k in service)
        or any(
            type(a[k]) is not int or a[k] <= 0 for k in ("system_id", "system_type_id")
        )
    ):
        raise ValueError("Transition service is unverified or inconsistent")
    if (
        joints.dot(a.get("normal"), b.get("normal")) > -0.999999
        or dist(a["origin_m"], b["origin_m"]) <= joints.JOINT_TOL
        or a["shape"] == b["shape"]
        and all(
            abs(x - y) <= 0.01
            for x, y in zip(
                sorted(joints.dimensions(a)), sorted(joints.dimensions(b)), strict=True
            )
        )
    ):
        raise ValueError("No confirmed change of section between opposed faces")
    links = sorted(
        (_link(e, p, owners, pins, names) for p in (a, b)),
        key=lambda x: (x["role"] != "DuctFitting", x["mark"].casefold()),
    )
    parent, other = links
    if other["role"] != "DuctCurves" or parent["uid"] == other["uid"]:
        raise ValueError("Need two distinct neighbours including a rigid duct")
    # Use the same parent-port convention as new tees in _junctions.name_secondary.
    mark = parent["mark"] + "-T" + str(parent["port"])
    if not joints.name(mark) or names[mark.casefold()] != int(reopened):
        raise ValueError("Proposed transition mark is occupied or too long")
    return dict(uid=e["unique_id"], id=e["id"], mark=mark, peers=links)


def inspect(capture):
    """Read-only. A finding confers no authority to change the captured file."""
    pending, candidates = [], []
    rows = [
        e
        for e in capture["elements"]
        if e.get("role") == "DuctFitting" and not (e.get("mark") or "").strip()
    ]
    if rows:
        owners, pins = joint_check.index(capture)
        names = Counter(
            (e.get("mark") or "").strip().casefold() for e in owners.values()
        )
        for e in sorted(rows, key=lambda x: x["unique_id"]):
            try:
                if capture.get("link_instances") != []:
                    raise ValueError("Standalone service inventory required")
                candidates.append(_identify(e, owners, pins, names))
            except (ValueError, KeyError, TypeError) as err:
                pending.append(dict(uid=e["unique_id"], id=e["id"], reason=str(err)))
    counts = Counter(r["mark"].casefold() for r in candidates)
    edits = []
    for row in candidates:
        if counts[row["mark"].casefold()] == 1:
            edits.append(row)
        else:
            pending.append(
                dict(
                    uid=row["uid"], id=row["id"], reason="Conflicting transition marks"
                )
            )
    return dict(proposals=edits, pending=pending)


def expected(capture, proposals):
    """Derive the comparison state. Preserve both native captures unmodified."""
    marks = {r["uid"]: r["mark"] for r in proposals}
    return dict(
        capture,
        elements=[
            dict(e, mark=marks[e["unique_id"]]) if e["unique_id"] in marks else e
            for e in capture["elements"]
        ],
    )


def verify(capture, proposals):
    """Re-identify both physical neighbours after the write, even if flow was recalculated."""
    if capture.get("link_instances") != []:
        raise ValueError("Unexpected links after marking transitions")
    owners, pins = joint_check.index(capture)
    names = Counter((e.get("mark") or "").strip().casefold() for e in owners.values())
    for planned in proposals:
        e = owners.get(planned["uid"])
        if (
            not e
            or e.get("mark") != planned["mark"]
            or names[e["mark"].casefold()] != 1
        ):
            raise ValueError(
                "Missing or duplicated reopened transition " + planned["mark"]
            )
        actual = _identify(e, owners, pins, names, reopened=True)
        if actual != planned:
            raise ValueError(
                "Reopened transition connections differ at " + planned["mark"]
            )
