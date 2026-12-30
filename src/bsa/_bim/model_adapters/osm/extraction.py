"""Recover world geometry from SDK spaces without applying synthetic multipliers."""

from math import isclose

from ...readback import Glazing, Model, Space, glazing, to_document
from ...readback.model import identifier
from ...readback.room_shell import measure_shell
from ...readback.room_walls import check_opening
from . import features as attr

WINDOWS = ("FixedWindow", "OperableWindow")
GLASS_PREFIX = "A-GLAZ/"
LIMITS = [
    "Site coordinates include the space placement and building north axis. Quantities cover physical instances only.",
    "Only a declared unframed glass face establishes clear dimensions. Retain other openings and all systems in the original OSM.",
    "Surface observations do not transfer adjacencies, operating schedules, shading, loads or HVAC to the neutral model.",
]


def _vertices(item, transform):
    result = []
    for point in item.vertices():
        v = transform * point
        result.append((v.x(), v.y(), v.z()))
    return result


def _opening(pane, transform, tagged):
    name = pane.nameString()
    frame = not pane.windowPropertyFrameAndDivider().empty()
    uid = None
    if tagged:
        uid = attr.uid(pane)
    elif name.startswith(GLASS_PREFIX):
        uid = identifier(name[len(GLASS_PREFIX) :], "OSM glass mark")
    if uid and (pane.subSurfaceType() not in WINDOWS or frame or pane.multiplier() != 1):
        raise ValueError("An OSM clear pane must be a single unframed window")
    return dict(
        id=attr.ref(pane) if tagged else name,
        kind=pane.subSurfaceType(),
        net_uid=uid,
        multiplier=pane.multiplier(),
        has_frame=frame,
        vertices_m=_vertices(pane, transform),
        gross_m2=pane.grossArea(),
        net_m2=pane.netArea(),
    )


def _surface(face, transform, tagged):
    openings = [_opening(p, transform, tagged) for p in face.subSurfaces()]
    return dict(
        id=attr.ref(face) if tagged else face.nameString(),
        kind=face.surfaceType(),
        exposure=face.outsideBoundaryCondition(),
        sun=face.sunExposure(),
        wind=face.windExposure(),
        vertices_m=_vertices(face, transform),
        gross_m2=face.grossArea(),
        net_m2=face.netArea(),
        openings=sorted(openings, key=lambda x: x["id"]),
    )


def _dim(s, tagged):
    transform = s.siteTransformation()
    faces = sorted((_surface(f, transform, tagged) for f in s.surfaces()), key=lambda x: x["id"])
    shell = measure_shell([face["vertices_m"] for face in faces])
    uid = attr.uid(s) if tagged else "osm-space-" + str(s.handle()).strip("{}")
    room = Space(
        uid=uid,
        number=attr.feature(s, attr.NUMBER) if tagged else None,
        name=attr.feature(s, "displayName") if tagged else s.nameString(),
        loops_m=shell.loops(),
        height_m=shell.height,
        area_m2=shell.footprint.area,
    )
    conflicts = [
        key
        for key, x, y in (("area", s.floorArea(), room.area_m2), ("volume", s.volume(), shell.volume))
        if not isclose(x, y, rel_tol=1e-9, abs_tol=1e-6)
    ]
    openings = [p for f in faces for p in f["openings"]]
    zone = s.thermalZone()
    row = dict(
        space=s.nameString(),
        zone=None if zone.empty() else zone.get().nameString(),
        multiplier=s.multiplier(),
        part_of_total_area=s.partofTotalFloorArea(),
        space_origin_m=[s.xOrigin(), s.yOrigin(), s.zOrigin()],
        relative_north_deg=s.directionofRelativeNorth(),
        sdk_area_m2=s.floorArea(),
        sdk_volume_m3=s.volume(),
        measured_area_m2=room.area_m2,
        measured_volume_m3=shell.volume,
        quantity_discrepancies=conflicts,
        glazing=sum(p["kind"] in WINDOWS for p in openings),
        skylights=sum(
            p["kind"] in ("Skylight", "TubularDaylightDome", "TubularDaylightDiffuser") for p in openings
        ),
        ceilings=[dict(elevation_m=z, area_m2=a) for z, a in shell.ceilings],
        surfaces=faces,
    )
    return room, row


def _panes(room, row):
    for face in row["surfaces"]:
        for p in face["openings"]:
            if (uid := p["net_uid"]) is None:
                continue
            measured = glazing.measure(p["vertices_m"], [room])
            pane = Glazing(uid=uid, **measured)
            if face["kind"] != "Wall" or not isclose(p["net_m2"], pane.area_m2, abs_tol=1e-6, rel_tol=1e-9):
                raise ValueError("Changed OSM clear pane area or parent surface type")
            check_opening(face["vertices_m"], p["vertices_m"])
            yield pane


def inspect(model, frame, diagnostics):
    building = model.getBuilding()
    profile = attr.feature(building, attr.MARK)
    if profile is not None and (profile != attr.PROFILE or attr.feature(building, attr.FRAME) != frame):
        raise ValueError("Unexpected OSM transfer profile or coordinate frame")
    tagged = bool(profile)
    rooms = []
    panes = []
    native = {}
    for item in model.getSpaces():
        room, row = _dim(item, tagged)
        rooms.append(room)
        panes.extend(_panes(room, row))
        native[room.uid] = row
    if not rooms:
        raise ValueError("Expected at least one measured OSM space")
    neutral = Model(
        frame=frame,
        elements=(),
        spaces=tuple(sorted(rooms, key=lambda x: x.uid)),
        glazing=tuple(sorted(panes, key=lambda x: x.uid)),
    )
    faces = [face for row in native.values() for face in row["surfaces"]]
    openings = sum(len(face["openings"]) for face in faces)
    if len(faces) != len(model.getSurfaces()) or openings != len(model.getSubSurfaces()):
        raise ValueError("Detached OSM surface or opening")
    conflicts = sum(bool(row["quantity_discrepancies"]) for row in native.values())
    limits = list(LIMITS)
    if any(row["multiplier"] != 1 for row in native.values()):
        limits.append("Zone multipliers remain in native evidence and do not create additional rooms.")
    if any(room.height_m is None for room in rooms):
        limits.append("Stepped ceilings have no single neutral height. Retain the original volume evidence.")
    if conflicts:
        limits.append(
            "SDK overrides differ from the measured shell. Resolve quantity conflicts before analysis."
        )
    if openings > len(panes):
        limits.append(f"{openings - len(panes)} openings do not establish net glass.")
    evidence = dict(
        openstudio=diagnostics,
        transfer_profile=profile,
        building_north_deg=building.northAxis(),
        spaces=len(rooms),
        thermal_zones=len(model.getThermalZones()),
        surfaces=len(faces),
        openings=openings,
        quantity_conflicts=conflicts,
        simulation_executed=False,
        design_accepted=False,
    )
    if tagged:
        from .thermal import audit

        audit(model, neutral, native, evidence)
    return dict(model=to_document(neutral), native=native, evidence=evidence, limitations=limits)
