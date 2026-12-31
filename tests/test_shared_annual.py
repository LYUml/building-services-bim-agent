"""No commercial host required for feedback, controller and route failures."""

from copy import deepcopy
import json
import pytest
import numpy as np
from test_shared_air import brief, geometry, ROOT
from bsa.plant import (
    bank_annual,
    bank_control,
    bank_feedback,
    bank_graph,
    bank_rooms,
    banks,
    bank_sheet,
)
from bsa import drawing_document
from bsa.roomair import program
from bsa.plant.native import payload


def spec():
    b = brief()
    settings = json.loads(
        (ROOT / "benchmarks/independent-hvac/annual-settings.json").read_bytes()
    )
    b["simulation"] = settings.pop("simulation")
    b["scope"] = settings.pop("scope")
    b["shared_air"].update(settings)
    return b


def model():
    m = geometry(3)
    for r in m["zones"]:
        r["sim_area_m2"] = r["net_area_m2"]
        lo = r["edges"][0]["a"][0]
        x = lo + 2.8
        points = [(lo, 0), (x, 0), (x, 4.4), (lo, 4.4)]
        r["edges"] = [
            dict(
                a=p,
                b=q,
                out=i == 0 or (i == 3 and lo == 0),
                length=np.linalg.norm(np.subtract(p, q)),
                glass=1.5 if i == 0 else 0,
            )
            for i, (p, q) in enumerate(zip(points, points[1:] + points[:1]))
        ]
    return m


def test_air_heater_duct_identity_and_controller(tmp_path):
    m, b = model(), spec()
    bank_annual.validate(b)
    p = banks.plan(m, b, ["m", "b"], heaters={"Z001"})
    bank = p["banks"][0]
    bank.update(trim_target={"Z001": 0.7}, reset="warmest")
    net = bank["network"]
    part = net["nodes"]["HT001A"]
    up, end = net["ducts"]["US001A"], net["ducts"]["BS001A"]
    assert up["b"] == end["a"] == "HT001A"
    assert up["mm"] == end["mm"] and up["q"] == end["q"]
    assert part["heater_w"] == 500 and part["room"] == "Z001"
    assert up["m"] + end["m"] + part["size"][1] == pytest.approx(1.01)
    path = bank["performance"]["sides"]["S"]["paths"]["S001A"]
    assert path[-2:] == ["US001A", "BS001A"]
    assert (
        net["end_losses"]["S001A"] == bank["rooms"]["Z001"]["terminal"]["face_pa"] + 8
    )
    raw = payload(
        m,
        b,
        dict(nodes=net["nodes"], ducts=net["ducts"], levels=[{}, {}]),
        tmp_path,
        tmp_path,
    )
    ports = raw["families"][raw["nodes"]["HT001A"]["symbol"]][2]
    assert len(ports) == 2 and all(port[-1] == 0 for port in ports)
    text = bank_control.model(m["zones"], [bank], b, [45, 6, 1, 450])
    assert "ZoneVentilation:" not in text and "HVACTemplate" not in text
    assert text.count("EnergyManagementSystem:Program,") == 1
    assert text.count("ZoneHVAC:IdealLoadsAirSystem,Z") == 6
    assert "SET TempZ001 = @Min WantZ001" in text and "SET TempZ002 = @Min" not in text
    assert "SET Contact =" in text
    b["shared_air"]["coil_bypass"] = False
    assert "SET Contact =" not in bank_control.model(
        m["zones"], [bank], b, [45, 6, 1, 450]
    )
    with pytest.raises(ValueError, match="repeated"):
        bank_control.model(m["zones"], [bank, bank], b, [45, 6, 1, 450])
    end["q"] += 22
    with pytest.raises(ValueError, match="flow mismatch"):
        bank_graph.solve(net, bank_rooms.conditions(b), "S")


@pytest.mark.parametrize(
    "bad",
    [
        dict(awake_hours=[9, 9]),
        dict(operating_hours=[10]),
        dict(awake_hours=[False]),
        dict(base_heating_cop=0),
        dict(light_w_m2=20),
        dict(pmv_limit=-1),
        dict(ppd_limit=200),
        dict(zone_timesteps_per_hour=13),
        dict(station=" "),
    ],
)
def test_reject_inconsistent_year(bad):
    b = spec()
    b["simulation"].update(bad)
    with pytest.raises(ValueError):
        bank_annual.validate(b)


def test_unavailable_or_infeasible_heater():
    b = spec()
    m = model()
    b["shared_air"]["electric_trim"]["size_m"][1] = 0.85
    with pytest.raises(ValueError, match="service route"):
        banks.plan(m, b, [1, 2], heaters={"Z001"})
    with pytest.raises(ValueError, match="Unknown revised room"):
        banks.plan(m, b, [1, 2], heaters={"Z007"})
    b["shared_air"]["electric_trim"]["each_w"] = 0
    with pytest.raises(ValueError, match="each_w"):
        bank_annual.validate(b)


def response(choice, passed=False):
    pc = dict(status="pass", fraction=0.9, pmv_p05_p50_p95=[-0.2, 0, 0.2])
    cold = dict(status="fail", fraction=0.65, pmv_p05_p50_p95=[-0.8, -0.6, 0.1])
    zones = {}
    for bank in choice:
        for k, row in bank["rooms"].items():
            has = bool(bank.get("trim_target", {}).get(k))
            bad = k == "Z001" and not passed
            zones[k] = dict(
                unit="AH" + bank["tag"],
                comfort=pc,
                sensitivity=cold if bad else pc,
                issues=["heating"] if bad and not has else [],
                trim_w=500 if has else 0,
                trim_kwh=25 if has else 0,
                people=1,
                supply_lps=row["flow_lps"],
                min_on_lps=10,
                unmet_h=0,
            )
    return dict(
        zones=zones,
        failed={} if passed else {"Z001": ["heating"]},
        status="pass" if passed else "fail",
        sensitivity_review=[] if passed else ["Z001"],
        worst_unmet_h=0 if passed else 150,
        min_comfort=0.9,
        min_sensitivity=0.9 if passed else 0.65,
        hvac_kwh=2200 if passed else 1900,
        systems=dict(x=dict(local_kwh=25)),
        vr_ms=0.1,
        sensitivity_ms=0.2,
    )


