"""Controlled gravity routes on dual-domain AHU families."""

from copy import deepcopy
import math

import pytest
import shapely as sh

from bsa.plant import bank_drain as drain


def task():
    cfg = dict(
        grade=0.02,
        manning_n=0.011,
        density_kg_m3=1000,
        tap_above_base_m=0.19,
        receiver_access_m=0.32,
        runs_m=[1.2, 0.9],
        basis="assumption",
        boundary="trapped_outlet_to_proposed_air_break",
        source="Controlled geometry and taps",
    )
    return dict(
        shared_air=dict(
            condensate=cfg, units=[dict(id="A", cooling_kw=30)], clearance_m=0.02
        ),
        loads=dict(latent_heat=2500000),
    )


def bank(name="NE", y=0.0):
    ahu = dict(
        kind="AHU",
        xyz=[0.0, y, 2.0],
        size=[1.5, 2.0, 1.5],
        angle=0.0,
        selection="A",
        floor=0,
    )
    return dict(tag=name, unit="A", network=dict(nodes={"AH" + name: ahu}, ducts={}))


@pytest.mark.parametrize(
    "field,value",
    [
        ("grade", 0.005),
        ("grade", math.nan),
        ("manning_n", 0),
        ("runs_m", []),
        ("source", " "),
        ("boundary", "direct_to_sewer"),
        ("tap_above_base_m", 1.8),
        ("receiver_access_m", 2.0),
        ("density_kg_m3", False),
    ],
)
def test_invalid_drain_assumptions(field, value):
    b = task()
    b["shared_air"]["condensate"][field] = value
    with pytest.raises(ValueError):
        drain.routes([bank()], b, [])


def test_design_and_readback_share_a_standalone_gravity_screen():
    from bsa.plant import condensate, drain_hydraulics, gravity_branch

    assert drain.routes is gravity_branch.routes
    assert condensate.half_full_lph is drain_hydraulics.half_full_lph
    cfg = task()["shared_air"]["condensate"]
    cfg["grade"] = drain_hydraulics.MIN_GRADE
    check = gravity_branch.capacity(30, 2_500_000, cfg, 1, 0.01, 20)
    assert check["duty_lph"] == pytest.approx(43.2)
    assert check["half_full_lph"] == pytest.approx(212.58112 / math.sqrt(2))
    with pytest.raises(ValueError):
        gravity_branch.capacity(30, 2_500_000, cfg, 1, 0.0099, 20)


def test_proposal_respects_owner_and_exact_clearance_in_three_dimensions():
    from bsa.plant import bank_dx, bank_space, service_clearance

    assert bank_dx.blocked is service_clearance.blocked
    assert bank_space.solids is service_clearance.solids
    existing = list(service_clearance.solids(bank()["network"]))
    owner, outline, bottom, top = existing[0]
    wall = ("wall", outline, bottom, top)
    part = (outline, top + 0.125, top + 0.25)
    assert service_clearance.blocked([part], [wall], 0.125, owner) is None
    assert service_clearance.blocked([part], existing, 0.126, owner) is None
    assert service_clearance.blocked([part], [*existing, wall], 0.126, owner) == "wall"


def test_obstruction_changes_outlet_face_and_reserves_service_space():
    b = task()
    high = ("Lintel", sh.box(-1, 1.1, 1, 1.4), 6, 7)
    north = ("Column", sh.box(0.2, 2, 0.4, 2.1), 0, 3)
    south = ("Wall", sh.box(-1, -1.3, 1, -1.2), 0, 3)
    assert drain.routes([bank()], b, [high])["lines"]["AHNE"]["sign"] == 1
    proof = drain.routes([bank()], b, [north])
    line = proof["lines"]["AHNE"]
    assert line["sign"] == -1 and "AHNE / blocked by Column" in proof["rejected"]
    assert line["run_m"] == 0.9 and line["fall_mm"] == pytest.approx(18)
    assert line["duty_lph"] == pytest.approx(43.2)
    assert line["half_full_lph"] == pytest.approx(212.58112)
    with pytest.raises(ValueError, match="AHNE"):
        drain.routes([bank()], b, [north, south])


def test_assignment_checks_previous_receivers():
    b = task()
    first, second = bank("A"), bank("B", 4)
    north = ("Wall", sh.box(-1, 5.1, 1, 5.4), 0, 3)
    proof = drain.routes([first, second], b, [north])
    assert all(v["sign"] == -1 for v in proof["lines"].values())
    assert any("conflicts with" in why for why in proof["rejected"])
    south = ("Block", sh.box(-1, -1.3, 1, -1.2), 0, 3)
    with pytest.raises(ValueError, match="simultaneous"):
        drain.routes([first, second], b, [north, south])


