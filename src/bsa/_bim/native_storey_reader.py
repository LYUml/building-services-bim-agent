"""Native Revit reader shared with the independent full-storey benchmark operator."""
import math


def level_for(doc, element):
    level = doc.GetElement(element.LevelId)
    if level is None:
        level = getattr(element, "ReferenceLevel", None)
    if level is None:
        for key in ("FAMILY_LEVEL_PARAM", "INSTANCE_REFERENCE_LEVEL_PARAM", "RBS_START_LEVEL_PARAM"):
            p = element.get_Parameter(getattr(DB.BuiltInParameter, key))
            if p and p.StorageType == DB.StorageType.ElementId:
                level = doc.GetElement(p.AsElementId())
                if level:
                    break
    return level


def point_mm(point):
    return [round(v * 304.8, 4) for v in (point.X, point.Y, point.Z)]


def parameter_text(element, bip):
    p = element.get_Parameter(bip)
    if p and p.HasValue:
        return p.AsString() or p.AsValueString()
    return None


def spaces_on(document, transform, category, datum, boundary_options=None):
    rows = []
    for room in DB.FilteredElementCollector(document).OfCategory(category).WhereElementIsNotElementType():
        level = level_for(document, room)
        if not level or level.Name != datum:
            continue
        segments = room.GetBoundarySegments(boundary_options or DB.SpatialElementBoundaryOptions())
        rings = [[point_mm(transform.OfPoint(point)) for segment in ring
                  for point in list(segment.GetCurve().Tessellate())[:-1]] for ring in segments] if segments else []
        rows.append(dict(id=room.Id.Value, uid=room.UniqueId, number=room.Number,
                         name=parameter_text(room, DB.BuiltInParameter.ROOM_NAME), loops_mm=rings,
                         height_mm=round(room.UnboundedHeight*304.8,4), area_m2=round(room.Area * 0.09290304, 6), level=datum))
    return sorted(rows, key=lambda r: r["id"])


def end_ports(element, detailed=False):
    manager = getattr(element, "ConnectorManager", None)
    model = getattr(element, "MEPModel", None)
    if manager is None and model is not None:
        manager = model.ConnectorManager
    if manager is None:
        return []
    rows = []
    for port in manager.Connectors:
        if port.Domain != DB.Domain.DomainHvac or str(port.ConnectorType) not in ("End","Curve","Physical","Surface"):
            continue
        shape = str(port.Shape)
        if shape == "Round":
            section = [port.Radius * 2]
        elif shape in ("Rectangular", "Oval"):
            section = [port.Width, port.Height]
        else:
            section = []
        peers = sorted([p.Owner.Id.Value, p.Id] for p in port.AllRefs if p.Owner.Id != element.Id
                       and p.Domain == port.Domain and str(p.ConnectorType) in ("End","Curve","Physical","Surface") and port.IsConnectedTo(p))
        rows.append(dict(id=port.Id, xyz_mm=point_mm(port.Origin), shape=shape, connector_type=str(port.ConnectorType),
                         size_mm=[round(v * 304.8, 3) for v in section], peers=peers,
                         system_type=str(port.DuctSystemType), direction=str(port.Direction)))
        if detailed:
            cs = port.CoordinateSystem
            rows[-1].update(connected=port.IsConnected, flow_l_s=round(port.Flow*28.316846592,6),
                            axes=[[round(n,9) for n in (u.X,u.Y,u.Z)] for u in (cs.BasisX,cs.BasisY,cs.BasisZ)])
    return sorted(rows, key=lambda r: r["id"])


def plan_obstructions(arch,transform,bottom,top):
    """Transform all eight box corners before clipping linked symbols to this storey."""
    rows=[]
    for kind in ("OST_Stairs","OST_StairsRuns","OST_Ramps","OST_StructuralColumns",
                 "OST_Columns","OST_Doors","OST_PlumbingFixtures"):
        items=DB.FilteredElementCollector(arch).OfCategory(getattr(DB.BuiltInCategory,kind)).WhereElementIsNotElementType()
        for item in items:
            box=item.get_BoundingBox(None)
            if not box:continue
            trans=transform.Multiply(box.Transform)
            pts=[trans.OfPoint(DB.XYZ(x,y,z))
                 for x in (box.Min.X,box.Max.X) for y in (box.Min.Y,box.Max.Y) for z in (box.Min.Z,box.Max.Z)]
            if max(p.Z for p in pts)<=bottom+.001 or (top is not None and min(p.Z for p in pts)>=top-.001):
                continue
            coords=list(zip(*[point_mm(p) for p in pts]))
            rows.append(dict(uid=item.UniqueId,category=kind,
                             bounds_mm=[[f(values) for values in coords] for f in (min,max)]))
    return sorted(rows,key=lambda r:r["uid"])


