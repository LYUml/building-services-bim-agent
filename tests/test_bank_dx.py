"""Development data for shared-air reversible outdoor pairs."""

import math
from copy import deepcopy
import pytest
import shapely as sh

from bsa.plant import bank_drain, bank_dx, bank_erq


def task():
    return dict(
        loads=dict(latent_heat=2500000),
        shared_air=dict(
            clearance_m=0.025,
            units=[
                dict(id="A", cooling_kw=11.4, heat_kw=10.4, resistance_reheat_kw=5.0)
            ],
            condensate=dict(
                basis="assumption",
                source="Study",
                boundary="trapped_outlet_to_proposed_air_break",
                tap_above_base_m=0.19,
                runs_m=[0.9],
                receiver_access_m=0.3,
                grade=0.02,
                density_kg_m3=1000,
                manning_n=0.011,
            ),
            heat_rejection=dict(
                basis="assumption",
                source="Development",
                boundary="paired_erq_on_open_platform",
                cooling_fraction=0.82,
                heating_fraction=0.65,
                window_limit_dba=55,
                near_field_m=4.0,
                hood_separation_m=4.0,
                clearance_m=1.3,
                runs_m=[5, 7, 9],
                first_tap_m=0.38,
                line_pitch_m=0.15,
                internal_liquid_m=1.0,
                coils={
                    "A": dict(
                        cooling_kw=14.0, heating_kw=16.0, volume_l=2.35, design_mpa=4.0
                    )
                },
            ),
        ),
    )


def bank(key="A", x=0.0):
    n = dict(
        kind="AHU",
        xyz=[x, 0, 3.0],
        size=[1.5, 2.0, 1.9],
        angle=0.0,
        selection="A",
        floor=0,
    )
    return dict(tag=key, unit="A", network=dict(nodes={"AH" + key: n}, ducts={}))


def scene(x=0, y=0):
    return dict(
        elements=[
            dict(
                id="W1",
                kind="WINDOW",
                wkt=sh.box(x - 0.2, y - 0.1, x + 0.2, y + 0.1).wkt,
                z=2.0,
                h=1.78,
            )
        ]
    )


def route(b, units, m, obstacles=None):
    return bank_dx.routes(units, b, obstacles or [], bank_dx.site(m, b["shared_air"]))


def test_compatible_series_and_rounding_use_both_ratings():
    air = task()["shared_air"]
    rows = bank_erq.products(air)["A"]
    assert [r["model"] for r in rows] == ["ERQ125A7W1B", "ERQ200A7W1B", "ERQ250A7W1B"]
    assert rows[0]["gas_wall_mm"] == 0.99
    assert bank_erq.inventory(rows[0], 5, 1)["study_total_kg"] == 6.6
    for run in (4.99, 49.1):
        with pytest.raises(ValueError, match="length"):
            bank_erq.inventory(rows[0], run, 1)
    air["units"][0]["heat_kw"] = 10.6
    with pytest.raises(ValueError, match="limits"):
        bank_erq.products(air)


@pytest.mark.parametrize(
    "key,bad",
    [
        ("cooling_fraction", 1.1),
        ("heating_fraction", True),
        ("source", " "),
        ("internal_liquid_m", 5.1),
        ("runs_m", []),
        ("window_limit_dba", math.nan),
        ("coils", {}),
        ("clearance_m", 0),
    ],
)
def test_missing_conditions_hold(key, bad):
    air = task()["shared_air"]
    air["heat_rejection"][key] = bad
    with pytest.raises(ValueError):
        bank_erq.products(air)


@pytest.mark.parametrize(
    "key,bad",
    [("cooling_kw", 10), ("design_mpa", 3.8), ("volume_l", 1.97), ("heating_kw", 17.4)],
)
def test_wrong_coil_rejected(key, bad):
    air = task()["shared_air"]
    air["heat_rejection"]["coils"]["A"][key] = bad
    with pytest.raises(ValueError):
        bank_erq.products(air)


