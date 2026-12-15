"""Round-duct authoring. Physical host observations are recorded separately."""

import copy
import itertools
import json
import math
from pathlib import Path

import pytest
import shapely as sh

from bsa.coordination_tools import catalogue
from bsa.mcp_worker import OPERATIONS
from bsa.plant import (
    air_tables,
    native,
    routed_air as net,
    routed_context as site,
    routed_issue as issue,
    routed_sheets,
)
from bsa.field.routes import section


@pytest.fixture
def design():
    def node(kind, x, y, q=None):
        n = dict(
            xyz=[x, y, 2.65], size=[0.4] * 3, kind=kind, floor="Floor", selection=kind
        )
        if q is not None:
            n.update(duty_m3h=q, loss_pa=4, room="101", label=[x + 0.3, y + 0.6, 2.65])
        return n

    def d(a, b):
        return dict(a=a, b=b, k=0.5)

    def tree(system, **ducts):
        return dict(
            system=system, unit="Unit", ducts=ducts, fixed_pa=8, available_pa=60
        )

    return dict(
        schema="bsa.routed-air/1",
        ifc_sha256="1" * 64,
        source="test assumptions",
        nodes=dict(
            Unit=node("AHU", 1, 4),
            Tap=node("joint", 5, 4),
            Red=node("terminal", 5, 6, 110),
            Blue=node("terminal", 9, 4, 125),
            AirBack=node("terminal", 1, 1, 235),
        ),
        circuits=dict(
            Primary=tree(
                "S", Short=d("Tap", "Red"), Main=d("Unit", "Tap"), Far=d("Tap", "Blue")
            ),
            Return=tree("E", Inlet=d("AirBack", "Unit")),
        ),
        limits=dict(
            sizes_mm=[125, 160, 200, 250, 315],
            max_velocity_ms=6,
            max_pa_m=6,
            rho=1.20,
            roughness_mm=0.09,
            kinematic_viscosity=1.51e-5,
        ),
        rooms={"101": dict(guid="A", use="Office")},
        clearance=dict(
            free_m=2.1, clearance_m=0.02, opening_margin_m=0.035, opening_head_m=0.05
        ),
    )


def survey():
    area = dict(
        id="area",
        floor="Floor",
        category="area",
        kind="UNASSIGNED",
        guid="A",
        z=0,
        h=3.2,
        wkt=sh.box(0, 0, 10, 8).wkt,
    )
    return dict(elements=[area], rooms={"A": {}}, pending=[])


def test_metric_and_internal_levels_print_the_same_millimetre():
    a = 5.4375
    assert (
        routed_sheets.elevation(math.nextafter(a, 0))
        == routed_sheets.elevation(a)
        == "+5.438"
    )
    assert routed_sheets.elevation(a - 0.0001) == "+5.437"


def test_registered():
    assert "bsa.plant.routed_issue.run" in OPERATIONS
    assert any(
        row["mcp"] == "bsa_author_air_network"
        and row["cli"] == "bsa coordination author-air-network"
        for row in catalogue()
    )


def test_arbitrary_marks_reach_both_native_views(design, monkeypatch):
    monkeypatch.setattr(issue.ifc_survey, "survey", lambda model, sha: survey())
    source = copy.deepcopy(design)
    plan = issue.build(None, design, design["ifc_sha256"])
    assert source == design
    assert plan["unit_m3h"] == {"Unit": {"S": 235, "E": 235}}
    assert plan["pressure"]["Return"]["final"]["paths"] == {"AirBack": ["Inlet"]}
    assert plan["pressure"]["Primary"]["final"]["paths"]["Red"] == ["Main", "Short"]
    assert plan["ducts"]["Main"]["m"] == pytest.approx(3.6)
    job = native.payload({}, {}, plan, Path("local"), Path("templates"))
    assert job["nodes"]["Red"]["branch"] == "Short"
    assert job["nodes"]["AirBack"]["branch"] == "Inlet"
    assert "branch" not in design["nodes"]["Red"]
    for name, doc in routed_sheets.drawings(
        plan, {"items": {**plan["nodes"], **plan["ducts"]}}
    ):
        assert name in ("M-101", "M-601")
        assert doc["units"] == "mm"
        texts = [r["text"] for r in doc["entities"] if r["kind"] == "text"]
        assert {"Red", "Blue", "AirBack", "Short", "Inlet"} <= set(texts)
        if name == "M-101":
            assert any(e["kind"] == "dimension" for e in doc["entities"])


def test_revise_from_terminal_demands(design):
    before = net.compile_network(design)
    design["nodes"]["Red"]["duty_m3h"] += 60
    design["nodes"]["AirBack"]["duty_m3h"] += 60
    design["nodes"]["Red"]["xyz"][1] += 0.25
    after = net.compile_network(design)
    assert after["ducts"]["Far"] == before["ducts"]["Far"]
    for key in ["Main", "Short", "Inlet"]:
        assert after["ducts"][key]["q"] == before["ducts"][key]["q"] + 60
    assert after["ducts"]["Short"]["m"] == pytest.approx(
        before["ducts"]["Short"]["m"] + 0.25
    )
    assert after["ducts"]["Main"]["mm"] > before["ducts"]["Main"]["mm"]


