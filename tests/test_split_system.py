import json
from pathlib import Path
import math
import pytest
import numpy as np
from bsa.split_system import performance as perf, sound

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def b():
    return json.loads((ROOT / "benchmarks/split-system/brief.json").read_bytes())


def test_energetic_and_spreading():
    assert sound.dbsum([60, 60]) == pytest.approx(63.01029996)
    assert np.allclose(sound.dbsum([[50, 50], [40, 40]], axis=1), [53.0103, 43.0103])
    assert sound.dbsum([-8000, -8000]) == pytest.approx(-7996.9897)
    assert np.allclose(sound.divergence_attenuation([1, 10, 100]), [11.0, 31.0, 51.0])
    with pytest.raises(ValueError):
        sound.divergence_attenuation([0])
    with pytest.raises(ValueError):
        sound.dbsum([math.nan])


def test_balanced_curve_and_pressure(b):
    for d in b["devices"]:
        air = perf.air(d, 1.72, b)
        assert air["status"] == "pass" and not air["field_verified"]
        assert air["balanced_lps"] == pytest.approx(d[5])
        assert air["dirty_lps"] < d[5]
        assert air["t150_m"] < air["t100_m"] < air["t50_m"]
        assert abs(air["fan_pa"] - d[6]) < 1.0
        assert air["path_pa"] + air["trim_pa"] == pytest.approx(air["fan_pa"])
    # H-duty marker at 8.7 m3/min and 30 Pa, Daikin 3D081327C.
    air = perf.air(b["devices"][0], 1.72, b)
    assert air["fan_pa"] == pytest.approx(30, abs=0.1)
    assert air["unbalanced_lps"] > 145
    assert perf.air(b["devices"][2], 1.72, b)["unbalanced_lps"] is None
    b["limits"]["k"] = 100
    with pytest.raises(ValueError, match="balancing"):
        perf.air(b["devices"][0], 1.72, b)


def test_charge_and_fall(b):
    p = perf.DATA["devices"]["FDXM25F9"]
    assert perf.refrigerant(p, 10, 10, 5)["charge_kg"] == 0.76
    assert perf.refrigerant(p, 15, 15, 5)["charge_kg"] == 0.86
    for distances in [(1.0, 1.0, 0), (15, 15, 16), (21.0, 20.0, 2), (15, 21, 2)]:
        with pytest.raises(ValueError):
            perf.refrigerant(p, *distances)
    with pytest.raises(ValueError):
        perf.drainage(5, 0.049, 2450, b)
    with pytest.raises(ValueError):
        perf.drainage(5, -0.05, 2450, b)
    s = perf.drainage(5, 0.05, b["loads"]["latent_heat"] * 0.001, b)
    assert s["peak_lph"] == pytest.approx(3.6)
    assert not s["downstream_verified"] and s["capacity_lph"] > 30
    b["split"]["pump_design_lph"] = 500
    assert perf.drainage(5, 0.05, 2450, b)["status"] == "fail"


def test_noise_identifies_the_exposed_window(b):
    source = dict(xyz=[0, 0, 0], cooling_lwa=58)
    rooms = [dict(id="far", xyz=[10, 0, 0]), dict(id="close", xyz=[1, 0, 0])]
    v = sound.review(dict(a=source, b=source), rooms, b["split"])
    assert v["critical"] == "close" and v["worst_dba"] == pytest.approx(53.0206)
    assert sound.review(dict(a=source), [], b["split"])["status"] == "review"
    b["split"]["window_dba"] = 51
    assert sound.review(dict(a=source, b=source), rooms, b["split"])["status"] == "fail"


def test_field_cooling_control():
    from bsa.split_system import field
    from copy import deepcopy

    r = {"key": "Z001", "wkt": "POLYGON ((0 0, 4 0, 4 4, 0 4, 0 0))"}
    s = dict(
        rooms={"Z001": dict(air=dict(target_lps=145, fan_pa=30))},
        noise={"L1": dict(receivers=[dict(id="win", xyz=[0, 1, 2])])},
    )
    refs = {k + "001": dict(uid=k) for k in "SRUO"}
    t = field.template(
        [r],
        dict(items=refs, services=dict(items=refs)),
        s,
        {k: k for k in ("Model", "Brief", "Revit", "Readback", "Services")},
    )
    assert field.assess(t, t, s, 55)["status"] == "review"
    d = deepcopy(t)
    d.update(
        date="2020-03-15",
        calibration_due="2020-04-04",
        instruments="control fixture",
        record_sha256="a" * 64,
        measured=True,
    )
    v = d["rooms"]["Z001"]
    v.update(
        supply_lps=145,
        return_lps=144,
        static_pa=31,
        control_c=24,
        drain_test_ok=True,
        receptor_verified=True,
    )
    d["windows"]["win"]["dba"] = 48
    for p in v["traverse"]:
        p.update(temperature_c=24, speed_ms=0.15)

    def check():
        return field.assess(t, d, s, 55, "a" * 64)

    assert field.assess(t, d, s, 55)["status"] == "review"
    res = check()
    assert (
        res["status"] == "pass"
        and res["rooms"]["Z001"]["fraction"] == 1
        and not res["construction_approved"]
    )
    d["calibration_due"] = "2020-03-14"
    assert check()["status"] == "review"
    for p in v["traverse"][:3]:
        p.update(temperature_c=25, speed_ms=0.35)
    assert check()["rooms"]["Z001"]["fraction"] == 0.75
    v.update(supply_lps=100, static_pa=15, drain_test_ok=False)
    d["windows"]["win"]["dba"] = 65
    assert set(check()["failed"]) == {
        "Z001 supply",
        "Z001 imbalance",
        "Z001 static",
        "Z001 drain_test_ok",
        "Z001 cooling distribution",
        "Receiver win",
    }
    v["supply_lps"] = float("nan")
    with pytest.raises(ValueError):
        check()
    v["supply_lps"] = 145
    v["supply_uid"] = "B"
    with pytest.raises(ValueError):
        check()
    with pytest.raises(ValueError, match="evidence"):
        field.assess(t, d, s, 55, "b" * 64)


