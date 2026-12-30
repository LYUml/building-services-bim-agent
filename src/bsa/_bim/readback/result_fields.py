"""Visible scalar properties shared by result adapters. No embedded cell meshes."""

from .model import number


def describe(field):
    """A flat set of typed properties for a field, including its display key."""
    values = {k: v for k, v in field.items() if k not in ("parameters", "legend")}
    for key, value in field["parameters"].items():
        if isinstance(value, dict):
            for name, item in value.items():
                values["parameter." + key + "." + name] = item
        else:
            values["parameter." + key] = value
    for i, patch in enumerate(field["legend"]):
        values[f"tick.{i:02}.value"] = patch["value"]
        values[f"tick.{i:02}.rgb"] = bytes(patch["rgb"]).hex()
    return values


def field(values):
    data = dict(values)
    legend = []
    for i in range(11):
        value = number(data.pop(f"tick.{i:02}.value"))
        rgb = data.pop(f"tick.{i:02}.rgb")
        if not isinstance(rgb, str) or len(rgb) != 6:
            raise ValueError("Expected a six-digit workplane colour")
        legend.append(dict(value=value, rgb=list(bytes.fromhex(rgb))))
    parameters = {}
    for name in list(data):
        if not name.startswith("parameter."):
            continue
        key, _, subkey = name[len("parameter.") :].partition(".")
        if subkey:
            parameters.setdefault(key, {})[subkey] = data.pop(name)
        else:
            parameters[key] = data.pop(name)
    return dict(**data, parameters=parameters, legend=legend)


def reading(row, info):
    x, y, z = row["point_m"]
    return dict(
        sensor=row["sensor"],
        metric=info["metric"],
        units=info["units"],
        value=row["value"],
        x_m=x,
        y_m=y,
        z_m=z,
        area_m2=row["area_m2"],
        **{"reading." + k: v for k, v in row["readings"].items()},
    )


def cell(properties, info):
    values = dict(properties)
    if values.pop("units") != info["units"] or values.pop("metric") != info["metric"]:
        raise ValueError("Inconsistent unit or metric on workplane sensor")
    readings = {k[8:]: values.pop(k) for k in list(values) if k.startswith("reading.")}
    point = [number(values.pop(d + "_m")) for d in ("x", "y", "z")]
    if set(values) != {"sensor", "value", "area_m2"}:
        raise ValueError("Unexpected fields on workplane sensor")
    return dict(**values, point_m=point, readings=readings)
