"""Design and evidence checks for dedicated outdoor-air circuits."""

from copy import deepcopy
import json
from pathlib import Path

import pytest
import shapely as sh

from bsa.plant import bank_exhaust, bank_exhaust_route
from bsa.split_system import outdoor_air as vent, outdoor_sheets, ventilation_pressure

EXAMPLE = (
    Path(__file__).resolve().parents[1]
    / "benchmarks/independent-hvac/direct-ventilation.json"
)


def brief():
    return dict(
        ifc=dict(scope={}),
        simulation=dict(operating_hours=[10]),
        limits=dict(free_m=2.1),
        loads=dict(rho=1.2),
        room_program={},
        split=dict(
            whole_window=True,
            all_storeys=True,
            balanced_ventilation=json.loads(EXAMPLE.read_text()),
        ),
    )


def direct_branch(air, spec, code):
    e = dict(
        code=code,
        terminal="V" + code + "004",
        hood="OA4" if code == "S" else "EA4",
        fan="Fan4",
        balanced=True,
        zone="Z004",
        lps=42,
        fan_pa=100,
        efficiency=0.5,
    )
    cut = dict(axis=0, centre_m=[0, 2 if code == "S" else 5, 2.36])
    fan = spec["fans"][0]
    net = bank_exhaust_route.geometry(e, cut, -1, 0.15, spec, fan, 1.8, 160, air)
    return e, cut, fan, net


def test_fan_pressure_reprices_the_same_pair_without_editing_the_issued_routes():
    b = brief()
    policy = dict(source="Test", basis="assumption", minimum_pa=75, trim_pa=2, step_pa=1)
    b["control_study"] = dict(ventilation_pressure=policy)
    air, spec = vent.parameters(b)
    plan = dict(circuits={}, noise={})
    for code in ("S", "X"):
        e, cut, fan, net = direct_branch(air, spec, code)
        point = vent.operating_point(e, bank_exhaust.evaluate(e, net, air, fan), fan)
        plan["circuits"][code] = dict(cut=cut, entry=e, network=net, duty=point)
    before = deepcopy(plan)
    proposed = ventilation_pressure.limits(plan, policy, set())["Z004"]["proposed_pa"]
    assert proposed == 89
    for bad in (88, 90):
        with pytest.raises(ValueError, match="index path"):
            ventilation_pressure.reprice(plan, b, dict(Z004=bad))
    result = ventilation_pressure.reprice(plan, b, dict(Z004=proposed))
    for key, route in result["circuits"].items():
        original = before["circuits"][key]
        assert route["network"] == original["network"]
        assert route["cut"] == original["cut"]
        assert route["entry"] == dict(original["entry"], fan_pa=89)
        duty = route["duty"]
        assert duty["clean_w"] == pytest.approx(42 / 1000 * 89 / 0.5)
        assert duty["loaded_w"] == pytest.approx(42 / 1000 * 109 / 0.5)
        assert duty["margin_pa"] == pytest.approx(original["duty"]["margin_pa"] + 11)
    assert plan == before


def test_direct_route_is_not_a_sanitary_transfer():
    air, spec = vent.parameters(brief())
    assert spec["transfer_pa"] == 0
    with pytest.raises(ValueError):
        bank_exhaust.requirements(air)
    for code in ("S", "X"):
        e, _, fan, net = direct_branch(air, spec, code)
        label = net["nodes"][e["terminal"]]["selection"]
        assert label == ("Outdoor supply" if code == "S" else "Room exhaust")
        path = bank_exhaust.evaluate(e, net, air, fan)
        assert path["transfer_pa"] == 0
        point = vent.operating_point(e, path, fan)
        assert point["required_pa"] == pytest.approx(
            path["required_pa"] + point["balance_pa"]
        )
        assert point["clean_w"] == pytest.approx(8.4)
        assert point["loaded_w"] == pytest.approx(10.08)
        assert point["loaded_pa"] == 120
        assert point["margin_pa"] == pytest.approx(point["available_pa"] - 120 - 15)
        for changed in (
            dict(e, efficiency=0.6),
            dict(e, fan_pa=60),
            dict(e, fan_pa=170),
        ):
            with pytest.raises(ValueError, match="Fan"):
                vent.operating_point(changed, path, fan)
        branch = net["ducts"]["B" + e["terminal"]]
        branch["a"], branch["b"] = branch["b"], branch["a"]
        with pytest.raises(ValueError):
            bank_exhaust.evaluate(e, net, air, fan)


@pytest.mark.parametrize(
    "field", ["source", "transfer", "pressure", "area", "hours", "noise", "extra"]
)
def test_direct_pairs_require_defined_constraints(field):
    b = brief()
    spec = b["split"]["balanced_ventilation"]
    if field == "source":
        spec["basis"] = "measured"
    if field == "transfer":
        spec["system"]["transfer_pa"] = 6
    if field == "pressure":
        spec["fan_reserve_pa"] = -1
    if field == "area":
        spec["opening_head_m"] = float("nan")
    if field == "hours":
        b["simulation"].clear()
    if field == "noise":
        b["split"]["whole_window"] = False
    if field == "extra":
        spec["manual_cuts"] = []
    with pytest.raises(ValueError):
        vent.parameters(b)


