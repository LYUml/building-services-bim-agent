"""Private pyRevitRunner command. JOB and __revit__ are provided by the runner."""

# ruff: noqa: F821  (globals injected by the Revit batch runner)
import os
import math
import traceback
import clr  # noqa: F401
from System.Collections.Generic import List
from Autodesk.Revit import DB

app = __revit__.Application
folder = os.path.dirname(JOB["output"])


def log(x):
    with open(os.path.join(folder, "progress.txt"), "a", encoding="utf8") as fp:
        fp.write(str(x) + "\n")


alerts = []
placement = {}


class Capture(DB.IFailuresPreprocessor):
    def PreprocessFailures(self, x):
        stop = False
        for msg in x.GetFailureMessages():
            text = msg.GetDescriptionText()
            ids = [int(i.Value) for i in msg.GetFailingElementIds()]
            alerts.append(
                dict(message=text, ids=ids, severity=msg.GetSeverity().ToString())
            )
            log(("Revit", text, ids))
            if msg.GetSeverity() == DB.FailureSeverity.Warning:
                x.DeleteWarning(msg)
            else:
                stop = True
        return (
            DB.FailureProcessingResult.ProceedWithRollBack
            if stop
            else DB.FailureProcessingResult.Continue
        )


def transaction(doc, name, op):
    tx = DB.Transaction(doc, name)
    tx.Start()
    opts = tx.GetFailureHandlingOptions()
    opts.SetFailuresPreprocessor(Capture())
    opts.SetClearAfterRollback(True)
    tx.SetFailureHandlingOptions(opts)
    try:
        ans = op()
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError("Commit rejected " + name)
        return ans
    except:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()
        raise


def pt(a):
    return DB.XYZ(*[v / 0.3048 for v in a])


def solid(fam, n, center, size, depth):
    normal = DB.XYZ(*n)
    u = DB.XYZ.BasisY if abs(n[2]) > 0.5 else DB.XYZ.BasisZ
    v = normal.CrossProduct(u)
    if abs(u.DotProduct(normal)) > 1e-7:
        u = v.CrossProduct(normal).Normalize()
        v = v.Normalize()
    start = pt(center) - normal.Multiply(depth / 0.3048)
    half = size[0] / 2 / 0.3048
    other = size[1] / 2 / 0.3048
    pts = [
        start + u.Multiply(x * half) + v.Multiply(y * other)
        for x, y in [(1, 1), (-1, 1), (-1, -1), (1, -1)]
    ]
    ring = DB.CurveArray()
    for x, y in zip(pts, pts[1:] + pts[:1]):
        ring.Append(DB.Line.CreateBound(x, y))
    profile = DB.CurveArrArray()
    profile.Append(ring)
    sk = DB.SketchPlane.Create(fam, DB.Plane.CreateByNormalAndOrigin(normal, start))
    x = fam.FamilyCreate.NewExtrusion(True, profile, sk, depth / 0.3048)
    fam.Regenerate()
    options = DB.Options()
    options.ComputeReferences = True
    geom = x.get_Geometry(options)
    face = next(
        a
        for sol in geom
        if isinstance(sol, DB.Solid)
        for a in sol.Faces
        if a.FaceNormal.DotProduct(normal) > 0.99999
    )
    return face.Reference


BIP = DB.BuiltInParameter
Types = DB.Mechanical.DuctSystemType
systems = {
    "S": Types.SupplyAir,
    "E": Types.ReturnAir,
    "X": Types.ExhaustAir,
    "OA": Types.SupplyAir,
    "EA": Types.ExhaustAir,
}
factor = 101.9406477312


def coord(p, doc=None):
    if doc is not None and JOB.get("project_angle"):
        pos = doc.ActiveProjectLocation.GetProjectPosition(p)
        return [v * 0.3048 for v in (pos.EastWest, pos.NorthSouth, pos.Elevation)]
    return [p.X * 0.3048, p.Y * 0.3048, p.Z * 0.3048]