def read_storey(doc, level_name, architectural_path, members, level_id=None):
    levels = list(DB.FilteredElementCollector(doc).OfClass(DB.Level))
    matches = [lev for lev in levels if (lev.Id.Value==level_id if level_id is not None else lev.Name==level_name)]
    if len(matches) != 1:
        raise ValueError("Expected exactly one mechanical datum " + level_name)
    lev = matches[0]
    level_name=lev.Name
    bottom = lev.ProjectElevation
    upper_levels=[level.ProjectElevation for level in levels if level.ProjectElevation>bottom+.001]
    top=min(upper_levels) if upper_levels else None
    links = [link for link in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance)
             if link.GetLinkDocument() and os.path.normcase(link.GetLinkDocument().PathName) == os.path.normcase(architectural_path)]
    if len(links) != 1:
        raise ValueError("The selected local architectural copy must resolve exactly once")
    link = links[0]
    arch=link.GetLinkDocument()
    transform=link.GetTotalTransform()
    arch_datums=[v for v in DB.FilteredElementCollector(arch).OfClass(DB.Level)
                 if abs(transform.OfPoint(DB.XYZ(0,0,v.ProjectElevation)).Z-bottom)<.001]
    if len(arch_datums)!=1:raise ValueError("Expected one architectural datum at the selected mechanical elevation")
    rooms = spaces_on(arch, transform, DB.BuiltInCategory.OST_Rooms, arch_datums[0].Name)
    spaces = spaces_on(doc, DB.Transform.Identity, DB.BuiltInCategory.OST_MEPSpaces, level_name)
    elements = []
    source_counts = {}
    for cat in ("OST_DuctCurves", "OST_FlexDuctCurves", "OST_DuctTerminal", "OST_MechanicalEquipment",
                "OST_DuctFitting", "OST_DuctAccessory"):
        collector = DB.FilteredElementCollector(doc).OfCategory(getattr(DB.BuiltInCategory, cat)).WhereElementIsNotElementType()
        count = 0
        for e in collector:
            if e.Id.Value not in members:
                continue
            if e.UniqueId != members[e.Id.Value]:
                raise ValueError("The storey inventory identifies a replaced native element")
            level = level_for(doc, e)
            loc = e.Location
            pts = []
            if isinstance(loc, DB.LocationCurve):
                pts = list(loc.Curve.Tessellate())
            elif isinstance(loc, DB.LocationPoint):
                pts = [loc.Point]
            bounds = e.get_BoundingBox(None)
            count += 1
            ports = end_ports(e)
            flow = e.get_Parameter(DB.BuiltInParameter.RBS_DUCT_FLOW_PARAM)
            dtype = doc.GetElement(e.GetTypeId())
            name = parameter_text(dtype, DB.BuiltInParameter.SYMBOL_NAME_PARAM) if dtype else None
            row = dict(id=e.Id.Value, uid=e.UniqueId, category=cat,
                       source_level=level.Name if level else None, type=name, type_id=e.GetTypeId().Value,
                       family=getattr(dtype, "FamilyName", None), mark=parameter_text(e, DB.BuiltInParameter.ALL_MODEL_MARK),
                       flow_l_s=round(flow.AsDouble() * 28.316846592, 6) if flow and flow.HasValue else None,
                       system=parameter_text(e, DB.BuiltInParameter.RBS_SYSTEM_NAME_PARAM),
                       bounds_mm=[point_mm(bounds.Min), point_mm(bounds.Max)] if bounds else None,
                       path_mm=[point_mm(p) for p in pts], ports=ports)
            row["section_mm"] = {}
            if cat == "OST_DuctFitting" and e.MEPModel:
                row["part_type"] = str(e.MEPModel.PartType)
            for dimension in ("DIAMETER","WIDTH","HEIGHT"):
                p = e.get_Parameter(getattr(DB.BuiltInParameter,"RBS_CURVE_"+dimension+"_PARAM"))
                if p and p.HasValue:
                    row["section_mm"][dimension] = round(p.AsDouble()*304.8,6)
            elements.append(row)
        source_counts[cat] = count
    if set(e["id"] for e in elements) != set(members):
        raise ValueError("The native storey is missing one or more selected members")
    extra={}
    if globals().get("JOB",{}).get("air_order"):
        extra["plan_obstructions"]=plan_obstructions(arch,transform,bottom,top)
    return dict(level=level_name, level_id=lev.Id.Value, elevation_mm=round(bottom*304.8, 3),
                upper_elevation_mm=round(top*304.8, 3) if top is not None else None, rooms=rooms, spaces=spaces,
                elements=sorted(elements, key=lambda r:r["id"]), coverage=source_counts,**extra)