def example():
    b = task()
    unit = bank()
    plan = dict(banks=[unit], condensate=drain.routes([unit], b, []))
    job = drain.install(dict(nodes=unit["network"]["nodes"]), plan, b)
    assert "pipe_ports" not in unit["network"]["nodes"]["AHNE"]
    assert job["nodes"]["AHNE"]["pipe_ports"][0][2] == [1, -0.02]
    assert job["services"]["equipment"]["TAHNE"]["pipe_ports"][0][2] == [-1, 0.02]
    pipe = job["services"]["pipes"]["CAHNE"]
    start, end = pipe["start"], pipe["end"]

    def port(other, direction, point):
        return dict(
            owners=[other],
            connected=True,
            mm=20,
            xyz=point,
            direction=direction,
            assigned_direction=direction,
        )

    items = {
        "CAHNE": dict(
            start=start,
            end=end,
            system="SS Condensate",
            m=math.dist(start, end),
            nominal_mm=20,
            od_mm=26,
            bore_mm=20,
            penetrations=0,
            ports=[port("AHNE", "In", start), port("TAHNE", "Out", end)],
        )
    }
    for mark, node in {**job["nodes"], **job["services"]["equipment"]}.items():
        items[mark] = dict(
            xyz=node["xyz"],
            angle=0,
            comment=node["selection"],
            ports=[
                port(
                    "CAHNE",
                    "Out" if mark == "AHNE" else "In",
                    start if mark == "AHNE" else end,
                )
            ],
        )
    for key, v in items.items():
        v.update(uid=key, mark=key)
    receipt = dict(
        items=dict(AHNE=dict(uid="AHNE")),
        services=dict(
            items=deepcopy(items),
            editable=2,
            fields=["Mark", "System Type", "Diameter", "Length", "Comments"],
        ),
    )
    return job, plan, b, receipt


def test_capacity_and_peak_use_distinct_units():
    job, plan, b, receipt = example()
    live = dict(
        condensate=drain.review(job, plan, b, receipt),
        annual=dict(systems=dict(AHNE=dict(peak_drain_kg_h=11.3, drain_kg=1413.1))),
    )
    drain.compare_annual(live, b)
    row = live["condensate"]["lines"]["AHNE"]
    assert (row["peak_lph"], row["annual_kg"]) == (11.3, 1413.1)
    assert row["duty_lph"] == pytest.approx(43.2)
    live["annual"]["systems"]["AHNE"]["peak_drain_kg_h"] = 46
    with pytest.raises(ValueError, match="exceeds"):
        drain.compare_annual(live, b)
    b["shared_air"]["units"][0]["cooling_kw"] = 400
    with pytest.raises(ValueError, match="full latent duty"):
        drain.routes(plan["banks"], b, [])


def test_trial_carries_revised_drain_not_previous_peak_or_host_capture(monkeypatch):
    from bsa.plant import bank_response

    _, plan, b, _ = example()
    plan["banks"][0]["cuts"] = []
    b["shared_air"]["condensate"]["density_kg_m3"] = 990
    original = deepcopy(plan)
    monkeypatch.setattr(bank_response.bank_revision, "details", lambda m, x: x)
    annual = dict(systems=dict(AHNE=dict(peak_drain_kg_h=9.9, drain_kg=780)))
    state = bank_response.predicted({}, plan, annual, b)
    item = state["condensate"]["lines"]["AHNE"]
    assert (item["pipe"], item["receiver"]) == ("CAHNE", "TAHNE")
    assert item["peak_lph"] == pytest.approx(10)
    assert item["annual_kg"] == 780
    assert plan == original
    annual["systems"].clear()
    with pytest.raises(ValueError, match="units differ"):
        bank_response.predicted({}, plan, annual, b)


def test_submission_discloses_unmodelled_services():
    from bsa.roomair.transmittal import review_items

    info = dict(units=3, native_review=dict(condensate_routes=0))

    def boundary():
        return review_items(info, system="shared")["shared_services"]

    assert boundary()["condensate_routes"] == 0
    assert "shared_services" not in review_items(info, system="split")
    info["native_review"]["condensate_routes"] = 2
    with pytest.raises(ValueError, match="Incomplete"):
        boundary()
    info["native_review"]["condensate_routes"] = 3
    assert (
        "air breaks" in boundary()["condensate"]
        and boundary()["refrigerant_pairs"] == 0
    )


def test_revision_separates_moisture_change_from_physical_change():
    from bsa.plant.bank_revision import drain_effects

    item = dict(
        pipe="CD",
        receiver="T",
        start_m=[0, 1, 4],
        end_m=[0, 2, 3.98],
        fall_mm=20,
        bore_mm=20,
        annual_kg=111,
        peak_lph=5.0,
        capacity_lph=213,
        bound_lph=44,
    )
    previous = dict(units={"A": {}}, drains={"A": item})
    current = deepcopy(previous)
    current["drains"]["A"]["annual_kg"] += 5
    assert drain_effects(previous, current)["A"] == dict(
        installation="Retained", changed=["annual_kg"]
    )
    current["drains"]["A"]["end_m"] = [0, 0, 3.98]
    assert drain_effects(previous, current)["A"]["installation"] == "Rerouted"
    current["drains"].clear()
    with pytest.raises(ValueError, match="lost"):
        drain_effects(previous, current)
    current["units"].clear()
    assert drain_effects(previous, current)["A"]["installation"] == "Removed"
    assert drain_effects(current, previous)["A"]["installation"] == "Added"


@pytest.mark.parametrize(
    "fault",
    ["uid", "direction", "reverse", "broken", "nominal", "penetration", "field"],
)
def test_reopen_requires_physical_drop_identity_and_direction(fault):
    job, plan, b, receipt = example()
    items = receipt["services"]["items"]
    pipe = items["CAHNE"]
    if fault == "uid":
        receipt["items"]["AHNE"]["uid"] = "other"
    elif fault == "direction":
        items["TAHNE"]["ports"][0]["assigned_direction"] = "Out"
    elif fault == "reverse":
        pipe["end"][2] += 0.03
    elif fault == "broken":
        pipe["ports"][0]["owners"] = []
    elif fault == "nominal":
        pipe["nominal_mm"] = 26
    elif fault == "penetration":
        pipe["penetrations"] = 1
    elif fault == "field":
        receipt["services"]["fields"].remove("Diameter")
    with pytest.raises(ValueError):
        drain.review(job, plan, b, receipt)
