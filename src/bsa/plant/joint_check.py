"""Read-only comparison of designed joints with the actual reopened network."""

from collections import Counter
from math import dist, isfinite
from . import joints, continuity, rectangular_faces


def index(capture):
    owners = {e["unique_id"]: e for e in capture["elements"]}
    if len(owners) != len(capture["elements"]) or len(
        {e["id"] for e in owners.values()}
    ) != len(owners):
        raise ValueError("Ambiguous Revit owner identity")
    ports = {}
    for uid, e in owners.items():
        for p in e["connectors"]:
            key = (uid, p["id"])
            if key in ports or not joints.point(p["origin_m"]):
                raise ValueError("Ambiguous or invalid Revit port")
            ports[key] = p
    return owners, ports


def face(key, pins, request):
    p = pins[key]
    peer = continuity.reciprocal(key, pins)
    if peer is None:
        raise ValueError("Missing reciprocal physical connection")
    q = pins[peer]
    for end in [p, q]:
        if (
            end["connector_type"] != "End"
            or end["domain"] != request["ports"][0]["domain"]
            or end["classification"] != request["classification"]
            or end["system_type_id"] != request["type_id"]
            or end["system_type"] != request["system_type"]
        ):
            raise ValueError("Connected to a different service")
    cos = -0.9997 if request["classification"] == "Sanitary" else -0.999999
    if p["shape"] == "Rectangular":
        compatible = rectangular_faces.compare(p, q) in rectangular_faces.MATCH
    else:
        compatible = (
            p["shape"] == q["shape"]
            and joints.dot(p["normal"], q["normal"]) <= cos
            and all(
                abs(x - y) <= 0.01
                for x, y in zip(joints.dimensions(p), joints.dimensions(q), strict=True)
            )
        )
    if dist(p["origin_m"], q["origin_m"]) > joints.JOINT_TOL or not compatible:
        raise ValueError("Opposed faces do not coincide or sections differ")
    return peer


def fitting(row, added, marks, pins):
    """Recognize a direct device link or exactly one fitting with optional automatic reducers."""
    ends = {(p["uid"], p["port"]) for p in row["ports"]}
    if row["kind"] == "device":
        if {face(k, pins, row) for k in ends} != ends:
            raise ValueError("Wrong peer at a device")
        return {}
    name = row["id"]
    primary = marks.get(name)
    role = (
        "PipeFitting" if row["ports"][0]["domain"] == "DomainPiping" else "DuctFitting"
    )
    if (
        not primary
        or primary["role"] != role
        or len(primary["connectors"]) != len(ends)
    ):
        raise ValueError("Missing primary fitting or unexpected branch")
    used = {name: primary["unique_id"]}
    for p in primary["connectors"]:
        peer = face((used[name], p["id"]), pins, row)
        if peer[0] in added:
            secondary = added[peer[0]]
            tag = name + "-T" + str(p["id"])
            if (
                secondary["mark"] != tag
                or secondary["role"] != role
                or len(secondary["connectors"]) != 2
            ):
                raise ValueError("Unexpected intermediate part")
            used[tag] = peer[0]
            other = next(c for c in secondary["connectors"] if c["id"] != peer[1])
            peer = face((peer[0], other["id"]), pins, row)
        if peer not in ends:
            raise ValueError("Fitting joins unapproved ends")
        ends.remove(peer)
    return used


