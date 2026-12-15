"""Private batch extension, loaded only for the service-aware room issuer."""
# ruff: noqa: F821


def water_port(f, entry, equipment):
    kind, loc, axis, dia = entry
    # Older bank/split designs give the Y and Z components in the family
    # frame. Routed designs can also terminate on the local X faces.
    normal = DB.XYZ(*([0.0] + axis if len(axis) == 2 else axis)).Normalize()
    face = solid(f, [normal.X, normal.Y, normal.Z], loc, [0.048, 0.048], 0.022)
    c = DB.ConnectorElement.CreatePipeConnector(
        f, DB.Plumbing.PipeSystemType.OtherPipe, face
    )
    c.get_Parameter(BIP.CONNECTOR_RADIUS).Set(dia / 609.6)
    # A heat pump changes refrigerant direction between operating modes.
    direction = DB.FlowDirectionType.Bidirectional
    if kind == "C":
        direction = (
            DB.FlowDirectionType.In
            if equipment == "airbreak"
            else DB.FlowDirectionType.Out
        )
    p = c.get_Parameter(BIP.RBS_PIPE_FLOW_DIRECTION_PARAM)
    if p.AsInteger() != int(direction) and not p.Set(int(direction)):
        raise ValueError("Cannot assign port direction " + equipment + " " + kind)


def pipe_ends(e):
    manager = (
        e.ConnectorManager
        if isinstance(e, DB.Plumbing.Pipe)
        else e.MEPModel.ConnectorManager
    )
    return [
        c
        for c in manager.Connectors
        if c.Domain == DB.Domain.DomainPiping
        and c.ConnectorType == DB.ConnectorType.End
    ]


def make_pipe_type(doc, base, name, dims):
    mat = DB.Material.Create(doc, "SS " + name)
    schedule = DB.Plumbing.PipeScheduleType.Create(doc, "SS " + name)
    sizes = List[DB.MEPSize]()
    for n, i, o in dims:
        sizes.Add(DB.MEPSize(n / 304.8, i / 304.8, o / 304.8, True, True))
    segment = DB.Plumbing.PipeSegment.Create(doc, mat, schedule.Id, sizes)
    typ = base.Duplicate("SS " + name)
    rpm = typ.RoutingPreferenceManager
    group = DB.RoutingPreferenceRuleGroupType.Segments
    for index in range(rpm.GetNumberOfRules(group) - 1, -1, -1):
        rpm.RemoveRule(group, index)
    rule = DB.RoutingPreferenceRule(segment.Id, name)
    rule.AddCriterion(DB.PrimarySizeCriterion(0.0, 1.0))
    rpm.AddRule(group, rule)
    return typ


def mount_water(doc, levels, objs):
    log("Service types")
    base = next(iter(collect(doc, DB.Plumbing.PipeType)))
    needed = set(pipe["service"] for pipe in JOB["pipes"].values())
    copper, waste = {}, {}
    for pipe in JOB["pipes"].values():
        size, od = pipe["nominal_mm"], pipe["od_mm"]
        drain = pipe["service"] == "C"
        sections = waste if drain else copper
        bore = pipe.get("bore_mm", 20.0 if drain else od - 1.6)
        spec = (size, bore, od)
        if not 0 < bore < od or sections.setdefault(size, spec) != spec:
            raise ValueError("Conflicting pipe sections")
    cu = make_pipe_type(doc, base, "Refrigerant copper OD", sorted(copper.values())) if copper else None
    pvc = make_pipe_type(doc, base, "Condensate PVC", sorted(waste.values())) if waste else None
    system = {}
    for k, title in [("L", "Liquid"), ("G", "Gas"), ("C", "Condensate")]:
        if k not in needed:
            continue
        system[k] = DB.Plumbing.PipingSystemType.Create(
            doc, DB.MEPSystemClassification.OtherPipe, "SS " + title
        )
    doc.Regenerate()
    for name, pipe in sorted(JOB["pipes"].items()):
        log("Pipe " + name)
        k = pipe["service"]
        typ = pvc if k == "C" else cu
        a, b = pt(pipe["start"]), pt(pipe["end"])
        e = DB.Plumbing.Pipe.Create(
            doc, system[k].Id, typ.Id, levels[pipe["floor"]].Id, a, b
        )
        e.get_Parameter(BIP.RBS_PIPE_DIAMETER_PARAM).Set(pipe["nominal_mm"] / 304.8)
        tag(e, name)
        e.get_Parameter(BIP.ALL_MODEL_INSTANCE_COMMENTS).Set(
            pipe.get("caption", "SS " + k + " / OD " + str(pipe["od_mm"]) + " mm")
        )
        objs[name] = e
        doc.Regenerate()
        for side, target in [("a", a), ("b", b)]:
            end = min(pipe_ends(e), key=lambda c: c.Origin.DistanceTo(target))
            joint = min(
                pipe_ends(objs[pipe[side]]), key=lambda c: c.Origin.DistanceTo(target)
            )
            if (
                max(end.Origin.DistanceTo(target), joint.Origin.DistanceTo(target))
                > 0.0002
            ):
                raise ValueError(
                    "Connector position "
                    + name
                    + " "
                    + side
                    + " "
                    + str(joint.Origin.DistanceTo(target))
                )
            join_faces(end, joint)
    doc.Regenerate()
    schedule = DB.ViewSchedule.CreateSchedule(
        doc, DB.ElementId(DB.BuiltInCategory.OST_PipeCurves)
    )
    schedule.Name = water_schedule_name()
    fields = list(schedule.Definition.GetSchedulableFields())
    for key in [
        BIP.ALL_MODEL_MARK,
        BIP.RBS_PIPING_SYSTEM_TYPE_PARAM,
        BIP.RBS_PIPE_DIAMETER_PARAM,
        BIP.CURVE_ELEM_LENGTH,
        BIP.ALL_MODEL_INSTANCE_COMMENTS,
    ]:
        item = next((v for v in fields if v.ParameterId == DB.ElementId(key)), None)
        if item:
            field = schedule.Definition.AddField(item)
            if JOB.get("routed_services") and key in (
                BIP.RBS_PIPE_DIAMETER_PARAM,
                BIP.CURVE_ELEM_LENGTH,
            ):
                spec = DB.FormatOptions(DB.UnitTypeId.Millimeters)
                spec.Accuracy = 0.01
                field.SetFormatOptions(spec)


