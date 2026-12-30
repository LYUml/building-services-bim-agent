"""Neutral support, provenance, colour and exact-vs-display round trips."""

from copy import deepcopy
from dataclasses import replace
from math import nan
from pathlib import Path

import pytest
from bsa.annual_daylight.metrics import Assessment
from bsa.daylight_analysis import grid, maps, palette
from bsa.daylight_analysis.metrics import Field
from bsa.readback import result_grid
from bsa.readback.codec import from_document, load_json, parse_json
from bsa.readback.footprints import polygon
from bsa.source_refs import file_hash

from bsa import result_maps, result_viewer, workspace

EXAMPLE = workspace.ROOT / "examples/model-readback"


def sample(*, irregular=False):
    model = from_document(load_json(EXAMPLE / "glazed-office.json"))
    (room,) = model.spaces
    if irregular:
        # Clip the NW corner and leave a small atrium entirely inside one tile.
        a, b, c, _ = room.loops_m[0]
        outer = (a, b, c, (2.0, 6.0, 0.0), (0.0, 4.0, 0.0))
        inner = ((0.3, 0.3, 0.0), (0.3, 0.6, 0.0), (0.6, 0.6, 0.0), (0.6, 0.3, 0.0))
        room = replace(room, loops_m=(outer, inner), area_m2=45.91)
        model = replace(model, spaces=(room,))
    shape, _ = polygon(room)
    geometry = dict(boundary=shape.wkt, area_m2=shape.area, height_m=room.height_m, floor_m=0.0)
    sensors = grid.cells(geometry, 0.78, 4, refined=True)
    values = tuple(200.0 * i for i in range(len(sensors)))
    context = dict(
        frame=model.frame,
        room_uid=room.uid,
        case="baseline",
        status="hold",
        profile="screen",
        readings_sha256="a" * 64,
    )
    return model, context, Field(sensors, values)


def overcast(model_data):
    model, context, field = model_data
    sky = load_json(EXAMPLE / "moosas-glazing.json")["daylight"]
    (layer,) = maps.overcast(context, field, sky)
    return model, layer


def test_licensed_moosas_colour_and_clipping():
    directory = Path(palette.__file__).parent
    info = load_json(directory / "palette.json")
    assert file_hash(directory / info["notice"]) == info["files"]["LICENSE"]
    assert [palette.colour(x, 100) for x in (-1, 0, 12.5, 25, 49, 50, 75, 100, 200)] == [
        (40, 100, 220),
        (40, 100, 220),
        (40, 132, 177),
        (40, 165, 135),
        (40, 227, 53),
        (0, 230, 50),
        (110, 155, 50),
        (220, 80, 50),
        (220, 80, 50),
    ]
    for args in [(nan, 10), (1, 0), (1, float("inf"))]:
        with pytest.raises(ValueError):
            palette.colour(*args)


def test_hole_and_clipped_cells_weighted_by_actual_area():
    model, layer = overcast(sample(irregular=True))
    rows = layer["cells"]
    assert any(len(r["loops_m"]) == 2 for r in rows)
    assert any(len(r["loops_m"][0]) != 4 for r in rows)
    check = result_grid.inspect(model, layer)
    assert check["area_m2"] == pytest.approx(45.91)
    assert check["area_weighted_mean"] == pytest.approx(sum(r["area_m2"] * r["value"] for r in rows) / 45.91)
    assert layer["field"]["clipped_cells"] > 0
    assert check["maximum"] > layer["field"]["display_maximum"]
    observed = deepcopy(layer)
    observed["cells"].reverse()
    for row in observed["cells"]:
        for ring in row["loops_m"]:
            ring.append(ring.pop(0))
    assert result_grid.compare(model, layer, observed)["max_corner_error_m"] == 0


