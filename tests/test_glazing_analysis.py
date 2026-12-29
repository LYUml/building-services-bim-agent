"""Independent checks on timestamps, energy boundaries, points and path geometry."""

from copy import deepcopy

import pytest
from bsa.annual_series import calendar_hours
from bsa.moosas_case import periods, review
from bsa.readback.glazing_schedule import measure

from bsa import readback, workspace


def _year(engine=True):
    native = [dict(hour_ending=str(i), **{k: "1.5" for k in periods.INPUTS}) for i in range(1, 8761)]
    ideal = []
    counts = {i: 0 for i in range(1, 13)}
    for m, d, h in calendar_hours(2006):
        counts[m] += 1
        ideal.append(dict(year=2006, month=m, day=d, hour_ending=h, **{k: "2.75" for k in periods.IDEAL}))
    monthly = [dict(month=str(m), **{k: str(n * 1.5) for k in periods.INPUTS}) for m, n in counts.items()]
    thermal = dict(hours=8760, annual={k: 8760 * 1.5 for k in periods.INPUTS})
    ep = dict(
        hours=8760,
        calendar_year=2006,
        completion_verified=True,
        ideal_loads_thermal_kwh={k.removesuffix("_kwh"): 8760 * 2.75 for k in periods.IDEAL},
    )
    return dict(
        thermal=thermal,
        engine=ep if engine else None,
        hourly=native,
        months=monthly,
        ideal=ideal if engine else None,
    )


@pytest.mark.parametrize("engine", [True, False])
def test_separate_energy_columns(engine):
    series = periods.rollup(**_year(engine))
    assert len(series["monthly"]) == 12 and series["monthly"][1]["hours"] == 672
    assert series["totals"]["heating_input_kwh"] == 13140
    if engine:
        assert series["totals"]["total_heating_kwh"] == 24090
    else:
        assert not set(series["totals"]).intersection(periods.IDEAL)


@pytest.mark.parametrize(
    ("path", "name", "value"),
    [
        ("hourly", "hour_ending", "3"),
        ("ideal", "hour_ending", "3"),
        ("ideal", "year", "2007"),
        ("hourly", "lighting_kwh", "nan"),
        ("months", "month", "12"),
        ("months", "cooling_input_kwh", "199"),
        ("ideal", "total_heating_kwh", "-0.3"),
        ("ideal", "total_cooling_kwh", "43"),
    ],
)
def test_displaced_and_invalid_results(path, name, value):
    data = _year()
    data[path][1][name] = value
    with pytest.raises(ValueError):
        periods.rollup(**data)


@pytest.fixture
def room():
    return measure(readback.read(workspace.ROOT / "examples/model-readback/glazed-office.json"))["rooms"][0]


def test_sensor_positions_are_measured_in_the_original_frame(room):
    grid = [
        dict(x_m=1, y_m=2, z_m=0.78, illuminance_lux=80),
        dict(x_m=4, y_m=3, z_m=0.78, illuminance_lux=120),
    ]
    stats = dict(
        workplane_above_floor_m=0.78,
        point_count=2,
        minimum_lux=80,
        mean_lux=100,
        maximum_lux=120,
        daylight_factor_percent=1,
    )
    sky = dict(diffuse_horizontal_lux=10000)
    assert [p["sensor"] for p in review.sensors(room, grid, stats, sky)] == ["S01", "S02"]
    for change in (dict(x_m=8), dict(z_m=0.7), dict(x_m=4, y_m=3), dict(illuminance_lux=120)):
        with pytest.raises(ValueError):
            review.sensors(room, [dict(grid[0], **change), grid[1]], stats, sky)


def test_actual_pane_is_matched_by_id_and_corners(room):
    op, controls, paths = {}, [], {}
    for wall in room["walls"]:
        (pane,) = wall["panes"]
        uid = pane["uid"]
        op[uid] = dict(face=wall["face"], polygon_m=deepcopy(pane["polygon_m"]), area_m2=pane["area_m2"])
        controls.append(dict(uid=uid, pressure_pa=0, open_area_fraction=0.1))
        paths[uid] = dict(
            applied_pa=0, differential_pa=0, opening=dict(area_m2=0.192), inflow_m3_h=0, outflow_m3_h=0
        )
    data = dict(geometry=dict(openings=op), scenario=dict(windows=controls[::-1]))
    air = dict(paths=paths, inflow_m3_h=0, outflow_m3_h=0, converged=True)
    assert review.paths(room, data, air)[0]["uid"] == "W-East"
    op["W-East"]["polygon_m"][0][1] += 0.125
    with pytest.raises(ValueError, match="corners"):
        review.paths(room, data, air)
