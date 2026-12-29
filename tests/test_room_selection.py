"""Room selection is a geometry projection. Keep source checks and full evidence."""

import json
import shutil
from copy import deepcopy

import pytest
from bsa.readback import room_selection
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash

from bsa import model_conversion, readback, workspace

DEMO = workspace.ROOT / "examples/model-readback"
OPTIONS = dict(
    targets=["exchange", "dxf"], frame="office-local", brief=DEMO / "duties.json", rooms=["room-b"]
)


@pytest.fixture
def pair(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    original = load_json(DEMO / "glazed-office.json")
    original["elements"] = load_json(DEMO / "model.json")["elements"]
    extra = deepcopy(original["spaces"][0])
    extra.update(uid="room-b", number="102")
    for point in extra["loops_m"][0]:
        point[0] += 10
        point[2] += 3
    original["spaces"].append(extra)
    for pane in deepcopy(original["glazing"]):
        pane["sill_center_m"][0] += 10
        pane["sill_center_m"][2] += 3
        pane.update(uid=pane["uid"] + "-B", space_uid="room-b")
        original["glazing"].append(pane)
    original["architecture"] = [
        dict(
            uid="column",
            kind="column",
            source_uid="c-1",
            height_m=3,
            loops_m=[[[19, 0, 0], [20, 0, 0], [20, 1, 0], [19, 1, 0]]],
        )
    ]
    src = tmp_path / "wings.json"
    src.write_text(json.dumps(original))
    return src


def test_room_set_tracks_full_source_and_coordinates(pair, tmp_path):
    dst = tmp_path / "out"
    full = file_hash(pair)
    result = model_conversion.run(pair, dst, **OPTIONS)
    assert full == file_hash(pair) and result["complete"] and not result["design_accepted"]
    assert result["air"] == "not_requested" and result["counts"]["ports"] == 0
    summary = result["room_selection"]
    assert summary["room_uids"] == ["room-b"]
    assert summary["source"]["air"] == "pass" and summary["source"]["counts"]["spaces"] == 2
    assert summary["omissions"] == dict(spaces=1, glazing=2, architecture=1, elements=7, ports=12)
    report = load_json(dst / summary["index"])
    assert report["selection_sha256"] == file_hash(dst / "rooms.json")
    assert report["source_observation_sha256"] == file_hash(dst / "observation.json")
    assert report["omitted"]["architecture"] == ["column"]
    assert report["omitted"]["spaces"] == ["room-a"]
    assert sorted(report["omitted"]["glazing"]) == ["W-East", "W-West"]
    assert report["glazing_hosts"] == {"W-East-B": "room-b", "W-West-B": "room-b"}
    assert report["net_glass_m2"] == pytest.approx(3.84)
    src = load_json(dst / "observation.json")
    assert len(src["elements"]) == 7 and len(src["glazing"]) == 4
    assert load_json(dst / "quality.json")["air"]["status"] == "pass"
    for name in [summary["file"], "dxf/reopened.json", "exchange/reopened.json"]:
        selected = load_json(dst / name)
        assert not selected["elements"] and not selected.get("architecture")
        assert selected["frame"] == "office-local"
        assert selected["spaces"] == [s for s in src["spaces"] if s["uid"] == "room-b"]
        panes = [p for p in src["glazing"] if p["space_uid"] == "room-b"]
        for actual, expected in zip(selected["glazing"], panes, strict=True):
            assert actual["height_m"] == pytest.approx(expected["height_m"], abs=1e-12, rel=0)
            assert actual == dict(expected, height_m=actual["height_m"])
    moved = shutil.copytree(dst, tmp_path / "moved")
    assert model_conversion.verify(pair, moved, **OPTIONS)["replayed"]


@pytest.mark.parametrize(
    "rooms",
    [
        [],
        ["room-a", "room-a"],
        ["room-b", "unknown"],
        ["Synthetic office"],
        ["102"],
        "room-b",
        [None],
        ["  "],
    ],
)
def test_requires_exact_distinct_ids(pair, tmp_path, rooms):
    dst = tmp_path / "invalid"
    with pytest.raises(ValueError, match="room UID"):
        model_conversion.run(pair, dst, **(OPTIONS | dict(rooms=rooms)))
    assert not dst.exists()


@pytest.mark.parametrize(
    "name", ["observation.json", "quality.json", "rooms.json", "room-selection.json", "exchange/model.json"]
)
def test_edited_evidence_fails_replay(pair, tmp_path, name):
    dst = tmp_path / "out"
    opts = OPTIONS | dict(targets=["exchange"])
    model_conversion.run(pair, dst, **opts)
    (dst / name).write_text("{}")
    with pytest.raises(ValueError):
        model_conversion.verify(pair, dst, **opts)


def test_absent_services_remain_a_failed_source_check(pair, tmp_path):
    opts = OPTIONS | dict(rooms=["room-a"], targets=["exchange"])
    result = model_conversion.run(DEMO / "glazed-office.json", tmp_path / "absent", **opts)
    assert result["complete"] and result["air"] == "not_requested"
    assert result["room_selection"]["source"]["air"] == "fail"
    assert not result["design_accepted"]


def test_missing_data_and_requested_order(pair):
    doc = load_json(pair)
    doc["glazing"] = []
    doc["spaces"][0].update(height_m=None, loops_m=[])
    model = readback.from_document(doc)
    selection, record = room_selection.project(model, ["room-b", "room-a"])
    assert [s.uid for s in selection.spaces] == record["room_uids"] == ["room-a", "room-b"]
    assert record["missing_heights"] == record["missing_boundaries"] == ["room-a"]
    assert not selection.spaces[0].loops_m and selection.spaces[0].height_m is None


def test_different_selection_or_changed_excluded_room_fails_replay(pair, tmp_path):
    dst = tmp_path / "set"
    opts = OPTIONS | dict(targets=["exchange"])
    model_conversion.run(pair, dst, **opts)
    with pytest.raises(ValueError):
        model_conversion.verify(pair, dst, **(opts | dict(rooms=["room-a"])))
    with pytest.raises(ValueError):
        model_conversion.verify(pair, dst, **(opts | dict(rooms=None)))
    data = load_json(pair)
    data["spaces"][0]["name"] = "Excluded room edited"
    pair.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="observation"):
        model_conversion.verify(pair, dst, **opts)


