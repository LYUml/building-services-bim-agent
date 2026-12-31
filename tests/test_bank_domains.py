"""Thermal separation is an explicit design assumption. It cannot repair a coupled floor."""

from copy import deepcopy
import sqlite3

import numpy as np
import pytest

from bsa.plant import bank_domains as d, bank_history, bank_season


def floor(x=-1):
    """Facing rectangles, west surface facing east. Other zone normally behind it."""
    return f"""GlobalGeometryRules,UpperLeftCorner,CounterClockWise,World;
Zone,P;
Zone,Q;
ZoneHVAC:EquipmentConnections,P,PEquip,PInlet,,PZone,PReturn;
ZoneHVAC:EquipmentConnections,Q,QEquip,QInlet,,QZone,QReturn;
BuildingSurface:Detailed,Outer,Wall,Wall,P,,Outdoors,,SunExposed,WindExposed,,4,0,0,3,0,0,0,0,2,0,0,2,3;
BuildingSurface:Detailed,Inner,Wall,Shared,Q,,Adiabatic,,NoSun,NoWind,,4,{x},0,3,{x},0,0,{x},2,0,{x},2,3;
FenestrationSurface:Detailed,W,Window,Window,Outer,,,,1,4,0,1,2,0,1,1,0,2,1,0,2,2;
"""


def test_only_independent_explicit_groups(monkeypatch):
    assert not d.enabled({}) and not d.enabled({"thermal_domains": "floor"})
    assert d.enabled({"thermal_domains": d.POLICY})
    with pytest.raises(ValueError):
        d.enabled({"thermal_domains": "per_room"})
    monkeypatch.setattr(d.bank_control, "model", lambda *a: floor())
    rooms = [{"key": "P"}, {"key": "Q"}]
    banks = [dict(tag="01E", rooms={"P": {}}), dict(tag="02W", rooms={"Q": {}})]
    groups, count = d.domains(rooms, banks, {}, None)
    assert count == 1 and groups == {
        "AH01E": ([rooms[0]], [banks[0]]),
        "AH02W": ([rooms[1]], [banks[1]]),
    }
    for invalid in (
        banks[:1],
        banks * 2,
        [banks[0], dict(tag="../2", rooms={"Q": {}})],
        banks + [dict(tag="03W", rooms={"P": {}})],
        banks + [dict(tag="03E", rooms={})],
    ):
        with pytest.raises(ValueError):
            d.domains(rooms, invalid, {}, None)
    with pytest.raises(ValueError, match="shading"):
        d.check_faces(floor(3), {"P": "West", "Q": "East"})
    assert d.check_faces(floor(3), {"P": "West", "Q": "West"}) == 1


@pytest.mark.parametrize(
    "a,b",
    [
        ("Adiabatic", "Surface"),
        ("World", "Relative"),
        ("Zone,Q;", "Zone,Q,30;"),
        ("SunExposed", "NoSun"),
        ("PEquip", "QEquip"),
        ("PReturn", "QReturn"),
        ("Window,Outer", "Window,Inner"),
        ("QReturn;", "QReturn;\nZoneMixing,t;"),
        ("Zone,P;", "Shading:Site:Detailed,North;"),
        ("Zone,Q;", "AirflowNetwork:MultiZone:Zone,Q;"),
        (",0,2,3;", ",nan,2,3;"),
        ("Zone,Q;", "Zone,Q;\nZone,Q;"),
    ],
)
def test_reject_coupling_or_unverifiable_faces(a, b):
    with pytest.raises(ValueError):
        d.check_faces(floor().replace(a, b), {"P": "A", "Q": "B"})


def part(tag, k, when):
    e = np.zeros(8760)
    e[when] = 7
    zone = dict(
        unit=tag,
        issues=[],
        unmet_h=0,
        comfort=dict(fraction=1),
        sensitivity=dict(fraction=1, status="pass"),
    )
    return dict(
        hours=8760,
        occupied_h=100,
        operating_h=150,
        zone_steps=60,
        vr_ms=0.1,
        sensitivity_ms=0.2,
        measured_airflow=False,
        product_verified=False,
        construction_approved=False,
        area_m2=4,
        systems={tag: dict(issues=[])},
        zones={k: zone},
        hvac_kwh=7,
        hvac_peak_hour_kw=7,
        hvac_by_month_kwh=[7] + [0] * 11,
        lights_plugs_kwh=1,
        scope_kwh=8,
        warnings=[],
        failed={},
        status="pass",
        sensitivity_review=[],
    ), e