@pytest.mark.parametrize(
    "change",
    [
        "frame",
        "gap",
        "overlap",
        "duplicate",
        "end",
        "sensor",
        "colour",
        "byte",
        "value",
        "swap",
        "reverse",
        "height",
        "approval",
        "legend",
        "scalar",
        "physical",
        "origin",
    ],
)
def test_reject_relabelled_or_displaced_readings(change):
    model, layer = overcast(sample())
    actual = deepcopy(layer)
    f, rows = actual["field"], actual["cells"]
    a, b = rows[:2]
    if change == "frame":
        f["frame"] = "site"
    if change == "gap":
        rows.pop()
    if change == "overlap":
        rows.append(dict(a, sensor="other"))
    if change == "duplicate":
        b["sensor"] = a["sensor"]
    if change == "end":
        a["loops_m"][0][0][2] += 0.01
    if change == "sensor":
        a["point_m"] = b["point_m"]
    if change == "colour":
        a["rgb"] = [255, 255, 255]
    if change == "byte":
        a["rgb"][0] = True
    if change == "value":
        a["value"] += 0.00001
    if change == "swap":
        a["sensor"], b["sensor"] = b["sensor"], a["sensor"]
    if change == "reverse":
        a["loops_m"][0].reverse()
    if change == "height":
        f["z_m"] = 3.5
    if change == "approval":
        f["design_accepted"] = True
    if change == "legend":
        f["legend"][-1]["value"] += 1
    if change == "scalar":
        a["readings"]["illuminance_lux"] = False
    if change == "physical":
        a["area_m2"] *= 1.02
    if change == "origin":
        f["readings_sha256"] = "f" * 64
    with pytest.raises(ValueError):
        result_grid.compare(model, layer, actual)


def test_annual_preserves_fraction_and_hours_separately():
    model, context, field = sample()
    points = tuple(
        dict(da=0.55, direct_exceedance_hours=622, exceeds_duration=True, meets_da=True)
        for _ in field.sensors
    )
    result = Assessment(field.sensors, points, dict(occupied_hours=3650), {})
    options = load_json(EXAMPLE / "daylight-year.json")
    da, direct = maps.annual(context, result, options)
    for export, unit, value, maximum in [(da, "%", 55, 100), (direct, "h", 622, 500)]:
        assert export["field"]["units"] == unit and export["field"]["display_maximum"] == maximum
        assert result_grid.inspect(model, export)["area_weighted_mean"] == pytest.approx(value)
        assert export["cells"][0]["readings"] == points[0]
    assert direct["field"]["clipped_cells"] == len(points)
    assert direct["cells"][0]["rgb"] == [220, 80, 50]


def test_portable_receipt_no_host(tmp_path):
    model, layer = overcast(sample())
    layer["field"]["basis"] = "</script><script>alert(1)</script>"
    files = {}
    info, record = result_maps.publish(tmp_path, model, layer, ("exchange",), files, False)
    assert not info["native"] and info["file"] == "maps/baseline/daylight-factor.json"
    html = result_viewer.render([(model, record)]).decode()
    assert "<script>alert" not in html and 'src="http' not in html
    (page,) = parse_json(html.split('id="records">')[1].split("</script>")[0])
    assert page["field"] == layer["field"] and page["cells"][0]["references"] == {}
    assert page["cells"][0]["colour"] == "#2864dc"
    assert result_maps.publish(tmp_path, model, layer, ("exchange",), {}, True)[0] == info
    path = tmp_path / info["file"]
    path.write_text("{}")
    with pytest.raises(ValueError):
        result_maps.publish(tmp_path, model, layer, ("exchange",), {}, True)


def test_optional_targets_and_no_assumed_footprints():
    assert result_maps.targets(None) == ()
    assert result_maps.targets(["sketchup", "exchange"]) == ("exchange", "sketchup")
    for invalid in [[], ["../other"], ["exchange", "exchange"], "sketchup", [True]]:
        with pytest.raises(ValueError):
            result_maps.targets(invalid)
    model, context, _ = sample()
    with pytest.raises(ValueError, match="measured"):
        result_maps.room(replace(model, glazing=()))
    with pytest.raises(ValueError, match="clipped"):
        overcast((model, context, Field((grid.Sensor("N", (1.0, 1.0, 0.78)),), (10.0,))))
