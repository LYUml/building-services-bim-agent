"""IFC room identifiers and the project orientation, independent of office design rules."""

from math import atan2, degrees, hypot, isfinite

from bsa.model_adapters.ifc.properties import properties
from bsa.readback import SCHEMA
from bsa.readback.model import identifier


def _orientation(context):
    # IFC project Y measured clockwise from north. A map conversion takes
    # precedence over TrueNorth and may only provide a grid north reference.
    operations = getattr(context, "HasCoordinateOperation", ())
    if operations:
        if len(operations) != 1 or operations[0].is_a() != "IfcMapConversion":
            raise ValueError("Provide an explicit orientation for this IFC coordinate operation")
        conversion = operations[0]
        x, y = conversion.XAxisAbscissa, conversion.XAxisOrdinate
        if x is None and y is None:
            x, y = 1.0, 0.0
        if x is None or y is None:
            raise ValueError("Both map X axis components are needed")
        north = (y, x)
        source = "Project grid north from IfcMapConversion. True north convergence is unmeasured."
    elif context.TrueNorth is not None:
        north = context.TrueNorth.DirectionRatios
        source = "IfcGeometricRepresentationContext.TrueNorth."
    else:
        north = (0.0, 1.0)
        source = "North assumed along model +Y. No IFC TrueNorth or map rotation was supplied."
    if len(north) != 2 or not all(map(isfinite, north)) or not hypot(*north):
        raise ValueError("A nonzero two-dimensional north direction is required")
    return dict(vector=list(north), north_axis_deg=degrees(atan2(-north[0], north[1])) % 360, source=source)


def identify(path):
    import ifcopenshell

    if path.suffix.lower() != ".ifc":
        raise ValueError("Select an IFC file containing the room solids")
    native = ifcopenshell.open(str(path))
    projects = native.by_type("IfcProject")
    if len(projects) != 1:
        raise ValueError("One IFC project is required")
    project = projects[0]
    meta = properties(project)
    if meta and meta.get("Schema") != SCHEMA:
        raise ValueError("Unrecognised IFC exchange identity")
    frame = identifier(meta["Frame"] if meta else "IFC-" + project.GlobalId, "project frame")
    orientations = [_orientation(c) for c in project.RepresentationContexts or ()
                    if c.is_a() == "IfcGeometricRepresentationContext" and c.CoordinateSpaceDimension == 3]
    if not orientations or any(abs(c["north_axis_deg"] - orientations[0]["north_axis_deg"]) > 1e-7
                               for c in orientations):
        raise ValueError("One consistent 3-D IFC orientation is needed")
    spaces = {}
    for item in native.by_type("IfcSpace"):
        uid = identifier(properties(item)["UID"] if meta else item.GlobalId, "IFC room")
        if uid in spaces or not item.GlobalId:
            raise ValueError("Every room needs a unique IFC identity")
        spaces[uid] = dict(guid=item.GlobalId, name=item.Name, long_name=item.LongName)
    if not spaces:
        raise ValueError("The office profile requires closed IfcSpace solids")
    return dict(frame=frame, orientation=orientations[0], spaces=spaces)
