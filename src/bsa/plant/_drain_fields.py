"""Private Revit schedule constants and readback for the connected sizing parameter."""
# ruff: noqa: F821

DRAIN_GUID = "5af19492-4f87-4922-9ea1-877a11f81c3c"
DRAIN_NAME = "BSA Condensate sizing flow"
DRAIN_SCHEDULE = "BSA Condensate sizing"
DRAIN_HEADING = "Sizing (L/h)"


def drain_parameter(doc):
    from System import Guid

    return DB.SharedParameterElement.Lookup(doc, Guid(DRAIN_GUID))


def drain_table(view):
    data = dict(id=int(view.Id.Value), name=view.Name, rows=[])
    try:
        definition = view.Definition
        size = drain_parameter(view.Document)
        if (
            size is None
            or size.Name != DRAIN_NAME
            or not definition.IsItemized
            or int(definition.CategoryId.Value)
            != int(DB.BuiltInCategory.OST_MechanicalEquipment)
        ):
            raise ValueError("Expected an itemized equipment sizing schedule")
        columns = {}
        visible = 0
        for key in definition.GetFieldOrder():
            field = definition.GetField(key)
            if field.IsHidden:
                continue
            if field.ParameterId == size.Id:
                fmt = field.GetFormatOptions()
                if (
                    "flow" in columns
                    or field.ColumnHeading != DRAIN_HEADING
                    or fmt.UseDefault
                    or fmt.GetUnitTypeId() != DB.UnitTypeId.LitersPerHour
                    or fmt.Accuracy > 0.001
                ):
                    raise ValueError("Check the sizing flow field and units")
                columns["flow"] = visible
            if int(field.ParameterId.Value) == int(DB.BuiltInParameter.ALL_MODEL_MARK):
                if "mark" in columns:
                    raise ValueError("Duplicate drain mark column")
                columns["mark"] = visible
            visible += 1
        if len(columns) != 2:
            raise ValueError("Need mark and flow columns")
        section = DB.SectionType.Body
        grid = view.GetTableData().GetSectionData(section)
        grid.RefreshData()
        if grid.NumberOfColumns != visible:
            raise ValueError("Drain table field count")
        for i in range(grid.FirstRowNumber, grid.LastRowNumber + 1):
            row = {
                key: view.GetCellText(section, i, grid.FirstColumnNumber + col)
                for key, col in columns.items()
            }
            if row["mark"] and row["flow"] != DRAIN_HEADING:
                data["rows"].append(row)
        data["unit"] = "L/h"
    except Exception as exc:
        data["unavailable"] = str(exc)
    return data