def test_surface_compared_to_all_feasible_sizes(design):
    design["circuits"]["Primary"]["available_pa"] = 23
    plan = net.compile_network(design)
    summary = plan["pressure"]["Primary"]
    assert (
        summary["initial"]["required_pa"] > 23 and summary["final"]["required_pa"] <= 23
    )
    group = ["Main", "Short", "Far"]

    def cost(mm):
        return sum(d * plan["ducts"][k]["m"] for k, d in zip(group, mm))

    offers = []
    for mm in itertools.product(design["limits"]["sizes_mm"], repeat=3):
        drops = []
        for key, diam in zip(group, mm):
            d = plan["ducts"][key]
            v, dyn, grad, _ = section(d["q"], diam, False, design["limits"])
            if v > 6 or grad > 6:
                break
            drops.append(d["m"] * grad + 0.5 * dyn)
        if len(drops) == 3 and 12 + drops[0] + max(drops[1:]) <= 23:
            offers.append(cost(mm))
    assert cost([plan["ducts"][k]["mm"] for k in group]) == pytest.approx(min(offers))


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("zero", "terminal flow"),
        ("duty", "Unbalanced"),
        ("reverse", "reversed duct"),
        ("wrong", "misses"),
        ("overlap", "Overlapping equipment"),
        ("pressure", "No remaining bore"),
        ("collar", "No permitted diameter"),
        ("alias", "Repeated mark"),
        ("unknown", "Expected fields"),
        ("angle", "normal"),
        ("missing", "circuit"),
        ("inf", "coordinates"),
        ("nan", "loss coefficient"),
    ],
)
def test_reject_before_revit(design, fault, reason):
    s = design["circuits"]["Primary"]
    if fault == "zero":
        design["nodes"]["Red"]["duty_m3h"] = 0
    if fault == "duty":
        design["nodes"]["Blue"]["duty_m3h"] += 1
    if fault == "reverse":
        s["ducts"]["Main"].update(a="Tap", b="Unit")
    if fault == "wrong":
        s["ducts"]["Main"].update(start=[1.25, 4, 2.65], end=[4.8, 4, 2.65])
    if fault == "overlap":
        design["nodes"]["Red"]["xyz"][1] = 4.1
    if fault == "pressure":
        s["available_pa"] = 11
    if fault == "collar":
        s["ducts"]["Main"]["sizes_mm"] = [400]
    if fault == "alias":
        s["ducts"]["unit"] = s["ducts"].pop("Main")
    if fault == "unknown":
        s["ducts"]["Short"]["q"] = 12
    if fault == "angle":
        design["nodes"]["Tap"]["angle"] = math.pi / 9
    if fault == "missing":
        design["nodes"]["Ghost"] = dict(design["nodes"]["Tap"])
    if fault == "inf":
        design["nodes"]["Blue"]["xyz"][0] = float("inf")
    if fault == "nan":
        s["ducts"]["Main"]["k"] = float("nan")
    with pytest.raises(ValueError, match=reason):
        net.compile_network(design)


def test_named_label_cannot_override_ambiguous_branch(design):
    plan = net.compile_network(design)
    plan["ducts"]["BRed"] = plan["ducts"]["Short"]
    with pytest.raises(ValueError, match="ambiguous"):
        air_tables.terminal_branches(plan)


def test_room_limits_and_exclusions(design):
    plan = net.compile_network(design)
    plan["nodes"]["Blue"]["xyz"][0] = 10.1
    with pytest.raises(ValueError, match="outside"):
        site.context(plan, survey(), design)
    data = survey()
    data["elements"].append(
        dict(
            id="col",
            floor="Floor",
            category="separator",
            kind="COLUMN",
            guid="C",
            z=0,
            h=3,
            wkt=sh.box(2.9, 3.94, 3.1, 4.2).wkt,
        )
    )
    with pytest.raises(ValueError, match="Obstruction Main"):
        site.context(net.compile_network(design), data, design)


def test_second_crossing_independent_readback_key(design):
    data = survey()
    for i in (2, 3):
        data["elements"].append(
            dict(
                id=str(i),
                floor="Floor",
                category="separator",
                kind="WALL",
                guid=str(i),
                z=0,
                h=3.2,
                wkt=sh.box(i, 2, i + 0.2, 6).wkt,
            )
        )
    plan = site.context(net.compile_network(design), data, design)
    assert [v["probe"] for v in plan["levels"][0]["air_openings"]] == [
        "Main@2",
        "Main@3",
    ]


def test_stale_ifc_leaves_hold(tmp_path, monkeypatch, design):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    model, src, out = tmp_path / "in.ifc", tmp_path / "d.json", tmp_path / "result"
    model.write_bytes(b"other")
    src.write_text(json.dumps(design))
    with pytest.raises(ValueError, match="digest"):
        issue.run(model, src, out, revit=None, runner=None, autocad=None)
    assert json.loads((out / "hold.json").read_bytes())["stage"] == "design"
    assert not (out / "routed-issue.json").exists()
