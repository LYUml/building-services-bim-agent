"""Read-only schedule functions shared by the standalone and authoring runners."""

# ruff: noqa: F821


def evaluate_air_systems(doc):
    return _evaluate(doc, DB.Mechanical.MechanicalSystem)


def evaluate_pipe_systems(doc):
    return _evaluate(doc, DB.Plumbing.PipingSystem)


def _evaluate(doc, system_class):
    # GetFlow asks Revit for a synchronous result before formatted table reads.
    rows = []
    for system in DB.FilteredElementCollector(doc).OfClass(system_class):
        row = dict(id=int(system.Id.Value), name=system.Name)
        try:
            row["m3h"] = float(system.GetFlow()) * 3600.0 * 0.3048**3
        except Exception as error:
            row["unavailable"] = str(error)
        rows.append(row)
    return rows


def air_format(document, spec, options=None):
    """Keep field overrides separate from the parameter's project units."""
    units = document.GetUnits()
    if options is None or options.UseDefault:
        options = units.GetFormatOptions(spec)
    unit = options.GetUnitTypeId()
    return dict(
        unit=unit.TypeId,
        factor_m3h=DB.UnitUtils.ConvertToInternalUnits(1.0, unit) * 3600.0 * 0.3048**3,
        step=options.Accuracy,
        decimal=units.DecimalSymbol.ToString(),
        grouped=options.UseDigitGrouping,
    )


def displayed_airflow(element):
    param = element.get_Parameter(BIP.RBS_DUCT_FLOW_PARAM)
    if param is None:
        return None
    try:
        value = float(param.AsDouble()) * 3600.0 * 0.3048**3
        result = dict(m3h=value if param.HasValue else None, text=param.AsValueString())
    except Exception as error:
        return dict(unavailable=str(error))
    try:
        result["format"] = air_format(element.Document, param.Definition.GetDataType())
    except Exception as error:
        result["format_error"] = str(error)
    return result


def read_air_table(view, pipe=False):
    """Select visible fields by built-in IDs. Headings can be localised or renamed."""
    categories = {
        int(getattr(DB.BuiltInCategory, "OST_" + name)): name
        for name in (
            "MechanicalEquipment",
            "DuctTerminal",
            "DuctCurves",
            "FlexDuctCurves",
            "DuctFitting",
            "DuctAccessory",
        )
    }
    if pipe:
        categories = {int(DB.BuiltInCategory.OST_PipeCurves): "PipeCurves"}
    definition = view.Definition
    role = categories.get(int(definition.CategoryId.Value))
    if not role:
        return None
    table = dict(id=int(view.Id.Value), name=view.Name, role=role, rows=[])
    try:
        by_id = {
            int(BIP.ALL_MODEL_MARK): "mark",
            int(BIP.RBS_PIPE_FLOW_PARAM if pipe else BIP.RBS_DUCT_FLOW_PARAM): "flow",
            int(BIP.ALL_MODEL_INSTANCE_COMMENTS): "comment",
        }
        if pipe:
            by_id[int(BIP.RBS_PIPING_SYSTEM_TYPE_PARAM)] = "service"
            by_id[int(BIP.RBS_PIPE_DIAMETER_PARAM)] = "diameter"
            by_id[int(BIP.CURVE_ELEM_LENGTH)] = "length"
        columns, headings = {}, {}
        visible = 0
        for field_id in definition.GetFieldOrder():
            field = definition.GetField(field_id)
            if field.IsHidden:
                continue
            name = by_id.get(int(field.ParameterId.Value))
            if name:
                if name in columns:
                    raise ValueError("Duplicate " + name + " column")
                columns[name] = visible
                if not pipe and name == "flow":
                    try:
                        table["flow_format"] = air_format(
                            view.Document,
                            field.GetSpecTypeId(),
                            field.GetFormatOptions(),
                        )
                    except Exception as error:
                        table["format_error"] = str(error)
                if pipe:
                    headings[name] = field.ColumnHeading
                if pipe and name in ("diameter", "length"):
                    fmt = field.GetFormatOptions()
                    table[name + "_mm"] = (
                        not fmt.UseDefault
                        and fmt.GetUnitTypeId() == DB.UnitTypeId.Millimeters
                        and fmt.Accuracy <= 0.01
                    )
                if pipe and name == "flow":
                    fmt = field.GetFormatOptions()
                    table["flow_lph"] = (
                        not fmt.UseDefault
                        and fmt.GetUnitTypeId() == DB.UnitTypeId.LitersPerHour
                    )
                    table["heading"] = field.ColumnHeading
            visible += 1
        table["columns"] = columns
        if "mark" not in columns or len(columns) < 2 or not definition.IsItemized:
            raise ValueError("Need itemized marks and native flow or comments")
        section = DB.SectionType.Body
        grid = view.GetTableData().GetSectionData(section)
        grid.RefreshData()
        if grid.NumberOfColumns != visible:
            raise ValueError("Table and visible field counts disagree")
        for i in range(grid.FirstRowNumber, grid.LastRowNumber + 1):
            row = {"index": int(i)}
            for key, index in columns.items():
                row[key] = view.GetCellText(section, i, grid.FirstColumnNumber + index)
            if (
                pipe
                and definition.ShowHeaders
                and i == grid.FirstRowNumber
                and all(row[key] == value for key, value in headings.items())
            ):
                table["header"] = row
                continue
            if row["mark"]:
                table["rows"].append(row)
    except Exception as error:
        table["unavailable"] = str(error)
    return table
