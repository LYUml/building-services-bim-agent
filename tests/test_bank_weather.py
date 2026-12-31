"""Station pressure sensitivity and bounded same-duty relocation checks."""

from copy import deepcopy
import math

import numpy as np
import pytest

from bsa.plant import bank_weather as weather, bank_intake as intake

SIM = dict(operating_hours=[6], epw_sha256="a" * 64)


def example():
    nodes = {}
    ducts = {}
    for mark, point in [("OA01W", [1, 0, 0]), ("EA01W", [1, 5, 1])]:
        nodes[mark] = dict(kind="hood", xyz=point, size=[0.4, 0.4, 0.4])
        ducts["D" + mark] = dict(
            system=mark[:2],
            role="weather",
            a=mark if mark.startswith("OA") else "AH01W",
            b="AH01W" if mark.startswith("OA") else mark,
            q=360,
            mm=200,
            velocity_ms=10 / math.pi,
        )
    network = dict(nodes=nodes, ducts=ducts)
    perf = dict(
        loaded=dict(reserve_pa=5, sides=dict(S=dict(margin_pa=3), E=dict(margin_pa=7)))
    )
    return dict(
        banks=[dict(network=network, performance=perf, tag="01W")],
        heat_rejection=dict(
            pairs={
                "AH01W": dict(
                    outdoor="OAH01W", xyz=[-3, 0, 0], unit=dict(size=[1, 1, 2])
                )
            }
        ),
    )


def inputs():
    clock = np.arange(8760) % 24 + 1
    when = clock == 6
    a, v = np.zeros(8760), np.zeros(8760)
    a[when] = np.resize([0, 180, 270, 90, np.nan], 365)
    v[when] = np.resize([5, 3, 2, 0, np.nan], 365)
    v[~when] = 40
    return np.stack([a, v]), {"AH01W": when & (a == 270)}


def test_coil_mask_ignores_roundoff_only_and_verifies_unfiltered_energy(monkeypatch):
    power = np.zeros(8760)
    power[:5] = (0, 2.1e-12, 1e-6, 2e-6, 2000)
    history = (None, np.arange(8760) % 24 + 1, lambda *args: power)
    monkeypatch.setattr(weather.bank_history, "profiles", lambda *a: [("R", history)])
    unit = dict(cooling_kwh_th=power.sum() / 1000)
    record = dict(zones={"R": {"unit": "A"}}, systems={"A": unit})
    mask = weather.cooling_hours(None, SIM, record)["A"]
    assert np.flatnonzero(mask).tolist() == [3, 4]
    unit["cooling_kwh_th"] += 0.001
    with pytest.raises(ValueError, match="cooling history"):
        weather.cooling_hours(None, SIM, record)


def test_per_handler_weather_requires_the_same_unit_tag_as_the_meter_reader(tmp_path):
    sim = dict(SIM, thermal_domains="independent_air_handlers")
    plan = example()
    plan["banks"][0]["tag"] = "01W/../02E"
    with pytest.raises(ValueError, match="handler profile"):
        weather.read({"units": weather.wind.AXES}, {"simulation": sim}, plan, tmp_path)


def test_wind_from_north_and_west_with_coil_and_fan_schedules():
    wind, coils = inputs()
    r = weather.evaluate(example(), SIM, 1.2, wind, coils)
    assert (r["operating_h"], r["calm_h"], r["missing_h"]) == (365, 73, 73)
    assert r["maximum_pa"] == 15
    assert not r["site_verified"] and not r["reentry_verified"]
    oa = r["openings"]["OA01W"]
    assert oa["duct_ms"] == pytest.approx(10 / math.pi)
    assert oa["over_spare_h"] == 146 and oa["over_limit_h"] == 73
    assert r["openings"]["EA01W"]["over_spare_h"] == 73
    pair = r["pairs"]["EA01W"]["OA01W"]
    assert pair["rise_m"] == -1 and pair["moving_h"] == 219 and pair["aligned_h"] == 73
    active = r["pairs"]["OAH01W"]["OA01W"]
    assert active["active_h"] == active["aligned_h"] == 73
    # Reverse only the wind during the coil operation.
    wind[0, coils["AH01W"]] = 90
    r = weather.evaluate(example(), SIM, 1.2, wind, coils)
    assert r["pairs"]["OAH01W"]["OA01W"]["aligned_h"] == 0


