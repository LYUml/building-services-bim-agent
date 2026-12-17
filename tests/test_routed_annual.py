"""Regression on an invented room, including deliberate capacity shortfalls."""

from copy import deepcopy
import gzip
import os
from pathlib import Path

import pytest
import shapely as sh
from shapely import affinity

from bsa.plant import routed_envelope as env, routed_annual as study
from bsa.roomair import energy


def test_review_replay_accepts_only_internal_annual_objects(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    from replay_room_series import validate

    validate("Version,25.2;\nZone,Z001;\n")
    for invalid in (
        "Schedule:File,Ref;",
        "Zone,Z001;Schedule:File,Ref;",
        "Version,25.2;\nPythonPlugin:Instance,custom;",
        "Zone,Z001;! external",
        "",
    ):
        with pytest.raises(ValueError, match="Unsupported"):
            validate(invalid)


@pytest.mark.parametrize("keep,failed", [(False, False), (False, True), (True, False)])
def test_replay_owns_only_its_engine_files(tmp_path, monkeypatch, keep, failed):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    from replay_room_series import engine_files

    original = tmp_path / "eplusout.sql"
    original.write_bytes(b"original")
    out = tmp_path / "rerun"
    try:
        with engine_files(out, keep) as job:
            (out / "run.log").write_bytes(b"diagnostic")
            (job / "eplusout.sql").write_bytes(b"duplicate")
            (job / "eplusout.err").write_bytes(b"warnings")
            if failed:
                raise RuntimeError("engine error")
    except RuntimeError as exc:
        assert failed and str(exc) == "engine error"
    assert original.read_bytes() == b"original"
    assert (out / "eplusout.err").read_bytes() == b"warnings"
    assert (out / "run.log").read_bytes() == b"diagnostic"
    assert job.exists() is keep
    assert (out / "eplusout.sql").exists() is keep
    with pytest.raises(FileExistsError):
        with engine_files(out, keep):
            pytest.fail("reused output")


def config():
    return dict(
        station="test",
        notes="synthetic room / assumptions",
        epw_sha256="e" * 64,
        zone_timesteps_per_hour=4,
        shgc=0.35,
        light_w_m2=4,
        equipment_w_m2=7,
        gain_fraction_off=0.30,
        awake_hours=list(range(9, 18)),
        operating_hours=list(range(6, 19)),
        met=1.1,
        summer_clo=0.6,
        winter_clo=1.0,
        vr_ms=0.10,
        sensitivity_ms=0.20,
        pmv_limit=0.5,
        ppd_limit=10,
        comfort_fraction=0.80,
        unmet_h_limit=120,
        base_cooling_cop=3,
        base_heating_cop=2.75,
        min_coil_c=12,
        max_coil_c=45,
        outdoor_w=0.010,
        filter="loaded",
        targets=[dict(summer=23.5, winter=23.5), dict(summer=23.95, winter=23.5)],
    )


def loads():
    return dict(
        rho=1.2,
        heat_c=23,
        cool_c=24,
        base=0.38,
        wall=0.55,
        roof=0.32,
        glass=1.6,
        ach=0.7,
        internal_w_m2=11,
        latent_w_m2=0,
    )


def test_scope():
    cfg = config()
    spec = dict(
        simulation=cfg,
        fan_control={},
        thermal=loads(),
        loads={
            "R": dict(
                base_fraction=0, roof_fraction=1, fixed_sensible_w=0, sensible_w_m2=11
            )
        },
    )
    env.validate(spec)
    for v in (
        dict(exterior={"epw_sha256": "0" * 64}),
        dict(simulation=dict(cfg, light_w_m2=3)),
        dict(simulation=dict(cfg, targets=[dict(summer=23.5, winter=22.5)])),
        dict(simulation=dict(cfg, targets=[dict(summer=23.991, winter=23.5)])),
        dict(simulation=dict(cfg, operating_hours=[1, 2])),
        dict(simulation=dict(cfg, sensitivity_ms=0.1)),
        dict(loads={"R": dict(spec["loads"]["R"], roof_fraction=0.2)}),
    ):
        with pytest.raises(ValueError):
            env.validate(spec | v)


def test_survey_perimeter_and_disputed_wall():
    def rotate(p):
        return affinity.rotate(p, 33, origin=(0, 0))

    room = dict(p=rotate(sh.Polygon([(1, 0), (5, 0), (5, 3), (0, 3), (0, 0)])))
    walls = [
        sh.box(0, -1, 5, 0),
        sh.box(5, 0, 6, 3),
        sh.box(0, 3, 5, 4),
        sh.box(-1, 0, 0, 3),
    ]
    section = dict(
        output_rotation_deg=33,
        walls=[dict(guid=str(i), wkt=rotate(p).wkt) for i, p in enumerate(walls)],
    )
    faces = [
        dict(
            wall=str(i),
            contact_m=5 if i % 2 == 0 else 3,
            declared_external=False,
            role=("exposed", "unresolved", "partition", "partition")[i],
        )
        for i in range(4)
    ]
    thermal = dict(
        envelope=dict(
            faces=faces, openings=[dict(guid="w", wall="0", kind="WINDOW", area_m2=3)]
        ),
        cases={
            case: dict(openings=["w"], facade_m=length, glass_m2=2.4)
            for case, length in zip(env.CASES, (5, 8))
        },
    )

    def edges(case):
        return env.geometry(section, room, dict(window_fraction=0.8), thermal, case)

    for i, case in enumerate(env.CASES, 1):
        sides = edges(case)
        assert len(sides) == 4
        assert sum(r["out"] for r in sides) == i
        assert sum(r["glass"] for r in sides) == pytest.approx(2.4)
        assert sh.Polygon([r["a"] for r in sides]).area == pytest.approx(15)
    faces[1]["contact_m"] += 0.02
    with pytest.raises(ValueError, match="wall contact"):
        edges("outdoors")


def test_either_air_port_can_block_replay():
    plan = dict(
        fans=dict(
            F=dict(
                unit="U", q_m3h=125, loaded=dict(electric_w=7), clean=dict(electric_w=4)
            )
        )
    )
    issued = dict(unit="U", selection="test", fan=dict(mark="F"), scheduled_m3h=125)
    ports = [
        dict(direction=d, owners=["one"], connected=True, flow=124.99999)
        for d in ("In", "Out")
    ]

    def check(p, condition):
        return env.machine(
            issued, dict(selection="test"), plan, dict(U=dict(ports=p)), condition
        )

    assert check(ports, "clean")["fan_w"] == 4
    assert check(ports, "loaded")["fan_w"] == 7
    for field in [
        dict(owners=[]),
        dict(connected=False),
        dict(flow=0),
        dict(flow=125.1),
        dict(direction="In"),
        dict(flow=float("nan")),
    ]:
        with pytest.raises(ValueError, match="two-port"):
            check([ports[0], ports[1] | field], "loaded")


def test_joint_selection_and_replay_are_different_checks():
    def trial(t, result):
        return dict(
            controls=dict(U=t),
            cases={
                c: dict(result=dict(rooms={"R": dict(issues=issues, hvac_kwh=kwh)}))
                for c, (issues, kwh) in zip(env.CASES, result)
            },
        )

    times = config()["targets"]
    a = trial(times[0], [([], 18), ([], 19)])
    b = trial(times[1], [([], 1), ([], 20)])

    def best():
        return study.choose([a, b], {"R": "U"})["R"]

    assert best()["trial"] == 0
    a["cases"]["declared"]["result"]["rooms"]["R"]["issues"] = ["comfort"]
    assert best()["trial"] == 1
    b["cases"]["outdoors"]["result"]["rooms"]["R"]["issues"] = ["cooling"]
    assert best()["trial"] == 0 and best()["feasible_trials"] == []
    runs = {
        c: dict(
            engine="E",
            files={"climate.epw": "a", "model.idf": "b", "hvac.csv": "c"},
            result={"hvac_kwh": 12},
        )
        for c in env.CASES
    }
    study.check_combined(runs, deepcopy(runs))
    for path in ("model.idf", "hvac.csv", "climate.epw", "hvac_kwh"):
        new = deepcopy(runs)
        new["outdoors"]["result" if path == "hvac_kwh" else "files"][path] = 12.0001
        with pytest.raises(ValueError, match="native reopen"):
            study.check_combined(runs, new)


@pytest.mark.skipif(
    not os.environ.get("BSA_TEST_ENERGYPLUS"), reason="EnergyPlus required"
)
@pytest.mark.parametrize("wet", [False, True])
def test_capped_coils_in_real_weather(tmp_path, wet):
    src = (
        Path(__file__).resolve().parents[1]
        / "examples/annual-energy/USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw.gz"
    )
    weather = tmp_path / "test.epw"
    weather.write_bytes(gzip.decompress(src.read_bytes()))
    cfg = config()
    cfg["epw_sha256"] = energy.sha(weather)
    use = dict(
        m2_person=20,
        sensible_w_person=70,
        latent_w_person=45,
        outdoor=dict(method="Sum", lps_person=5, lps_m2=0.3, fixed_lps=0, ach=0),
    )
    b = dict(
        loads=loads(),
        simulation=cfg,
        room_program=dict(
            uses={"office": use}, rooms={}, source="test", basis="assumption"
        ),
    )
    ring = [(0, 0), (4, 0), (4, 4), (0, 4)]
    local = dict(
        tag="U",
        m3h=170,
        fan_w=7,
        sensible_w=150,
        latent_w=80,
        heating_w=200,
        cooling_w=180,
    )
    r = dict(
        key="Z0001",
        id="Cell 1",
        kind="office",
        sim_area_m2=16,
        net_area_m2=16,
        h=3,
        z=0,
        base=True,
        roof=True,
        paired=False,
        machines=dict(Local=local),
        edges=[
            dict(a=a, b=b, out=True, glass=1.0)
            for a, b in zip(ring, ring[1:] + ring[:1])
        ],
    )
    if wet:
        cfg["humidity"] = dict(
            basis="assumption",
            source="Test",
            maximum_rh=70,
            allowance_h=0,
            integrated_w={"Cell": 150},
        )
        b["loads"]["latent_heat"] = 2500000
        local.update(
            reheat_w=150, sensible_w=2600, cooling_w=3400, latent_w=800, heating_w=2800
        )
        cfg["targets"][0]["dry_rh"] = 52
    target = tmp_path / "capacity"
    result = study.run_case(
        target,
        [r],
        b,
        weather,
        Path(os.environ["BSA_TEST_ENERGYPLUS"]),
        dict(U=cfg["targets"][0]),
    )["result"]
    z = result["rooms"][r["id"]]
    if not wet:
        assert z["unmet_h"] > cfg["unmet_h_limit"] and result["failed"] == ["Cell 1"]
    assert result["missing_paths"] == result["missing_plant"] == ["Cell 1"]
    assert z["modelled_outdoor_lps"] == 0 and z[
        "required_outdoor_lps"
    ] == pytest.approx(9.8)
    unit = z["units"]["Local"]
    assert unit["occupied_limited_h"] > 0 and unit["fan_kwh"] == pytest.approx(
        0.007 * 4745
    )
    for field, peak in unit["peak"].items():
        assert peak <= local[field] + 1e-5
    assert len((target / "hvac.csv").read_text().splitlines()) == 8761
    if wet:
        assert 0 < unit["peak"]["reheat_w"] <= 150.0001 and unit["reheat_kwh"] > 0
        heat = unit["thermal_kwh"]
        assert z["hvac_kwh"] == pytest.approx(
            unit["fan_kwh"]
            + unit["reheat_kwh"]
            + heat["Cooling"] / 3
            + heat["Heating"] / 2.75
        )
    else:
        assert "reheat_kwh" not in unit


def test_integral_heat_requires_permission_and_keeps_baseline():
    from bsa.plant import routed_moisture as m

    params = config()
    params["targets"][1]["dry_rh"] = 61
    spec = {"simulation": params, "units": [dict(selection="Cabinet")]}
    with pytest.raises(ValueError, match="heater ratings"):
        m.validate(spec)
    h = params["humidity"] = dict(
        basis="assumption",
        source="Study",
        maximum_rh=70,
        allowance_h=0,
        integrated_w={"Cabinet": 300},
    )
    m.validate(spec)
    for delta in (
        dict(integrated_w={}),
        dict(integrated_w={"Other": 300}),
        dict(integrated_w={"Cabinet": -2}),
        dict(maximum_rh=61),
        dict(source=""),
        dict(allowance_h=5000),
    ):
        with pytest.raises(ValueError):
            m.validate(dict(spec, simulation=dict(params, humidity=h | delta)))
    z = params["targets"][1]
    assert "dry_rh" not in m.control(z, {})
    assert m.control(z, dict(reheat_w=300)) == z
    with pytest.raises(ValueError, match="baseline"):
        m.validate(dict(spec, simulation=dict(params, targets=[z])))


def test_occupied_moisture_retains_high_rh_samples():
    import numpy as np
    from bsa.plant import routed_moisture as m

    s = dict(humidity=dict(maximum_rh=70, allowance_h=1))
    hours = np.array([100.0, 70.0, 89.0, 99.0])
    response = m.summary(s, hours, np.array([False, True, True, True]))
    assert response["exceeded"] and response["hours"] == 2
