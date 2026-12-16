"""Independent failure cases for shared donor and sanitary branch design."""

from types import SimpleNamespace

import pytest
import shapely as sh

from bsa.plant import bank_annotation, bank_exhaust, bank_exhaust_route
from bsa.split_system import outdoor_air, sanitary, sanitary_sheets, sanitary_route
from pathlib import Path
import json


def config():
    p = dict(
        source="Test duty and proposal only.",
        basis="assumption",
        labels=["WC west", "WC east"],
        makeup_uses=["OFFICE"],
        through_labels=["Hall"],
        protected_guids=[],
        per_fixture_lps=8,
        per_compartment_lps=10,
        transfer_pa=5,
        transfer_ms=1.1,
        free_fraction=0.4,
        opening_m=0.2,
        centre_heights_m=[0.4, 2.36],
        edge_margin_m=0.1,
        minimum_direct_lps=5,
        minimum_throw_m=1,
    )
    return dict(
        split=dict(sanitary_exhaust=p, balanced_ventilation=True),
        kinds={"OFFICE": {}},
        ifc=dict(scope=dict(storey="Test")),
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("basis", "measured"),
        ("free_fraction", 1.1),
        ("centre_heights_m", [0.11]),
        ("transfer_pa", float("nan")),
        ("through_labels", ["WC EAST"]),
        ("makeup_uses", ["Hall"]),
        ("labels", []),
        ("protected_guids", ["D", "D"]),
    ],
)
def test_fail_closed_on_ambiguous_authority(field, value):
    b = config()
    b["split"]["sanitary_exhaust"][field] = value
    with pytest.raises(ValueError):
        sanitary.validate(b)


def test_duty_and_cumulative_debits():
    p = sanitary.validate(config())
    small = sanitary.flow([], p)
    large = sanitary.flow(["a", "b"], p)
    assert small["transfer_lps"] == 10 and small["quantity_basis"] == "one_compartment"
    assert large["extract_lps"] == 16 and large["velocity_ms"] == pytest.approx(1)
    with pytest.raises(ValueError, match="free area"):
        sanitary.flow(["a", "b", "c"], p)
    donors = {
        k: dict(guid=k, key=k, use="OFFICE", section_m2=area, available_lps=flow)
        for k, area, flow in (("a", 45, 22), ("b", 30, 16))
    }
    options = dict(A=dict(a=small, b=small), B=dict(a=large, b=large))
    chosen, debits, attempts = sanitary.distribute(options, donors, p)
    assert chosen["B"]["donor"] == "a" and debits == dict(a=16, b=10) and attempts > 2
    donors["b"]["available_lps"] = 14
    with pytest.raises(ValueError, match="assignment"):
        sanitary.distribute(options, donors, p)


def test_partitions_require_affirmative_survey_and_full_membership():
    wall = SimpleNamespace(GlobalId="w")
    for obj in (
        dict(),
        dict(LoadBearing=True),
        dict(IsExternal=True),
        dict(FireRating="1h"),
        dict(SmokeStop=True),
        dict(AcousticRating="45"),
    ):
        prop = {"LoadBearing": False, "IsExternal": False, **obj}
        api = SimpleNamespace(get_pset=lambda *_: prop)
        assert sanitary.interior(wall, {"w"}, set(), api) == (not obj)
        assert not sanitary.interior(wall, {"w"}, {"w"}, api)
        assert not sanitary.interior(wall, set(), set(), api)


def test_transfer_cannot_pass_a_door_or_use_an_unrelated_room():
    def part(name, x, y, u, v, height=2.6):
        return dict(
            id=name, guid=name, category="other", p=sh.box(x, y, u, v), z=0, h=height
        )

    w = part("wall", 0, 0, 0.1, 1)
    home = part("home", -1, 0, 0, 1)
    other = part("office", 0.1, 0, 1, 1)
    door = part("door", 0, 0, 0.1, 1, 2.05)
    p = sanitary.validate(config())
    found = list(sanitary.opening(w, home, other, [door, w], p))
    assert found and all(
        c["centre_m"][2] == 2.36 and c["approval"] == "required" for c in found
    )
    assert not list(sanitary.opening(w, home, home, [], p))
    assert not list(sanitary.opening(w, home, other, [dict(door, h=2.3)], p))
    assert sanitary_route.clear_exit(found[0], [door, w], 0.02)
    assert not sanitary_route.clear_exit(found[0], [dict(door, h=2.26), w], 0.02)


def installed():
    b = config()
    p = sanitary.validate(b)
    pairs = {}
    for i in (1, 2):
        cut = dict(duct=f"TG00{i}", approval="required", opening_m=0.2)
        pairs[str(i)] = dict(
            sanitary.flow([], p),
            room=str(i),
            zone="Z019",
            donor="OFF",
            terminal=f"WX00{i}",
            transfer=cut,
        )
    study = dict(
        donors=dict(OFF=dict(key="Z019", available_lps=35)),
        makeup_lps=dict(OFF=20),
        extract_lps=20,
        pairs=pairs,
        field_verified=False,
        construction_approved=False,
        source=p["source"],
        basis=p["basis"],
    )
    entries = {
        "V" + s + "019": dict(
            code=s,
            guid="OFF",
            room="Office",
            zone="Z019",
            efficiency=0.5,
            lps=35,
            fan_pa=100,
        )
        for s in "SX"
    }
    sanitary.allocate(dict(sanitary=study), b, entries)
    circuits = {
        k: dict(
            entry=e,
            read_lps=e["lps"],
            duty=dict(transfer_pa=e.get("transfer_pa", 0), clean_w=0.2 * e["lps"]),
        )
        for k, e in entries.items()
    }
    return dict(circuits=circuits, sanitary=study, noise=dict(worst_dba=47))


