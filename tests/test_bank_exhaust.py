"""Separate ventilation shares floor authoring and undergoes its own physical audit."""

from copy import deepcopy

import pytest
import shapely as sh

from bsa import drawing_document
from bsa.field import spaces
from bsa.roomair import exhaust
from bsa.roomair._revit import covered_length
from bsa.plant import (
    bank_annotation,
    bank_exhaust,
    bank_exhaust_route,
    bank_exhaust_sheet,
    bank_field,
    bank_issue,
    bank_measurements,
    bank_response,
    bank_revision,
    bank_rooms,
    bank_space,
    banks,
    issue_audit,
    native,
)
from test_shared_air import brief, geometry
from test_exhaust import policy


def project(duty=10):
    m = geometry()
    for e in m["elements"]:
        e.setdefault("guid", e["id"])
    level = dict(id="A", rooms=m["zones"], z=3.0, h=2.7)

    def add(tag, kind, category, xy, h=2.7, z=3.0):
        m["elements"].append(
            dict(
                id=tag,
                guid=tag,
                unit="",
                floor="A",
                kind=kind,
                category=category,
                z=z,
                h=h,
                wkt=sh.box(*xy).wkt,
            )
        )

    add("donor", "corridor", "area", (3, 7, 9, 10))
    add("sink", "toilet", "area", (3, 10.2, 6, 13.2))
    add("door", "DOOR", "opening", (4, 9.98, 5, 10.22), 2.16)
    add("south", "WALL", "structure", (2.7, 7, 3, 10))
    add("north", "WALL", "structure", (3, 13.2, 6, 13.5))
    add("glass", "WINDOW", "opening", (3, 13.1, 4.6, 13.6), 1.5, 3.9)
    scope = m["ifc_scope"]
    scope["rooms"] = {
        g: dict(
            id=g,
            section_m2=a,
            number=g,
            status="excluded",
            floor="A",
            evidence={"LongName": kind},
            wall_boundaries=[dict(wall=wall, kind="PHYSICAL", boundary="EXTERNAL")],
        )
        for g, kind, a, wall in [
            ("donor", "corridor", 18, "south"),
            ("sink", "toilet", 9, "north"),
        ]
    }
    p = dict(policy(), per_compartment_lps=duty)
    scope["separate_exhaust"] = exhaust.design(spaces.parse(m)["A"], scope, {}, p)
    b = brief()
    spec = dict(
        basis="assumption",
        source="Synthetic exercise",
        control="constant_volume",
        operation="shared_schedule",
        makeup_condition="unconditioned",
        fan_offsets_m=[4, 6],
        hood_offset_m=2,
        room_offset_m=1,
        centre_m=2.4,
        access_m=0.4,
        terminal_size_m=0.3,
        grille_pa=8,
        hood_pa=8,
        transfer_pa=4,
        filter_pa=16,
        duct_mm=[80, 100, 125],
        fans=[
            dict(
                id="A",
                size_m=0.34,
                efficiency=0.4,
                curve=[[0, 110], [0.015, 78]],
                casing_lwa=55,
                hood_lwa=54,
            ),
            dict(
                id="B",
                size_m=0.4,
                efficiency=0.42,
                curve=[[0, 140], [0.04, 90]],
                casing_lwa=58,
                hood_lwa=55,
            ),
        ],
    )
    b["shared_air"]["separate_exhaust"] = dict(system=spec, policy=p)
    return m, b, level


