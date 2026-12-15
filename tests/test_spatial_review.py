"""Analytic fixtures for the four licensed ports and their public paths."""

from pathlib import Path
import inspect
from hashlib import sha256
import json
from zipfile import ZipFile
import pytest
import shapely as sh
from bsa.spatial_review import bimcraft, ddc, exchange, pascal, review, text2bim
from bsa.roomair import design
from bsa.field.spaces import polygon


def test_attribution():
    lib = Path(inspect.getfile(pascal)).parent
    pins = json.loads((lib / "upstream.json").read_bytes())
    for key in ("pascal", "bimcraft", "ddc", "text2bim"):
        v = pins[key]
        assert len(v["revision"]) == 40 and v["license"] == "MIT"
        assert (
            sha256((lib / (key + ".LICENSE")).read_bytes()).hexdigest()
            in v["files"].values()
        )
        assert all(len(h) == 64 for h in v["files"].values()) and v["changes"]


def test_clear_floor_and_survey_gap():
    left = sh.box(0, 0, 2.2, 3)
    right = sh.box(2, 0, 4, 3)
    shell = sh.box(0, 0, 5, 3)
    plan = pascal.coverage({"A": left, "B": right}, [], shell)
    assert [x["rule"] for x in plan["checks"]] == ["zones_overlap", "floor_unclaimed"]
    assert [x["area_m2"] for x in plan["checks"]] == pytest.approx([0.6, 3])
    assert plan["checks"][0]["equivalent_width_m"] == pytest.approx(0.2)
    claim = pascal.coverage(
        {"A": left, "B": right}, [sh.box(2, 0, 2.2, 3)], shell, [sh.box(4, 0, 5, 3)]
    )
    assert not claim["checks"]
    assert not list(pascal.strips(sh.box(0, 0, 0.14, 5), 0.1))
    assert pascal.coverage({"A": left}, [], None)["coverage_status"] == "unknown"
    assert review.find_enclosure([left, right]) is None


def test_candidates_are_not_hits():
    prism = bimcraft.Prism
    a = prism("A", "Unit", sh.Polygon([(0, 0), (2, 0), (0, 2)]), 0, 2, True)
    b = prism("B", "Wall", sh.box(1, 0, 2, 1), 1, 3, False)
    c = prism("C", "Wall", sh.box(1.2, 1, 2, 2), 1, 3, False)
    d = prism("D", "Wall", sh.box(0, 0, 2, 2), 2, 3, False)
    result = bimcraft.inspect([a, b, c, d])
    assert (
        result["candidates"] == 2
        and len(result["hits"]) == 1
        and result["hits"][0]["ids"] == ["A", "B"]
    )
    assert result["hits"][0]["volume_m3"] == pytest.approx(0.5)
    assert result == bimcraft.inspect([c, b, a, d])
    with pytest.raises(ValueError):
        bimcraft.inspect([a, b], limit=0)


def test_repeated_conditions():
    hits = [
        dict(
            key=str(i),
            disciplines=["HVAC", "Structure"][:: 1 if i % 2 else -1],
            systems=["Unit" if i else "Duct", "Column"],
        )
        for i in range(3)
    ]
    table = ddc.summarize(hits)
    assert (
        table["matrix"]["HVAC"]["Structure"]
        == table["matrix"]["Structure"]["HVAC"]
        == 3
    )
    assert table["patterns"][0]["issues"] == ["1", "2"]
    assert not ddc.summarize(hits[1:])["patterns"]