def test_coincident_sound_changes_the_layout():
    b = task()
    cfg = b["shared_air"]["heat_rejection"]
    cfg["window_limit_dba"] = 49.5
    units = [bank("A", -2), bank("B", 2)]
    one = route(b, units[:1], scene())["heat_rejection"]
    assert one["pairs"]["AHA"]["inventory"]["external_m"] == 5
    both = route(b, units, scene())["heat_rejection"]
    assert any("sound" in k for k in both["rejected"])
    assert sum(v["inventory"]["external_m"] for v in both["pairs"].values()) > 10
    sums = both["acoustics"]
    assert 48 < sums["peak_dba"] <= 49.5
    assert sums["peak_dba"] == pytest.approx(
        10
        * math.log10(
            sum(
                2 * 10 ** ((72 - 11) / 10) / math.dist((0, 0, 2.89), v["xyz"]) ** 2
                for v in both["pairs"].values()
            )
        )
    )
    cfg["runs_m"] = [5]
    with pytest.raises(ValueError, match="sound"):
        route(b, units, scene())


def test_reposition_on_upper_obstruction_and_keep_gravity_access():
    b = task()
    overhead = ("Projection", sh.box(-3, 5, 3, 15), 9.0, 11.0)
    units = [bank()]
    selected = route(b, units, scene(), [overhead])
    pair = selected["heat_rejection"]["pairs"]["AHA"]
    assert pair["sign"] == -1
    assert selected["condensate"]["lines"]["AHA"]["sign"] == 1
    assert "Projection" in str(selected["heat_rejection"]["rejected"])
    with pytest.raises(ValueError, match="receptors"):
        route(b, units, dict(elements=[]))


def test_dual_domain_payload_and_reopened_pair():
    b = task()
    units = [bank()]
    m = scene()
    plan = dict(banks=units, **route(b, units, m))
    keep = deepcopy(plan)
    a = dict(nodes=units[0]["network"]["nodes"])
    job = bank_dx.install(bank_drain.install(a, plan, b), plan)
    assert plan == keep
    assert len(job["nodes"]["AHA"]["pipe_ports"]) == 3
    pipes = job["services"]["pipes"]
    assert set(pipes) == {"GAHA", "LAHA", "CAHA"}
    assert pipes["GAHA"]["bore_mm"] == pytest.approx(13.92)
    assert pipes["LAHA"]["b"] == pipes["GAHA"]["b"] == "OAHA"
    outdoor = job["services"]["equipment"]["OAHA"]
    items = {k: dict(v, m=math.dist(v["start"], v["end"])) for k, v in pipes.items()}
    items["OAHA"] = dict(xyz=outdoor["xyz"], comment=outdoor["selection"])
    dx = bank_dx.review(m, b, units, plan, items)
    assert (
        dx["pairs"] == keep["heat_rejection"]["pairs"] and not dx["verified_capacity"]
    )
    for name, change in [
        ("GAHA", dict(m=8)),
        ("OAHA", dict(comment="wrong")),
        ("LAHA", dict(bore_mm=10)),
    ]:
        with pytest.raises(ValueError):
            bank_dx.review(
                m, b, units, plan, {**items, name: dict(items[name], **change)}
            )


def test_reselection_move_and_missing_condenser_on_revision():
    b = task()
    units = [bank()]
    dx = route(b, units, scene())["heat_rejection"]
    base = dict(units={"AHA": {}}, pairs=bank_dx.detail(dx))
    revised = deepcopy(base)
    assert bank_dx.effects(base, revised) == {"AHA": "Retained"}
    revised["pairs"]["AHA"]["run_m"] += 1
    assert bank_dx.effects(base, revised) == {"AHA": "Revised"}
    revised["pairs"]["AHA"]["model"] = "other"
    assert bank_dx.effects(base, revised) == {"AHA": "Reselected"}
    revised["pairs"].clear()
    with pytest.raises(ValueError, match="Incomplete"):
        bank_dx.effects(base, revised)


