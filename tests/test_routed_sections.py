"""Compare the plotted slope, pipe limits and opening with the two end points."""

from copy import deepcopy
from pathlib import Path
import math

import pytest

from bsa import drawing_document
from bsa.plant import routed_sections as section, routed_sheets
from test_room_layout import compile_rooms
from test_routed_condensate import sample


@pytest.fixture
def issue(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_routed_sections as qa

    data, spec = sample(37)
    src, p, _ = compile_rooms(data, spec)
    r = dict(items=p["nodes"], services=dict(items=p["services"]["pipes"]))
    groups = dict(section.drawings(p, r, routed_sheets.cover(p)))
    assert groups.keys() == {"M-301"}
    doc = groups["M-301"]
    drawing_document.validate(doc)
    cad, _ = drawing_document.author(doc)
    cuts = {}
    units = []
    for q, level in enumerate(p["levels"]):
        for c in level["air_openings"]:
            if c.get("pipe") != "C":
                continue
            cuts[c["probe"]] = dict(c, plan=f"M-{101 + q}")
            pipe = p["services"]["pipes"][c["duct"]]
            a = pipe["a"]
            units.extend(
                [
                    dict(
                        mark=c["duct"],
                        axis_m=[pipe["start"], pipe["end"]],
                        od_mm=pipe["od_mm"],
                        length_m=math.dist(pipe["start"], pipe["end"]),
                    ),
                    dict(mark=a, origin_m=p["nodes"][a]["xyz"]),
                ]
            )
    native = dict(
        elements=units,
        enclosures=[
            dict(
                kind="Room",
                number=p["room_numbers"]["101"],
                level_m=p["levels"][0]["z"],
            )
        ],
    )

    def review():
        return qa.verify({"M-301": cad}, src, native, cuts, p["room_numbers"])

    assert len(review()) == 1
    return cad, review, doc, p, r


@pytest.mark.parametrize(
    "fault",
    [
        "drop",
        "label",
        "dimension",
        "override",
        "wall",
        "jacket",
        "diameter",
        "receiver",
        "axis",
    ],
)
def test_changed_section_cannot_pass(issue, fault, tmp_path):
    cad, review, doc, _, _ = issue
    path = tmp_path / "detail.dxf"
    cad.saveas(path)
    section.check(path)
    layers = {"A-WALL", "H-UNIT", "H-PIPE-AXIS", "H-PIPE-C", "H-INSUL"}
    assert routed_sheets.check_marks(doc, path, layers=layers) > 0
    ms = cad.modelspace()
    if fault in ("drop", "axis"):
        line = ms.query('LINE[layer=="H-PIPE-AXIS"]').first
        line.dxf.end = line.dxf.end.replace(y=line.dxf.end.y + 5)
        if fault == "axis":
            line.dxf.start = line.dxf.start.replace(y=line.dxf.start.y + 5)
    elif fault == "label":
        label = next(t for t in ms.query("TEXT") if t.dxf.text == "Fall")
        next(
            t
            for t in ms.query("TEXT")
            if t.dxf.insert.y == label.dxf.insert.y
            and t.dxf.insert.x > label.dxf.insert.x
        ).dxf.text = "0.0 mm"
    elif fault in ("dimension", "override"):
        dim = ms.query("DIMENSION").first
        if fault == "dimension":
            dim.dxf.defpoint3 = dim.dxf.defpoint3.replace(x=dim.dxf.defpoint3.x + 1)
        else:
            dim.dxf.text = "Auto"
    else:
        layer = {
            "jacket": "H-INSUL",
            "wall": "A-WALL",
            "receiver": "H-UNIT",
            "diameter": "H-PIPE-C",
        }[fault]
        next(e for e in ms if e.dxf.layer == layer).translate(1, 0, 0)
    with pytest.raises(ValueError):
        review()
    cad.saveas(path)
    if fault in ("dimension", "override", "drop", "axis"):
        with pytest.raises(ValueError):
            section.check(path)
    if fault in ("jacket", "wall", "receiver", "diameter"):
        with pytest.raises(ValueError):
            routed_sheets.check_marks(doc, path, layers=layers)


def test_flat_drain_or_misplaced_wall_fails_before_issue(issue):
    _, _, _, plan, live = issue
    bad = deepcopy(live)
    (pipe,) = [q for q in bad["services"]["items"].values() if q["service"] == "C"]
    pipe["end"][2] = pipe["start"][2]
    with pytest.raises(ValueError, match="fall"):
        list(section.rows(plan, bad))
    for item in plan["levels"][0]["air_openings"]:
        if item.get("pipe") == "C":
            item["centre_m"][2] += 0.03
    with pytest.raises(ValueError, match="centre"):
        list(section.rows(plan, live))