def test_issue_roundtrip_and_offline_lookup(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    path = tmp_path / "review.bcf"
    issues = [
        dict(
            key="unit " + str(i),
            at=[i, 1, 2],
            uids=["u" + str(i)],
            message="Review unit clearance",
        )
        for i in range(2)
    ]
    result = exchange.export(path, "residential", issues, {"u0": "U001", "u1": "U002"})
    assert result["descriptions"] == dict(
        total_issues=2, unique_types=1, type_counts={"Review unit clearance": 2}
    )
    receipt = tmp_path / "readback.json"
    receipt.write_text(json.dumps(dict(items={"U001": {"uid": "u0"}})))
    out = tmp_path / "linked.json"
    assert review.read_bcf(path, out, receipt=receipt)["unresolved"] == 1
    assert json.loads(out.read_bytes())["unresolved"] == ["u1"]
    with pytest.raises(FileExistsError):
        review.read_bcf(path, out)
    assert text2bim.extract_issue_descriptions(
        "Issue description: \nIssue description: Mark\nIssue description: Mark\n"
    )["type_counts"] == {"Mark": 2}


def test_viewpoints_scoped_by_topic_and_ifc(tmp_path, monkeypatch):
    import ifcopenshell
    from ifcopenshell.guid import new

    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    m = ifcopenshell.file(schema="IFC4")
    guid = new()
    m.create_entity("IfcWall", GlobalId=guid, Name="Partition")
    model = tmp_path / "source.ifc"
    m.write(str(model))
    archive = tmp_path / "review.bcf"
    with ZipFile(archive, "w") as z:
        z.writestr("A/other.bcfv", "<VisualizationInfo/>")
        z.writestr(
            "A/v.bcfv",
            f'<VisualizationInfo><Components><Selection><Component IfcGuid="{guid}"/></Selection><Visibility><Exceptions><Component IfcGuid="unrelated"/></Exceptions></Visibility></Components></VisualizationInfo>',
        )
        z.writestr(
            "A/markup.bcf",
            '<Markup><Topic Guid="a"><Title>Wall</Title></Topic><Viewpoints><Viewpoint>v.bcfv</Viewpoint></Viewpoints></Markup>',
        )
        z.writestr(
            "B/markup.bcf",
            '<Markup><Topic Guid="b"><Title>Other</Title></Topic></Markup>',
        )
    out = tmp_path / "result.json"
    result = review.read_bcf(archive, out, ifc=model)
    assert result["topics"] == 2 and result["unresolved"] == 0
    t, u = json.loads(out.read_bytes())["topics"]
    assert t["viewpoints"][0]["components"][0]["element"].endswith("IfcWall Partition")
    assert u["viewpoints"] == []
    bad = tmp_path / "bad.bcfzip"
    with ZipFile(bad, "w") as z:
        z.writestr(
            "A/markup.bcf",
            '<Markup><Topic Guid="a"/><Viewpoint>../B/view.bcfv</Viewpoint></Markup>',
        )
    with pytest.raises(ValueError):
        text2bim.inspect_bcf(bad, {})


def test_actual_layout_moves_around_column():
    base = Path(__file__).resolve().parents[1]
    b = json.loads((base / "benchmarks/roomair/brief.json").read_bytes())
    r = dict(
        id="A",
        floor="F",
        kind="ROOM",
        unit="A",
        category="area",
        usage="RESIDENTIAL",
        z=0,
        h=2.7,
        wkt=sh.box(0, 0, 6, 5).wkt,
    )
    m = dict(building="test", elements=[r])
    raw = design.plan(m, b, [])["rooms"][0]
    x, y = raw["coords"][:2]
    obstacle = dict(
        r,
        id="P",
        category="separator",
        kind="COLUMN",
        wkt=sh.box(x - 0.18, y - 0.18, x + 0.18, y + 0.18).wkt,
    )
    m["elements"].append(obstacle)
    shifted = design.plan(m, b, [])["rooms"][0]
    assert shifted["avoided_obstacles"] == ["P"]
    u, v, s, t = shifted["coords"]
    assert sh.LineString([(u, v), (s, t)]).distance(polygon(obstacle)) > 0.51
    obstacle["h"] = 1
    assert design.plan(m, b, [])["rooms"][0]["coords"] == raw["coords"]


def test_ambiguous_native_identity_and_unrelated_zip(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    z = tmp_path / "notes.zip"
    with ZipFile(z, "w") as f:
        f.writestr("notes.txt", "A note")
    with pytest.raises(ValueError, match="metadata"):
        text2bim.inspect_bcf(z, {})
    receipt = tmp_path / "ids.json"
    receipt.write_text(
        json.dumps(dict(items=dict(U1=dict(uid="same"), U2=dict(uid="same"))))
    )
    with pytest.raises(ValueError, match="Ambiguous Revit"):
        review.read_bcf(z, tmp_path / "out.json", receipt=receipt)


def test_joint_sensitivity_preserves_the_gap():
    walls = [
        sh.box(0, 0, 0.2, 4),
        sh.box(3.8, 0, 4, 4),
        sh.box(0.2, 0, 3.8, 0.2),
        sh.box(0.2001, 3.8, 3.8, 4),
    ]
    assert review.find_enclosure(walls) is None
    assert review.find_enclosure(walls, 0.0001).area == pytest.approx(3.6**2, abs=0.005)


def test_component_viewpoints_distinguish_window_clearance_and_coil_conditions():
    key = "Z012"
    messages = {}

    def add(rule, ids, xyz, message, pair, systems, **evidence):
        messages[rule] = (ids, xyz, message, evidence)

    sleeve = dict(
        host_ids=["wall"],
        band_m=[2.23, 2.49],
        window_heads=dict(minimum_m=0.03, openings=[dict(opening_guid="void")]),
    )
    state = dict(corrected=True)
    product = dict(
        indoor="A", outdoor="B", book="D", chart="C", page=12, coil_state=state
    )
    problem = (
        'Sizing "Z012 PTHP HEATING COIL" rated airflow rate per watt is out of range.'
    )
    annual = dict(
        services=dict(rooms={key: dict(sleeve=sleeve)}),
        cooling_basis=dict(rooms={key: product}),
        base=dict(warnings=[problem, problem.replace(key, "Z102")]),
        near_rating=dict(warnings=[problem.replace(key, "Z0123")]),
    )
    system = dict(service_routes={key: dict(slot=dict(anchor=[1, 2]))})
    equipment = dict(U012=dict(xyz=[3, 4, 5]))
    review.service_holds(add, key, equipment, system, annual)
    cut = messages["window_head"]
    assert cut[0] == ["C012", "L012", "G012"] and cut[1] == pytest.approx([1, 2, 2.36])
    assert "30.0 mm" in cut[2] and cut[3]["openings"][0]["opening_guid"] == "void"
    coil = messages["coil_rating"]
    assert coil[0] == ["U012", "O012"] and coil[1] == [3, 4, 5]
    assert coil[3]["warnings"] == {"base": [problem]}
    assert "bypass" in coil[2] and not coil[3]["verified_rating"]
    annual["base"]["warnings"] = []
    state.update(corrected=False)
    messages.clear()
    review.service_holds(add, key, equipment, system, annual)
    assert set(messages) == {"window_head"}


def test_coil_warning_identity_is_replayed(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    folder = tmp_path / "base"
    folder.mkdir()
    log = folder / "eplusout.err"
    warning = "** Warning ** Z012 PTHP HEATING COIL rated flow rate per watt"
    log.write_text(warning)
    row = dict(completion="completed", warnings=[warning])
    annual = dict(base=row)
    proof = dict(
        artifacts={log.name: review.sha(log)},
        completion_verified=True,
        status=row["completion"],
    )
    (folder / "completion.json").write_text(json.dumps(proof))
    review.verify_coil_logs(tmp_path, annual)
    row["warnings"] = [warning.replace("Z012", "Z003")]
    with pytest.raises(ValueError, match="diagnostics changed"):
        review.verify_coil_logs(tmp_path, annual)
    log.write_text(row["warnings"][0])
    with pytest.raises(ValueError, match="diagnostics changed"):
        review.verify_coil_logs(tmp_path, annual)
    log.unlink()
    with pytest.raises(ValueError, match="Missing EnergyPlus"):
        review.verify_coil_logs(tmp_path, annual)
