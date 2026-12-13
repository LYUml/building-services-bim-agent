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
