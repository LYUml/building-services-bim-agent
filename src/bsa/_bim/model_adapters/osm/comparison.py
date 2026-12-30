"""Reconcile the translator's persisted surfaces and assigned properties against gbXML."""

from math import atan2, degrees, dist, fsum, isclose

from ...opaque_assembly import properties
from ...readback import glazing
from ...readback.room_projection import compare_spaces
from ..gbxml.envelope.geometry import same_loop
from ..gbxml.envelope.spec import faces
from ..gbxml.profile import ENVELOPE, measure
from .features import PROFILE

TYPE = {"exterior_wall": "Wall", "roof": "RoofCeiling", "floor": "Floor"}


def _check_numbers(expected, actual, path):
    """Check every provenance field and property, allowing SDK text precision on numbers."""
    if isinstance(expected, dict) and isinstance(actual, dict) and expected.keys() == actual.keys():
        for key, item in expected.items():
            _check_numbers(item, actual[key], path + "." + key)
        return
    if isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        for i, (left, right) in enumerate(zip(expected, actual, strict=True)):
            _check_numbers(left, right, f"{path}[{i}]")
        return
    if type(expected) in (float, int) and type(actual) in (float, int):
        if isclose(expected, actual, rel_tol=1e-9, abs_tol=1e-10):
            return
    elif actual == expected:
        return
    raise ValueError("OSM value differs from gbXML at " + path)


def _opening(positions, measured, spec, host, azimuth):
    uid = measured["net_uid"]
    if uid not in positions:
        raise ValueError("Misplaced OSM glass on " + host)
    location = positions.pop(uid)
    same_loop(measured["vertices_m"], location["polygon_m"])
    for key in ("gross_m2", "net_m2"):
        _check_numbers(location["area_m2"], measured[key], "window." + uid + "." + key)
    return dict(
        mark=uid,
        opening=measured["id"],
        host=host,
        azimuth_deg=azimuth,
        clear_area_m2=measured["net_m2"],
        **spec["windows"][uid],
    )


def _surfaces(source, record):
    space = source.spaces[0]
    located = glazing.locate(source)[space.uid]
    native = {f["id"]: f for f in record["surfaces"]}
    if len(native) != len(record["surfaces"]):
        raise ValueError("Duplicate OSM surface reference")
    items = []
    windows = []
    for index, role, points in faces(space):
        ref = f"Surface-{index + 1}"
        face = native.pop(ref, None)
        if face is None or face["kind"] != TYPE[role]:
            raise ValueError("OSM role differs for " + ref)
        same_loop(face["vertices_m"], points)
        positions = {k: v for k, v in located.items() if v["face"] == index}
        area = space.area_m2
        azimuth = None
        if role == "exterior_wall":
            a, b = points[:2]
            area = dist(a, b) * space.height_m
            azimuth = degrees(atan2(b[1] - a[1], a[0] - b[0])) % 360
        glass = fsum(p["area_m2"] for p in positions.values())
        _check_numbers(area, face["gross_m2"], ref + ".gross_m2")
        _check_numbers(area - glass, face["net_m2"], ref + ".net_m2")
        for pane in face["openings"]:
            windows.append(_opening(positions, pane, record["envelope"], ref, azimuth))
        if positions:
            raise ValueError("Lost openings on " + ref)
        items.append(
            dict(
                surface=ref,
                role=role,
                boundary=face["exposure"],
                sun=face["sun"],
                wind=face["wind"],
                azimuth_deg=azimuth,
                gross_m2=face["gross_m2"],
                net_glass_m2=glass,
                opaque_m2=face["net_m2"],
            )
        )
    if native:
        raise ValueError("Unexpected OSM surfaces")
    return items, windows


def check(source, observed):
    if (
        source.evidence["exchange_profile"] != ENVELOPE
        or observed.evidence.get("transfer_profile") != PROFILE
        or observed.evidence.get("gbxml_sha256") != source.evidence["source_sha256"]
    ):
        raise ValueError("OSM profile or gbXML source mismatch")
    if source.model.frame != observed.model.frame:
        raise ValueError("Changed OpenStudio frame")
    comparison = compare_spaces(
        source.model,
        observed,
        measure=measure,
        length_limit=glazing.EPSILON,
        area_limit=1.0e-6,
        net_glazing=True,
    )
    if comparison["differences"]:
        raise ValueError("OSM geometry differs from the measured source")
    uid = source.model.spaces[0].uid
    record = observed.native[uid]
    spec = record["envelope"]
    _check_numbers(source.native[uid]["envelope"], spec, "envelope")
    surfaces, windows = _surfaces(source.model, record)
    layers = []
    for role, assembly in spec["opaque_constructions"].items():
        for i, layer in enumerate(assembly["layers"], 1):
            r, c = properties([layer])
            layers.append(dict(role=role, outside_in=i, **layer, resistance_m2k_w=r, heat_capacity_j_m2k=c))
    walls = [f for f in surfaces if f["role"] == "exterior_wall"]
    summary = dict(
        room=uid,
        area_m2=record["measured_area_m2"],
        volume_m3=record["measured_volume_m3"],
        gross_wall_m2=fsum(w["gross_m2"] for w in walls),
        opaque_wall_m2=fsum(w["opaque_m2"] for w in walls),
        net_glass_m2=fsum(p["clear_area_m2"] for p in windows),
        surfaces=len(surfaces),
        openings=len(windows),
        opaque_layers=len(layers),
    )
    return dict(comparison=comparison, quantities=summary, faces=surfaces, windows=windows, layers=layers)