def test_occupied_supply_and_meter_preserved():
    vent = installed()
    circuits = vent["circuits"]
    assert circuits["VX019"]["read_lps"] == 15 and circuits["VS019"]["read_lps"] == 35
    zone = dict(program=dict(min_on_lps=35, fan_each_w=7, vent_fans_kwh=14))
    annual = dict(base=dict(zones=dict(Z019=zone), operation=dict(available_h=1000)))
    result = outdoor_air.annual(vent, annual)
    assert result["sanitary"]["transfer_lps"] == 20 and result["ventilation_kwh"] == 14
    circuits["WX002"]["duty"]["clean_w"] += 1
    with pytest.raises(ValueError, match="fan demand"):
        outdoor_air.annual(vent, annual)


@pytest.mark.parametrize(
    "fault",
    [
        "zero",
        "zone",
        "lost",
        "transfer",
        "pressure",
        "credit",
        "source",
        "direct",
        "donor",
        "total",
        "missing",
    ],
)
def test_wrongly_distributed_or_unapproved_air(fault):
    v = installed()
    runs = v["circuits"]
    w = runs["WX001"]
    if fault == "zero":
        w["read_lps"] = 0
        runs["WX002"]["read_lps"] = 20
    elif fault == "zone":
        w["entry"]["zone"] = "Z010"
    elif fault == "lost":
        del runs["WX001"]
    elif fault == "transfer":
        w["entry"]["transfer"]["probe"] = "TG002"
    elif fault == "pressure":
        w["entry"]["transfer_pa"] = 0
    elif fault == "credit":
        v["sanitary"]["field_verified"] = True
    elif fault == "source":
        v["sanitary"]["pairs"]["1"]["field_verified"] = True
    elif fault == "direct":
        runs["VX019"]["read_lps"] = 35
    elif fault == "donor":
        runs["VS019"]["entry"]["guid"] = "elsewhere"
    elif fault == "total":
        v["sanitary"]["extract_lps"] = 10
    elif fault == "missing":
        del v["sanitary"]
    with pytest.raises(ValueError):
        sanitary.balance(v)


def test_transfer_added_once_and_separate_from_both_direct_branches():
    cfg = json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "benchmarks/independent-hvac/direct-ventilation.json"
        ).read_text()
    )
    brief = dict(
        ifc=dict(scope={}),
        simulation=dict(operating_hours=[10]),
        limits=dict(free_m=2.1),
        loads=dict(rho=1.2),
        room_program={},
        split=dict(whole_window=True, all_storeys=True, balanced_ventilation=cfg),
    )
    air, spec = outdoor_air.parameters(brief)
    e = installed()["circuits"]["WX002"]["entry"]
    fan = spec["fans"][0]
    net = bank_exhaust_route.geometry(
        e, dict(axis=0, centre_m=[0, 2, 2.36]), -1, 0.15, spec, fan, 1.8, 125, air
    )
    duty = bank_exhaust.evaluate(e, net, air, fan)
    plain = bank_exhaust.evaluate(dict(e, sanitary=False), net, air, fan)
    assert duty["transfer_pa"] == 5 and plain["transfer_pa"] == 0
    assert duty["required_pa"] - plain["required_pa"] == pytest.approx(5)
    assert net["ducts"]["BWX002"]["a"] == "WX002"
    assert net["ducts"]["DEAWX002"]["b"] == "EAWX002"


def test_measured_openings_need_individual_evidence():
    cuts = [
        dict(probe=key, duct="BWX007", depth_m=0.1, opening_m=0.2)
        for key in ("IP007", "TG007")
    ]
    measurements = {
        k: [0.2, 0.2, 0, 0.1, 0.1, 0.1, 0.1, 0, 0, 0, 0] for k in ("TG007", "IP007")
    }
    outdoor_air.verify_cuts(cuts, measurements)
    measurements["IP007"][3] = 0.2
    with pytest.raises(ValueError, match="probes"):
        outdoor_air.verify_cuts(cuts, measurements)
    with pytest.raises(ValueError, match="repeated"):
        outdoor_air.verify_cuts(cuts[:1] * 2, measurements)


def test_sanitary_register_cannot_omit_or_duplicate_report_rows():
    vent = installed()
    tag, subset = next(sanitary_sheets.groups(vent))
    lines = [sanitary_sheets.TITLE + " / " + tag, *sanitary_sheets.notes(vent)]
    lines.extend(" ".join(sanitary_sheets.fields(vent, r)) for r in subset)
    sanitary_sheets.verify_report(" ".join(lines), vent)
    for broken in (lines[:-1], lines + [lines[-1]], lines[:2] + lines[3:]):
        with pytest.raises(ValueError):
            sanitary_sheets.verify_report(" ".join(broken), vent)


def test_mixed_annotation_retry_keeps_only_the_successful_attempt(monkeypatch):
    page = SimpleNamespace(doc={"entities": ["plan"]})
    first, second = object(), object()

    def dimensions(page, paths, limits, **kw):
        page.doc["entities"].extend(paths)
        if len(paths) == 2:
            raise ValueError("collisions")
        if second in paths:
            assert kw["reserved"] == ["first", "tags"]
        return ["first"]

    def tags(page, anchors, limits, ink):
        page.doc["entities"].append("tags")
        return ["tags"]

    monkeypatch.setattr(bank_annotation, "dimensions", dimensions)
    monkeypatch.setattr(bank_annotation, "tags", tags)
    bank_annotation.branch_annotations(page, {}, [first, second], ())
    assert page.doc["entities"] == ["plan", first, "tags", second]