def test_short_step_limits_and_occupied_interventions():
    import sqlite3
    import numpy as np
    from bsa.plant import bank_startup
    from contextlib import closing

    b = task()
    u = b["shared_air"]["units"][0]
    settings = dict(awake_hours=[9, 10])
    signals = {k: np.zeros(8760) for k in [*bank_startup.RATINGS, "Limited"]}
    signals["Limited"][5] = 0.1
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
        CREATE TABLE ReportExtendedData(ReportDataIndex,MaxValue,MaxMonth,MaxDay,MaxHour,MaxStartMinute,MaxMinute);
        CREATE TABLE ReportData(ReportDataIndex,ReportDataDictionaryIndex);
        CREATE TABLE ReportDataDictionary(ReportDataDictionaryIndex,Name,KeyValue,Units,ReportingFrequency);
        """)
        for j, k in enumerate(bank_startup.RATINGS):
            db.execute(
                "INSERT INTO ReportDataDictionary VALUES(?,?,'EMS','W','Run Period')",
                (j, "AHA " + k),
            )
            db.execute("INSERT INTO ReportData VALUES(?,?)", (j, j))
            db.execute(
                "INSERT INTO ReportExtendedData VALUES(?,?,8,1,5,1,10)", (j, 5500.0)
            )

        def measure():
            return bank_startup.measure(db, "AHA", u, signals, settings)

        result = measure()
        assert result["limited_h"] == 0.1
        assert result["component_peaks"]["Reheat"]["kw"] == 5.5
        comparison = dict(systems={"AHA": dict(result, issues=["capacity"])})
        assert not bank_startup.trigger(b, comparison)
        b["shared_air"]["coil_bypass"] = True
        assert bank_startup.trigger(b, comparison) == {"AHA": result["component_peaks"]}
        signals["Limited"][8] = 0.025
        with pytest.raises(ValueError, match="outside preconditioning"):
            measure()
        signals["Limited"][8] = 0
        signals["Cooling"][7] = 6000
        with pytest.raises(ValueError, match="Invalid"):
            measure()
        db.execute("DELETE FROM ReportExtendedData")
        with pytest.raises(ValueError, match="Missing"):
            measure()


def test_no_common_route_can_recover_only_from_authorized_prior_groups(monkeypatch):
    from bsa.roomair import thermal_loads
    from bsa.plant import banks, bank_response, bank_revision

    b = task()
    model = dict(
        zones=[dict(id="a", key="New"), dict(id="b", key="Keep")],
        ifc_rooms=dict(a=dict(guid="A"), b=dict(guid="B")),
    )

    def duty(n):
        return dict(
            program=dict(use="office", people=n, outdoor_lps=6 * n),
            cooling_w=200 * n,
            heating_w=100,
        )

    baseline = dict(
        rooms={
            k: dict(
                requirements=bank_revision.requirements(duty(2), 12),
                unit="AHnorth",
                control=dict(reset="warmest", trim=None),
            )
            for k in "AB"
        }
    )
    source = deepcopy(baseline)
    basis = dict(previous=baseline, previous_issue_sha256="old")

    def fail(*args):
        raise banks.NoServiceRoute("Volume range")

    def retry(*args, zoning):
        assert zoning == dict(
            owners={"New": "AHnorth", "Keep": "AHnorth"}, assist=["Keep"]
        )
        return dict(banks=[])

    monkeypatch.setattr("bsa.plant.bank_plan.plan", fail)
    monkeypatch.setattr("bsa.plant.bank_recovery.restore", retry)
    monkeypatch.setattr(
        thermal_loads, "duty", lambda room, b, **kw: duty(7 if room["id"] == "a" else 2)
    )
    for previous in (basis, None):
        with pytest.raises(banks.NoServiceRoute, match="Volume"):
            bank_response.initial_plan(model, b, [], previous)
    b["shared_air"]["electric_trim"] = {}
    with pytest.raises(banks.NoServiceRoute, match="Volume"):
        bank_response.initial_plan(model, b, [], None)
    plan = bank_response.initial_plan(model, b, [], basis)
    assert plan["route_recovery"]["rejected"] == "Volume range"
    assert plan["route_recovery"]["previous_issue_sha256"] == "old"
    assert baseline == source
    monkeypatch.setattr(thermal_loads, "duty", lambda *a, **kw: duty(2))
    with pytest.raises(banks.NoServiceRoute, match="Volume"):
        bank_response.initial_plan(model, b, [], basis)
    model["ifc_rooms"]["b"]["guid"] = "A"
    with pytest.raises(ValueError, match="identity"):
        bank_response.initial_plan(model, b, [], basis)


def exterior():
    b = task()
    unit = bank("R")
    nodes = unit["network"]["nodes"]
    for port, y in (("OA", -1), ("EA", 1)):
        nodes[port + "R"] = dict(
            kind="hood", selection=port, xyz=[-2, y, 3], size=[0.6] * 3
        )
    cfg = b["shared_air"]["heat_rejection"]
    a = cfg["outdoor_sound"] = dict(
        limit_dba=55,
        reserve_db=2,
        by_unit=dict(
            A=dict(
                basis="design_limit",
                source="Procurement assumption",
                casing=65,
                intake=65,
                relief=65,
            )
        ),
    )
    return b, unit, cfg, a


def test_exterior_terminals_joint_budget_relocates_pair():
    from bsa.plant import bank_dx_sheet

    b, u, cfg, a = exterior()
    m = scene(5)

    def trial():
        return route(b, [u], m)["heat_rejection"]

    initial = trial()
    data = initial["combined"]
    assert set(data["sources"]) == {"AHR", "OAR", "EAR", "OAHR"}
    assert not data["field_verified"]
    receiver = data["windows"][0]
    expected = 10 * math.log10(
        sum(
            10 ** (0.1 * row["lwa"])
            / (2 * math.pi * math.dist(row["xyz"], receiver["xyz"]) ** 2)
            for row in data["sources"].values()
        )
    )
    assert data["peak_dba"] == pytest.approx(expected, abs=1e-8)
    assert data["headroom_db"] == pytest.approx(53 - expected)
    assert initial["pairs"]["AHR"]["inventory"]["external_m"] == 5
    a["reserve_db"] = 55 - expected + 0.02
    moved = trial()
    assert moved["pairs"]["AHR"]["inventory"]["external_m"] == 7
    assert moved["combined"]["peak_dba"] < expected - 0.02
    assert "combined sound" in str(moved["rejected"])
    assert list(bank_dx_sheet.sheets(dict(heat_rejection=moved))) == ["M-401", "M-701"]
    cfg["runs_m"] = [5]
    with pytest.raises(ValueError, match="sound"):
        trial()


@pytest.mark.parametrize(
    "bad",
    [
        dict(casing=True),
        dict(intake=float("nan")),
        dict(relief=-10),
        dict(basis="measured"),
        dict(source=""),
        dict(extra=9),
    ],
)
def test_invalid_terminal_sound_powers(bad):
    b, u, cfg, a = exterior()
    a["by_unit"]["A"].update(bad)
    with pytest.raises(ValueError, match="sound"):
        bank_erq.products(b["shared_air"])


def test_exterior_clearance_and_changing_source_evidence():
    from bsa.plant import bank_exterior

    b, u, cfg, a = exterior()
    with pytest.raises(ValueError, match="near field"):
        route(b, [u], scene(-2, 1))
    model = scene(5)
    data = route(b, [u], model)["heat_rejection"]["combined"]
    check = deepcopy(data)
    bank_exterior.compare(check, data)
    check["windows"][0]["contributions_dba"]["OAR"] = math.nan
    with pytest.raises(ValueError, match="reopening"):
        bank_exterior.compare(check, data)
    check = deepcopy(data)
    check["sources"]["EAR"]["xyz"][1] += 0.01
    with pytest.raises(ValueError, match="source"):
        bank_exterior.compare(check, data)
    a["by_unit"]["A"]["casing"] = 86
    with pytest.raises(ValueError, match="budget"):
        route(b, [u], model)
    del u["network"]["nodes"]["EAR"]
    with pytest.raises(ValueError, match="Incomplete"):
        route(b, [u], model)


def test_no_reheat_limit_no_authoring():
    b = task()
    del b["shared_air"]["units"][0]["resistance_reheat_kw"]
    with pytest.raises(ValueError, match="reheat"):
        bank_erq.products(b["shared_air"])


def test_disclose_pending_manufacturer_and_site_checks():
    from bsa.roomair.transmittal import review_items

    result = bank_dx.summary(route(task(), [bank()], scene()))
    info = dict(units=1, native_review=dict(condensate_routes=1), **result)
    evidence = review_items(info, system="shared")["shared_services"]
    assert evidence["refrigerant_pairs"] == 1
    assert (
        not evidence["field_verified"]
        and not evidence["heat_rejection"]["capacity_confirmed"]
    )
    info["heat_rejection"]["refrigerant_pairs"] = 0
    with pytest.raises(ValueError, match="Incomplete"):
        review_items(info, system="shared")