def direction_in_survey(doc, element):
    angle = element.Location.Rotation
    if JOB.get("project_angle"):
        a = coord(DB.XYZ.Zero, doc)
        b = coord(DB.XYZ.BasisX, doc)
        angle += math.atan2(b[1] - a[1], b[0] - a[0])
    return angle


def port(f, entry):
    n, location, dia, q, service, direction = entry
    width = dia * 0.001 + 0.02
    face = solid(f, n, location, [width, width], 0.018)
    kind = systems[service] if direction else Types.Fitting
    c = DB.ConnectorElement.CreateDuctConnector(
        f, kind, DB.ConnectorProfileType.Round, face
    )
    c.get_Parameter(BIP.CONNECTOR_RADIUS).Set(dia / 609.6)
    if direction:
        c.get_Parameter(BIP.RBS_DUCT_FLOW_DIRECTION_PARAM).Set(direction)
        if q:
            label = {"OA": "Outdoor intake flow", "EA": "Exhaust discharge flow"}.get(
                service, "Design airflow"
            )
            preset(f, c, label, q / factor)
        else:
            c.get_Parameter(BIP.RBS_DUCT_FLOW_CONFIGURATION_PARAM).Set(0)
            f.Regenerate()


def family(doc, name, item):
    f = app.NewFamilyDocument(JOB["family"])
    try:
        kind, size, ports = item[:3]

        def populate():
            cat = {
                "joint": DB.BuiltInCategory.OST_DuctFitting,
                "heater": DB.BuiltInCategory.OST_DuctAccessory,
                "terminal": DB.BuiltInCategory.OST_DuctTerminal,
            }
            if kind in cat:
                f.OwnerFamily.FamilyCategory = f.Settings.Categories.get_Item(cat[kind])
            f.FamilyManager.NewType(name)
            shrink = 0.0 if kind in ("outdoor", "airbreak") else 0.024
            if len(item) == 4:
                diffuser_solids(f, size, item[3])
            else:
                solid(
                    f,
                    [0.0, 0.0, 1.0],
                    [0.0, 0.0, size[2] / 2.0 - shrink / 2.0],
                    [size[1] - shrink, size[0] - shrink],
                    size[2] - shrink,
                )
            for entry in ports:
                if len(entry) == 4:
                    water_port(f, entry, kind)
                else:
                    port(f, entry)

        transaction(f, "Duct connectors", populate)
        target = os.path.join(folder, name + ".rfa")
        f.SaveAs(target)
        require_native_path(f.PathName, target)
        fam = f.LoadFamily(doc)
        return doc.GetElement(next(iter(fam.GetFamilySymbolIds())))
    finally:
        f.Close(False)


def placed(e):
    manager = (
        e.ConnectorManager
        if isinstance(e, DB.Mechanical.Duct)
        else e.MEPModel.ConnectorManager
    )
    return [
        c
        for c in manager.Connectors
        if c.Domain == DB.Domain.DomainHvac and c.ConnectorType == DB.ConnectorType.End
    ]


def mark(e):
    return e.get_Parameter(BIP.ALL_MODEL_MARK).AsString()


def tag(e, key):
    e.get_Parameter(BIP.ALL_MODEL_MARK).Set(key)


def collect(doc, cls):
    return DB.FilteredElementCollector(doc).OfClass(cls)


def identify(doc, objs):
    return dict((k, str(e.UniqueId)) for k, e in objs.items())


def verify_instances(objs):
    # Read only after regeneration. The project transformation has already
    # been applied to JOB. Applying it again here would mask a rotated error.
    observed = {}
    for key, instance in objs.items():
        ends = []
        for c in instance.MEPModel.ConnectorManager.Connectors:
            if c.ConnectorType != DB.ConnectorType.End:
                continue
            if c.Domain not in (DB.Domain.DomainHvac, DB.Domain.DomainPiping):
                continue
            ends.append(
                dict(
                    id=int(c.Id),
                    kind="ducts" if c.Domain == DB.Domain.DomainHvac else "pipes",
                    xyz=coord(c.Origin),
                    mm=c.Radius * 609.6,
                )
            )
        observed[key] = dict(xyz=coord(instance.Location.Point), ends=ends)
    placement.update(check_placement(JOB, observed))
    if placement["issues"]:
        raise ValueError(
            "Port placement before routing, %d findings. First %s"
            % (len(placement["issues"]), placement["issues"][0])
        )


