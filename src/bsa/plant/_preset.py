"""Shared Revit family operation, embedded in the two private runner commands."""

# ruff: noqa: F821


def terminal_schedule(doc, title):
    table = DB.ViewSchedule.CreateSchedule(
        doc, DB.ElementId(DB.BuiltInCategory.OST_DuctTerminal)
    )
    table.Name = title
    definition = table.Definition
    definition.IsItemized = True
    for key in (BIP.ALL_MODEL_MARK, BIP.ELEM_TYPE_PARAM, BIP.RBS_DUCT_FLOW_PARAM):
        field = definition.AddField(DB.ScheduleFieldType.Instance, DB.ElementId(key))
        if key == BIP.ALL_MODEL_MARK:
            definition.AddSortGroupField(DB.ScheduleSortGroupField(field.FieldId))
    return int(table.Id.Value)


def preset(family_doc, connector, label, internal_flow):
    """Drive a terminal from an instance quantity, never from a text label."""
    if not internal_flow > 0:
        raise ValueError("A terminal needs positive design airflow")
    configuration = connector.get_Parameter(BIP.RBS_DUCT_FLOW_CONFIGURATION_PARAM)
    if configuration.AsInteger() != 1:
        configuration.Set(1)
    family_doc.Regenerate()
    manager = family_doc.FamilyManager
    rate = connector.get_Parameter(BIP.RBS_DUCT_FLOW_PARAM)
    if configuration.AsInteger() != 1 or manager.GetAssociatedFamilyParameter(rate):
        raise ValueError("Cannot preset an already controlled or unsupported terminal")
    fp = manager.AddParameter(
        label, DB.GroupTypeId.MechanicalAirflow, DB.SpecTypeId.AirFlow, True
    )
    manager.AssociateElementParameterToFamilyParameter(rate, fp)
    manager.Set(fp, internal_flow)
    if manager.GetAssociatedFamilyParameter(rate).Id != fp.Id:
        raise ValueError("Failed to bind the physical air port")
