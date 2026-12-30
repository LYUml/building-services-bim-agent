"""Shared geometry and measured precision boundaries in heterogeneous comparisons."""

from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import pytest
from bsa.model_adapters import ADAPTERS, catalogue
from bsa.readback import result_fields, result_grid, result_mesh
from bsa.readback.codec import load_json
from bsa.readback.glazing import EPSILON
from test_result_grid import overcast, sample

from bsa import moosas_inputs, result_maps, workspace


def test_workplane_targets_come_from_projections():
    query = catalogue.formats()["formats"]
    actual = {name for name, info in query.items() if info["workplane"]}
    assert actual == set(result_maps.TARGETS) == {"exchange", "sketchup", "ifc", "blender"}
    for name in actual - {"exchange"}:
        adapter = ADAPTERS[name]
        assert adapter.net_glazing and adapter.write and adapter.extension
        assert callable(adapter.workplane.write) and callable(adapter.workplane.reopen)


def test_coincident_vertices_are_rotatable_and_holes_may_be_reordered():
    model, layer = overcast(sample())
    source = layer["cells"][0]
    source["loops_m"].extend(
        [
            [[x, y, 0.78], [x, y + 0.08, 0.78], [x + 0.09, y + 0.08, 0.78], [x + 0.09, y, 0.78]]
            for x, y in [(0.13, 0.1), (1.35, 0.6)]
        ]
    )
    source["area_m2"] -= 2 * 0.08 * 0.09
    (room,) = model.spaces
    holes = tuple(tuple((x, y, 0.0) for x, y, _ in ring) for ring in source["loops_m"][1:])
    room = replace(room, loops_m=room.loops_m + holes, area_m2=room.area_m2 - 2 * 0.08 * 0.09)
    model = replace(model, spaces=(room,))
    actual = deepcopy(layer)
    altered = actual["cells"][0]
    faces = result_mesh.facets(source)
    altered["loops_m"] = result_mesh.measured(faces[::-1])
    assert len(altered["loops_m"]) == 3 and len(faces) == 14
    assert result_grid.compare(model, layer, actual)["max_corner_error_m"] == 0
    altered["loops_m"][1:] = altered["loops_m"][:0:-1]
    assert result_grid.compare(model, layer, actual)["max_corner_error_m"] == 0
    with pytest.raises(ValueError, match="overlap|Overlapping"):
        result_mesh.measured(faces + [faces[0]])
    with pytest.raises(ValueError, match="reversed"):
        result_mesh.measured([faces[0][::-1], *faces[1:]])
    with pytest.raises(ValueError, match="coplanar"):
        faces[0][0][2] += 0.01
        result_mesh.measured(faces)


def test_numeric_fields_are_typed_and_geometry_is_read_separately():
    _, grid = overcast(sample())
    info = grid["field"]
    data = result_fields.describe(info)
    assert result_fields.field(data) == info
    cell = grid["cells"][1]
    props = result_fields.reading(cell, info)
    assert all(type(x) in (int, float, str, bool) for x in (*data.values(), *props.values()))
    assert result_fields.cell(props, info) == {k: v for k, v in cell.items() if k not in ("rgb", "loops_m")}
    for bad in [dict(props, units="h"), dict(props, colour=1), dict(props, metric="mistake")]:
        with pytest.raises(ValueError):
            result_fields.cell(bad, info)


def test_preserve_small_coordinate_deltas_without_claiming_a_second_window_moved():
    root = workspace.ROOT / "examples/model-readback"
    args = dict(data=load_json(root / "moosas-glazing.json"), frame="office-local", epw=None, blender=None)
    base = moosas_inputs.bind(root / "glazed-office.json", **args)
    moved = moosas_inputs.bind(root / "glazed-office-shift.json", **args)
    assert moosas_inputs.window_comparison(base, moved) == dict(changed_windows=["W-East"])
    for dy in (0.3 * EPSILON, 2.0 * EPSILON):
        b = SimpleNamespace(geometry=deepcopy(moved.geometry), observation=moved.observation)
        window = b.geometry["openings"]["W-West"]
        window["polygon_m"] = [[x, y + dy, z] for x, y, z in window["polygon_m"]]
        original = deepcopy(b.geometry)
        info = moosas_inputs.window_comparison(base, b)
        assert b.geometry == original
        if dy < EPSILON:
            assert info["changed_windows"] == ["W-East"]
            evidence = info["window_resolution"]
            assert evidence["corner_tolerance_m"] == EPSILON
            assert evidence["within_tolerance"]["W-West"]["max_corner_delta_m"] == pytest.approx(dy)
        else:
            assert info == dict(changed_windows=["W-East", "W-West"])
    b.geometry = deepcopy(moved.geometry)
    b.geometry["openings"]["W-West"]["face"] += 1
    assert moosas_inputs.paired(base, b) == ["W-East", "W-West"]
