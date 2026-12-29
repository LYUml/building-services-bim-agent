"""AC026 plan dimensions and cross-references use the measured service reservations."""

from dataclasses import replace
from math import dist

import pytest
from bsa.dwelling_delivery.book import _access
from bsa.dwelling_sheets import (
    LAYERS,
    Room,
    access,
    installation,
    navigation,
    schedules,
    section,
)
from bsa.readback.codec import load_json
from bsa.sheet_templates import Register
from bsa.sheet_templates.canvas import dimension_text

from bsa import plan_files, work_area, workspace
from bsa.roomair import installation as fit
from bsa.roomair.optimization import planning
from bsa.roomair.projection import audit, storeys

pytest.importorskip("reportlab")
ezdxf = pytest.importorskip("ezdxf")
pypdf = pytest.importorskip("pypdf")


@pytest.fixture
def trial():
    repo = workspace.ROOT / "examples/optimization"
    model = load_json(repo / "dwelling.json")
    brief = load_json(repo / "roomair-low-static.json")["brief"]
    _, plan = planning.plan(model, brief, 0)
    (item,) = storeys(model, brief, plan, frame="enu")
    checks = audit.check(item, item.model, brief)
    report = fit.check(item, item.model, checks, brief)
    c = checks["circuits"][0]
    room = next(s for s in item.model.spaces if s.uid == c["room"])
    r = Room(
        dict(use="BEDROOM"),
        c,
        report["units"][c["zone"]],
        room.loops_m,
        Register("M-101", level="FLOOR 1"),
        (3,),
        ("A1",),
        "M-301",
        "test-room",
        False,
        False,
    )
    return r, brief


def test_references_stay_bound_to_zones_and_cells(trial):
    r, brief = trial
    assert r.access_no == "M-A01"
    refs = {
        ("M-001", 1): 0,
        ("M-002", 1): 1,
        ("M-101", 1): 2,
        ("M-101", 3): 4,
        (r.section_no, 1): 5,
        (r.access_no, 1): 6,
    }
    summary = dict(
        metrics=dict(awake_discomfort_h=0),
        awake_room_hours=1,
        rooms=1,
        installation=dict(held_zones=[], height_failures=[], status="review"),
    )
    jumps = list(navigation.links([r], refs, summary))
    assert len(jumps) == 15
    assert {j.target for j in jumps if j.page == 6} == {1, 2, 4, 5}
    assert {j.page for j in jumps if j.target == 6} == {1, 5}
    doc, _ = schedules.compose(installation, [r], summary, brief, "test")
    labels = [v["text"] for v in doc["entities"] if v["kind"] == "text"]
    assert r.access_no in labels and "+80.5" in labels and "ACCESS" in labels
    assert not any("FDXM" in label for label in labels)
    entry = _access(r, refs)
    assert entry["model_both_hands_clear"] and entry["access_pdf_page"] == 7
    assert entry["minimum_duct_each_mm"] == 300 and not entry["hand_confirmed"]
    assert entry["centred_base_margin_mm"] == pytest.approx(80.5)
    old = replace(r, installation={})
    assert not old.access_no and _access(old, refs) == {}
    with pytest.raises(ValueError, match="openings"):
        access.compose(old)


def test_long_room_keeps_the_half_millimetre_underside_dimension(trial):
    room, _ = trial
    view = dict(room.view, room_x_m=[-2.99, 2.997], context=[])
    room = replace(room, installation=dict(room.installation, section=view))
    drawing, _ = section.compose(room)
    assert drawing["sheet"]["scale"] == 25
    dims = [d for d in drawing["entities"] if d["kind"] == "dimension"]
    assert dimension_text(dims[0]) == "5987"
    assert dimension_text(dims[-1]) == "2280.5"


def test_plotted_model_dimensions_stay_editable_and_verified(trial, monkeypatch):
    room, _ = trial
    with work_area.scratch() as area:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(area))
        for template in (access, section):
            name = "panel" if template == access else "section"
            spec, bar = template.compose(room)
            dims = [d for d in spec["entities"] if d["kind"] == "dimension"]
            if template == access:
                assert spec["sheet"]["scale"] == 10 and len(dims) == 5
                assert [dimension_text(d) for d in dims[2:]] == ["1000", "500", "440"]
                assert [d["classification"] for d in dims] == ["given"] * 2 + ["assumed"] * 3
                for d, key in zip(dims[:2], ("return_air", "supply"), strict=True):
                    assert dist(d["p1"], d["p2"]) == pytest.approx(1000 * room.checks[key]["length_m"])
            else:
                assert dimension_text(dims[-1]) == "2280.5"
            for replay in (False, True):
                plan_files.draw(area, name, spec, bar, [], replay, layers=LAYERS)
            doc = ezdxf.readfile(area / (name + ".dxf"))
            text = pypdf.PdfReader(area / (name + ".pdf")).pages[0].extract_text()
            for d, v in zip(dims, doc.modelspace().query("DIMENSION"), strict=True):
                assert v.get_measurement() == pytest.approx(dist(d["p1"], d["p2"]))
                assert [t.dxf.text for t in v.virtual_entities() if t.dxftype() == "MTEXT"] == [
                    dimension_text(d)
                ]
                assert dimension_text(d) in text
            assert "M-A01" in text and "NOT FOR CONSTRUCTION" in text
            if template == access:
                assert "DO NOT CUT FROM THIS DRAWING" in text and "MARGIN IF LOSS" in text
                dims[-1]["p2"][0] += 25
                with pytest.raises(ValueError):
                    plan_files.draw(area, name, spec, bar, [], True, layers=LAYERS)