@pytest.mark.parametrize("hour,peak", [(1, 7), (0, 14)])
def test_coincident_peak_preserves_room_evidence(hour, peak):
    a = part("A", "P", 0)
    b = part("B", "Q", hour)
    b[0]["zones"]["Q"]["comfort"]["fraction"] = 0.86
    b[0]["zones"]["Q"]["unmet_h"] = 5
    components = {"A": a, "B": b}
    r = d.combine(components, 2)
    assert (r["hvac_peak_hour_kw"], r["hvac_kwh"], r["scope_kwh"]) == (peak, 14, 16)
    assert r["min_comfort"] == 0.86 and r["worst_unmet_h"] == 5
    assert not r["measured_airflow"] and r["status"] == "pass"
    b[0].update(warnings=["case"], status="review")
    assert d.combine(components, 2)["status"] == "review"
    a[0]["zones"]["P"]["sensitivity"].update(fraction=0.1, status="fail")
    a[0].update(status="fail", sensitivity_review=["P"])
    r = d.combine(components, 2)
    assert (
        r["status"] == "fail"
        and r["sensitivity_review"] == ["P"]
        and r["warnings"] == ["case"]
    )


@pytest.mark.parametrize(
    "error",
    [
        "missing",
        "hour",
        "zone",
        "owner",
        "system",
        "double",
        "month",
        "nan",
        "negative",
        "decision",
        "missing_fault",
    ],
)
def test_no_passing_partial_results(error):
    row, profile = part("B", "Q", 2)
    if error == "missing":
        profile = profile[1:]
    if error == "hour":
        row["zone_steps"] = 12
    if error == "zone":
        row["zones"] = {}
    if error == "owner":
        row["zones"]["Q"]["unit"] = "A"
    if error == "system":
        row["systems"] = {}
    if error == "double":
        row["zones"]["P"] = deepcopy(row["zones"]["Q"])
    if error == "month":
        row["hvac_by_month_kwh"] = [0] * 12
    if error == "nan":
        profile[2] = float("nan")
    if error == "negative":
        profile[2:4] = [-1, 8]
    if error == "decision":
        row["status"] = "fail"
    if error == "missing_fault":
        row["systems"]["B"]["issues"].append("capacity")
    with pytest.raises(ValueError):
        d.combine({"A": part("A", "P", 1), "B": (row, profile)}, 2)


@pytest.mark.parametrize("domain", [False, True])
def test_profile_source_is_never_created_or_opened_for_writing(monkeypatch, tmp_path, domain):
    sim = {"thermal_domains": d.POLICY} if domain else {}
    folder = tmp_path / "AH01W" if domain else tmp_path
    folder.mkdir(exist_ok=True)
    source = folder / "eplusout.sql"
    selected = {"Q": {"unit": "AH01W"}, "P": {"unit": "AH01W"}}
    with pytest.raises(sqlite3.OperationalError):
        list(bank_history.profiles(tmp_path, sim, selected))
    assert not source.exists()
    source.touch()
    visits = []

    def inspect(con):
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            con.execute("CREATE TABLE forbidden (id INTEGER)")
        visits.append(con)
        return 123

    monkeypatch.setattr(bank_history.hourly_meters, "series", inspect)
    assert list(bank_history.profiles(tmp_path, sim, selected)) == [("P", 123), ("Q", 123)]
    assert len(visits) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        visits[0].execute("SELECT 1")
    assert source.read_bytes() == b""


def test_only_read_the_assigned_domain_once_per_reset(monkeypatch, tmp_path):
    opened = []

    def read(folder, tag):
        opened.append(tag)
        return tag, (1, 2, 3, 4, 5)

    with pytest.raises(ValueError):
        d.series(tmp_path, "../AH")
    monkeypatch.setattr(bank_history, "series", read)
    selected = {"Q": {"unit": "AH02E"}, "P": {"unit": "AH01W"}, "R": {"unit": "AH01W"}}
    data = dict(
        bank_season.profiles(tmp_path, dict(thermal_domains=d.POLICY), selected)
    )
    assert sorted(opened) == ["AH01W", "AH02E"]
    assert data["P"] == data["R"] and data["Q"] != data["R"]
