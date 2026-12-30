"""Reconstruct the tagged study from native gbXML geometry and SI properties."""

from ....room_envelope import SCHEMA, SCOPE, validate
from ...base import Observation
from ..profile import ENVELOPE, ENVELOPE_VERSION
from .geometry import measure
from .links import Links, check, child, label, scalar

LIMITS = (
    "One isolated ground-floor prism with +Y north. Exposure and unframed openings are explicit study assumptions.",
    "Surface types, layers and simple glazing are declared inputs, separate from measured shell and clear glass.",
    "The neutral model carries geometry only. Supply properties explicitly for downstream analysis. No shading, loads, schedules or HVAC included.",
)


def _shell(root, space):
    check(
        root,
        ("Campus", "Zone", "Construction", "Layer", "Material", "WindowType"),
        id=ENVELOPE,
        version=ENVELOPE_VERSION,
        lengthUnit="Meters",
        areaUnit="SquareMeters",
        volumeUnit="CubicMeters",
        temperatureUnit="C",
        useSIUnitsForResults="true",
    )
    check(child(root, "Zone"), id="Zone-1")
    campus = check(child(root, "Campus"), ("Description", "Building", "Surface"), id="Campus-1")
    label(campus, "Description")
    building = check(
        child(campus, "Building"), ("Description", "Area", "Space"), id="Building-1", buildingType="Unknown"
    )
    room = check(
        child(building, "Space"),
        ("Name", "Description", "CADObjectId", "ShellGeometry", "Area", "Volume"),
        id="Space-1",
        zoneIdRef="Zone-1",
    )
    label(room, "CADObjectId")
    if space.name is not None:
        label(room, "Name")
    if space.number is not None:
        label(room, "Description")
    for item in (building, room):
        if abs(scalar(item, "Area", unit="SquareMeters") - space.area_m2) > 1e-6:
            raise ValueError("gbXML envelope area mismatch")
    if abs(scalar(room, "Volume", unit="CubicMeters") - space.area_m2 * space.height_m) > 1e-6:
        raise ValueError("gbXML envelope volume mismatch")
    shape = check(child(room, "ShellGeometry"), ("ClosedShell",), id="Shell-1", unit="Meters")
    shell = check(child(shape, "ClosedShell"), ("PolyLoop",))
    return campus, shell, label(building, "Description")


def observe(root, model, evidence, native):
    if len(model.spaces) != 1 or len(model.spaces[0].loops_m) != 1:
        raise ValueError("Expected one gbXML envelope room without shafts")
    space = model.spaces[0]
    campus, shell, basis = _shell(root, space)
    links = Links(root)
    result, windows = measure(campus, shell, model, links)
    spec = validate(
        result,
        dict(
            schema=SCHEMA,
            basis=basis,
            space_uid=space.uid,
            scope=SCOPE,
            north="+Y",
            ground_elevation_m=space.loops_m[0][0][2],
            opaque_constructions=links.finish(),
            windows=windows,
        ),
    )
    native[space.uid].update(envelope=spec, glazing=len(windows), envelope_surfaces=len(shell))
    return Observation(result, evidence, native, LIMITS)
