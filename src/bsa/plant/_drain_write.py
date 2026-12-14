"""Native sizing flow at the actual sanitary outlet, isolated from refrigerant and air ports."""
# ruff: noqa: F821


def drain_definition(doc):
    from System import Guid

    path = os.path.join(os.path.dirname(JOB["output"]), "SizingFields.txt")
    if os.path.exists(path):
        raise ValueError("Use a fresh job directory")
    with open(path, "w", encoding="utf-16") as stream:
        stream.write(
            "# BSA hydraulic design\n*META\tVERSION\tMINVERSION\nMETA\t2\t1\n"
            "*GROUP\tID\tNAME\n*PARAM\tGUID\tNAME\tDATATYPE\tDATACATEGORY\tGROUP\tVISIBLE\tDESCRIPTION\tUSERMODIFIABLE\n"
        )
    doc.Application.SharedParametersFilename = path
    file = doc.Application.OpenSharedParameterFile()
    group = file.Groups.Create("BSA")
    options = DB.ExternalDefinitionCreationOptions(DRAIN_NAME, DB.SpecTypeId.Flow)
    options.GUID = Guid(DRAIN_GUID)
    options.Description = (
        "Sizing envelope including project test flow. See hydraulic assumptions."
    )
    return group.Definitions.Create(options)


def bind_drain(doc, entry, field):
    from System import Guid

    family = doc.GetElement(entry["uid"]).Symbol.Family
    if not family.IsEditable or family.IsInPlace:
        raise ValueError("Need an editable equipment family")
    fam = doc.EditFamily(family)
    try:
        shared = fam.OwnerFamily.get_Parameter(BIP.FAMILY_SHARED)
        if not shared or shared.AsInteger():
            raise ValueError("Preserve shared equipment families")
        (c,) = [
            el
            for el in DB.FilteredElementCollector(fam).OfClass(DB.ConnectorElement)
            if el.Domain == DB.Domain.DomainPiping
            and el.get_Parameter(
                BIP.RBS_PIPE_CONNECTOR_SYSTEM_CLASSIFICATION_PARAM
            ).AsInteger()
            == int(DB.MEPSystemClassification.Sanitary)
        ]
        manager = fam.FamilyManager
        config = c.get_Parameter(BIP.RBS_PIPE_FLOW_CONFIGURATION_PARAM)
        direction = c.get_Parameter(BIP.RBS_PIPE_FLOW_DIRECTION_PARAM)
        rate = c.get_Parameter(BIP.RBS_PIPE_FLOW_PARAM)
        if (
            direction.AsInteger() != int(DB.FlowDirectionType.Out)
            or manager.GetAssociatedFamilyParameter(config)
            or manager.GetAssociatedFamilyParameter(direction)
        ):
            raise ValueError("Need a dedicated sanitary outlet")
        bound = manager.GetAssociatedFamilyParameter(rate)
        preset = int(DB.Plumbing.PipeFlowConfigurationType.Preset)
        if bound is not None:
            if (
                bound.IsShared
                and bound.GUID == Guid(DRAIN_GUID)
                and bound.IsInstance
                and not bound.IsDeterminedByFormula
                and bound.Definition.Name == DRAIN_NAME
                and bound.Definition.GetDataType() == DB.SpecTypeId.Flow
                and config.AsInteger() == preset
            ):
                return False
            raise ValueError("Preserve existing sanitary flow controls")
        if (
            config.AsInteger() != int(DB.Plumbing.PipeFlowConfigurationType.Calculated)
            or abs(rate.AsDouble()) > 1e-12
        ):
            raise ValueError("Preserve foreign drain duties")

        def bind():
            config.Set(preset)
            fam.Regenerate()
            fp = manager.AddParameter(field, DB.GroupTypeId.Mechanical, True)
            manager.AssociateElementParameterToFamilyParameter(rate, fp)
            manager.Set(
                fp,
                DB.UnitUtils.ConvertToInternalUnits(
                    entry["sizing_lph"], DB.UnitTypeId.LitersPerHour
                ),
            )
            if manager.GetAssociatedFamilyParameter(rate).Id != fp.Id:
                raise ValueError("Drain association failed")

        edit(fam, "Bind the sanitary outlet to the sizing flow", bind)
        if fam.LoadFamily(doc, Reload()) is None:
            raise ValueError("Drain equipment reload failed")
        return True
    finally:
        fam.Close(False)


def ensure_drain_table(doc):
    named = [
        v
        for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule)
        if v.Name == DRAIN_SCHEDULE
    ]
    if named:
        (view,) = named
        if "unavailable" in drain_table(view):
            raise ValueError("Preserve existing drain schedule")
        return view
    view = DB.ViewSchedule.CreateSchedule(
        doc, DB.ElementId(DB.BuiltInCategory.OST_MechanicalEquipment)
    )
    view.Name = DRAIN_SCHEDULE
    definition = view.Definition
    definition.IsItemized = True
    mark = definition.AddField(
        DB.ScheduleFieldType.Instance, DB.ElementId(BIP.ALL_MODEL_MARK)
    )
    definition.AddSortGroupField(DB.ScheduleSortGroupField(mark.FieldId))
    f = definition.AddField(DB.ScheduleFieldType.Instance, drain_parameter(doc).Id)
    opt = DB.FormatOptions(DB.UnitTypeId.LitersPerHour)
    opt.Accuracy = 0.001
    f.SetFormatOptions(opt)
    f.ColumnHeading = DRAIN_HEADING
    definition.AddFilter(
        DB.ScheduleFilter(f.FieldId, DB.ScheduleFilterType.GreaterThan, 0.0)
    )
    return view


def write_drains(doc, entries):
    from System import Guid

    targets = {e["uid"]: e for e in entries}
    families = {}
    for uid in targets:
        e = doc.GetElement(uid)
        if (
            e.Pinned
            or e.GroupId != DB.ElementId.InvalidElementId
            or e.SuperComponent is not None
            or e.DesignOption is not None
            or int(e.Category.Id.Value)
            != int(DB.BuiltInCategory.OST_MechanicalEquipment)
        ):
            raise ValueError("Need editable drain sources")
        families.setdefault(e.Symbol.Family.UniqueId, []).append(uid)
    for e in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance):
        if e.Symbol.Family.UniqueId in families and e.UniqueId not in targets:
            raise ValueError("Unscheduled family member shares a drain source")
    reloaded = 0
    previous = doc.Application.SharedParametersFilename
    try:
        field = drain_definition(doc)
        for group in families.values():
            reloaded += int(bind_drain(doc, targets[group[0]], field))
    finally:
        doc.Application.SharedParametersFilename = previous
    summary = dict(instances=len(entries), reloaded=reloaded, families=len(families))

    def apply():
        for uid, r in targets.items():
            elem = doc.GetElement(uid)
            param = elem.get_Parameter(Guid(DRAIN_GUID))
            if (
                not param
                or param.IsReadOnly
                or param.Definition.GetDataType() != DB.SpecTypeId.Flow
                or param.Element.Id != elem.Id
                or len(list(elem.GetParameters(DRAIN_NAME))) != 1
            ):
                raise ValueError("Need unique editable instance sizing flow")
            q = DB.UnitUtils.ConvertToInternalUnits(
                r["sizing_lph"], DB.UnitTypeId.LitersPerHour
            )
            if not param.HasValue or abs(param.AsDouble() - q) > 1e-12:
                param.Set(q)
        doc.Regenerate()
        summary["schedule_id"] = int(ensure_drain_table(doc).Id.Value)

    edit(doc, "Apply drain sizing and schedule the connected equipment", apply)
    return summary