def test_openings_remove_only_the_confirmed_cuts_from_their_own_host():
    obj = dict(kind="WALL", p=sh.box(-0.15, 0, 0.15, 5), z=0, h=3, id="W", guid="ABC")
    cut = dict(
        centre_m=[0, 3, 2.4],
        axis=0,
        duct="B",
        wall="W",
        guid="ABC",
        opening_m=0.25,
        depth_m=0.30,
    )
    evidence = [0.25, 0.25, 0, 0.30, 0.30, 0.30, 0.30, 0, 0, 0, 0]
    vent.verify_cuts([cut], {"B": evidence})
    for i in range(11):
        bad = evidence.copy()
        bad[i] += 0.002
        with pytest.raises(ValueError, match="probes"):
            vent.verify_cuts([cut], {"B": bad})
    with pytest.raises(ValueError, match="ventilation penetration"):
        vent.verify_cuts([cut, cut], {"B": evidence})
    parts = list(vent.wall_parts([obj, dict(obj, guid="OTHER")], [cut]))
    assert parts[-1]["p"].equals(obj["p"])
    assert sum(p["p"].area * p["h"] for p in parts[:-1]) == pytest.approx(
        4.5 - 0.25**2 * 0.3
    )


def test_search_retries_for_separation_and_sound():
    def branch(x, code):
        return dict(
            entry=dict(code=code, terminal="t", hood="h"),
            network=dict(nodes=dict(t=dict(xyz=[0, x, 0]), h=dict(xyz=[1, x, 0]))),
        ), []

    options = dict(
        supply=[branch(0, "S")],
        extract=[branch(2, "X"), branch(4, "X"), branch(6, "X")],
    )

    def finish(circuits):
        if vent.point(circuits["extract"], "hood")[1] == 4:
            raise ValueError("sound")
        return dict(circuits=circuits)

    air, _ = vent.parameters(brief())
    result = vent.search(options, air, finish)
    assert result["attempts"] == 2
    assert result["conflicts"] == {"extract separation": 1, "sound": 1}
    with pytest.raises(ValueError, match="No coordinated"):
        vent.search(dict(options, extract=options["extract"][:1]), air, finish)


@pytest.mark.parametrize("axis", [0, 1])
def test_clear_cut_past_a_coincident_wall_face_without_widening(axis):
    from bsa.split_system.installation import cut_clearances

    small = 1e-15
    face = (
        sh.box(0, -0.14, 2, 0.14 + small) if axis else sh.box(-0.14, 0, 0.14 + small, 2)
    )
    wall = dict(rings=[list(face.exterior.coords)], z=0, h=2.6)
    level = dict(objects=dict(WALL=[wall]))
    cut = dict(
        centre_m=[1, 0, 2.36] if axis else [0, 1, 2.36],
        axis=axis,
        opening_m=0.23,
        depth_m=0.28,
    )
    cut_clearances(level, [vent.opening(cut)])
    pieces = level["objects"]["WALL"]
    assert len(pieces) == 4
    shapes = [sh.Polygon(p["rings"][0]) for p in pieces]
    assert min(p.minimum_clearance for p in shapes) > 0.1
    actual = sum(p["h"] * s.area for p, s in zip(pieces, shapes, strict=True))
    assert actual == pytest.approx(face.area * 2.6 - 0.23 * 0.23 * 0.28)


def test_meter_is_shared_by_the_two_physical_paths_without_extra_energy():
    record = dict(
        circuits={
            c: dict(entry=dict(zone="Z", code=c), read_lps=42, duty=dict(clean_w=8.4))
            for c in ("S", "X")
        },
        noise=dict(worst_dba=44),
    )
    z = dict(program=dict(min_on_lps=42, fan_each_w=8.4, vent_fans_kwh=16.8))
    data = dict(base=dict(zones=dict(Z=z), operation=dict(available_h=1000)))
    result = vent.annual(record, data)
    assert result["ventilation_kwh"] == 16.8
    assert "16.80 kWh included" in outdoor_sheets.annual_line(result)
    for field in ("sign", "power", "flow", "hours"):
        v = deepcopy(record)
        annual = deepcopy(data)
        if field == "sign":
            v["circuits"]["X"]["entry"]["code"] = "S"
        if field == "power":
            v["circuits"]["S"]["duty"]["clean_w"] = 4.2
        if field == "flow":
            v["circuits"]["S"]["read_lps"] = 41.5
        if field == "hours":
            annual["base"]["operation"]["available_h"] = 8760
        with pytest.raises(ValueError):
            vent.annual(v, annual)
