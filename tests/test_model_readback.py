"""Public exchange, native evidence projection and source-independent supply checks."""

import json
from dataclasses import replace

import pytest
from bsa.model_adapters import read_model, revit
from bsa.observed_air import review
from bsa.readback import Element, Model, Port, from_document, read, to_document
from bsa.readback.codec import load_json
from bsa.readback.comparison import compare
from bsa.readback.topology import Index, joint
from bsa.source_refs import file_hash

from bsa import model_exchange, workspace

EXAMPLE = workspace.ROOT / "examples/model-readback"
SOURCE = EXAMPLE / "model.json"
BRIEF = EXAMPLE / "duties.json"
FRAME = "office-local"


@pytest.fixture
def sample():
    return load_json(SOURCE), load_json(BRIEF)


def by_uid(data, uid):
    return next(e for e in data["elements"] if e["uid"] == uid)


def verdict(sample):
    data, brief = sample
    return review(from_document(data), brief)


def save(path, content):
    path.write_text(json.dumps(content), encoding="utf8")


def test_both_public_contracts():
    jsonschema = pytest.importorskip("jsonschema")
    for name, source in (("model", SOURCE), ("air", BRIEF)):
        schema = load_json(workspace.ROOT / f"contracts/{name}-readback-v1.json")
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.validate(load_json(source), schema)
        if name == "model":
            jsonschema.validate(json.loads(json.dumps(to_document(read(source)))), schema)


def test_exchange_is_sorted_and_replays(sample):
    data, brief = sample
    model = read_model("exchange", SOURCE, frame=FRAME).model
    data["elements"].reverse()
    for e in data["elements"]:
        e["ports"].reverse()
    other = from_document(data)
    assert to_document(other) == to_document(model)
    assert review(other, brief) == review(model, brief)
    report = verdict(sample)
    assert report["status"] == "pass" and not report["design_accepted"]
    findings = report["branches"][0]["findings"]
    assert sum(x["check"] == "joint" for x in findings) == 6
    assert sum(x["check"] == "physical_path" for x in findings) == 2


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d.update(units=dict(length="mm", flow="L/s")),
        lambda d: d.update(run="some-command"),
        lambda d: d["elements"].append(d["elements"][0]),
        lambda d: d["spaces"][0].update(uid="unit"),
        lambda d: d["elements"][0]["ports"][0].update(size_m=[1, 2]),
        lambda d: d["elements"][0]["ports"][0].update(connected=1),
        lambda d: d["elements"][0]["ports"][0].update(flow_l_s=float("nan")),
        lambda d: d["elements"][0]["ports"][0].update(origin_m=[0, True, 0]),
        lambda d: d["elements"][0]["ports"][0].update(width_axis=[1, 0, 0]),
        lambda d: d["elements"][0]["ports"][0].update(peers=[["a", "b"], ["a", "b"]]),
    ],
)
def test_reject_ambiguous_records(sample, edit):
    edit(sample[0])
    with pytest.raises(ValueError):
        from_document(sample[0])


def test_reader_boundary_and_duplicate_json(tmp_path):
    with pytest.raises(ValueError, match="frame"):
        read_model("exchange", SOURCE, frame="different")
    with pytest.raises(ValueError, match="Revit capture"):
        read_model("revit", SOURCE, frame=FRAME)
    f = tmp_path / "model.json"
    f.write_text('{"uid":"a","uid":"b"}')
    with pytest.raises(ValueError, match="Duplicate"):
        load_json(f)


def test_redistribution_and_missing_values(sample):
    data, _ = sample
    for part, value in (("north", 45), ("south", 55)):
        e = by_uid(data, "terminal-" + part)
        e["flow_l_s"] = e["ports"][0]["flow_l_s"] = value
    result = verdict(sample)
    assert result["status"] == "fail"
    checks = result["branches"][0]["findings"]
    assert [x["check"] for x in checks if x["status"] == "fail"] == ["terminal_duty"] * 2
    assert any(x["check"] == "terminal_sum" and x["status"] == "pass" for x in checks)
    for part in ("north", "south"):
        e = by_uid(data, "terminal-" + part)
        e.pop("flow_l_s")
        p = e["ports"][0]
        p["assigned_l_s"] = p.pop("flow_l_s")
    assert verdict(sample)["status"] == "pending"


@pytest.mark.parametrize(
    ("change", "status"),
    [
        (dict(connected=False, peers=[]), "fail"),
        (dict(peers=[["absent", "missing"]]), "fail"),
        (dict(direction="in"), "fail"),
        (dict(normal=None), "pending"),
        (dict(connected=None), "pending"),
        (dict(direction="both"), "pending"),
        (dict(size_m=[0.15]), "fail"),
        (dict(origin_m=[1.002, 3, 2.6]), "fail"),
        (dict(invalid_reference=True), "fail"),
        (dict(service="return_air"), "fail"),
    ],
)
def test_ports_must_be_real_and_compatible(sample, change, status):
    by_uid(sample[0], "unit")["ports"][0].update(change)
    assert verdict(sample)["status"] == status


def test_no_connection_by_proximity(sample):
    data, _ = sample
    for obj in ("unit", "trunk"):
        by_uid(data, obj)["ports"][0].update(connected=False, peers=[])
    assert len(list(Index(from_document(data)).pairs())) == 5
    assert verdict(sample)["status"] == "fail"


def test_equipment_needs_declared_passage(sample):
    data, brief = sample
    by_uid(data, "trunk")["role"] = "equipment"
    assert verdict(sample)["status"] == "pending"
    brief["passages"].append(dict(mark="D-01", inlet="in", outlet="out"))
    assert verdict(sample)["status"] == "pass"
    brief["passages"][0]["inlet"] = "out"
    with pytest.raises(ValueError, match="distinct"):
        verdict(sample)


