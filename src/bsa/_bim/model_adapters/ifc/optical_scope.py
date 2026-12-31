"""Read native IFC4 evidence relevant to an isolated-room lighting study.

A closed space prism is a geometric fact. It cannot establish the optical
properties of the surrounding construction.
"""

from importlib.metadata import version
from pathlib import Path
import re

from bsa.ifc_space_surfaces import prepare
from bsa.source_refs import file_hash


_OPEN = ("IfcFeatureElementSubtraction", "IfcDoor", "IfcWindow", "IfcCurtainWall", "IfcVirtualElement",
         "IfcRelVoidsElement", "IfcRelFillsElement", "IfcWindowType", "IfcDoorType", "IfcCurtainWallType")
_GLASS = re.compile(r"glass|glazing|glazed|transparent|translucent|skylight|玻璃|透光", re.IGNORECASE)


def _id(item):
    return dict(step=item.id(), entity=item.is_a(), guid=getattr(item, "GlobalId", None),
                name=getattr(item, "Name", None))


def _signal(item):
    if any(item.is_a(kind) for kind in _OPEN):
        return "opening, void, filling, glazed facade or virtual element"
    if (item.is_a("IfcArbitraryProfileDefWithVoids") or item.is_a("IfcIndexedPolygonalFaceWithVoids")
            or (item.is_a("IfcFace") and len(item.Bounds) > 1)
            or (item.is_a("IfcBooleanResult") and item.Operator == "DIFFERENCE")):
        return "subtracted geometry or interior loop needs an opening review"
    if item.is_a("IfcRelSpaceBoundary"):
        if item.PhysicalOrVirtualBoundary != "PHYSICAL" or item.RelatedBuildingElement is None:
            return "virtual or unidentified space boundary"
    if item.is_a("IfcPlate") and item.PredefinedType == "CURTAIN_PANEL":
        return "curtain panel"
    if item.is_a("IfcSurfaceStyleShading") and item.Transparency not in (0, None):
        return "nonzero surface transparency"
    if item.is_a("IfcSurfaceStyleLighting") or item.is_a("IfcSurfaceStyleRefraction"):
        return "surface optical properties require review"
    if item.is_a("IfcPropertySingleValue"):
        name = re.sub("[^a-z]", "", (item.Name or "").lower())
        if "transmittance" in name or "transparency" in name:
            if getattr(item.NominalValue, "wrappedValue", None) != 0:
                return "nonzero or unknown optical property"
    if any(item.is_a(k) for k in ("IfcElement", "IfcTypeObject", "IfcMaterialDefinition")):
        words = " ".join(str(getattr(item, key, None) or "")
                         for key in ("Name", "Description", "ObjectType", "Category"))
        if _GLASS.search(words):
            return "glazing or transmission indicated by native description"
    return None


def observe(path):
    """Return a conservative whole-file inventory. Never infer opacity from missing records."""
    import ifcopenshell

    path = Path(path).resolve()
    digest = file_hash(path)
    try:
        model = ifcopenshell.open(str(path))
        if model.schema != "IFC4":
            raise ValueError("Room light observations require IFC4")
        roots = model.by_type("IfcRoot")
        ids = {v.GlobalId for v in roots}
        if len(ids) != len(roots) or any(not k for k in ids):
            raise ValueError("Missing or duplicate IFC identifiers for room lighting")
        signals = []
        for item in model:
            if reason := _signal(item):
                signals.append(dict(_id(item), reason=reason))
        _, _, proof = prepare(path, length_tolerance_m=1e-7, area_tolerance_m2=1e-7)
    except (AttributeError, IndexError, RuntimeError, TypeError, ValueError) as exc:
        raise ValueError(f"Cannot confirm closed IFC room geometry for lighting: {exc}") from exc
    if proof["ifc_sha256"] != digest or file_hash(path) != digest:
        raise ValueError("IFC changed while checking room lighting boundaries")
    methods = {Path(k).name: v for k, v in proof["inputs"].items() if Path(k) != path}
    methods[Path(__file__).name] = file_hash(Path(__file__))
    spaces = [dict(_id(model.by_guid(row["guid"])), **row) for row in proof["spaces"]]
    return dict(schema="bsa.ifc-optical-scope/1", ifc_schema=model.schema, source_sha256=digest,
                methods=methods, ifcopenshell=version("ifcopenshell"), spaces=spaces,
                whole_file_signals=sorted(signals, key=lambda s: s["step"]),
                wall_count=len(model.by_type("IfcWall")), boundary_records=len(model.by_type("IfcRelSpaceBoundary")),
                complete_saved_space_coverage=proof["complete_saved_space_coverage"],
                physical_opacity_verified=False, design_accepted=False,
                scope="Closed space solids and declared IFC features only. Missing features do not establish "
                      "partitions, opacity, daylight conditions or the absence of inter-room light transfer.")