def mount(doc, levels, symbols):
    objs = {}
    edges = JOB["ducts"]
    for key, item in JOB["nodes"].items():
        symbol = symbols[item["symbol"]]
        if not symbol.IsActive:
            symbol.Activate()
        target = pt(item["xyz"])
        obj = doc.Create.NewFamilyInstance(
            target,
            symbol,
            levels[item["floor"]],
            DB.Structure.StructuralType.NonStructural,
        )
        tag(obj, key)
        if "selection" in item:
            obj.get_Parameter(BIP.ALL_MODEL_INSTANCE_COMMENTS).Set(item["selection"])
        objs[key] = obj
    doc.Regenerate()
    adjustments = {}
    for key, obj in objs.items():
        move = pt(JOB["nodes"][key]["xyz"]) - obj.Location.Point
        if move.GetLength() > 0.00001:
            adjustments[key] = coord(move)
            DB.ElementTransformUtils.MoveElement(doc, obj.Id, move)
        if "angle" in JOB["nodes"][key]:
            center = pt(JOB["nodes"][key]["xyz"])
            axis = DB.Line.CreateBound(center, center + DB.XYZ.BasisZ)
            DB.ElementTransformUtils.RotateElement(
                doc, obj.Id, axis, JOB["nodes"][key]["angle"]
            )
    doc.Regenerate()
    placement["translations_m"] = adjustments
    verify_instances(objs)
    dt = next(
        t
        for t in collect(doc, DB.Mechanical.DuctType)
        if t.Shape == DB.ConnectorProfileType.Round
    )

    def endpoint(d, side, loc):
        obj = objs[d[side]]
        target = pt(d[loc])
        c = min(placed(obj), key=lambda k: k.Origin.DistanceTo(target))
        if c.Origin.DistanceTo(target) > 0.0001:
            raise ValueError(
                "Port " + d[side] + " " + str(c.Origin) + " != " + str(target)
            )
        return c

    for code, d in sorted(edges.items()):
        log(code)
        i = min(JOB["nodes"][k]["floor"] for k in (d["a"], d["b"]))
        a = endpoint(d, "a", "start")
        b = endpoint(d, "b", "end")
        system_type = next(
            t
            for t in collect(doc, DB.Mechanical.MechanicalSystemType)
            if t.SystemClassification.ToString() == systems[d["system"]].ToString()
        )
        duct = DB.Mechanical.Duct.Create(
            doc, system_type.Id, dt.Id, levels[i].Id, a.Origin, b.Origin
        )
        duct.get_Parameter(BIP.RBS_CURVE_DIAMETER_PARAM).Set(d["mm"] / 304.8)
        for c in [a, b]:
            end = min(placed(duct), key=lambda z: z.Origin.DistanceTo(c.Origin))
            join_faces(end, c)
        tag(duct, code)
        objs[code] = duct
    doc.Regenerate()
    circuits = {d.get("circuit", d["system"]): d["system"] for d in edges.values()}
    for circuit, s in sorted(circuits.items()):
        log("system " + circuit)
        base = None
        members = DB.ConnectorSet()
        for d in edges.values():
            if d.get("circuit", d["system"]) != circuit:
                continue
            for k, loc in [("a", "start"), ("b", "end")]:
                kind = JOB["nodes"][d[k]]["kind"]
                if kind in ("joint", "heater"):
                    continue
                if kind == "terminal" or (kind == "AHU" and s in ("OA", "EA")):
                    members.Insert(endpoint(d, k, loc))
                else:
                    base = endpoint(d, k, loc)
        system = doc.Create.NewMechanicalSystem(base, members, systems[s])
        system.Name = "AT-" + circuit
        doc.Regenerate()
    if JOB.get("pipes"):
        mount_water(doc, levels, objs)
    return identify(doc, objs)