def test_feedback_preserves_trials_and_reopened_check(tmp_path, monkeypatch):
    m, b = model(), spec()
    base = banks.plan(m, b, ["m", "b"])
    original = deepcopy(base)

    def simulate(path, rooms, systems, brief, weather, exe):
        return response(systems, passed=path.name == "selective")

    monkeypatch.setattr(bank_annual, "run", simulate)
    study = tmp_path / "run"
    p, record = bank_feedback.compare(m, b, ["m", "b"], base, study, None, None)
    assert record["selected"] == "selective"
    assert original == base
    assert record["attempts"]["modulate"]["trim_target"] == {"Z001": 0.7}
    assert record["attempts"]["selective"]["trim_target"] == {"Z001": 1}
    assert record["attempts"]["flow"]["flow_floors"] == {
        "Z001": base["banks"][0]["rooms"]["Z001"]["flow_lps"] + 5
    }
    for k, v in record["attempts"].items():
        if v["status"] == "infeasible":
            continue
        saved = json.loads((study / (k + ".json")).read_bytes())
        assert {
            code: t
            for unit in saved["banks"]
            for code, t in unit.get("trim_target", {}).items()
        } == v["trim_target"]
    assert "HT001A" in p["banks"][0]["network"]["nodes"]
    with pytest.raises(ValueError, match="after native"):
        bank_feedback.replay(tmp_path / "bad", m["zones"], p, p, b, None, None, record)
    doc = bank_sheet.controls(
        m, dict(rooms=m["zones"]), dict(p, annual=response(p["banks"], True))
    )
    drawing_document.validate(doc)
    assert doc["sheet"]["not_to_scale"] is True
    assert any(e.get("text") == "M-601    /    NTS" for e in doc["entities"])
    assert sum(e.get("text") == "HT001A" for e in doc["entities"]) == 2


def test_no_authority_for_terminal_heat_retains_original(tmp_path, monkeypatch):
    m, b = model(), spec()
    del b["shared_air"]["electric_trim"]
    monkeypatch.setattr(
        bank_annual, "run", lambda out, rooms, systems, *args: response(systems)
    )
    base = banks.plan(m, b, [1, 2])
    path = tmp_path / "study"
    p, record = bank_feedback.compare(m, b, [1, 2], base, path, None, None)
    assert p is None and record["status"] == "hold"
    assert "trim" not in record["attempts"] and (path / record["rollback"]).exists()
    assert bank_feedback.hold(path)["construction_approved"] is False


@pytest.mark.parametrize("fault", ["mass", "supply", "humidity", "gains", "outdoor"])
def test_sql_mismatch_fails_before_acceptance(fault):
    m, b = model(), spec()
    r = m["zones"][0]
    v = program.requirements(r, b, central=True)
    q = dict(Supply=np.array([16.0]), Humidity=np.array([0.008]))

    def val(key, name, unit=None):
        return np.array(
            [
                {
                    program.SENSIBLE: 3600 * v["sensible_w"]
                    + (100 if fault == "gains" else 0),
                    program.LATENT: 3600 * v["latent_w"],
                    "System Node Mass Flow Rate": 0.09 if fault == "mass" else 0.12,
                    "System Node Humidity Ratio": 0.009
                    if fault == "humidity"
                    else 0.008,
                    "System Node Temperature": 17 if fault == "supply" else 16,
                }[name]
            ]
        )

    on = np.array([True])
    with pytest.raises(ValueError, match="mismatch|shortfall"):
        bank_annual.room_summary(
            r,
            dict(flow_lps=100),
            q,
            val,
            b,
            np.array([1]),
            on,
            on,
            0.01 if fault == "outdoor" else 0.2,
            0,
        )


def test_readonly_review_replays_each_selection_without_file_writes(
    tmp_path, monkeypatch
):
    from bsa.plant import bank_review
    from bsa.mcp_worker import OPERATIONS

    assert "bsa.plant.bank_review.run" in OPERATIONS
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root, safe = bank_review.inside(tmp_path)
    with pytest.raises(ValueError, match="external evidence"):
        safe(ROOT / "AGENTS.md")
    b, m = spec(), model()
    source = banks.plan(m, b, [1, 2])

    def fixed(path, rooms, units, *args):
        return response(units, passed=path.name == "selective")

    monkeypatch.setattr(bank_annual, "run", fixed)
    study = root / "revision"
    selected, decisions = bank_feedback.compare(m, b, [1, 2], source, study, None, None)
    before = {p.name: p.stat().st_mtime_ns for p in study.iterdir()}

    def restore(path, plan):
        bank_review.check_json(safe(path), plan)
        return response(plan["banks"], passed=path.stem == "selective")

    new, c = bank_feedback.compare(m, b, [1, 2], source, study, review=restore)
    assert decisions == c and selected == new
    assert before == {p.name: p.stat().st_mtime_ns for p in study.iterdir()}
    (study / "trim.json").write_text("{}")
    with pytest.raises(ValueError, match="trim.json"):
        bank_feedback.compare(m, b, [1, 2], source, study, review=restore)
