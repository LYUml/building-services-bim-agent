"""Shared measurement contract, isolated from any CAD installation or engine."""

import json
from dataclasses import replace
from math import sqrt

import pytest
from bsa.model_adapters.base import Observation
from bsa.model_adapters.moosas_rdf import staging
from bsa.moosas_case import inputs
from bsa.readback import Glazing, from_document, read, to_document
from bsa.readback.codec import load_json
from bsa.readback.comparison import compare
from bsa.readback.footprints import polygon
from bsa.readback.glazing import locate
from bsa.readback.quality import inventory
from bsa.readback.room_projection import compare_spaces

from bsa import workspace

EXAMPLES = workspace.ROOT / "examples/model-readback"


@pytest.fixture
def office():
    return read(EXAMPLES / "glazed-office.json")


@pytest.fixture
def case():
    return load_json(EXAMPLES / "moosas-glazing.json")


def test_glazing_is_optional_and_preserves_the_old_contract(office):
    glass = json.loads(json.dumps(to_document(office)))
    assert from_document(glass) == office
    assert inventory(office)["net_glass_m2"] == pytest.approx(3.84)
    assert inventory(office)["design_accepted"] is False
    legacy = read(EXAMPLES / "model.json")
    assert "glazing" not in to_document(legacy) and "glazing" not in inventory(legacy)
    assert "width_m" not in compare(legacy, legacy)["precision"]


def test_glazing_contract_schema(office):
    jsonschema = pytest.importorskip("jsonschema")
    schema = load_json(workspace.ROOT / "contracts/model-readback-v1.json")
    doc = json.loads(json.dumps(to_document(office)))
    jsonschema.validate(doc, schema)
    doc["glazing"][0]["pressure_pa"] = 2
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(doc, schema)


@pytest.mark.parametrize(
    "edit",
    [
        dict(width_m=0),
        dict(width_m=True),
        dict(height_m=float("nan")),
        dict(space_uid="missing"),
        dict(uid="room-a"),
        dict(uid="W-West"),
        dict(sill_center_m=[8, 3, 0]),
        dict(sill_center_m=[8, 3, 1.8]),
        dict(sill_center_m=[8, 0.8, 1]),
        dict(sill_center_m=[8.003, 3, 1]),
        dict(sill_center_m=[8, 3]),
        dict(sill_center_m=[8, 3, float("inf")]),
        dict(open_area_fraction=0.3),
    ],
)
def test_only_finite_measured_net_rectangles(edit):
    doc = load_json(EXAMPLES / "glazed-office.json")
    doc["glazing"][0].update(edit)
    with pytest.raises(ValueError):
        from_document(doc)


def test_clearances_and_stacked_panes(office):
    east, west = office.glazing
    for delta in (0.3, 1.6, 1.6000005):
        adjacent = replace(east, uid="another", sill_center_m=(8, 3 + delta, 1.1))
        with pytest.raises(ValueError, match="overlap or touch"):
            replace(office, glazing=(east, adjacent))
    lower = replace(east, uid="low", sill_center_m=(8, 3, 0.1), height_m=0.6)
    assert len(locate(replace(office, glazing=(east, west, lower)))["room-a"]) == 3
    with pytest.raises(ValueError, match="measured room height"):
        replace(office, spaces=(replace(office.spaces[0], height_m=None),))


def test_vertical_measurement_is_independent_of_vertex_origin_and_rotation(office):
    def turn(x, y, z):
        return ((x - y) / sqrt(2) + 5, (x + y) / sqrt(2) - 7, z + 10)

    room = office.spaces[0]
    tilted = replace(room, loops_m=(tuple(turn(*p) for p in room.loops_m[0]),))
    w = office.glazing[0]
    pts = tuple(turn(*p) for p in locate(office)[room.uid][w.uid]["polygon_m"])
    for order in (pts, pts[2:] + pts[:2], tuple(reversed(pts))):
        pane = Glazing.measured(w.uid, order, [tilted])
        assert pane.width_m == pytest.approx(w.width_m)
        assert pane.height_m == pytest.approx(w.height_m)
        assert pane.sill_center_m == pytest.approx(turn(*w.sill_center_m))
        assert pane.space_uid == room.uid
    with pytest.raises(ValueError, match="unambiguous"):
        Glazing.measured(w.uid, pts, [tilted, replace(tilted, uid="other")])
    pane = Glazing.measured(w.uid, pts, [tilted, replace(tilted, uid="other")], space_uid="other")
    assert pane.space_uid == "other"


