"""Select a measurement contract and check any redundant design geometry."""

from math import dist

from .. import thermal_binding, thermal_geometry, workspace
from ..readback.model import number
from ..source_refs import file_hash
from . import rooms


def _observations(path, mapping):
    from ..model_adapters import read_model
    from ..model_adapters.catalogue import detect

    adapter = detect(path)
    observation = read_model(adapter, path, frame=mapping.get("frame"))
    return rooms.measure(observation, adapter, mapping)


def _consistent(reference, measured):
    thermal_geometry.boxes({"spaces": reference})
    saved = {row["id"]: row for row in measured}
    if (
        len(saved) != len(reference)
        or {r["id"] for r in reference} != saved.keys()
        or any(dist(r[key], saved[r["id"]][key]) > 1e-6 for r in reference for key in ("origin_m", "size_m"))
    ):
        raise ValueError("Saved model differs from the declared room geometry")


def resolve(project, mapping, path):
    if not isinstance(mapping, dict) or not workspace.allowed(path) or not path.exists():
        raise ValueError("Select a local project model with an explicit room binding")
    building = project["building"]
    reference = building.pop("spaces", None)
    north = building.pop("north_axis_deg", None)
    digest = file_hash(path) if path.is_file() else None
    if mapping.get("schema") == rooms.SCHEMA:
        measured, evidence = _observations(path, mapping)
    else:
        if path.suffix.lower() != ".ifc" or set(mapping) != {"source", "north_axis_deg", "spaces"}:
            raise ValueError("Select IFC GUIDs or a bsa.annual-rooms/1 observation mapping")
        thermal_binding.validate_contract(project, mapping)
        measured, evidence = thermal_binding.extract(path, mapping)
    if north is not None and number(north) != mapping["north_axis_deg"]:
        raise ValueError("Room binding and project north axes disagree")
    if reference is not None:
        _consistent(reference, measured)
    if digest and file_hash(path) != digest:
        raise ValueError("Annual model changed while binding")
    building.update(spaces=measured, north_axis_deg=mapping["north_axis_deg"])
    return dict(
        **evidence,
        source_sha256=digest,
        north_axis_deg=mapping["north_axis_deg"],
        orientation_source=mapping["source"],
    )