def test_reopen_at_two_faces_and_increase_duty(tmp_path):
    systems = []
    for q in (10, 20):
        m, b, level = project(q)
        plan = banks.plan(m, b, ["x", "y"])
        aux = plan["separate_exhaust"]
        systems.append(aux)
        a = bank_issue.physical_model(m, level, plan, b)
        payload = native.payload(m, b, a, tmp_path, tmp_path)
        assert len(payload["levels"][0]["boundaries"]) == 7
        assert len(bank_space.openings(plan)) == 12
        assert len(issue_audit.intended(a["nodes"], a["ducts"])) == 12
        assert a["ducts"]["BPX001"]["system"] == "X"
        assert a["ducts"]["BPS001"]["system"] == "S"
        assert a["ducts"]["DEAPX001"]["system"] == "EA"
        assert a["ducts"]["DOAPS001"]["system"] == "OA"
        assert aux["clean_w"] == pytest.approx(plan["banks"][0]["separate_fan_w"])
        assert aux["loaded_w"] == aux["clean_w"]
        assert {s["cut"]["axis"] for s in aux["circuits"].values()} == {0, 1}
        assert aux["circuits"]["PX001"]["cut"]["centre_m"][0] > 4.6
        assert {e["duty"]["fan"] for e in aux["circuits"].values()} == {
            "A" if q == 10 else "B"
        }
        doc = bank_exhaust_sheet.sheets(plan)["M-301"](m, level, plan)
        drawing_document.validate(doc)
        assert len([e for e in doc["entities"] if e["kind"] == "dimension"]) == 2
        assert any(e.get("text") == "T001" for e in doc["entities"])
    old, new = map(bank_revision.exhaust_details, systems)
    assert all(
        new[g]["mm"] > old[g]["mm"]
        and new[g]["opening"]["opening_m"] > old[g]["opening"]["opening_m"]
        for g in old
    )
    assert new["sink"]["free_cm2"] == 2 * old["sink"]["free_cm2"]


def test_readback_recomputes_separate_fans():
    m, b, lv = project()
    air = bank_rooms.conditions(b)
    plan = banks.plan(m, b, ["x", "y"])
    a = bank_issue.physical_model(m, lv, plan, b)
    native_items = {
        k: dict(
            n,
            uid=k,
            mark=k,
            airflow=a["ducts"]["B" + k]["q"] if n["kind"] == "terminal" else None,
            category="Air Terminals"
            if n["kind"] == "terminal"
            else "Mechanical Equipment",
        )
        for k, n in a["nodes"].items()
    }
    native_items.update({k: dict(v, category="Ducts") for k, v in a["ducts"].items()})
    aux = bank_exhaust.review(plan, air, native_items)
    assert aux["clean_w"] == pytest.approx(plan["separate_exhaust"]["clean_w"])
    hashes = {k: "0" * 64 for k in ["Model", "Brief", "Revit", "Readback", "Duties"]}
    field = bank_field.measurement_plan(m, plan, dict(items=native_items), hashes)
    assert bank_field.summary(field)["transfers"] == 1
    assert bank_field.summary(field)["terminals"] == 12
    assert len([k for k in bank_measurements.targets(field) if "/door/" in k[0]]) == 2
    curves = bank_measurements.fan_limits(field, b, plan)
    log = bank_measurements.Balance(field, curves)
    row = {
        "PX001/door/drop_pa": 0,
        "PX001/door/flow_lps": 9.1,
        "PX001/flow_lps": 10.9,
        "PS001/flow_lps": 10.9,
        "FPX001/flow_lps": 17,
    }
    log.sample("time", row)
    assert "FPX001" in log.out_of_range
    for key in (
        "PX001/door/direction",
        "PS001/makeup_residual_lps",
        "PX001/transfer_residual_lps",
    ):
        assert log.results[key]["outside"] == 1
    native_items["PX001"]["airflow"] = 0
    with pytest.raises(ValueError, match="flow or sizing"):
        bank_exhaust.review(plan, air, native_items)


def test_protect_service_access_and_retry_downstream():
    m, b, lv = project()
    air = bank_rooms.conditions(b)
    choices = bank_exhaust_route.prepare(m, spaces.parse(m)["A"], air)

    def finish(aux, parts):
        if aux["circuits"]["PX001"]["fan_offset_m"] == 4:
            raise ValueError("Synthetic access conflict")
        return {"ok": True}

    res = bank_exhaust_route.arrange(
        choices, [], m["ifc_scope"]["separate_exhaust"], air, finish
    )
    assert res["ok"] and res["separate_exhaust"]["attempts"] > 1