def test_unknown_holds_cannot_become_zero_exposure():
    wind, coils = inputs()
    for value in (np.nan, 0):
        wind[:] = value
        r = weather.evaluate(example(), SIM, 1.2, wind, coils)
        assert r["pairs"]["OAH01W"]["OA01W"]["aligned_h"] is None
        if math.isnan(value):
            assert r["missing_h"] == 365 and r["maximum_pa"] is None
            assert r["openings"]["EA01W"]["over_spare_h"] is None
    wind, coils = inputs()
    model = example()
    model["banks"][0]["network"]["nodes"]["EA01W"]["xyz"] = [1, 0, 3]
    assert (
        weather.evaluate(model, SIM, 1.2, wind, coils)["pairs"]["EA01W"]["OA01W"][
            "aligned_h"
        ]
        is None
    )


@pytest.mark.parametrize(
    "defect", ["area", "direction", "length", "outside", "density", "missing"]
)
def test_do_not_accept_malformed_weather_or_port_data(defect):
    wind, coils = inputs()
    p = example()
    d = p["banks"][0]["network"]["ducts"]["DEA01W"]
    rho = 1.2
    if defect == "area":
        d["mm"] += 1
    if defect == "direction":
        d["b"] = "AH01W"
    if defect == "length":
        wind = wind[:, :-1]
    if defect == "outside":
        coils["AH01W"][2] = True
    if defect == "density":
        rho = math.nan
    if defect == "missing":
        coils.clear()
    with pytest.raises(ValueError):
        weather.evaluate(p, SIM, rho, wind, coils)


def test_every_direction_and_connected_source_matter():
    old = {"EA1": [4] * 5, "EA2": [1] * 5}
    proposed = deepcopy(old)
    proposed["EA1"][2] = 1
    assert intake.improvement(old, proposed) == 3
    proposed["EA2"][0] += 1
    assert intake.improvement(old, proposed) == 0
    proposed.pop("EA2")
    assert intake.improvement(old, proposed) == 0
    a = dict(windows=[dict(id="a", total_dba=54), dict(id="b", total_dba=49)])
    b = deepcopy(a)
    b["windows"][1]["total_dba"] += 0.5
    assert intake.sound_delta(a, b) == 0.5
    b["windows"][1]["id"] = "a"
    with pytest.raises(ValueError, match="receiver"):
        intake.sound_delta(a, b)


def test_missing_station_hours_stop_move_without_reading_geometry(monkeypatch):
    wind, coils = inputs()
    monkeypatch.setattr(weather, "read", lambda *a: (wind, coils))
    choice, study = intake.propose(
        {},
        dict(simulation=SIM),
        dict(separate_exhaust={}, heat_rejection={"combined": {}}),
        {},
        None,
    )
    assert (
        choice is None
        and study["status"] == "retained"
        and "Missing wind" in study["reason"]
    )


def test_reopened_move_needs_same_wall_position_and_source_hours():
    live = example()
    wind, coils = inputs()
    node = dict(size=[0.4] * 3, xyz=[1, 1, 0])
    circuit = dict(
        entry={"hood": "OAP"},
        duty={"margin_pa": 4, "reserve_pa": 5},
        cut=dict(guid="wall"),
        network=dict(nodes={"OAP": node}),
    )
    live["separate_exhaust"] = dict(circuits={"P": circuit})
    src = intake.source_set(live, SIM)
    before = intake.counts("OAP", dict(node, xyz=[1, 0, 0]), src, wind, coils)
    after = intake.counts("OAP", node, src, wind, coils)
    study = dict(
        hood="OAP",
        circuit="P",
        wall="wall",
        to_m=node["xyz"].copy(),
        shifts_deg=list(weather.SHIFTS),
        before=before,
        after=after,
        fewer_pair_hours=intake.improvement(before, after),
    )
    assert study["fewer_pair_hours"] == 73
    intake.confirm(live, SIM, wind, coils, study)
    for key, value in [
        ("to_m", [1, 0, 0]),
        ("wall", "next"),
        ("shifts_deg", [0]),
        ("fewer_pair_hours", 74),
        ("after", before),
    ]:
        with pytest.raises(ValueError, match="Reopened intake"):
            intake.confirm(live, SIM, wind, coils, dict(study, **{key: value}))


