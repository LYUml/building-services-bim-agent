"""Drawing references must survive disconnection, partial data and a full detail table."""

import csv
import json

import ezdxf
import pytest
from bsa.model_plan.detail_index import assign
from bsa.readback import from_document
from bsa.readback.codec import dump_json, load_json

from bsa import plan_review, workspace

pytest.importorskip("shapely")
pytest.importorskip("reportlab")
pypdf = pytest.importorskip("pypdf")

SOURCE = workspace.ROOT / "examples/model-readback"
MODEL = SOURCE / "model.json"
ARGS = dict(
    adapter="exchange",
    frame="office-local",
    details=True,
    sheet=SOURCE / "sheet.json",
    brief=SOURCE / "duties.json",
)


@pytest.fixture
def plan(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path / "plan"


def test_drawing_number_printed_tags_positions_and_full_chain(plan):
    kwargs = dict(ARGS, context=SOURCE / "floor-context.json")
    report = plan_review.run(MODEL, plan, **kwargs)
    assert plan_review.verify(MODEL, plan, **kwargs)["replayed"]
    book = report["sheet_set"]
    assert len(book["details"]) == 1 and book["pages"] == 3
    view = book["details"][0]
    assert view["sheet"] == 3 and view["tagged"] == 3 and not view["unplaced"]
    assert view["pdf"]["scale_denominator"] == 25
    assert view["pdf"]["reference_measured_mm"] == pytest.approx(40, abs=0.001)
    profile = load_json(plan / "detail-03-index.json")
    assert len(profile["dimensions"]) == 1
    spacing = profile["dimensions"][0]
    assert spacing["from_refs"] == ["T01"] and spacing["to_refs"] == ["T02"] and spacing["distance_m"] == 4
    assert profile["tagged"] == ["D01", "D02", "D03"]
    cad = ezdxf.readfile(plan / "detail-03.dxf")
    msp = cad.modelspace()
    ids = {e.get_xdata("BSA_DRAWING")[0].value: e for e in msp}
    assert ids[spacing["entity"]].get_measurement() == pytest.approx(4000)
    # The enlarged plan is in project coordinates, independent of page scale.
    line = next(e for e in msp.query("LINE") if e.dxf.layer == "M-AXIS" and abs(e.dxf.start.x - 1000) < 0.01)
    assert tuple(line.dxf.start)[:2] == pytest.approx((1000, 3000))
    assert tuple(line.dxf.end)[:2] == pytest.approx((3800, 3000))
    assert {e.dxf.text for e in msp.query("TEXT") if e.dxf.layer == "M-TAG"} == set(profile["tagged"])
    with (plan / "duct-inlets.csv").open(encoding="utf-8-sig") as stream:
        assert {r["detail"] for r in csv.DictReader(stream)} == {"3"}
    pdf = pypdf.PdfReader(plan / "drawings.pdf")
    assert len(pdf.pages) == 3
    for i, page in enumerate(pdf.pages, 1):
        assert f"{i} OF 3" in page.extract_text()
    assert "SHT." in pdf.pages[1].extract_text()
    assert "DUCT LAYOUT DETAIL" in pdf.pages[2].extract_text()
    assert "KEY PLAN" in pdf.pages[2].extract_text()
    with pytest.raises(ValueError):
        plan_review.verify(MODEL, plan, **dict(kwargs, details=False, schedules=True))
    profile["dimensions"][0]["distance_m"] = 5
    (plan / "detail-03-index.json").write_text(json.dumps(profile))
    with pytest.raises(ValueError, match="detail-03-index"):
        plan_review.verify(MODEL, plan, **kwargs)


def test_proximity_does_not_restore_a_broken_connection(plan):
    data = load_json(MODEL)
    for row in data["elements"]:
        for port in row["ports"]:
            if (row["uid"], port["id"]) in {("split", "south"), ("south", "in")}:
                port.update(connected=False, peers=[])
    path = plan.parent / "broken.json"
    dump_json(path, data)
    report = plan_review.run(path, plan, **ARGS)
    assert report["air"] == "fail" and report["inlet_sections"]["withheld"] == {"connection": 1}
    schedule = load_json(plan / "schedule.json")
    assert [d["refs"] for d in schedule["details"]] == [["D01", "D03"], ["D02"]]
    assert sum(d["tagged"] for d in report["sheet_set"]["details"]) == 3


def _chain(n):
    rows = []
    for i in range(n):
        ports = []
        for j, side in enumerate(("in", "out")):
            neighbour = i + 2 * j - 1
            linked = 0 <= neighbour < n
            ports.append(
                dict(
                    id=side,
                    origin_m=[i + j, 0, 2],
                    service="supply_air",
                    direction=side,
                    shape="round",
                    size_m=[0.1],
                    flow_l_s=12,
                    normal=[2 * j - 1, 0, 0],
                    connected=linked,
                    peers=[[str(neighbour), "in" if j else "out"]] if linked else [],
                )
            )
        rows.append(
            dict(uid=str(i), role="flex_duct", axis_m=[[i, 0, 2], [i + 1, 0, 2]], length_m=1, ports=ports)
        )
    return dict(
        schema="bsa.model-readback/1",
        frame="office-local",
        units=dict(length="m", flow="L/s"),
        elements=rows,
        spaces=[],
    )


def test_complete_eight_rows_on_each_side_of_centre_tick(plan):
    doc = _chain(16)
    path = plan.parent / "full.json"
    dump_json(path, doc)
    report = plan_review.run(path, plan, **dict(ARGS, brief=None))
    # Densify along the same line so one full page is selected.
    for item in doc["elements"]:
        item["length_m"] = 0.5
        for point in [*item["axis_m"], *(p["origin_m"] for p in item["ports"])]:
            point[0] *= 0.5
    dense = plan.parent / "dense.json"
    dump_json(dense, doc)
    assert len(report["sheet_set"]["details"]) == 2
    full = plan_review.run(dense, plan.parent / "full", **dict(ARGS, brief=None))
    assert len(full["sheet_set"]["details"]) == 1
    assert full["sheet_set"]["details"][0]["tagged"] == 16


def test_deterministic_partition_no_overlap_and_no_missing_axes():
    model = from_document(_chain(73))
    table = dict(inlets=[dict(uid=str(i), grid=None, ref=f"D{i + 1:02d}") for i in range(73)])
    views = assign(model, table, 4)
    assert all(len(v["ducts"]) <= 16 and v["scale"] <= 50 for v in views)
    assert sorted(int(uid) for v in views for uid in v["ducts"]) == list(range(73))
    table["inlets"].reverse()
    assert assign(model, table, 4) == views