def test_merged_equipment_has_air_rotation():
    from bsa.split_system import integration

    receipt = dict(
        items={"U": dict(rotation=3)},
        services=dict(items={"U": dict(angle=3), "O": dict(angle=1)}),
    )
    data = integration.lookup(receipt)
    assert data["U"]["rotation"] == 3 and data["O"]["angle"] == 1


def test_combined_noise_and_reservations(b):
    import shapely as sh
    from bsa.split_system.layout import optimize, floor_result

    def option(x, score, db):
        return dict(
            footprint=sh.box(x, 0, x + 0.9, 1),
            ok=True,
            score=score,
            energy=10 ** (np.array(db) / 10),
        )

    g = [
        [option(0, 70, [50, 49]), option(1, 74, [50, 46])],
        [option(1, 72, [36, 37]), option(2, 73, [54, 40])],
    ]
    winners, review = optimize(g, b)
    assert review["search_complete"] and [s["score"] for s in winners] == [70, 72]
    assert floor_result(winners, b)["failed"] == 0
    with pytest.raises(ValueError):
        floor_result([g[0][0], g[0][0]], b)


def test_interval_upper_bound():
    from bsa.split_system.layout import bounds

    pts = np.random.default_rng(6).uniform(-4, 5, (2300, 2))
    slot = dict(anchor=[1.0, 2.0], along=[0.6, 0.8])
    depth = np.arange(1, 6, 0.005)
    curve = bounds(pts, slot, -0.86, depth, 3.0)
    for i in range(0, len(depth), 17):
        loc = (
            np.array([1, 2])
            + depth[i] * np.array([-0.8, 0.6])
            - 0.86 * np.array([0.6, 0.8])
        )
        assert curve[i] == np.mean(np.linalg.norm(pts - loc, axis=1) <= 3.0)


def test_precision_of_visible_reach():
    import shapely as sh
    from bsa.split_system.layout import coverage

    p = sh.box(-1, -1, 3, 3)
    points = np.array([[2 + 4e-16, 0], [2 + 1e-6, 0]])
    assert coverage(p, points, (0, 0), [2.0], stable=True) == [0.5]
    assert coverage(p, points, (0, 0), [2 - 4e-16], stable=True) == [0.5]


def test_all_glazing_including_other_floors(b):
    import shapely as sh

    by = {
        i: [dict(kind="WINDOW", id=i, p=sh.box(x - 1, -0.1, x + 1, 0.1), z=z, h=1.5)]
        for i, x, z in [("low", 15, 0), ("high", 0, 3)]
    }
    cfg = b["split"]
    assert len(sound.survey_windows(by, "low", cfg)) == 1
    cfg["all_storeys"] = True
    windows = sound.survey_windows(by, "low", cfg)
    assert [w["level"] for w in windows] == ["low", "high"]
    assert (
        sound.review({"O": dict(xyz=[0, -1, 2.65], cooling_lwa=58)}, windows, cfg)[
            "critical"
        ]
        == "high"
    )


def test_large_pair_needs_the_farther_platform():
    from bsa.split_system import layout, geometry

    b = json.loads((ROOT / "benchmarks/platform/brief.json").read_bytes())
    b["loads"]["internal_w_m2"] = 110
    z = dict(
        key="Z001",
        id="r",
        net_area_m2=16,
        glass_m2=6,
        h=3,
        facade_m=4,
        base=0,
        roof=0,
        z=0,
        index=1,
        floor="a",
        wkt="POLYGON ((0 0, 4 0, 4 4, 0 4, 0 0))",
    )
    slot = dict(
        anchor=[2, 0], along=[1, 0], setbacks_m=[0.9, 1.8], depths=[[1.84, 2, 2.10]]
    )
    windows = [dict(id="w", xyz=[1, 0.3, 2])]
    plans = layout.options(z, [slot], [], windows, b)
    assert len(plans) == 1
    q = plans[0]["choice"]
    assert q["indoor"] == "FDXM50F9" and q["setback_m"] == 1.8
    assert len(plans[0]["route"]["stress"]["trials"]) == 3
    for patch, reason in [
        ({"depth_m": 2.01}, "Outside service bay"),
        ({"depth_m": 2.021}, "setting grid"),
        ({"setback_m": 1.5}, "platform"),
    ]:
        with pytest.raises(ValueError, match=reason):
            layout.select(z, b, slot, dict(q, **patch), geometry.geo([]), windows)