def inspect(doc, ids):
    # Rolling back an edit invalidates Revit's calculated flow cells. Verify
    # editability first, then request calculation and read the displayed rows.
    test = DB.Transaction(doc, "Check editable identifiers then roll back")
    test.Start()
    try:
        for key, uid in ids.items():
            obj = doc.GetElement(uid)
            tag(obj, "Check-" + key)
            if mark(obj) != "Check-" + key:
                raise ValueError("Locked " + key)
    finally:
        test.RollBack()
    systems_read = evaluate_air_systems(doc) if JOB.get("tables") else []
    data = {}
    for key, uid in ids.items():
        e = doc.GetElement(uid)
        if key in JOB.get("pipes", {}) or JOB["nodes"].get(key, {}).get("kind") in (
            "outdoor",
            "airbreak",
        ):
            continue
        ports = []
        for c in placed(e):
            owners = [
                mark(r.Owner)
                for r in c.AllRefs
                if r.ConnectorType == DB.ConnectorType.End
                and r.Owner.Id != e.Id
                and physical_pair(c, r)
            ]
            ports.append(
                dict(
                    xyz=coord(c.Origin, doc),
                    mm=c.Radius * 609.6,
                    flow=c.Flow * factor,
                    direction=c.Direction.ToString(),
                    owners=owners,
                    connected=c.IsConnected,
                )
            )
        row = dict(
            uid=uid,
            mark=mark(e),
            pinned=e.Pinned,
            ports=ports,
            category=e.Category.Name,
        )
        if isinstance(e, DB.Mechanical.Duct):
            if JOB.get("tables"):
                row["displayed_flow"] = displayed_airflow(e)
            flow = e.get_Parameter(BIP.RBS_DUCT_FLOW_PARAM).AsDouble() * factor
            row.update(
                q=flow,
                mm=e.Diameter * 304.8,
                m=e.Location.Curve.Length * 0.3048,
                system=e.MEPSystem.Name if e.MEPSystem else None,
            )
        else:
            row.update(xyz=coord(e.Location.Point, doc))
            if "diffuser" in JOB["nodes"][key]:
                row["diffuser_solids_mm"] = diffuser_measurements(e)
            if "levels" in JOB:
                row.update(
                    rotation=direction_in_survey(doc, e),
                    selection=e.get_Parameter(
                        BIP.ALL_MODEL_INSTANCE_COMMENTS
                    ).AsString(),
                )
            duty_param = e.LookupParameter("Design airflow")
            if duty_param:
                if JOB.get("tables"):
                    row["displayed_flow"] = displayed_airflow(e)
                row.update(
                    airflow=duty_param.AsDouble() * factor,
                    writable_flow=not duty_param.IsReadOnly,
                )
        data[key] = row
    schedule = next(
        s
        for s in collect(doc, DB.ViewSchedule)
        if s.Name == "Air Distribution - Duct Schedule"
    )
    labels = [
        v.Text.strip()
        for v in collect(doc, DB.TextNote)
        if v.Text and v.Text.strip().endswith("m3/h")
    ]
    fields = [
        schedule.Definition.GetField(i).GetName()
        for i in range(schedule.Definition.GetFieldCount())
    ]
    tables = (
        [
            read_air_table(v)
            for v in collect(doc, DB.ViewSchedule)
            if v.Name in (schedule.Name, "Terminal design airflow")
        ]
        if JOB.get("tables")
        else []
    )
    return dict(
        air_tables=tables,
        air_systems=systems_read,
        survey=room_check(doc) if "levels" in JOB else None,
        items=data,
        fields=fields,
        labels=labels,
        editable=len(data),
        services=inspect_water(doc, ids) if JOB.get("pipes") else None,
        alerts=alerts,
        walls=collect(doc, DB.Wall).GetElementCount(),
        floors=collect(doc, DB.Floor).GetElementCount(),
        views=[
            v.Name
            for v in collect(doc, DB.View)
            if v.Name.startswith("Air Distribution - ")
        ],
        warnings=[w.GetDescriptionText() for w in doc.GetWarnings()],
    )


