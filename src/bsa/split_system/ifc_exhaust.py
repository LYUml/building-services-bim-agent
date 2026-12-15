"""Count separately identified WC terminals and survey possible transfer doors."""

from collections import defaultdict

import ifcopenshell
import ifcopenshell.geom as geom
from ifcopenshell.util import element, shape
import shapely as sh
from shapely import affinity

from bsa.field import spaces
from bsa.roomair import exhaust
from . import ifc_connections, ifc_footprint, ifc_voids


def is_protected(door):
    p = element.get_pset(door, "Pset_DoorCommon") or {}
    return (
        p.get("FireRating") not in (None, "")
        or p.get("AcousticRating") not in (None, "")
        or any(
            p.get(key) not in (None, False)
            for key in ("SmokeStop", "FireExit", "IsExternal")
        )
    )


def space_for(obj, areas, angle, settings):
    """Check space containment and the world SI centre of the fixture where available."""
    owner = element.get_container(obj)
    room = owner.GlobalId if owner is not None and owner.is_a("IfcSpace") else None
    if obj.Representation:
        form = geom.create_shape(settings, obj)
        low, high = shape.get_bbox(shape.get_vertices(form.geometry))
        x, y, z = (float(a + b) / 2 for a, b in zip(low, high, strict=True))
        point = affinity.rotate(sh.Point(x, y), angle, origin=(0, 0))
        choices = [
            a["guid"]
            for a in areas
            if a["z"] <= z < a["z"] + a["h"] and a["p"].contains(point)
        ]
        if len(choices) != 1 or room and room != choices[0]:
            raise ValueError("Check WC location and containment " + obj.GlobalId)
        return choices[0], "space_and_body" if room else "body"
    if room and any(r["guid"] == room for r in areas):
        return room, "space"
    raise ValueError("Missing WC space or body " + obj.GlobalId)


def inventory(model, floor, scene, angle):
    areas = [e for e in scene if e["category"] == "area"]
    settings = geom.settings()
    settings.set("use-world-coords", True)
    result = defaultdict(list)
    seen = set()
    for obj in model.by_type("IfcFlowTerminal"):
        family = element.get_type(obj)
        if not (
            obj.is_a("IfcSanitaryTerminal")
            or family
            and family.is_a("IfcSanitaryTerminalType")
        ):
            continue
        storey, _ = ifc_footprint.room_storey(obj, element)
        if not storey or not storey.is_a("IfcBuildingStorey"):
            raise ValueError("No verified sanitary terminal storey " + obj.GlobalId)
        if "F" + str(storey.id()) != floor:
            continue
        uid = obj.GlobalId
        if not uid or uid in seen:
            raise ValueError("Missing or repeated sanitary terminal identity")
        seen.add(uid)
        kinds = {
            kind
            for node in (obj, family)
            if (kind := getattr(node, "PredefinedType", None))
            not in (None, "NOTDEFINED")
        }
        if len(kinds) != 1 or "USERDEFINED" in kinds:
            raise ValueError("Review sanitary terminal function " + uid)
        kind = kinds.pop()
        if kind in ("TOILETPAN", "URINAL"):
            dest, method = space_for(obj, areas, angle, settings)
            result[dest].append(dict(guid=uid, kind=kind, method=method))
    return {
        key: sorted(values, key=lambda row: row["guid"])
        for key, values in sorted(result.items())
    }


def bind(path, data, scope, request):
    if (
        not isinstance(request, dict)
        or "policy" not in request
        or request.keys() - {"policy", "system"}
    ):
        raise ValueError("Specify separate exhaust policy and optional system")
    if data["pending"] or scope["counts"]["unresolved"]:
        raise ValueError("Resolve geometry and room uses before assigning transfer air")
    scope["separate_exhaust"] = survey(path, data, scope, request["policy"])


def survey(path, data, scope, policy):
    rooms, _ = exhaust.roles(scope, policy)
    if ifc_connections.conflicts(data, rooms):
        raise ValueError("Review shading geometry before assigning transfer air")
    ifc_voids.check_rooms(data, rooms)
    levels = {r["floor"] for r in rooms.values()}
    if len(levels) != 1 or set(data.get("area_review", {})).intersection(rooms):
        raise ValueError(
            "Need a single verified storey with body sections for separate extract"
        )
    (floor,) = levels
    scene = spaces.parse(data)[floor]
    original = ifcopenshell.open(str(path))
    fixtures = inventory(original, floor, scene, data["rotation_to_north_deg"])
    uncovered = {uid for uid in fixtures if rooms.get(uid, {}).get("role") != "extract"}
    if uncovered:
        raise ValueError(
            "WC fixtures outside exhaust scope " + ", ".join(sorted(uncovered))
        )
    barriers = [
        e["guid"]
        for e in scene
        if e["kind"] == "DOOR" and is_protected(original.by_guid(e["guid"]))
    ]
    return exhaust.design(scene, scope, fixtures, policy, barriers=barriers)
