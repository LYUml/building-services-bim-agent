"""Fixed read-only Revit command. Read the reopened document without a proposed inventory."""

# ruff: noqa: F821
import os
import traceback
from Autodesk.Revit import DB

app = __revit__.Application
BIP = DB.BuiltInParameter
BIC = DB.BuiltInCategory
domains = (DB.Domain.DomainHvac, DB.Domain.DomainPiping)
physical = (DB.ConnectorType.End, DB.ConnectorType.Curve, DB.ConnectorType.Physical)
roles = {
    int(getattr(BIC, "OST_" + k)): k
    for k in (
        "DuctCurves",
        "FlexDuctCurves",
        "DuctFitting",
        "DuctAccessory",
        "DuctTerminal",
        "MechanicalEquipment",
        "PipeCurves",
        "FlexPipeCurves",
        "PipeFitting",
        "PipeAccessory",
        "MechanicalEquipmentSet",
    )
    if hasattr(BIC, "OST_" + k)
}


def xyz(p):
    pos = doc.ActiveProjectLocation.GetProjectPosition(p)
    return [float(v) * 0.3048 for v in (pos.EastWest, pos.NorthSouth, pos.Elevation)]


def axis(c, local):
    a=xyz(c.Origin)
    b=xyz(c.Origin+local)
    length=sum((x-y)**2 for x,y in zip(a,b))**0.5
    return [(y-x)/length for x,y in zip(a,b)]


def ref(c, r):
    return dict(
        owner_unique_id=r.Owner.UniqueId,
        connector_id=int(r.Id),
        origin_m=xyz(r.Origin),
        connector_type=r.ConnectorType.ToString(),
        domain=r.Domain.ToString(),
        separation_m=c.Origin.DistanceTo(r.Origin) * 0.3048,
        api_connected_to=c.IsConnectedTo(r),
        reciprocal_reference=any(
            s.Owner.Id == c.Owner.Id and s.Id == c.Id for s in r.AllRefs
        ),
    )


def port(c):
    air = c.Domain == DB.Domain.DomainHvac
    family = isinstance(c.Owner, DB.FamilyInstance)
    data = dict(
        id=int(c.Id),
        domain=c.Domain.ToString(),
        connector_type=c.ConnectorType.ToString(),
        origin_m=xyz(c.Origin),
        shape=c.Shape.ToString(),
        direction=c.Direction.ToString(),
        physically_connected=c.IsConnected,
        references=[
            ref(c, r)
            for r in c.AllRefs
            if r.Owner.Id != c.Owner.Id
            and r.ConnectorType in physical
            and r.Domain in domains
        ],
    )
    if c.Shape == DB.ConnectorProfileType.Round:
        data["diameter_mm"] = c.Radius * 609.6
    elif c.Shape in (DB.ConnectorProfileType.Rectangular, DB.ConnectorProfileType.Oval):
        data["width_mm"] = c.Width * 304.8
        data["height_mm"] = c.Height * 304.8
    for name, getter in [
        ("normal", lambda: axis(c,c.CoordinateSystem.BasisZ)),
        ("width_axis", lambda: axis(c,c.CoordinateSystem.BasisX) if c.Shape==DB.ConnectorProfileType.Rectangular else None),
        ("system_type_id",lambda: int(c.MEPSystem.GetTypeId().Value) if c.MEPSystem else None),
        ("system_type",lambda: doc.GetElement(c.MEPSystem.GetTypeId()).get_Parameter(BIP.SYMBOL_NAME_PARAM).AsString() if c.MEPSystem else None),
        (
            "assigned_direction",
            lambda: c.AssignedFlowDirection.ToString()
            if isinstance(c.Owner, DB.FamilyInstance)
            else None,
        ),
        ("flow_m3h", lambda: c.Flow * (3600.0 * 0.3048**3)),
        (
            "assigned_flow_m3h",
            lambda: c.AssignedFlow * (3600.0 * 0.3048**3) if family else None,
        ),
        (
            "flow_configuration",
            lambda: (
                c.AssignedDuctFlowConfiguration
                if air
                else c.AssignedPipeFlowConfiguration
            ).ToString()
            if family
            else None,
        ),
        ("system_id", lambda: int(c.MEPSystem.Id.Value) if c.MEPSystem else None),
        ("system", lambda: c.MEPSystem.Name if c.MEPSystem else None),
        (
            "classification",
            lambda: (c.DuctSystemType if air else c.PipeSystemType).ToString(),
        ),
    ]:
        try:
            data[name] = getter()
        except Exception:
            data[name] = None
    return data


