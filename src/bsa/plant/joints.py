"""Compile explicit junction intent against the ports of an independently opened model."""

from collections import Counter
from itertools import combinations
import math

from . import continuity, rectangular_faces


POINT_TOL = 0.0001  # m, allows a design point rounded to 0.1 mm
JOINT_TOL = 1e-6
CURVES = {"DuctCurves", "PipeCurves"}
ENDS = {"DuctTerminal", "MechanicalEquipment", "PlumbingFixtures"}
ALLOWED = {"SupplyAir", "ReturnAir", "ExhaustAir", "OtherAir", "OtherPipe", "Sanitary"}


def name(s):
    return (
        isinstance(s, str)
        and 0 < len(s) <= 200
        and s.strip() == s
        and all(c.isprintable() for c in s)
    )


def point(v):
    return (
        isinstance(v, list)
        and len(v) == 3
        and all(type(c) in (int, float) and math.isfinite(c) for c in v)
    )


def validate(data, sha):
    if (
        not isinstance(data, dict)
        or set(data) != {"schema", "model_sha256", "basis", "joints"}
        or data["schema"] != "bsa.hvac-joints/1"
        or data["model_sha256"] != sha
        or not isinstance(data["basis"], str)
        or not data["basis"].strip()
        or not isinstance(data["joints"], list)
        or not data["joints"]
    ):
        raise ValueError("Supply the matching model hash and documented joint design")
    seen = set()
    for r in data["joints"]:
        if (
            not isinstance(r, dict)
            or "round_elbow" in r
            and "rectangular_elbow" in r
            or set(r) - {"round_elbow", "rectangular_elbow"}
            != {"id", "members", "point_m", "system_type", "classification"}
            or not name(r["id"])
            or r["id"] in seen
            or not name(r["system_type"])
            or not name(r["classification"])
            or r["classification"] not in ALLOWED
            or not point(r["point_m"])
            or not isinstance(r["members"], list)
            or len(r["members"]) not in (2, 3)
            or not all(name(k) for k in r["members"])
            or len(set(r["members"])) != len(r["members"])
        ):
            raise ValueError(
                "Declare unique joint, owners, shared XYZ in metres, type and classification"
            )
        seen.add(r["id"])
        if "round_elbow" in r or "rectangular_elbow" in r:
            rectangle = "rectangular_elbow" in r
            spec = r["rectangular_elbow" if rectangle else "round_elbow"]
            fields = {"radius_mm", "tail_mm", "minimum_straight_mm"}
            if (
                not isinstance(spec, dict)
                or rectangle
                and r["classification"] in ("Sanitary", "OtherPipe")
                or set(spec)
                not in (
                    fields | {"basis"},
                    fields
                    | (
                        {"basis", "max_translation_mm"}
                        if rectangle
                        else {"basis", "max_pullback_mm", "offset_angles_deg"}
                    ),
                )
                or "max_translation_mm" in spec
                and (
                    type(spec["max_translation_mm"]) not in (float, int)
                    or not math.isfinite(spec["max_translation_mm"])
                    or spec["max_translation_mm"] <= 0
                )
                or "max_pullback_mm" in spec
                and (
                    r["classification"] in {"OtherPipe", "Sanitary"}
                    or type(spec["max_pullback_mm"]) not in (float, int)
                    or not math.isfinite(spec["max_pullback_mm"])
                    or spec["max_pullback_mm"] <= 0
                    or not isinstance(spec["offset_angles_deg"], list)
                    or not spec["offset_angles_deg"]
                    or any(
                        type(v) not in (int, float) or not 5 <= v <= 85
                        for v in spec["offset_angles_deg"]
                    )
                )
                or not isinstance(spec["basis"], str)
                or not spec["basis"].strip()
                or any(
                    type(spec[k]) not in (float, int)
                    or not math.isfinite(spec[k])
                    or spec[k] < 3
                    for k in fields
                )
            ):
                raise ValueError(
                    "Document the sweep radius, tail and remaining straight, each at least 3 mm for native geometry"
                )
    return data["joints"]


def dot(a, b):
    if any(not point(v) or abs(math.hypot(*v) - 1) > 1e-6 for v in (a, b)):
        raise ValueError("Unknown connector axis")
    return sum(x * y for x, y in zip(a, b))


