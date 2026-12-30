"""Describe the refined workplane once for all native map writers."""

from shapely import from_wkt
from shapely.geometry.polygon import orient

from ..readback import result_grid
from .palette import colour


def _cell(p, value, maximum, readings):
    if p.area_m2 is None or p.footprint is None:
        raise ValueError("Daylight maps require clipped sensor support areas")
    shape = orient(from_wkt(p.footprint), sign=1)
    loops = [
        [[x, y, p.xyz[2]] for x, y in list(loop.coords)[:-1]] for loop in (shape.exterior, *shape.interiors)
    ]
    return dict(
        sensor=p.key,
        point_m=list(p.xyz),
        area_m2=p.area_m2,
        loops_m=loops,
        value=value,
        rgb=list(colour(value, maximum)),
        readings=readings,
    )


def _grid(context, sensors, values, *, metric, title, units, maximum, parameters):
    legend = []
    for i in range(11):
        v = maximum * i / 10
        legend.append(dict(value=v, rgb=list(colour(v, maximum))))
    field = dict(
        schema=result_grid.SCHEMA,
        **context,
        grid="refined",
        z_m=sensors[0].xyz[2],
        metric=metric,
        title=title,
        units=units,
        parameters=parameters,
        display_maximum=maximum,
        legend=legend,
        design_accepted=False,
    )
    cells = [_cell(p, value, maximum, raw) for p, (value, raw) in zip(sensors, values, strict=True)]
    field["clipped_cells"] = sum(row["value"] > maximum for row in cells)
    return dict(field=field, cells=cells)


def overcast(context, field, sky):
    reference = sky["diffuse_horizontal_lux"]
    values = ((100 * lux / reference, dict(illuminance_lux=lux)) for lux in field.lux)
    yield _grid(
        context,
        field.sensors,
        values,
        metric="daylight-factor",
        title="Daylight factor",
        units="%",
        maximum=15,
        parameters=sky,
    )


def annual(context, field, settings):
    thresholds = settings["thresholds"]
    hours = field.summary["occupied_hours"]
    basis = dict(thresholds=thresholds, occupied_hours=hours)
    yield _grid(
        context,
        field.sensors,
        ((100 * p["da"], p) for p in field.points),
        metric="daylight-autonomy",
        title=f"Daylight autonomy at {thresholds['da_threshold_lux']:g} lx",
        units="%",
        maximum=100,
        parameters=basis,
    )
    # Place the study's duration criterion at midscale when the schedule permits.
    maximum = min(hours, 2 * thresholds["ase_hours"]) or hours
    yield _grid(
        context,
        field.sensors,
        ((p["direct_exceedance_hours"], p) for p in field.points),
        metric="direct-hours",
        title=f"Direct light above {thresholds['ase_threshold_lux']:g} lx",
        units="h",
        maximum=maximum,
        parameters=basis,
    )