def text(e, name):
    p = e.get_Parameter(name)
    return p.AsString() if p and p.HasValue else None


def describe(e):
    role = roles.get(int(e.Category.Id.Value)) if e.Category else None
    curve = isinstance(e, DB.MEPCurve)
    if curve or isinstance(e, DB.FabricationPart):
        cm = e.ConnectorManager
    elif isinstance(e, DB.FamilyInstance):
        cm = e.MEPModel.ConnectorManager if e.MEPModel else None
    else:
        cm = None
    cs = (
        []
        if cm is None
        else [
            c
            for c in cm.Connectors
            if c.Domain in domains and c.ConnectorType in physical
        ]
    )
    if not (role or cs):
        return None
    if (
        not role
        and e.Category
        and int(e.Category.Id.Value) == int(BIC.OST_PlumbingFixtures)
    ):
        role = "PlumbingFixtures"
    symbol = doc.GetElement(e.GetTypeId())
    item = dict(
        unique_id=e.UniqueId,
        id=int(e.Id.Value),
        mark=text(e, BIP.ALL_MODEL_MARK),
        comment=text(e, BIP.ALL_MODEL_INSTANCE_COMMENTS),
        role=role,
        category=e.Category.Name if e.Category else None,
        native_class=e.GetType().Name,
        family=symbol.FamilyName if isinstance(symbol, DB.ElementType) else None,
        type_name=text(symbol, BIP.SYMBOL_NAME_PARAM) if symbol else None,
        pinned=e.Pinned,
        grouped=e.GroupId != DB.ElementId.InvalidElementId,
        connector_manager_available=cm is not None,
        connectors=[port(c) for c in cs],
    )
    if role == "DuctFitting":
        try:
            item["part_type"] = e.MEPModel.PartType.ToString()
        except Exception:
            item["part_type"] = None
    if isinstance(e.Location, DB.LocationPoint):
        item["origin_m"] = xyz(e.Location.Point)
    elif isinstance(e.Location, DB.LocationCurve):
        line = e.Location.Curve
        item["length_m"] = line.Length * 0.3048
        item["axis_m"] = [xyz(p) for p in line.Tessellate()]
    if JOB.get("tables") and role in ("DuctTerminal", "DuctCurves", "FlexDuctCurves"):
        item["displayed_flow"] = displayed_airflow(e)
    if curve:
        for label, bip, factor in [
            ("flow_m3h", BIP.RBS_DUCT_FLOW_PARAM, 3600.0 * 0.3048**3),
            ("flow_m3h", BIP.RBS_PIPE_FLOW_PARAM, 3600.0 * 0.3048**3),
            ("diameter_mm", BIP.RBS_CURVE_DIAMETER_PARAM, 304.8),
            ("diameter_mm", BIP.RBS_PIPE_DIAMETER_PARAM, 304.8),
            ("bore_mm", BIP.RBS_PIPE_INNER_DIAM_PARAM, 304.8),
            ("od_mm", BIP.RBS_PIPE_OUTER_DIAMETER, 304.8),
            ("width_mm", BIP.RBS_CURVE_WIDTH_PARAM, 304.8),
            ("height_mm", BIP.RBS_CURVE_HEIGHT_PARAM, 304.8),
        ]:
            p = e.get_Parameter(bip)
            if p and p.HasValue:
                item[label] = p.AsDouble() * factor
    return item