def test_existing_source_gaps_follow_the_projection(pair, tmp_path, monkeypatch):
    from bsa.model_adapters import Observation

    from bsa import exchange_session

    reader = exchange_session.read_model

    def missing_native_panes(name, path, **kwargs):
        original = reader(name, path, **kwargs)
        if path != pair:
            return original
        return Observation(
            original.model,
            dict(original.evidence, quantity_conflicts=1),
            native={"room-b": dict(skylights=2, glazing=3)},
        )

    monkeypatch.setattr(exchange_session, "read_model", missing_native_panes)
    out = tmp_path / "limits"
    result = model_conversion.run(pair, out, **(OPTIONS | dict(targets=["exchange"])))
    warnings = load_json(out / "room-selection.json")["limitations"]
    assert all(
        any(s in item for item in warnings) for s in ["quantities conflict", "skylights", "without matched"]
    )
    assert set(warnings) <= set(result["limitations"])


@pytest.mark.parametrize("suffix", ["json", "skp"])
def test_downloadable_pair_and_reopened_ifc(suffix, tmp_path, monkeypatch):
    import os

    from bsa.model_adapters import read_model
    from bsa.moosas_case import inputs

    if suffix == "skp" and os.getenv("BSA_TEST_SKETCHUP") != "1":
        pytest.skip("Signed SketchUp API required")
    pytest.importorskip("ifcopenshell")
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    source = DEMO / f"office-pair.{suffix}"
    case = load_json(DEMO / "office-pair-study.json")
    out = tmp_path / "office"
    options = dict(rooms=[case["space_uid"]], frame=case["frame"], targets=["ifc", "exchange"])
    result = model_conversion.run(source, out, **options)
    assert result["complete"] and result["room_selection"]["omissions"]["glazing"] == 2
    assert result["counts"]["net_glass_m2"] == pytest.approx(3.84)
    assert model_conversion.verify(source, out, **options)["replayed"]
    assert load_json(out / "observation.json") == load_json(DEMO / "office-pair.json")
    reopened = read_model("ifc", out / "ifc/model.ifc", frame=case["frame"])
    shape = inputs.bind(reopened, case, external=False)
    assert shape["floor_m"] == 3 and shape["volume_m3"] == pytest.approx(144)
    assert shape["openings"]["W-East_74_75"]["face"] == 4
    assert shape["openings"]["W-West_74_75"]["face"] == 2