def dimensions(p):
    shape = p["shape"]
    keys = {"Round": ["diameter_mm"], "Rectangular": ["width_mm", "height_mm"]}.get(
        shape
    )
    if not keys or any(
        type(p.get(k)) not in (int, float) or not math.isfinite(p[k]) or p[k] <= 0
        for k in keys
    ):
        raise ValueError("Missing round or rectangular section")
    return [p[k] for k in keys]


def match(r, items):
    refs = []
    faces = []
    types = set()
    for mark in r["members"]:
        if mark not in items:
            raise ValueError("Unknown or ambiguous owner " + mark)
        e = items[mark]
        curve = e["role"] in CURVES
        if (
            not curve
            and e["role"] not in ENDS
            or e["pinned"]
            or e["grouped"]
            or curve
            and len(e.get("axis_m", [])) != 2
        ):
            raise ValueError(
                "Need editable straight runs or independent devices at " + mark
            )
        pins = [
            p
            for p in e["connectors"]
            if math.dist(p["origin_m"], r["point_m"]) <= POINT_TOL
        ]
        if len(pins) != 1:
            raise ValueError("Ambiguous or missing design port on " + mark)
        p = pins[0]
        faces.append(p)
        if (
            p["connector_type"] != "End"
            or p["classification"] != r["classification"]
            or p["physically_connected"]
            or p["references"]
            or (
                curve
                or p["system"]
                or p["system_type_id"] is not None
                or p["system_type"] is not None
            )
            and (p["system_type"] != r["system_type"] or not p["system_type_id"])
        ):
            raise ValueError("Check existing joint and system on " + mark)
        if p["system_type_id"] is not None:
            types.add(p["system_type_id"])
        if curve:
            a, b = e["axis_m"]
            if min(math.dist(x, p["origin_m"]) for x in (a, b)) > JOINT_TOL:
                raise ValueError("Curve end does not match connector on " + mark)
        refs.append(
            dict(
                uid=e["unique_id"],
                port=p["id"],
                mark=mark,
                curve=curve,
                point=p["origin_m"],
                normal=p["normal"],
                shape=p["shape"],
                dimensions=dimensions(p),
                domain=p["domain"],
                width_axis=p.get("width_axis"),
            )
        )
    if (
        not any(p["curve"] for p in refs)
        or len(types) != 1
        or len({(a["domain"], a["shape"]) for a in refs}) != 1
        or any(
            math.dist(a["point"], b["point"]) > JOINT_TOL
            for a, b in combinations(refs, 2)
        )
    ):
        raise ValueError("Use coincident compatible ends on one system type")
    domain = (
        "DomainPiping"
        if r["classification"] in ("OtherPipe", "Sanitary")
        else continuity.AIR
    )
    if refs[0]["domain"] != domain:
        raise ValueError("Wrong service domain")
    a, b = refs[:2]
    if len(refs) == 3:
        if not all(e["curve"] for e in refs):
            raise ValueError("A tee requires three straight runs")
        run = [
            (i, j)
            for i, j in combinations(range(3), 2)
            if dot(refs[i]["normal"], refs[j]["normal"]) < -0.999999
        ]
        if len(run) != 1:
            raise ValueError("No unique straight-through pair for tee")
        i, j = run[0]
        refs = [refs[i], refs[j], refs[3 - i - j]]
        if abs(dot(refs[0]["normal"], refs[2]["normal"])) > 1e-5:
            raise ValueError("Non-orthogonal tee needs a fitting specification")
        kind = "tee"
    else:
        cosine = dot(a["normal"], b["normal"])
        same = all(
            abs(x - y) <= 0.01
            for x, y in zip(a["dimensions"], b["dimensions"], strict=True)
        )
        if not (a["curve"] and b["curve"]):
            tolerance = -0.9997 if r["classification"] == "Sanitary" else -0.999999
            if a["shape"] == "Rectangular":
                same = rectangular_faces.compare(*faces) in rectangular_faces.MATCH
            if not same or cosine > tolerance:
                raise ValueError("Mismatched device faces")
            if b["curve"]:
                refs.reverse()
            kind = "device"
        elif cosine < -0.999999:
            kind = "union" if same else "transition"
        elif not -math.cos(math.radians(2)) <= cosine <= 0.08716:
            raise ValueError("Angle needs an explicit routing revision")
        else:
            kind = "elbow"
    result = dict(**r, kind=kind, ports=refs, type_id=next(iter(types)))
    if "round_elbow" in r:
        spec = r["round_elbow"]
        if (
            kind != "elbow"
            or a["shape"] != "Round"
            or abs(cosine) > 1e-9
            or abs(a["dimensions"][0] - b["dimensions"][0]) > 1e-6
            or spec["radius_mm"] <= a["dimensions"][0] / 2
        ):
            raise ValueError(
                "A round sweep needs equal diameters, perpendicular runs and a positive inside radius"
            )
        result["sweep"] = dict(
            **spec, pipe=domain == "DomainPiping", diameter_mm=a["dimensions"][0]
        )
    if "rectangular_elbow" in r:
        spec = r["rectangular_elbow"]
        if (
            kind != "elbow"
            or a["shape"] != "Rectangular"
            or domain != continuity.AIR
            or abs(cosine) > 1e-9
            or any(
                abs(x - y) > 1e-6
                for x, y in zip(a["dimensions"], b["dimensions"], strict=True)
            )
        ):
            raise ValueError("Need perpendicular rectangular ducts of equal section")
        # Both endpoints must agree on the plane. Reject twist, including
        # a quarter turn on square ducts with apparently matching dimensions.
        parallel = abs(dot(a["width_axis"], b["width_axis"]))
        along = [abs(dot(p["width_axis"], q["normal"])) for p, q in ((a, b), (b, a))]
        if any(abs(dot(p["normal"], p["width_axis"])) > 1e-6 for p in refs):
            raise ValueError("Invalid duct width direction")
        if parallel < 1e-6 and min(along) > 0.999999:
            in_plane = True
        elif parallel > 0.999999 and max(along) < 1e-6:
            in_plane = False
        else:
            raise ValueError("Twisted rectangular section")
        width, height = a["dimensions"]
        if spec["radius_mm"] <= (width if in_plane else height) / 2:
            raise ValueError("Rectangular sweep needs a positive inside radius")
        result["sweep"] = dict(
            **spec,
            pipe=False,
            width_mm=width,
            height_mm=height,
            width_in_plane=in_plane,
        )
    return result