def spatial_record(e):
    """Survey the actual enclosure loops, independently of any room schedule."""
    result = dict(uid=e.UniqueId, id=int(e.Id.Value), loops=[])
    try:
        result.update(
            number=e.Number,
            remarks=text(e, BIP.ALL_MODEL_INSTANCE_COMMENTS) or "",
            area_m2=e.Area * 0.3048**2,
            kind=e.GetType().Name,
        )
        level = doc.GetElement(e.LevelId)
        if level:
            result["level_m"] = xyz(DB.XYZ(0, 0, level.ProjectElevation))[2]
        if isinstance(e.Location, DB.LocationPoint):
            result["origin_m"] = xyz(e.Location.Point)
        options = DB.SpatialElementBoundaryOptions()
        try:
            for loop in e.GetBoundarySegments(options) or []:
                result["loops"].append(
                    [
                        [xyz(p) for p in segment.GetCurve().Tessellate()]
                        for segment in loop
                    ]
                )
        finally:
            options.Dispose()
    except Exception as error:
        result["unavailable"] = str(error)
    return result


def ceiling_record(e):
    """Measure a proposed overhead exclusion on the independently opened model."""
    result = dict(id=int(e.Id.Value), mark=text(e, BIP.ALL_MODEL_MARK))
    try:
        result["name"] = e.Name
        solids = [
            s for s in e.get_Geometry(DB.Options())
            if isinstance(s, DB.Solid) and s.Volume > 0
        ]
        if len(solids) != 1:
            raise ValueError("Expected one ceiling reserve solid")
        result["volume_m3"] = solids[0].Volume * 0.3048**3
        for face in solids[0].Faces:
            if not isinstance(face, DB.PlanarFace) or abs(face.FaceNormal.Z) < 0.999999:
                continue
            key = "lower" if face.FaceNormal.Z < 0 else "upper"
            loops = list(face.GetEdgesAsCurveLoops())
            if len(loops) != 1 or key in result:
                raise ValueError("Ambiguous ceiling face")
            result[key] = [
                xyz(p) for curve in loops[0] for p in list(curve.Tessellate())[:-1]
            ]
    except Exception as error:
        result["unavailable"] = str(error)
    return result


def service_body(e):
    """Capture planar family solids, including collars, in shared coordinates."""
    points = set()
    count = 0

    def solids(geometry):
        for g in geometry:
            if isinstance(g, DB.GeometryInstance):
                for child in solids(g.GetInstanceGeometry()):
                    yield child
            elif isinstance(g, DB.Solid) and g.Faces.Size and g.Volume > 0:
                yield g
            elif isinstance(g, DB.Mesh):
                raise ValueError("Unresolved service mesh")

    try:
        for body in solids(e.get_Geometry(DB.Options())):
            count += 1
            if any(not isinstance(f, DB.PlanarFace) for f in body.Faces):
                raise ValueError("Nonplanar service face")
            for edge in body.Edges:
                line = edge.AsCurve()
                if not isinstance(line, DB.Line):
                    raise ValueError("Nonlinear service edge")
                for i in (0, 1):
                    points.add(tuple(xyz(line.GetEndPoint(i))))
        if not points:
            raise ValueError("No solid service body")
        return dict(solids=count, vertices_m=sorted(points))
    except Exception as error:
        return dict(unavailable=str(error))


def wall_record(e):
    """Record both horizontal faces of each vertical wall extrusion in shared metres.

    The reader has no proposed opening coordinates. An independent reviewer
    can reconstruct sections, including jambs and the wall above each cut.
    """
    result = dict(id=int(e.Id.Value), solids=[])
    try:
        for obj in e.get_Geometry(DB.Options()):
            if not isinstance(obj, DB.Solid) or obj.Volume <= 0:
                raise ValueError("Unresolved wall geometry")
            rec = dict(volume_m3=obj.Volume * 0.3048**3)
            for face in obj.Faces:
                if not isinstance(face, DB.PlanarFace):
                    raise ValueError("Nonplanar wall")
                z = face.FaceNormal.Z
                if abs(z) < 1e-8:
                    continue
                key = "lower" if z < 0 else "upper"
                if abs(z) < 0.999999 or key in rec:
                    raise ValueError("Ambiguous wall extrusion")
                rec[key] = []
                for loop in face.GetEdgesAsCurveLoops():
                    pts = []
                    for edge in loop:
                        if not isinstance(edge, DB.Line):
                            raise ValueError("Curved wall edge")
                        pts.append(xyz(edge.GetEndPoint(0)))
                    rec[key].append(pts)
            if not rec.get("lower") or not rec.get("upper"):
                raise ValueError("Incomplete wall faces")
            result["solids"].append(rec)
    except Exception as error:
        result["unavailable"] = str(error)
    return result