@pytest.mark.parametrize("case", ["bow_tie", "trapezoid", "off_wall", "triangle", "tilt", "horizontal"])
def test_reject_broken_native_faces(office, case):
    a, b, c, d = locate(office)["room-a"]["W-East"]["polygon_m"]
    loops = {
        "bow_tie": [a, b, d, c],
        "trapezoid": [a, b, (8, 3.7, c[2]), d],
        "off_wall": [(x - 0.002, y, z) for x, y, z in (a, b, c, d)],
        "triangle": [a, b, c],
        "tilt": [a, b, (8.02, c[1], c[2]), d],
        "horizontal": [(x, y, 2.0) for x, y, z in (a, b, c, d)],
    }
    with pytest.raises(ValueError):
        Glazing.measured("W-X", loops[case], office.spaces)


def test_glazing_loss_or_valid_translation_is_visible(office):
    a, b = office.glazing
    moved = replace(office, glazing=(b, replace(a, sill_center_m=(8, 3.125, 1.1))))
    assert compare(office, moved)["differences"][0]["field"] == "sill_center_m"

    def project(model, measured):
        return compare_spaces(
            office,
            Observation(model, {}, {"room-a": {}}),
            measure=lambda i, s, n: (polygon(s)[0], 0.0, 3.0),
            area_limit=1e-6,
            length_limit=1e-6,
            net_glazing=measured,
        )

    empty = replace(office, glazing=())
    assert project(empty, False)["omitted"]["glazing"] == 2
    assert project(empty, True)["status"] == "changed"
    assert project(moved, True)["status"] == "changed"
    assert project(office, True)["glazing"]["net_glass_m2"] == pytest.approx(3.84)
    assert compare(office, empty)["status"] == "changed"
    assert compare(office, replace(office, glazing=(b, a)))["status"] == "preserved"


def test_study_uses_physical_faces_and_does_not_change_wall_ids_with_winding(office, case, tmp_path):
    room = office.spaces[0]
    (loop,) = room.loops_m
    ref = inputs.bind(Observation(office, {}), case, external=False)
    assert ref["glazing_source"] == "model"
    assert ref["openings"] == locate(office)["room-a"]
    staging.prepare(tmp_path, office)
    for k, ring in enumerate((loop[1:] + loop[:1], tuple(reversed(loop)))):
        changed = replace(office, spaces=(replace(room, loops_m=(ring,)),))
        assert inputs.bind(Observation(changed, {}), case, external=False) == ref
        work = tmp_path / str(k)
        work.mkdir()
        staging.prepare(work, changed)
        for file in ("mapping.json", "surfaces.gbxml"):
            assert (work / file).read_bytes() == (tmp_path / file).read_bytes()
    with pytest.raises(ValueError, match="overlay"):
        staging.prepare(tmp_path, office, openings=ref["openings"])
    old = load_json(EXAMPLES / "moosas-study.json")
    with pytest.raises(ValueError, match="overlay"):
        inputs.bind(Observation(office, {}), old, external=False)
    with pytest.raises(ValueError, match="exactly"):
        inputs.bind(Observation(replace(office, glazing=()), {}), case, external=False)


@pytest.mark.parametrize("fault", ["missing", "extra", "geometry", "source", "native", "skylights", "size"])
def test_reject_partial_or_conflicting_window_inputs(office, case, fault):
    native = {}
    if fault == "missing":
        case["windows"].pop()
    elif fault == "extra":
        case["windows"].append(dict(case["windows"][0], uid="W-Extra"))
    elif fault == "geometry":
        case["windows"][0]["width_m"] = 1.6
    elif fault == "source":
        case["glazing_source"] = "guessed"
    elif fault == "native":
        native["room-a"] = {"glazing": 3}
    elif fault == "skylights":
        native["room-a"] = {"skylights": 1}
    elif fault == "size":
        office = replace(office, glazing=tuple(replace(p, width_m=0.2) for p in office.glazing))
    with pytest.raises(ValueError):
        inputs.bind(Observation(office, {}, native), case, external=False)


def test_solver_copy_requires_exact_surface_order_and_preserves_raw_export(tmp_path, monkeypatch):
    from bsa.moosas_case import products

    saved = tmp_path / "saved"
    generated = tmp_path / "products"
    saved.mkdir()
    generated.mkdir()
    names = ("upstream.idf", "annual.idf")
    monkeypatch.setattr(products, "FILES", names)
    original = "BuildingSurface:Detailed, East;\n\nBuildingSurface:Detailed, West;"
    ordered = "BuildingSurface:Detailed, West;\n\nBuildingSurface:Detailed, East;"
    for name in names:
        (saved / name).write_text(original, encoding="utf8")
        (generated / name).write_text(ordered, encoding="utf8")
    assert set(products.save(tmp_path, saved, True)) == set(names)
    with pytest.raises(ValueError, match="annual.idf"):
        products.save(tmp_path, saved, True, ordered_annual=True)
    (generated / "annual.idf").write_text(original, encoding="utf8")
    assert set(products.save(tmp_path, saved, True, ordered_annual=True)) == set(names)
