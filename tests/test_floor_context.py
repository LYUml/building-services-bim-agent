"""Verify that the independent underlay fits the same rooms after model exchange."""

import json
from dataclasses import replace

import pytest
from bsa.model_adapters import read_model
from bsa.model_adapters.revit_floor import project as from_revit
from bsa.readback.codec import dump_json, load_json
from bsa.readback.floor_context import FloorContext
from bsa.readback.floor_review import check
from bsa.source_refs import file_hash

from bsa import model_conversion, model_exchange, plan_review, workspace

pytest.importorskip("shapely")

DEMO = workspace.ROOT / "examples/model-readback"
MODEL = DEMO / "model.json"
CONTEXT = DEMO / "floor-context.json"
FRAME = "office-local"
OPTIONS = dict(frame=FRAME, brief=DEMO / "duties.json", context=CONTEXT)


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path


def _office():
    return read_model("exchange", MODEL, frame=FRAME).model


def _floor():
    return FloorContext.read(load_json(CONTEXT))


def test_schema_and_revit_normalization():
    schema = pytest.importorskip("jsonschema")
    schema.Draft202012Validator(load_json(workspace.ROOT / "contracts/floor-context-v1.json")).validate(
        load_json(CONTEXT)
    )
    survey = dict(
        link_id=3,
        openings=[dict(category="OST_Doors", uid="d", xyz_mm=[1300, 0, 0], width_mm=900, axis=[1, 0, 0])],
        ceilings=[
            dict(
                id=4,
                uid="face-host",
                loops_mm=[[[0, 0, 2600], [8000, 0, 2600], [8000, 6000, 2600], [0, 6000, 2600]]],
            )
        ],
    )
    data = dict(
        architecture=survey,
        elements=[dict(uid="terminal-north", category="OST_DuctTerminal", host_face=[3, 4])],
    )
    floor = from_revit(data, _office(), dict(observed_sha256=file_hash(MODEL)))
    assert floor.openings[0].width_m == 0.9
    assert floor.terminal_hosts == {"terminal-north": "face-host"}
    result = check(_office(), floor)
    assert result["alignment"] == dict(aligned=2)
    assert {t["reason"] for t in result["terminals"]} == {"recorded_host", "geometry_only"}


@pytest.mark.parametrize(
    "edit", ["unit", "tilt", "uid", "extra", "empty", "source", "host", "width", "schema", "coord"]
)
def test_invalid_opening_or_host_data(edit):
    document = load_json(CONTEXT)
    door = document["openings"][0]
    if edit == "unit":
        door["axis"] = [2, 0, 0]
    elif edit == "tilt":
        door["axis"] = [0, 0, 1]
    elif edit == "uid":
        document["openings"].append(door)
    elif edit == "extra":
        document["path"] = "host/path"
    elif edit == "empty":
        document["rooms"] = []
    elif edit == "source":
        document["source_sha256"] = "missing"
    elif edit == "host":
        document["terminal_hosts"] = {"terminal-north": "missing"}
    elif edit == "width":
        door["width_m"] = False
    elif edit == "coord":
        door["origin_m"] = [0, float("nan"), 0]
    else:
        document["schema"] = "other"
    with pytest.raises(ValueError):
        FloorContext.read(document)


@pytest.mark.parametrize("edit", ["room", "offset", "floor", "number", "void", "terminal", "frame"])
def test_refuse_a_different_floor(edit):
    document = load_json(CONTEXT)
    room = document["rooms"][0]
    if edit == "room":
        room["uid"] = "elsewhere"
    elif edit == "offset":
        for p in room["loops_m"][0]:
            p[0] += 0.01
    elif edit == "floor":
        for p in room["loops_m"][0]:
            p[2] += 3
    elif edit == "number":
        room["number"] = "202"
    elif edit == "void":
        room["loops_m"].append([[1, 1, 0], [2, 1, 0], [2, 2, 0], [1, 2, 0]])
    elif edit == "terminal":
        document["terminal_hosts"] = {"missing": "ceiling-a"}
    else:
        document["frame"] = "site-2"
    with pytest.raises(ValueError, match="Floor context"):
        check(_office(), FloorContext.read(document))


