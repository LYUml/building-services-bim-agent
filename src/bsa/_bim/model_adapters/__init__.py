"""Explicit model adapters. Importing the registry loads no optional host SDK."""

from pathlib import Path
from types import MappingProxyType

from .. import workspace
from ..readback.model import identifier
from ..source_refs import file_hash
from . import blender, dxf, exchange, ifc, moosas, revit
from .base import Adapter, Host, Observation

ADAPTERS = MappingProxyType(
    {
        "exchange": Adapter(exchange.read, ".json", exchange.write),
        "dxf": Adapter(dxf.read, ".dxf", dxf.write, dxf.PRECISION),
        "blender": Adapter(blender.read, ".blend", blender.write, blender.PRECISION),
        "ifc": Adapter(ifc.read, ".ifc", ifc.write, ifc.PRECISION),
        "moosas": Adapter(
            moosas.read, ".moosas.json", moosas.write, projection=moosas.compare, extra_inputs=(".xml",)
        ),
        "revit": Adapter(revit.read, None),
    }
)


def read_model(adapter: str, source, *, frame: str, host: Host | None = None) -> Observation:
    if adapter not in ADAPTERS:
        raise ValueError("Unknown model adapter")
    path = Path(source).resolve()
    reader = ADAPTERS[adapter]
    if not workspace.allowed(path) or not path.exists():
        raise ValueError("Select an existing project model or readback folder")
    if reader.extension:
        allowed = (reader.extension, *reader.extra_inputs)
        if not path.is_file() or not path.name.lower().endswith(allowed):
            raise ValueError("Expected a model ending in " + " or ".join(allowed))
    before = file_hash(path) if path.is_file() else None
    try:
        observation = reader.read(path, frame=identifier(frame, "coordinate frame"), host=host or Host())
    except (KeyError, TypeError, IndexError, OverflowError) as exc:
        raise ValueError(f"Invalid {adapter} observation: {exc}") from exc
    if observation.model.frame != frame:
        raise ValueError("Reader returned a different coordinate frame")
    if before is not None and file_hash(path) != before:
        raise ValueError("Source changed during model inspection")
    return observation