def original(uid, x, y, before, after, changed):
    # Revit may merge numbered system instances and recalculate indicated
    # flows. Preserve the design settings and the service type, not its number.
    computed = {"flow_m3h"} if x["role"] == "DuctCurves" else set()
    for key in (
        (x.keys() | y.keys())
        - computed
        - {
            "connectors",
            "displayed_flow",
            "axis_m",
            "length_m",
        }
    ):
        if x.get(key) != y.get(key):
            raise ValueError("Changed original " + key)
    if {p["id"] for p in x["connectors"]} != {p["id"] for p in y["connectors"]}:
        raise ValueError("Changed connector set")
    for p in x["connectors"]:
        k = uid, p["id"]
        q = after[k]
        variable = {
            "references",
            "origin_m",
            "normal",
            "physically_connected",
            "system",
            "system_id",
            "direction",
            "flow_m3h",
        }
        if k in changed and p["system_type_id"] is None:
            variable.update(["system_type", "system_type_id"])
        if any(p.get(key) != q.get(key) for key in (p.keys() | q.keys()) - variable):
            raise ValueError("Changed connector settings")
        offset = changed.get(k, {}).get("offset")
        if (
            not offset
            and p["normal"] != q["normal"]
            and joints.dot(p["normal"], q["normal"]) < 0.999999
        ):
            raise ValueError("Rotated original port")
        a, b = p["origin_m"], q["origin_m"]
        if k not in changed:
            if (
                dist(a, b) > joints.JOINT_TOL
                or p["physically_connected"] != q["physically_connected"]
                or continuity.reciprocal(k, before) != continuity.reciprocal(k, after)
                or references(p) != references(q)
            ):
                raise ValueError("Unrequested displacement or reconnection")
        elif offset:
            target = offset["faces"][x["mark"]]
            if (
                dist(b, target["point"]) > joints.JOINT_TOL
                or joints.dot(q["normal"], target["ray"]) > -0.999999
                or y["length_m"] * 1000
                < changed[k]["sweep"]["minimum_straight_mm"] - 0.001
            ):
                raise ValueError("Revised offset does not match design faces")
        elif x["role"] in joints.CURVES:
            delta = [v - w for v, w in zip(a, b)]
            trim = sum(v * n for v, n in zip(delta, p["normal"]))
            if (
                trim < -joints.JOINT_TOL
                or dist(delta, [n * trim for n in p["normal"]]) > joints.JOINT_TOL
            ):
                raise ValueError("Run extended or moved off axis")
            spec = changed[k].get("sweep")
            if spec and (
                abs(trim * 1000 - spec["radius_mm"] - spec["tail_mm"]) > 0.001
                or y["length_m"] * 1000 < spec["minimum_straight_mm"] - 0.001
            ):
                raise ValueError("Bend takeout or remaining straight differs")
        elif dist(a, b) > joints.JOINT_TOL:
            raise ValueError("Moved device")
    if x.get("axis_m"):
        if len(y.get("axis_m", [])) != 2 or not all(
            joints.point(p) for p in y["axis_m"]
        ):
            raise ValueError("Missing native axis")
        if x["role"] in joints.CURVES:
            length = dist(*y["axis_m"])
            if (
                not isfinite(y["length_m"])
                or length <= joints.JOINT_TOL
                or abs(length - y["length_m"]) > joints.JOINT_TOL
                or any(
                    min(dist(a, p["origin_m"]) for p in y["connectors"])
                    > joints.JOINT_TOL
                    for a in y["axis_m"]
                )
            ):
                raise ValueError("Axis and connector readbacks disagree")
        elif x["axis_m"] != y["axis_m"] or x.get("length_m") != y.get("length_m"):
            raise ValueError("Changed service geometry")


def references(port):
    return Counter(
        (
            r["owner_unique_id"],
            r["connector_id"],
            r["api_connected_to"],
            r["reciprocal_reference"],
        )
        for r in port["references"]
    )


def compare(before, after, plan, log):
    old, p0 = index(before)
    fresh, p1 = index(after)
    if not old.keys() <= fresh.keys() or any(
        before[k] != after[k] for k in ("views", "frame", "link_instances")
    ):
        raise ValueError(
            "Lost native elements or changed view, frame or link inventory"
        )
    added = {k: v for k, v in fresh.items() if k not in old}
    marks = {v["mark"]: v for v in added.values()}
    known = Counter(e["mark"] for e in fresh.values())
    if len(marks) != len(added) or any(not k or known[k] != 1 for k in marks):
        raise ValueError("Missing or duplicate fitting mark")
    requests = {r["id"]: r for r in plan["joints"]}
    done = {r["id"]: r["uid"] for r in log["joined"]}
    if Counter(r["id"] for r in log["joined"] + log["holds"]) != Counter(
        requests.keys()
    ):
        raise ValueError("Missing or repeated authoring result")
    claimed = {k: v for k, v in done.items() if v is not None}
    for extra in log["secondary"]:
        if (
            extra["id"] in claimed
            or extra["parent"] not in done
            or not extra["id"].startswith(extra["parent"] + "-T")
        ):
            raise ValueError("Unassigned automatic transition")
        claimed[extra["id"]] = extra["uid"]
    if claimed != {k: e["unique_id"] for k, e in marks.items()}:
        raise ValueError("Unexpected fitting inventory on reopen")
    changed = {}
    faults = []
    verified = []
    matched = set()
    for tag in sorted(done):
        row = requests[tag]
        if "offset" in row and (
            row["offset"]["mate"] not in done
            or any(k not in done for k in row["offset"]["batch"])
        ):
            raise ValueError("Partial paired offset")
        for end in row["ports"]:
            changed[end["uid"], end["port"]] = row
        try:
            parts = fitting(row, added, marks, p1)
            if done[tag] != parts.get(tag) or matched.intersection(parts):
                raise ValueError("Fitting identity or ownership differs")
            matched.update(parts)
        except ValueError as exc:
            faults.append(
                dict(
                    id=tag,
                    members=row["members"],
                    point_m=row["point_m"],
                    reason=str(exc),
                )
            )
        else:
            verified.append(
                dict(id=tag, members=row["members"], kind=row["kind"], fittings=parts)
            )
    if matched != claimed.keys():
        faults.append(
            dict(reason="Unverified new parts", marks=sorted(claimed.keys() - matched))
        )
    for uid, x in old.items():
        try:
            original(uid, x, fresh[uid], p0, p1, changed)
        except ValueError as exc:
            faults.append(dict(mark=x["mark"], owner=uid, reason=str(exc)))
    flows = [
        dict(
            mark=e["mark"],
            uid=uid,
            before=e.get("displayed_flow"),
            after=fresh[uid].get("displayed_flow"),
        )
        for uid, e in old.items()
        if e.get("displayed_flow") != fresh[uid].get("displayed_flow")
    ]
    return dict(
        verified=verified,
        faults=faults,
        originals=len(old),
        added=len(added),
        changed_display_flows=len(flows),
        display_changes=flows,
    )