def reserve_lengths(work, items, holds):
    # Only a specified sweep has known takeout ahead of native routing.
    # One reserved end must not consume the straight needed at the other.
    reserved = {}
    for row in work:
        if "sweep" not in row or "offset" in row:
            yield row
            continue
        spec = row["sweep"]
        allocation = {}
        for p in row["ports"]:
            mark = p["mark"]
            spent, minimum, other = reserved.get(mark, (0, 0, None))
            need = spent + spec["radius_mm"] + spec["tail_mm"]
            minimum = max(minimum, spec["minimum_straight_mm"])
            length = math.dist(*items[mark]["axis_m"]) * 1000
            if not math.isfinite(length) or length - need < minimum - 1e-5:
                holds.append(
                    dict(
                        id=row["id"],
                        reason="Insufficient straight for specified bend",
                        mark=mark,
                        reserved_by=other,
                        required_mm=need + minimum,
                        available_mm=length,
                    )
                )
                break
            allocation[mark] = (need, minimum, row["id"])
        else:
            reserved.update(allocation)
            yield row


def compile_plan(capture, requests):
    if capture["link_instances"]:
        raise ValueError("Standalone host required for fitting creation")
    marks = Counter(e["mark"] for e in capture["elements"])
    items = {e["mark"]: e for e in capture["elements"] if marks[e["mark"]] == 1}
    work = []
    holds = []
    used = set()
    for r in requests:
        if r["id"] in marks:
            raise ValueError("Joint mark already exists " + r["id"])
        try:
            entry = match(r, items)
        except ValueError as error:
            holds.append(dict(id=r["id"], reason=str(error)))
            continue
        keys = {(p["uid"], p["port"]) for p in entry["ports"]}
        if keys & used:
            raise ValueError("Duplicate design port on " + r["id"])
        used.update(keys)
        work.append(entry)
    order = ["device", "tee", "union", "transition", "elbow"]
    work.sort(key=lambda j: (order.index(j["kind"]), j["id"]))
    search = []
    if any(
        {"max_pullback_mm", "max_translation_mm"}.intersection(r.get("sweep", {}))
        for r in work
    ):
        from . import joint_offsets

        search = joint_offsets.redesign(work, items, capture["elements"])
    work = list(reserve_lengths(work, items, holds))
    return dict(
        joints=work,
        holds=holds,
        kinds=dict(Counter(r["kind"] for r in work)),
        offset_search=search,
    )