def test_product_tables_cannot_disagree_on_large_neck(b):
    from bsa.roomair import design

    assert [x[3] for x in perf.DATA["tmra"]["355.6"]] == [10, 13, 15, 17]
    for device in b["devices"]:
        for span in (1.72, 2.32):
            duty = design.hydraulic(device, span, b)
            operating = perf.air(device, span, b)
            assert duty["external_pa"] == pytest.approx(operating["path_pa"])
            assert duty["t50_m"] == pytest.approx(operating["t50_m"])


def test_receiver_search_against_exhaustive(b):
    import itertools
    from bsa.split_system import layout
    import shapely as sh

    rng = np.random.default_rng(72)
    for _ in range(5):
        groups = []
        for i in range(4):
            choices = []
            for j in range(5):
                x = i * 2 + rng.uniform(0, 1.7)
                choices.append(
                    dict(
                        score=rng.uniform(65.0, 80.0),
                        ok=True,
                        energy=10 ** (rng.uniform(27.0, 50.0, 6) / 10),
                        footprint=sh.box(x, 0, x + 1, 1),
                    )
                )
            groups.append(choices)

        def value(combo):
            result = layout.floor_result(combo, b)
            return result["quality"] - 200 * result["failed"]

        opts = [
            combo
            for combo in itertools.product(*groups)
            if not any(
                a["footprint"].intersects(c["footprint"])
                for a, c in itertools.combinations(combo, 2)
            )
        ]
        best, proof = layout.optimize(groups, b)
        assert proof["search_complete"]
        assert value(best) == pytest.approx(max(map(value, opts)))


def test_wall_through_tag_relocated_and_rechecked(tmp_path):
    from bsa import drawing_document
    from bsa.split_system import labels

    common = dict(source="test geometry", classification="design_target")
    entities = [
        dict(
            **common,
            id="U1",
            kind="polyline",
            layer="H-UNIT",
            closed=True,
            points=[[98, 198], [102, 198], [102, 202], [98, 202]],
        ),
        dict(
            **common,
            id="W1",
            kind="line",
            layer="A-WALL",
            start=[115, 160],
            end=[115, 240],
        ),
        dict(
            **common,
            id="Z1",
            kind="text",
            layer="H-NOTE",
            insert=[111, 199],
            text="Z001",
            emphasis="bold",
            rotation=0,
            height=2.55,
        ),
    ]
    sheet = dict(
        paper="A1",
        scale=1,
        title="Tag check",
        number="M-001",
        typeface="sans",
        window=[0, 0, 836, 588],
        reference_length=50,
    )
    source = dict(
        schema="bsa.drawing-document/1",
        source="test",
        units="mm",
        layers={e["layer"]: dict(color=7, lineweight=25) for e in entities},
        blocks={},
        entities=entities,
        sheet=sheet,
    )
    before, _ = drawing_document.author(source)
    assert labels.conflicts(before.modelspace(), sheet) == ["Z001"]
    p = tmp_path / "test.dxf"
    before.saveas(p)
    with pytest.raises(ValueError, match="overlaps"):
        labels.verify_export(p, sheet, ["Z001"])
    placed = labels.place(source, {"Z1": "U1"})
    assert placed["entities"][:2] == source["entities"][:2]
    assert placed["entities"][-1]["id"] == "leader:Z1"
    after, _ = drawing_document.author(placed)
    after.saveas(p)
    assert labels.verify_export(p, sheet, ["Z001"]) == 1
    with pytest.raises(ValueError, match="Missing"):
        labels.verify_export(p, sheet, ["Z001", "O001"])


def test_true_clearance_at_a_rounded_slot_end():
    import shapely as sh
    from bsa.split_system import geometry

    # Place a wall between consecutive directions of a sixteen-segment quarter arc.
    angle = math.pi / 64
    slot = dict(anchor=[2.0, 0.0], along=[1.0, 0.0])
    coords = geometry.points(slot, 2.0, 1.8, 1)
    axis = sh.LineString([coords[:2], coords[2:]])

    def room(distance):
        mid = 2.9 + distance / math.cos(angle)
        shift = 2 * math.tan(angle)
        return sh.Polygon(
            [(0.0, 0.0), (mid + shift, 0.0), (mid - shift, 4.0), (0.0, 4.0)]
        )

    p = room(0.509972)
    assert p.covers(axis.buffer(0.51))
    assert axis.distance(p.boundary) == pytest.approx(0.509972)
    with pytest.raises(ValueError, match="Ceiling access"):
        geometry.check_geometry(
            dict(wkt=p.wkt), geometry.geo([]), slot, coords, 0.9, 2.0
        )
    geometry.check_geometry(
        dict(wkt=room(0.51).wkt), geometry.geo([]), slot, coords, 0.9, 2.0
    )