def rectangle(x, y, w, h):
    return [
        [x - w / 2.0, y - h / 2.0],
        [x + w / 2.0, y - h / 2.0],
        [x + w / 2.0, y + h / 2.0],
        [x - w / 2.0, y + h / 2.0],
        [x - w / 2.0, y - h / 2.0],
    ]


def profile(points, z):
    ring = DB.CurveLoop()
    for a, b in zip(points, points[1:]):
        ring.Append(DB.Line.CreateBound(pt(a + [z]), pt(b + [z])))
    return ring


def build_type(doc, types, name, size):
    original = next(
        t
        for t in types
        if t.GetCompoundStructure() and t.GetCompoundStructure().LayerCount == 1
    )
    t = original.Duplicate(name)
    cs = t.GetCompoundStructure()
    cs.SetLayerWidth(0, size / 0.3048)
    t.SetCompoundStructure(cs)
    return t


def architecture(doc, levels):
    log("enclosure")
    if "levels" in JOB:
        return room_enclosure(doc, levels)
    sx = JOB["sx"]
    height = JOB["height"]
    wall = build_type(
        doc,
        (w for w in collect(doc, DB.WallType) if w.Kind == DB.WallKind.Basic),
        "AT Shell",
        JOB["wall"],
    )
    slab = build_type(doc, collect(doc, DB.FloorType), "AT Plate", JOB["slab"])
    for i, lv in enumerate(levels):
        z = i * height
        roof = i == len(levels) - 1
        loops = List[DB.CurveLoop]()
        loops.Add(profile(JOB["outline"], z))
        if i:
            for y in (-0.83, 0.83):
                width = 1.08 + 2.0 * JOB["gap"]
                loops.Add(profile(rectangle(sx, y, width, width), z))
        DB.Floor.Create(doc, loops, slab.Id, lv.Id)
        loop = rectangle(sx, 0, 6.0, 5.6) if roof else JOB["outline"]
        for index, curve in enumerate(profile(loop, z)):
            w = DB.Wall.Create(
                doc,
                curve,
                wall.Id,
                lv.Id,
                (3.3 if roof else height - JOB["slab"]) / 0.3048,
                0.0,
                False,
                False,
            )
            if roof and index in (1, 3):
                x = sx + (3 if index == 1 else -3)
                doc.Create.NewOpening(
                    w, pt([x, -0.61, z + 1.04]), pt([x, 0.61, z + 2.26])
                )
            if roof and index == 0:
                doc.Create.NewOpening(
                    w, pt([sx - 0.65, -2.8, z]), pt([sx + 0.65, -2.8, z + 2.4])
                )
        if roof:
            lid = List[DB.CurveLoop]()
            lid.Add(profile(loop, z))
            floor = DB.Floor.Create(doc, lid, slab.Id, lv.Id)
            floor.get_Parameter(BIP.FLOOR_HEIGHTABOVELEVEL_PARAM).Set(
                (3.3 + JOB["slab"]) / 0.3048
            )