def test_criteria_are_independent(sample):
    data, brief = sample
    brief["branches"][0]["terminal_duties_l_s"].pop("SA-01")
    assert verdict(sample)["status"] == "fail"
    brief["branches"].append(brief["branches"][0])
    with pytest.raises(ValueError, match="Duplicate"):
        verdict(sample)


def check(a, b, side=False):
    owner = Element(
        uid="a", role="duct", ports=(a, Port(id="0"), Port(id="1")), axis_m=((0, 0, 0), (3, 0, 0))
    )
    fitting = Element(uid="b", role="fitting", fitting="tap" if side else "elbow", ports=(b,))
    return joint(
        Index(Model(frame=FRAME, elements=(owner, fitting))),
        ("b", b.id),
        ("a", a.id),
        joint_tolerance_m=0.0001,
        size_tolerance_m=0.00001,
    )


def test_rectangular_faces_rotate_and_taps_default_to_pending():
    a = Port(
        id="s",
        origin_m=(1, 0, 0),
        normal=(1, 0, 0),
        width_axis=(0, 1, 0),
        shape="rectangular",
        size_m=(0.3556, 0.2794),
    )
    b = replace(a, normal=(-1, 0, 0), width_axis=(0, 0, 1), size_m=a.size_m[::-1])
    assert not check(a, b)["failures"]
    assert "different_section" in check(a, replace(b, size_m=a.size_m))["failures"]
    tap = Port(id="t", origin_m=(1, 0.1778, 0), normal=(0, -1, 0), shape="round", size_m=(0.1524,))
    good = check(a, tap, True)
    assert good["kind"] == "side_tap" and good["gap_m"] == 0 and not good["failures"] and not good["pending"]
    assert "missing_trunk_frame" in check(replace(a, width_axis=None), tap, True)["pending"]
    assert "displaced_tap" in check(a, replace(tap, origin_m=(1, 0.179, 0)), True)["failures"]


def test_diff_cannot_hide_topology_or_swap_identity(sample):
    data, _ = sample
    reference = from_document(data)
    p = by_uid(data, "unit")["ports"][0]
    p.update(origin_m=[1.000001, 3, 2.6], peers=[["trunk", "other"]])
    checked = compare(reference, from_document(data), precision={"origin_m": 0.0001})
    assert [row["field"] for row in checked["differences"]] == ["peers"]
    assert checked["maximum_errors"]["origin_m"] > 0
    assert checked["status"] == "changed"


def test_revit_design_projection_retains_out_of_scope_peer():
    p = dict(
        id=0,
        xyz_mm=[400, 0, 2200],
        axis=[0, 0, 1],
        shape="Round",
        size_mm=[200],
        direction="In",
        system_type="SupplyAir",
        connected=True,
        peers=[[77, 12]],
        flow_l_s=55,
    )
    e = dict(id=1, uid="u", category="OST_DuctTerminal", ports=[p], mark="SA-01", flow_l_s=55)
    model = revit.project(
        dict(schema="bsa.air-design-observation/1", elements=[e], architecture=dict(rooms=[])), frame=FRAME
    )
    port = model.elements[0].ports[0]
    assert (port.origin_m, port.size_m, port.flow_l_s) == ((0.4, 0, 2.2), (0.2,), 55)
    assert Index(model).unresolved == {("u", "0"): "outside_observation"}


def test_standalone_revit_receipt_and_units(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    p = dict(
        id=1,
        shape="Round",
        diameter_mm=225,
        physically_connected=False,
        references=[],
        classification="SupplyAir",
        direction="In",
        flow_m3h=162,
        assigned_flow_m3h=180,
    )
    e = dict(id=8, unique_id="x", role="DuctTerminal", connectors=[p], flow_m3h=162)
    native = tmp_path / "submitted.rvt"
    native.write_bytes(b"synthetic receipt test")
    saved = tmp_path / "services.json"
    save(saved, dict(schema="reopened-services/1", elements=[e], revit_build="test"))
    save(
        tmp_path / "reopen.json",
        dict(
            schema="bsa.hvac-reopen/1",
            model=dict(
                revit_exit_code=0,
                capture_sha256=file_hash(saved),
                sha256=file_hash(native),
                revit_build="test",
                elements=1,
                ports=1,
            ),
        ),
    )
    item = read_model("revit", tmp_path, frame=FRAME).model.elements[0]
    assert item.flow_l_s == item.ports[0].flow_l_s == 45
    assert item.ports[0].assigned_l_s == 50
    native.write_bytes(b"changed")
    with pytest.raises(ValueError, match="receipt"):
        read_model("revit", tmp_path, frame=FRAME)


@pytest.mark.parametrize(
    "artifact",
    [
        "quality.json",
        "observation.json",
        "model.json",
        "comparison.json",
        "reopened.json",
        "reopened-quality.json",
        "report.json",
    ],
)
def test_convert_verify_and_detect_each_changed_artifact(tmp_path, monkeypatch, artifact):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root = tmp_path / "output"
    args = dict(adapter="exchange", target="exchange", frame=FRAME, brief=BRIEF)
    report = model_exchange.run(SOURCE, root, **args)
    assert report["conversion"]["status"] == "preserved" and report["conversion"]["air"] == "pass"
    assert model_exchange.verify(SOURCE, root, **args)["replayed"]
    with pytest.raises(ValueError, match="fresh"):
        model_exchange.run(SOURCE, root, **args)
    path = root / artifact
    data = load_json(path)
    data["design_accepted"] = True
    save(path, data)
    with pytest.raises(ValueError):
        model_exchange.verify(SOURCE, root, **args)
