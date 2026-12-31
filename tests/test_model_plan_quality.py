"""Trace published duct callouts back to the branch, not the drawing order."""

import csv
from math import dist

import ezdxf
import pytest
from bsa.readback.codec import dump_json, load_json

from bsa import plan_review, workspace

pytest.importorskip("shapely")
pytest.importorskip("reportlab")
pypdf = pytest.importorskip("pypdf")

ROOT = workspace.ROOT / "examples/model-readback"
MODEL = ROOT / "model.json"
OPTIONS = dict(adapter="exchange", frame="office-local", brief=ROOT / "duties.json")


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path / "plan"


def test_plan_leaders_match_duct_inlets_and_detail_tags(project):
    options = dict(OPTIONS, details=True, context=ROOT / "floor-context.json")
    plan_review.run(MODEL, project, **options)
    assert plan_review.verify(MODEL, project, **options)["replayed"]
    with (project / "duct-inlets.csv").open(encoding="utf-8-sig") as stream:
        inlets = {r["uid"]: r for r in csv.DictReader(stream)}
    plan = load_json(project / "plan.json")
    detail = load_json(project / "detail-03.json")
    pdf = pypdf.PdfReader(project / "plan.pdf").pages[0].extract_text()
    cad = ezdxf.readfile(project / "plan.dxf").modelspace()
    native = {e.get_xdata("BSA_DRAWING")[0].value: e for e in cad}
    refs = [e for e in plan["entities"] if e.get("text") in {"D01", "D02", "D03"}]
    assert [r["text"] for r in sorted(refs, key=lambda r: -r["insert"][1])] == ["D01", "D02", "D03"]
    # Both branches have the same size and level. Their IDs sort opposite to their refs.
    for uid, ref, origin, diameter in (
        ("north", "D03", (4000, 4100), 200),
        ("south", "D02", (4000, 1900), 200),
        ("trunk", "D01", (2400, 3000), 300),
    ):
        assert inlets[uid]["ref"] == ref and inlets[uid]["detail"] == "3"
        assert any(
            e["source"] == uid and e["layer"] == "M-TAG" and e.get("text") == ref
            for e in detail["entities"]
        )
        rows = [e for e in plan["entities"] if e["source"] == uid]
        assert any(e.get("text") == ref for e in rows)  # plan schedule
        callout = next(e for e in rows if e["layer"] == "M-DIM" and "SAD" in e["text"])
        expected = f"{ref}  SAD  D{diameter}"
        assert callout["text"] == native[callout["id"]].dxf.text == expected
        assert expected in pdf and any(e.get("text") == "CL Z 2.600 m" for e in rows)
        leader = next(e for e in rows if e["layer"] == "M-LEADER" and e["kind"] == "line")
        start = native[leader["id"]].dxf.start
        along = 0 if uid == "trunk" else 1
        assert start[along] == pytest.approx(origin[along])
        assert leader["end"][along] == pytest.approx(start[along])
        assert start[1 - along] - origin[1 - along] == pytest.approx(diameter / 2 + 0.22 * 40)


def test_standalone_plan_uses_only_distinct_printable_duct_marks(project):
    data = load_json(MODEL)
    for item in data["elements"]:
        if item["uid"] in ("north", "south"):
            item["mark"] = "SHARED"
    path = project.parent / "input.json"
    dump_json(path, data)
    plan_review.run(path, project, **OPTIONS)
    labels = {r["uid"]: r["text"] for r in load_json(project / "schedule.json")["labels"]}
    assert labels["trunk"].startswith("D-01  SAD  D300")
    assert labels["north"] == labels["south"] == "SAD  D200\nCL Z 2.600 m"
    next(e for e in data["elements"] if e["uid"] == "north")["mark"] = "%%d"
    path = project.parent / "escaped.json"
    dump_json(path, data)
    other = project.parent / "escaped"
    plan_review.run(path, other, **OPTIONS)
    labels = {r["uid"]: r["text"] for r in load_json(other / "schedule.json")["labels"]}
    assert labels["north"] == "SAD  D200\nCL Z 2.600 m"
    assert labels["south"].startswith("SHARED  SAD  D200")


@pytest.mark.parametrize("rotate", [False, True])
def test_run_on_outer_extent_leaves_the_dimension_chain_clear(project, rotate):
    # Remove the room and northern branch. The trunk now sets the top
    # extent, or the left one when the remaining services turn 90 degrees.
    model = load_json(MODEL)
    model["spaces"] = []
    omitted = {"split", "north", "terminal-north"}
    model["elements"] = [e for e in model["elements"] if e["uid"] not in omitted]

    def turn(point):
        x, y, z = point
        return [-y, x, z]

    for item in model["elements"]:
        if rotate:
            if "axis_m" in item:
                item["axis_m"] = [turn(p) for p in item["axis_m"]]
            if "origin_m" in item:
                item["origin_m"] = turn(item["origin_m"])
        for port in item["ports"]:
            if any(peer[0] == "split" for peer in port["peers"]):
                port.update(connected=False, peers=[])
            if rotate:
                for key in ("origin_m", "normal"):
                    port[key] = turn(port[key])
    source = project.parent / "outer.json"
    dump_json(source, model)
    options = dict(adapter="exchange", frame="office-local", details=True)
    plan_review.run(source, project, **options)
    assert plan_review.verify(source, project, **options)["replayed"]
    schedule = load_json(project / "schedule.json")
    tag = next(r for r in schedule["labels"] if r["uid"] == "trunk")
    assert "D300" in tag["text"] and "CL Z 2.600 m" in tag["text"]
    spec = load_json(project / "plan.json")
    dims = [row for row in spec["entities"] if row["kind"] == "dimension"]
    assert sorted(dist(d["p1"], d["p2"]) for d in dims) == pytest.approx([2000, 3400])
    # The callout moves to the clear side. The dimension and duct stay put.
    leader = next(e for e in spec["entities"] if e["source"] == "trunk" and e["kind"] == "line"
                  and e["layer"] == "M-LEADER")
    if rotate:
        assert leader["end"][0] > leader["start"][0]
    else:
        assert leader["end"][1] < leader["start"][1]


@pytest.mark.parametrize(
    "region, expected, issue",
    [
        ((89, 156, 111, 166), ["SAD  D200\nCL Z 2.600 m"], "duct_reference_in_schedule_only"),
        ((75, 154, 125, 161), ["D01  SAD  D200"], "duct_level_in_schedule_only"),
        ((95, 154, 105, 156), [], "no_clear_label_position"),
    ],
)
def test_cramped_labels_retain_size_and_record_every_omission(region, expected, issue):
    from bsa.model_plan.labels import Labels, _sections
    from bsa.sheet_templates.canvas import Frame, Sheet
    from shapely.geometry import LineString

    sheet = Sheet(Frame(40, 0, 0, ()), "source", None, {})
    line = LineString([(50, 150), (150, 150)])
    labels = Labels(sheet, [line.buffer(2.66)], region=region)
    run = dict(uid="r", mark=None, ref="D01", service="SAD", section_mm="D200", centreline_z_m=2.6)
    _sections(labels, [run], [("r", line, 2.5)])
    assert [r["text"] for r in labels.placed] == expected
    assert [(g["uid"], g["reason"]) for g in labels.gaps] == [("r", issue)]