def water_schedule_name():
    if any(p["service"] in ("L","G") for p in JOB["pipes"].values()):
        return "Split systems - Pipe schedule"
    return "Air handlers - Condensate schedule"


def inspect_water(doc, ids):
    result = {}
    reference = [
        s
        for item in collect(doc, DB.DirectShape)
        if item.ApplicationId == "BSA"
        for s in item.get_Geometry(DB.Options())
        if isinstance(s, DB.Solid) and s.Volume > 0.0
    ]
    options = DB.SolidCurveIntersectionOptions()
    for k, uid in ids.items():
        if k not in JOB["pipes"] and not JOB["nodes"].get(k, {}).get("pipe_ports"):
            continue
        e = doc.GetElement(uid)
        ends = []
        for c in pipe_ends(e):
            links = [
                mark(v.Owner)
                for v in c.AllRefs
                if v.ConnectorType == DB.ConnectorType.End
                and v.Owner.Id != e.Id
                and physical_pair(c, v)
            ]
            ends.append(
                dict(
                    xyz=coord(c.Origin, doc),
                    mm=c.Radius * 609.6,
                    connected=c.IsConnected,
                    direction=c.Direction.ToString(),
                    assigned_direction=(
                        c.AssignedFlowDirection.ToString()
                        if isinstance(e, DB.FamilyInstance)
                        else None
                    ),
                    owners=links,
                )
            )
        row = dict(
            uid=uid,
            mark=mark(e),
            ports=ends,
            category=e.Category.Name,
            comment=e.get_Parameter(BIP.ALL_MODEL_INSTANCE_COMMENTS).AsString(),
        )
        if k in JOB["pipes"]:
            row.update(
                penetrations=sum(
                    s.IntersectWithCurve(e.Location.Curve, options).SegmentCount
                    for s in reference
                ),
                start=coord(e.Location.Curve.GetEndPoint(0), doc),
                end=coord(e.Location.Curve.GetEndPoint(1), doc),
                m=e.Location.Curve.Length * 0.3048,
                nominal_mm=e.get_Parameter(BIP.RBS_PIPE_DIAMETER_PARAM).AsDouble()
                * 304.8,
                od_mm=e.get_Parameter(BIP.RBS_PIPE_OUTER_DIAMETER).AsDouble() * 304.8,
                bore_mm=e.get_Parameter(BIP.RBS_PIPE_INNER_DIAM_PARAM).AsDouble()
                * 304.8,
                system=e.get_Parameter(
                    BIP.RBS_PIPING_SYSTEM_TYPE_PARAM
                ).AsValueString(),
            )
        else:
            row.update(
                xyz=coord(e.Location.Point, doc), angle=direction_in_survey(doc, e)
            )
        result[k] = row
    s = next(
        x
        for x in collect(doc, DB.ViewSchedule)
        if x.Name == water_schedule_name()
    )
    return dict(
        items=result,
        fields=[
            s.Definition.GetField(i).GetName()
            for i in range(s.Definition.GetFieldCount())
        ],
        editable=len([k for k in result if k in JOB["pipes"] or JOB["nodes"][k]["kind"] in ("outdoor","airbreak")]),
    )
