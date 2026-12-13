import hashlib
import json
from pathlib import Path
import sqlite3
import numpy as np
import pytest
from bsa.roomair import design, comfort, annual, energy

base = Path(__file__).resolve().parents[1]


@pytest.fixture()
def b():
    return json.loads((base / "benchmarks/roomair/brief.json").read_text())


def single():
    return dict(
        building="fixture",
        elements=[
            dict(
                id="1",
                z=0,
                h=2.7,
                unit="U",
                floor="F",
                category="area",
                usage="RESIDENTIAL",
                kind="ROOM",
                wkt="POLYGON ((0 0, 4 0, 4 3, 3 3, 3 4, 0 4, 0 0))",
            )
        ],
    )


def test_source_regression():
    p = Path(comfort.__file__).with_name("comfort.LICENSE")
    assert (
        hashlib.sha256(p.read_bytes()).hexdigest()
        == json.loads(p.with_name("upstream.json").read_text())["sha256"]["LICENSE"]
    )
    # Independent values from the pinned scalar Fanger implementation.
    a, c = comfort.pmv_ppd([18, 27], 23, 0.2, 50, 1.1, 0.6)
    assert a == pytest.approx([-1.841962971355959, -0.04287291703706318], abs=1e-9)
    a, c = comfort.pmv_ppd(25, 25, 0.1, 50, 1.2, 0.5)
    assert [float(a), float(c)] == pytest.approx([0.08413731, 5.14658705], abs=1e-7)
    assert np.isnan(comfort.pmv_ppd(31, 25, 0.1, 50, 1, 0.5)[0])


def test_denominator(b):
    c = annual.comfort(
        np.array([25, 33]),
        np.array([25, 25]),
        np.array([50, 50]),
        np.array([6, 6]),
        np.array([True, True]),
        b["simulation"],
        0.1,
    )
    assert (
        c["unavailable_hours"] == 1 and c["fraction"] == 0.5 and c["status"] == "fail"
    )


def test_capacity_and_pressure(b):
    load = dict(cooling_w=1800, sensible_w=1200, latent_w=600, heating_w=1000)
    assert design.choose(load, b)[0] == "FDXM35F9"
    load["heating_w"] = 8000
    with pytest.raises(ValueError):
        design.choose(load, b)
    assert design.diffuser(0.4719474432 * 273, 254, b["tmra"]) == pytest.approx(
        [9 * 0.3048, 0.033 * 249.08891]
    )
    with pytest.raises(ValueError):
        design.diffuser(200, 254, b["tmra"])
    b["limits"]["return_pa"] = 100
    with pytest.raises(ValueError):
        design.hydraulic(b["devices"][0], 1.8, b)


def test_room(b):
    r = design.prepare(single(), b)[0]["rooms"][0]
    t = design.plan(single(), b, [])["rooms"][0]
    assert r["net_area_m2"] == 15 and r["facade_m"] == 16
    assert t["spare_pa"] > 0 and t["coverage"] > 0.85 and t["geometry_screen"]
    with pytest.raises(ValueError):
        design.performance(r, b, b["devices"][0], [3.7, 3.7, 2, 3.7])
    with pytest.raises(ValueError):
        design.performance(dict(r, h=2.2), b, b["devices"][0], t["coords"])
    with pytest.raises(ValueError):
        energy.idf([dict(r, key="X;bad")], [t], b, [1, 2, 3, 4], 0.4)


def test_incomplete_energy_evidence(tmp_path, b):
    with sqlite3.connect(":memory:") as db:
        db.execute(
            "CREATE TABLE Time (TimeIndex,Year,Month,Day,Hour,IntervalType,Interval,WarmupFlag)"
        )
        with pytest.raises(ValueError, match="calendar"):
            annual.calendar(db)
    sample = tmp_path / "weather.epw"
    sample.write_bytes(b"bad")
    with pytest.raises(ValueError, match="hash"):
        energy.weather(sample, b)
    with pytest.raises(ValueError):
        energy.fixed_flow("autosize, !- Unknown", {"Z001": 1})


def test_independent_proposal_and_port_rejection(b):
    import runpy
    from bsa.roomair import native

    m = single()
    levels = design.prepare(m, b)
    rooms = design.flatten(levels)
    packet = design.plan(m, b, ["m", "b"])
    judge = runpy.run_path(str(base / "benchmarks/roomair/judge.py"))["review"]
    m["zones"] = rooms
    assert judge(m, b, packet, ["m", "b"])["passed"]
    proposal = packet["rooms"]
    rows = native.checked(rooms, proposal, b)
    proposal[0]["t50_m"] += 0.02
    assert "Z001 air" in judge(m, b, packet, ["m", "b"])["failures"]
    with pytest.raises(ValueError, match="t50_m"):
        native.checked(rooms, proposal, b)
    a = native.system(m, levels, rows, b)
    items = {
        k: dict(
            uid=k,
            mark=k,
            pinned=False,
            ports=[],
            xyz=node["xyz"],
            writable_flow=True,
            airflow=round(rows[0]["q_lps"] * 3.6, 4),
            rotation=node["angle"],
            selection=node["selection"],
        )
        for k, node in a["nodes"].items()
    }
    for k, d in a["ducts"].items():
        items[k] = dict(
            uid=k,
            mark=k,
            pinned=False,
            ports=[],
            system="AT-" + d["circuit"],
            m=rows[0]["duct_m"] / 2,
            q=d["q"],
            mm=d["mm"],
        )
        for side, end, forward in [("a", "start", True), ("b", "end", False)]:
            for x, y, sign in [(k, d[side], forward), (d[side], k, not forward)]:
                items[x]["ports"].append(
                    dict(
                        owners=[y],
                        connected=True,
                        xyz=d[end],
                        direction="In" if sign else "Out",
                        flow=d["q"],
                        mm=d["mm"],
                    )
                )
    receipt = dict(
        editable=len(items),
        views=["Plan", "Schedule"],
        fields=["Mark", "System Name", "Diameter", "Flow", "Length"],
        survey=dict(areas={"Z001": 15}, context=[]),
        items=items,
        labels=["Z001   D254\r478.8 m3/h"],
    )
    assert native.audit(a, rooms, rows, b, receipt)[0]["geometry_screen"]
    items["BS001"]["q"] += 1
    with pytest.raises(ValueError, match="Duct BS001"):
        native.audit(a, rooms, rows, b, receipt)
    items["BS001"]["q"] -= 1
    items["U001"]["ports"][0]["owners"] = []
    with pytest.raises(ValueError, match="Physical port"):
        native.audit(a, rooms, rows, b, receipt)