@pytest.mark.parametrize("defect", ["none", "hold", "energy", "comfort", "other_unit"])
def test_preserve_parent_unless_annual_service_is_reproduced(
    monkeypatch, tmp_path, defect
):
    row = dict(
        unit="AH01W",
        people=4,
        trim_w=0,
        outdoor_lps=10,
        supply_lps=20,
        min_on_lps=10,
        trim_kwh=0,
        heat_unmet_h=0,
        cool_unmet_h=0,
        comfort=dict(inside_hours=40),
        sensitivity=dict(inside_hours=30),
    )
    base = dict(
        status="pass",
        hvac_kwh=250,
        hvac_peak_hour_kw=1,
        systems={"AH01W": dict(cooling_kwh_th=650)},
        zones={"R": row},
    )
    next_result = deepcopy(base)
    if defect == "hold":
        next_result["status"] = "hold"
    if defect == "energy":
        next_result["hvac_kwh"] += 1
    if defect == "comfort":
        next_result["zones"]["R"]["comfort"]["inside_hours"] -= 1
    if defect == "other_unit":
        next_result["systems"]["AH01W"]["cooling_kwh_th"] += 1
    proposal = {"name": "moved"}
    monkeypatch.setattr(
        intake, "propose", lambda *args: (proposal, dict(status="retained"))
    )
    controls = dict(reset="prior", trim_target={}, flow_floors={})
    trials = {"used": controls}

    def simulate(name, reason, *, initial, reset, targets, floors):
        assert initial == proposal and reset == "prior" and not targets and not floors
        trials[name] = {}
        return next_result

    selected, report = intake.compare(
        {}, {}, "used", {"used": {}}, {"used": base}, trials, simulate, tmp_path
    )
    assert report["parent"] == "used" and trials["used"] == controls
    if defect == "none":
        assert selected == "intake" and report["status"] == "selected"
        assert trials[selected]["parent"] == "used"
    else:
        assert (
            selected == "used" and report["status"] == "retained" and report["reason"]
        )


@pytest.fixture
def independent(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac")
    )
    import check_bank_weather

    return check_bank_weather


def test_north_wrap_and_lateral_offsets(independent):
    rng = np.random.default_rng(709)
    bearing = np.append(np.arange(360), [0, 350, 10, 360])
    valid = np.ones_like(bearing, dtype=bool)
    for a, b in [([0, 10, 2], [0, 0, 0])] + [
        (rng.normal(size=3) * 10, rng.normal(size=3)) for _ in range(9)
    ]:
        for shift in independent.SHIFTS:
            angle = np.deg2rad(bearing + shift)
            got = weather.alignment(
                dict(xyz=a, size=[0.6, 0.8, 0.5]),
                dict(xyz=b, size=[0.3, 0.4, 0.5]),
                valid,
                valid,
                -np.sin(angle),
                -np.cos(angle),
            )
            assert got["aligned_h"] == independent.sector(
                (a, 0.5), (b, 0.25), bearing, shift
            )


def test_neighbouring_labels_cannot_swap_speeds(independent):
    data = {
        "OA1": dict(duct_mm=160, flow_lps=30, duct_ms=1.49),
        "EA1": dict(duct_mm=200, flow_lps=30, duct_ms=0.95),
    }
    notes = [
        (16, delta + y, line)
        for y, name in [(190, "OA1"), (60, "EA1")]
        for delta, line in [
            (0, name),
            (-18, "D%d" % data[name]["duct_mm"]),
            (-28, "30.0 L/s"),
            (-35, "Duct %.2f m/s" % data[name]["duct_ms"]),
        ]
    ]
    assert independent.check_velocity(notes, data) == dict(OA1=1, EA1=1)
    notes[3], notes[7] = (*notes[3][:2], notes[7][2]), (*notes[7][:2], notes[3][2])
    with pytest.raises(ValueError, match="schematic duty OA1"):
        independent.check_velocity(notes, data)


def test_stale_dwg_stops_shifted_bodies_or_wrong_bore(independent):
    import ezdxf

    doc = ezdxf.new().modelspace()
    doc.add_lwpolyline(
        [(0, 0), (200, 0), (200, 200), (0, 200)],
        close=True,
        dxfattribs={"layer": "H-UNIT"},
    )
    doc.add_lwpolyline(
        [(200, 50), (1200, 50), (1200, 150), (200, 150)],
        close=True,
        dxfattribs={"layer": "H-SUPPLY"},
    )
    a = dict(origin_m=[0.2, 0.1, 1], diameter_mm=100)
    b = dict(origin_m=[1.2, 0.1, 1], diameter_mm=100)
    point = [0.1, 0.1, 1]
    devices = {"A": dict(origin_m=point, connectors=[a]), "D": dict(connectors=[a, b])}
    route = dict(network=dict(nodes={"A": dict(xyz=point)}, ducts={"D": {}}))
    assert independent.circuit_geometry(doc, devices, route) == 2
    a["diameter_mm"] = b["diameter_mm"] = 125
    with pytest.raises(ValueError, match="section D"):
        independent.circuit_geometry(doc, devices, route)
    a["diameter_mm"] = b["diameter_mm"] = 100
    for item in (point, a["origin_m"], b["origin_m"]):
        item[1] += 0.09
    with pytest.raises(ValueError, match="M-301 position"):
        independent.circuit_geometry(doc, devices, route)
