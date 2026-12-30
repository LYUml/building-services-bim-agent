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
    osm,
    revit,
    rhino,
    sketchup,
)
from .base import Adapter, Host, Observation
from .blender import maps as blender_maps
from .ifc import maps as ifc_maps
from .sketchup import maps as sketchup_maps

ADAPTERS = MappingProxyType(
    {
        "exchange": Adapter(
            exchange.read,
            ".json",
            exchange.write,
            net_glazing=True,
            description="BSA model observations in metres and L/s, including unresolved connections.",
        ),
        "dxf": Adapter(
            dxf.read,
            ".dxf",
            dxf.write,
            dxf.PRECISION,
            net_glazing=True,
            modules=("ezdxf", "shapely"),
            description="Tagged CAD data or A-ROOM polylines with optional A-GLAZ glass faces in model space.",
        ),
        "rhino": Adapter(
            rhino.read,
            ".3dm",
            rhino.write,
            rhino.PRECISION,
            net_glazing=True,
            modules=("rhino3dm", "shapely"),
            description="3DM version 8 extrusions, curves and connector UUIDs. Supports A-ROOM profiles and A-GLAZ quads.",
        ),
        "sketchup": Adapter(
            sketchup.read,
            ".skp",
            sketchup.write,
            sketchup.PRECISION,
            workplane=sketchup_maps,
            net_glazing=True,
            modules=("shapely",),
            description="SKP connector groups and nested A-ROOM or A-GLAZ occurrences. Requires the signed standalone SketchUp C API on Windows.",
            host_check=sketchup.library,
        ),
        "blender": Adapter(
            blender.read,
            ".blend",
            blender.write,
            blender.PRECISION,
            workplane=blender_maps,
            net_glazing=True,
            description="Tagged BSA scene or metric A-ROOM and A-GLAZ collections. Requires installed Blender.",
            host_check=blender.executable,
        ),
        "ifc": Adapter(
            ifc.read,
            ".ifc",
            ifc.write,
            ifc.PRECISION,
            workplane=ifc_maps,
            net_glazing=True,
            description="Read IFC2X3 or IFC4. Write IFC4 distribution objects, ports, spaces and net glass survey annotations.",
            modules=("ifcopenshell", "numpy", "manifold3d", "shapely"),
        ),
        "gbxml": Adapter(
            gbxml.read,
            ".gbxml",
            gbxml.write,
            projection=gbxml.compare,
            options=gbxml.OPTIONS,
            extra_inputs=(".xml",),
            xml_root=gbxml.ROOT,
            description="Measured gbXML 6.01 room shells. Optional 7.03 isolated envelope with explicit layers and net glass.",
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
            net_glazing=True,
            projection=moosas_rdf.compare,
            modules=("shapely",),
            host_check=moosas_runtime.locate,
            description="Native MOOSAS Turtle room shells and identified net glazing. Requires the optional pinned Windows runtime.",
        ),
        "openstudio": Adapter(
            osm.read,
            ".osm",
            modules=("openstudio", "shapely"),
            description="Saved OpenStudio spaces in site coordinates. Only declared unframed glass establishes net dimensions.",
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
