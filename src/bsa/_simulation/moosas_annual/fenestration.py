"""Compare tabular window rows to geometry and the solver's actual equivalent layer."""

from math import isclose, isfinite

from .geometry import surface_name


def _summary(db, name):
    fields = {}
    rows = db.execute(
        """SELECT ColumnName,Units,Value FROM TabularDataWithStrings
        WHERE ReportName='EnvelopeSummary' AND TableName='Exterior Fenestration' AND RowName=?""",
        (name,),
    )
    for key, unit, value in rows:
        if key in fields:
            raise ValueError("Duplicate fenestration table cell")
        fields[key] = (unit, value.strip())
    return fields


def window(db, name, obj, layer, location, expected):
    row = _summary(db, name)
    parent = surface_name(location["face"])
    for field, wanted in {
        "Parent Surface": parent,
        "Construction": obj["Name"],
        "Frame and Divider": "",
        "Shade Control": "No",
    }.items():
        if row.get(field) != ("", wanted):
            raise ValueError("Unexpected EnergyPlus fenestration " + field)

    def number(field, unit=""):
        if field not in row or row[field][0] != unit:
            raise ValueError("Missing or wrong unit for EnergyPlus " + field)
        v = float(row[field][1])
        if not isfinite(v):
            raise ValueError("Nonfinite EnergyPlus " + field)
        return v

    # EnvelopeSummary prints two decimals for area and three for the ratings.
    area = number("Glass Area", "m2")
    if (
        not isclose(area, location["area_m2"], abs_tol=0.005001, rel_tol=0)
        or number("Frame Area", "m2")
        or number("Divider Area", "m2")
    ):
        raise ValueError("Changed glass, frame or divider area in EnergyPlus")
    u = number("Glass U-Factor", "W/m2-K")
    solar = number("Glass SHGC")
    visible = number("Glass Visible Transmittance")
    if (
        not isclose(u, obj["Uvalue"], abs_tol=0.000501, rel_tol=0)
        or obj["Uvalue"] <= 0
        or not 0 <= solar <= 1
        or not 0 <= visible <= 1
    ):
        raise ValueError("Invalid equivalent EnergyPlus glass performance")
    if (
        not layer["Conductivity"] > 0
        or not layer["Thickness"] > 0
        or not isclose(layer["Thickness"] / layer["Conductivity"], layer["Resistance"], rel_tol=1e-9)
    ):
        raise ValueError("Invalid EnergyPlus equivalent glass layer")
    return dict(
        surface=name,
        parent=parent,
        construction=obj["Name"],
        material=layer["Name"],
        declared=expected,
        model_area_m2=location["area_m2"],
        equivalent=dict(
            u_factor_w_m2k=obj["Uvalue"],
            solar_heat_gain_coefficient=solar,
            visible_transmittance=visible,
            layer_resistance_m2k_w=layer["Resistance"],
        ),
    )