def test_unverified_height_ambiguous_face_and_shaft():
    context = _floor()
    office = _office()
    elements = tuple(
        replace(e, origin_m=(4, 1, 2.58)) if e.uid == "terminal-south" else e for e in office.elements
    )
    result = check(replace(office, elements=elements), context)
    assert result["alignment"] == {"aligned": 1, "conflict": 1}
    assert "different_elevation" in {r["reason"] for r in result["terminals"]}
    face = context.soffits[0]
    hole = ((3.5, 0.5, 2.6), (4.5, 0.5, 2.6), (4.5, 1.5, 2.6), (3.5, 1.5, 2.6))
    perforated = replace(face, loops_m=face.loops_m + (hole,))
    result = check(office, replace(context, soffits=(perforated,)))
    assert result["alignment"] == dict(aligned=1, pending=1)
    additional = replace(face, uid="B", host_uid="other")
    result = check(office, replace(context, soffits=(additional, face)))
    assert {r["reason"] for r in result["terminals"]} == {"ambiguous_coverage"}
    result = check(
        office,
        replace(context, soffits=(perforated, additional), terminal_hosts={"terminal-south": face.host_uid}),
    )
    assert result["alignment"] == dict(conflict=1, pending=1)
    assert {r["reason"] for r in result["terminals"]} == {"different_recorded_host", "ambiguous_coverage"}


def test_reopen_underlay_and_fail_on_source_change(project):
    root = project / "models"
    args = dict(targets=["dxf", "exchange", "gbxml"], **OPTIONS)
    result = model_conversion.run(MODEL, root, **args)
    assert result["complete"] and result["floor"]["alignment"] == {"aligned": 2}
    assert model_conversion.verify(MODEL, root, **args)["replayed"]
    for name in args["targets"]:
        data = load_json(root / name / "comparison.json")["floor_reference"]
        assert data["matched_rooms"] == 1 and not data["embedded_in_target"]
        if name == "gbxml":
            assert "same_terminal_alignment" not in data
        else:
            assert data["same_terminal_alignment"]
    path = root / "floor-context.json"
    data = load_json(path)
    data["openings"][0]["width_m"] += 0.1
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="floor-context"):
        model_conversion.verify(MODEL, root, **args)


def test_reuse_context_for_cad_plan_and_flag_missing_ceiling(project):
    e = pytest.importorskip("ezdxf")
    pytest.importorskip("reportlab")
    pytest.importorskip("pypdf")
    ctx = load_json(CONTEXT)
    for p in ctx["soffits"][0]["loops_m"][0]:
        if p[1] == 6:
            p[1] = 4
    path = project / "context.json"
    dump_json(path, ctx)
    folder = project / "input"
    model_exchange.run(MODEL, folder, adapter="exchange", frame=FRAME, target="dxf", context=path)
    source = folder / "model.dxf"
    sheet = project / "plan"
    opts = dict(
        adapter="dxf", sheet=DEMO / "sheet.json", **(OPTIONS | dict(context=folder / "floor-context.json"))
    )
    result = plan_review.run(source, sheet, **opts)
    assert result["air"] == "pass"
    assert result["floor"]["alignment"] == dict(aligned=1, pending=1)
    assert plan_review.verify(source, sheet, **opts)["replayed"]
    schedule = load_json(sheet / "schedule.json")
    assert [r["ref"] for r in schedule["issues"] if r["reason"] == "no_covering_soffit"] == ["T02"]
    doc = e.readfile(sheet / "plan.dxf")
    layout = doc.modelspace()
    assert len(layout.query('LINE[layer=="A-DOOR"]')) == 6
    assert len(layout.query('LINE[layer=="A-GLAZ"]')) == 8
    strings = [item.dxf.text for item in layout.query("TEXT")]
    assert "CHECK CEILING AT  T02" in strings and "CL Z 2.600 m" in strings
    assert schedule["floor"]["context_sha256"] == file_hash(sheet / "inspection/floor-context.json")
    assert all(r["drawn"] for r in schedule["floor"]["openings"])
    with pytest.raises(ValueError):
        plan_review.verify(source, sheet, **(opts | dict(context=CONTEXT)))