def views(doc, levels):
    log("views")
    typ = next(
        t
        for t in collect(doc, DB.ViewFamilyType)
        if t.ViewFamily == DB.ViewFamily.FloorPlan
    )
    for i, lv in enumerate(levels):
        view = DB.ViewPlan.Create(doc, typ.Id, lv.Id)
        view.Name = "Air Distribution - " + lv.Name
        view.ViewTemplateId = DB.ElementId.InvalidElementId
        view.Discipline = DB.ViewDiscipline.Mechanical
        shared = "levels" in JOB and JOB["levels"][i].get("air_openings")
        view.Scale = 50 if shared else 75
        view.DetailLevel = DB.ViewDetailLevel.Fine
        vr = view.GetViewRange()
        plane = DB.PlanViewPlane
        top = (
            JOB["levels"][i]["h"]
            if "levels" in JOB
            else (3.2 if i == len(levels) - 1 else JOB["height"] - 0.17)
        )
        for side, offset in [
            (plane.TopClipPlane, top),
            (plane.CutPlane, top - 0.12),
            (plane.BottomClipPlane, 0.0),
            (plane.ViewDepthPlane, 0.0),
        ]:
            vr.SetLevelId(side, lv.Id)
            vr.SetOffset(side, offset / 0.3048)
        view.SetViewRange(vr)
        if not i:
            DB.StartingViewSettings.GetStartingViewSettings(doc).ViewId = view.Id
        for key, item in JOB["nodes"].items():
            if item["floor"] != i or item["kind"] != "terminal":
                continue
            x, y, z = item["xyz"]
            d = JOB["ducts"][item["branch"]]
            label = "{}   D{}\r{} m3/h".format(key, int(d["mm"]), int(d["q"]))
            sign = 1 if y > 0 else -1
            loc = pt([x - 0.87, y + (0.99 if sign == 1 else -0.51), 0.0])
            if "levels" in JOB:
                if not (shared or JOB.get("label_terminals")) and d["system"] == "E":
                    continue
                label = "{}   D{:g}\r{:g} m3/h".format("Z" + key[1:], d["mm"], d["q"])
                if shared or JOB.get("label_terminals"):
                    label = "{} D{:g}\r{:g} m3/h".format(key, d["mm"], d["q"])
                loc = pt(item["label"])
            note = doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType)
            DB.TextNote.Create(doc, view.Id, loc, label, note)
    schedule = DB.ViewSchedule.CreateSchedule(
        doc, DB.ElementId(DB.BuiltInCategory.OST_DuctCurves)
    )
    schedule.Name = "Air Distribution - Duct Schedule"
    fields = list(schedule.Definition.GetSchedulableFields())
    for pid in [
        BIP.ALL_MODEL_MARK,
        BIP.RBS_SYSTEM_NAME_PARAM,
        BIP.RBS_CURVE_DIAMETER_PARAM,
        BIP.RBS_DUCT_FLOW_PARAM,
        BIP.CURVE_ELEM_LENGTH,
    ]:
        row = next((t for t in fields if t.ParameterId == DB.ElementId(pid)), None)
        if row:
            schedule.Definition.AddField(row)
    if schedule.Definition.GetFieldCount() != 5:
        raise ValueError("Schedule fields missing")
    schedule.Definition.IsItemized = True
    terminal_schedule(doc, "Terminal design airflow")


def structure(doc):
    levels = []
    for i in range(JOB["storeys"] + 1):
        z = (JOB["levels"][i]["z"] if "levels" in JOB else i * JOB["height"]) / 0.3048
        lv = next(
            (
                level
                for level in collect(doc, DB.Level)
                if abs(level.Elevation - z) < 0.001
            ),
            None,
        )
        if lv is None:
            lv = DB.Level.Create(doc, z)
        lv.Name = (
            "AT Roof"
            if i == JOB["storeys"] and "levels" not in JOB
            else "AT Floor " + str(i + 1)
        )
        levels.append(lv)
    return levels


def run():
    if app.Documents.Size or __revit__.ActiveUIDocument is not None:
        raise ValueError("Air authoring needs a fresh private host")
    doc = app.NewProjectDocument(JOB["template"])
    try:
        if doc.PathName:
            raise ValueError("Expected an untitled mechanical project")
        levels = transaction(doc, "Storeys", lambda: structure(doc))
        transaction(doc, "Plates", lambda: architecture(doc, levels))
        transaction(doc, "Mechanical drawings", lambda: views(doc, levels))
        symbols = {}
        for key, item in sorted(JOB["families"].items()):
            log(key)
            symbols[key] = family(doc, key, item)
        ids = transaction(doc, "Air distribution", lambda: mount(doc, levels, symbols))
        restore_job(doc, ids)
        doc.SaveAs(JOB["model"])
        require_native_path(doc.PathName, JOB["model"])
    finally:
        doc.Close(False)
    log("reopen")
    doc = app.OpenDocumentFile(JOB["model"])
    try:
        require_native_path(doc.PathName, JOB["model"])
        return inspect(doc, ids)
    finally:
        doc.Close(False)


try:
    result = run()
except Exception:
    result = {"error": traceback.format_exc()}
result["placement"] = placement
write_native_receipt(JOB["output"], result)