def inventory():
    items, views, links = [], [], []
    systems = evaluate_air_systems(doc) if JOB.get("tables") else []
    pipes = evaluate_pipe_systems(doc) if JOB.get("tables") else []
    schedules, enclosures, reserves, walls, bays = [], [], [], [], []
    edges=[]
    for e in DB.FilteredElementCollector(doc).WhereElementIsNotElementType():
        if isinstance(e, DB.View):
            if not e.IsTemplate and e.ViewType.ToString() in (
                "FloorPlan",
                "CeilingPlan",
                "Section",
                "Schedule",
                "DrawingSheet",
                "DraftingView",
            ):
                views.append(
                    dict(id=int(e.Id.Value), name=e.Name, kind=e.ViewType.ToString())
                )
                if JOB.get("tables") and isinstance(e, DB.ViewSchedule):
                    schedules.append(e)
        elif isinstance(e, DB.RevitLinkInstance):
            links.append(int(e.Id.Value))
        elif isinstance(e, DB.SpatialElement):
            enclosures.append(spatial_record(e))
        elif (
            isinstance(e, DB.DirectShape)
            and e.ApplicationId == "BSA"
            and (e.ApplicationDataId or "").endswith(" WALL")
        ):
            walls.append(wall_record(e))
        elif (
            isinstance(e, DB.DirectShape)
            and e.ApplicationId == "BSA"
            and " MA-" in (e.ApplicationDataId or "")
        ):
            bays.append(ceiling_record(e))
        elif (isinstance(e,DB.DirectShape) and e.ApplicationId=="BSA"
               and " SE-" in (e.ApplicationDataId or "")):
            edges.append(ceiling_record(e))
        elif (
            isinstance(e, DB.DirectShape)
            and e.ApplicationId == "BSA"
            and " CZ-" in (e.ApplicationDataId or "")
        ):
            reserves.append(ceiling_record(e))
        else:
            record = describe(e)
            if record is not None:
                items.append(record)
    if reserves or bays or edges:
        for row in items:
            if row["native_class"] == "FamilyInstance":
                row["service_body"] = service_body(doc.GetElement(row["unique_id"]))
    return dict(
        schema="reopened-services/1",
        units="metres",
        frame="shared",
        elements=items,
        enclosures=enclosures,
        ceiling_reserves=reserves,
        context_walls=walls,
        access_zones=bays,
        soffit_edges=edges,
        views=views,
        air_systems=systems,
        air_tables=[
            t
            for t in (read_air_table(s) for s in schedules if s.Name != DRAIN_SCHEDULE)
            if t
        ],
        drain_tables=[drain_table(s) for s in schedules if s.Name == DRAIN_SCHEDULE],
        pipe_systems=pipes,
        pipe_tables=[t for t in (read_air_table(s, pipe=True) for s in schedules) if t],
        link_instances=links,
        revit_build=app.VersionBuild,
        revit_version=app.VersionNumber,
        # Persistent FailureMessage uses a different API from a transaction's
        # FailureMessageAccessor. Preserve every warning, including empty ID sets.
        warnings=[
            dict(
                message=w.GetDescriptionText(),
                ids=sorted(int(x.Value) for x in w.GetFailingElements()),
                reference_ids=sorted(int(x.Value) for x in w.GetAdditionalElements()),
            )
            for w in doc.GetWarnings()
        ],
    )


try:
    info = DB.BasicFileInfo.Extract(JOB["model"])
    try:
        if info.IsWorkshared or info.Format != app.VersionNumber:
            raise ValueError("Use a standalone RVT saved by the current host version")
    finally:
        info.Dispose()
    doc = app.OpenDocumentFile(JOB["model"])
    try:
        if (
            doc.IsFamilyDocument
            or doc.IsWorkshared
            or doc.IsModelInCloud
            or os.path.normcase(doc.PathName) != os.path.normcase(JOB["model"])
        ):
            raise ValueError("Wrong document or unsupported document kind")
        result = inventory()
    finally:
        doc.Close(False)
except Exception:
    result = dict(error=traceback.format_exc())
write_native_receipt(JOB["output"], result)
