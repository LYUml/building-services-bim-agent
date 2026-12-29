"""Explicit model adapters. Importing the registry loads no optional host SDK."""

from pathlib import Path
from types import MappingProxyType

from .. import moosas_runtime, workspace
from ..readback.model import identifier
from ..source_refs import file_hash
from . import (
    blender,
    dxf,
    exchange,
    gbxml,
    ifc,
    moosas,
    moosas_rdf,
    revit,
    rhino,
    sketchup,
)
from .base import Adapter, Host, Observation

ADAPTERS = MappingProxyType(
    {
        "exchange": Adapter(
            exchange.read,
            ".json",
            exchange.write,
            description="BSA model observations in metres and L/s, including unresolved connections.",
        ),
        "dxf": Adapter(
            dxf.read,
            ".dxf",
            dxf.write,
            dxf.PRECISION,
            modules=("ezdxf", "shapely"),
            description="Tagged 3D CAD model. Untagged linear A-ROOM outlines carry space geometry only.",
        ),
        "rhino": Adapter(
            rhino.read,
            ".3dm",
            rhino.write,
            rhino.PRECISION,
            modules=("rhino3dm", "shapely"),
            description="3DM version 8 with native extrusions, curves and connector UUIDs. Untagged A-ROOM profiles provide only rooms.",
        ),
        "sketchup": Adapter(
            sketchup.read,
            ".skp",
            sketchup.write,
            sketchup.PRECISION,
            modules=("shapely",),
            description="SKP groups, connector profiles, room faces and net glazing. Requires the signed standalone SketchUp C API on Windows.",
            host_check=sketchup.library,
        ),
        "blender": Adapter(
            blender.read,
            ".blend",
            blender.write,
            blender.PRECISION,
            description="Tagged metric BSA scene. Requires an installed Blender executable.",
            host_check=blender.executable,
        ),
        "ifc": Adapter(
            ifc.read,
            ".ifc",
            ifc.write,
            ifc.PRECISION,
            description="Read IFC2X3 or IFC4. Write IFC4 distribution objects, ports, spaces and net glass survey annotations.",
            modules=("ifcopenshell", "numpy", "manifold3d", "shapely"),
        ),
        "gbxml": Adapter(
            gbxml.read,
            ".gbxml",
            gbxml.write,
            projection=gbxml.compare,
            extra_inputs=(".xml",),
            xml_root=gbxml.ROOT,
            description="Measured flat-floor room shells only. Write gbXML 6.01 with uniform ceiling heights.",
            modules=("defusedxml", "shapely"),
        ),
        "moosas": Adapter(
            moosas.read,
            ".moosas.json",
            moosas.write,
            projection=moosas.compare,
            companions=moosas.companions,
            extra_inputs=(".xml",),
            xml_root="model",
            description="Closed rooms only. Keep the room folder or the companion GEO beside the native XML.",
            modules=("defusedxml", "networkx", "scipy", "shapely", "numpy"),
        ),
        "moosas_rdf": Adapter(
            moosas_rdf.read,
            ".ttl",
            moosas_rdf.write,
            projection=moosas_rdf.compare,
            modules=("shapely",),
            host_check=moosas_runtime.locate,
            description="Native MOOSAS Turtle room shells and identified net glazing. Requires the optional pinned Windows runtime.",
        ),
        "revit": Adapter(
            revit.read,
            None,
            modules=("shapely",),
            description="Saved Revit capture folder with retained native files. Raw RVT requires a separate Revit capture.",
        ),
    }
)
TARGETS = tuple(key for key, adapter in ADAPTERS.items() if adapter.write)
ENGINEERING_TARGETS = tuple(t for t in TARGETS if t != "exchange" and ADAPTERS[t].projection is None)


def read_model(adapter: str, source, *, frame: str, host: Host | None = None) -> Observation:
    if adapter not in ADAPTERS:
        raise ValueError("Unknown model adapter")
    path = Path(source).resolve()
    reader = ADAPTERS[adapter]
    if not workspace.allowed(path) or not path.exists():
        raise ValueError("Select an existing project model or readback folder")
    if reader.extension:
        allowed = reader.inputs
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