@pytest.mark.parametrize(
    "fault",
    [
        "outside",
        "capacity",
        "window",
        "low",
        "opening",
        "rotation",
        "missing",
        "curve",
        "load",
    ],
)
def test_unsupported_cases_stop_issue(fault):
    m, b, level = project()
    air = b["shared_air"]
    cfg = air["separate_exhaust"]["system"]
    if fault == "outside":
        m["ifc_scope"]["rooms"]["donor"]["wall_boundaries"][0]["boundary"] = "INTERNAL"
    elif fault == "capacity":
        cfg["filter_pa"] = 400
    elif fault == "window":
        m["elements"][-1]["wkt"] = sh.box(3, 13.1, 6, 13.6).wkt
    elif fault == "low":
        cfg["centre_m"] = 2.16
    elif fault == "opening":
        cfg["room_offset_m"] = 0.05
    elif fault == "rotation":
        cfg["control"] = "fixed_tap"
    elif fault == "missing":
        del m["ifc_scope"]["separate_exhaust"]
    elif fault == "curve":
        cfg["fans"][1]["curve"] = [[0, 100], [0, 80]]
    elif fault == "load":
        air["filter_loading"] = dict(
            basis="brief",
            source="Synthetic",
            control="constant_volume",
            added_pa={"S": 2, "E": -1},
        )
    with pytest.raises(ValueError):
        banks.plan(m, b, ["x", "y"])


def test_shared_face_probe_and_electric_ledger():
    assert covered_length(
        [(0.1, 0.4), (0.1, 0.4), (0.15, 0.19), (0.36, 0.5)]
    ) == pytest.approx(0.4)
    assert covered_length([(0.1, 0.15), (0.2, 0.23), (0.1, 0.15)]) == pytest.approx(
        0.08
    )
    assert covered_length([]) == 0
    live = dict(
        separate_exhaust=dict(clean_w=4),
        annual=dict(
            operating_h=3000,
            separate_fans_kwh=12,
            systems={"AH": dict(electric_kwh=200)},
            hvac_kwh=212,
        ),
    )
    bank_exhaust.reconcile(live)
    bad = deepcopy(live)
    bad["annual"]["hvac_kwh"] = 224
    with pytest.raises(ValueError, match="electricity"):
        bank_exhaust.reconcile(bad)


def test_predicted_revision_preserves_exhaust_and_still_detects_real_loss(monkeypatch):
    m, b, _ = project()
    plan = banks.plan(m, b, ["x", "y"])
    watts = plan["separate_exhaust"]["clean_w"]
    annual = dict(
        operating_h=1000,
        systems={"AH": dict(electric_kwh=80)},
        hvac_kwh=80 + watts,
        separate_fans_kwh=watts,
    )
    monkeypatch.setattr(bank_revision, "details", lambda model, state: state)
    predicted = bank_response.predicted(m, plan, annual, b)
    assert predicted["openings"] == 12
    assert predicted["separate_exhaust"] == plan["separate_exhaust"]
    old = dict(
        rooms={"a": {}},
        separate_exhaust=bank_revision.exhaust_details(predicted["separate_exhaust"]),
    )
    for key in ("sink", "donor"):
        new = deepcopy(old)
        del new["separate_exhaust"][key]
        with pytest.raises(ValueError, match="Lost separate"):
            bank_revision.compare("old", old, new)


def test_reverse_flow_does_not_turn_dimension_text_upside_down_or_merge_labels():
    from bsa.plant.bank_sheet import Page

    m = geometry()
    page = Page(m, "M-301", "Exercise", 100, (0, 0))
    limits = (10, 220, 540, 528)
    blocked = bank_annotation.dimensions(
        page, [((250, 300), (170, 300)), ((450, 420), (450, 320))], limits
    )
    dims = [e for e in page.doc["entities"] if e["kind"] == "dimension"]
    assert len(dims) == 2 and all(d["p1"] < d["p2"] for d in dims)
    targets = {"FPS001": (250, 300), "OAPS001": (266, 300)}
    bank_annotation.tags(page, targets, limits, blocked)
    a, b = [e["insert"] for e in page.doc["entities"][-2:]]
    assert abs(a[1] - b[1]) > 480 or abs(a[0] - b[0]) > 2030
    with pytest.raises(ValueError, match="clear label"):
        bank_annotation.tags(page, dict(A=(20, 30)), limits, [])
    with pytest.raises(ValueError, match="axis-aligned"):
        bank_annotation.dimensions(page, [((10, 30), (20, 60))], limits)
