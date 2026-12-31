import copy
import hashlib
import json
from pathlib import Path
import pytest

from bsa.plant import (
    design,
    duty,
    recovery,
    readback,
    network,
    issue,
    sheet,
    performance,
)

ROOT = Path(__file__).resolve().parents[1]


def pair():
    return (
        dict(
            building="Trial",
            source="Trial specimen",
            attribution="Design study",
            use="office",
            storeys=3,
            height_m=12.0,
            outline=[[-9, -6], [9, -6], [9, 6], [6, 6], [6, 5.5], [-9, 5.5], [-9, -6]],
        ),
        json.loads((ROOT / "benchmarks/plant/brief.json").read_bytes()),
    )


def test_counterflow():
    notice = Path(recovery.__file__).with_name("ht.LICENSE")
    meta = json.loads(notice.with_name("upstream.json").read_bytes())
    assert (
        hashlib.sha256(notice.read_bytes()).hexdigest() == meta["sha256"]["LICENSE.txt"]
    )
    assert recovery.effectiveness(2.0, 1) == pytest.approx(2 / 3)
    assert recovery.effectiveness(2.0, 0.5) == pytest.approx(0.774600327)
    for n, c in [(-1, 0.5), (2, 1.1), (float("nan"), 0.5)]:
        with pytest.raises(ValueError):
            recovery.effectiveness(n, c)


def test_pressure_change_replays_the_real_proposal_and_paired_schedule(tmp_path):
    from pypdf import PdfReader

    m, b = pair()
    original = design.plan(m, b)
    hashes = ["shell", "reduced"]
    original["input_sha256"] = hashes
    assert original["pressure_revision"]["steps"] == []
    b["fan_budget_pa"] = 397
    with pytest.raises(ValueError, match="Excessive fan duty"):
        issue.validated(m, b, original, hashes)
    p = design.plan(m, b)
    p["input_sha256"] = hashes
    a = issue.validated(m, b, json.loads(json.dumps(p)), hashes)
    h = a["pressure_revision"]
    assert h["original_pa"]["S"] > 397 >= h["final_pa"]["S"]
    assert h["original_pa"]["E"] == h["final_pa"]["E"]
    assert h["added_m2"] > 0
    assert all(change["duct"][1] == "S" for change in h["steps"])
    assert a["plant"]["q"] == original["plant"]["q"]
    assert a["plant"]["fan_electric_kw"][0] < original["plant"]["fan_electric_kw"][0]
    assert a["plant"]["reheat_kw"] > original["plant"]["reheat_kw"]
    r = readback.audit(m, b, a, specimen(m, a))
    r["pressure_revision"] = h
    assert r["damper_settings_verified"] is False
    assert r["balance_zeta"] == p["balance_zeta"]
    doc = sheet.drawing(m, b, r, 0)
    target = tmp_path / "export.dxf"
    model, _ = issue.drawing_document.author(doc)
    model.saveas(target)
    assert sheet.verify_export(target, doc["sheet"], r, 0) == 28
    txt = next(e for e in model.modelspace().query("TEXT") if e.dxf.text == "400 / 355")
    txt.dxf.text = "400 / 400"
    model.saveas(target)
    with pytest.raises(ValueError, match="schedule"):
        sheet.verify_export(target, doc["sheet"], r, 0)
    pdf = tmp_path / "report.pdf"
    performance.publish(pdf, m, b, p["zones"], r, {})
    page = PdfReader(pdf).pages[1].extract_text()
    assert all(performance.change_text(row) in page for row in h["steps"])
    p["pressure_revision"]["steps"][0]["before_mm"] = 12
    with pytest.raises(ValueError, match="does not reproduce"):
        issue.validated(m, b, p, hashes)
    with pytest.raises(ValueError, match="No remaining bore"):
        design.plan(m, dict(b, fan_budget_pa=330))


def test_fan_curve_must_cover_the_duty_and_match_the_pressure_basis():
    from bsa.plant.pressure import limit

    m, b = pair()
    zones = duty.zones(m, b)
    spec = design.plan(m, b)["spec"]
    q = sum(spec["flow"])
    curves = b["fan_curves"] = dict(
        S=[[0, 430], [4, 390]],
        E=[[0, 400], [4, 340]],
        source="Synthetic duty test",
        basis="design_path_pa",
    )
    a = network.evaluate(m, b, spec, zones, select=True)
    assert a["limits_pa"]["S"] == pytest.approx(430 - 10 * q / 3600)
    assert a["plant"]["static_pa"][0] <= a["limits_pa"]["S"]
    assert a["pressure_revision"]["steps"]
    assert limit(dict(b, fan_reserve_pa=10), "S", q) == pytest.approx(
        a["limits_pa"]["S"] - 10
    )
    assert limit(dict(b, fan_budget_pa=350, fan_reserve_pa=12), "E", q) == 338
    with pytest.raises(ValueError, match="fan reserve"):
        limit(dict(b, fan_reserve_pa=-10), "E", q)
    assert (
        network.flow_data(q, 630, dict(b, kinematic_viscosity=2e-5))[2]
        > network.flow_data(q, 630, b)[2]
    )
    with pytest.raises(ValueError, match="outside supported"):
        limit(b, "E", 5 * 3600)
    for k, v in (("source", "  "), ("basis", "external_static"), ("S", None)):
        data = dict(curves)
        if v is None:
            del data[k]
        else:
            data[k] = v
        with pytest.raises(ValueError, match="Both fan curves"):
            limit(dict(b, fan_curves=data), "E", q)


def test_recompute_and_stale_inputs():
    m, b = pair()
    a = design.plan(m, b)
    assert len(a["options"]) == 3 and len(a["paths"]) == 24
    assert len({opt["spec"]["shaft_x"] for opt in a["options"]}) == 3
    assert a["plant"]["heating_coil_kw"] < a["plant"]["frost_bypass_heat_kw"]
    assert a["plant"]["q"] == sum(x["q"] for x in a["zones"])
    assert a["ducts"]["VS1"]["q"] == sum(z["q"] for z in a["zones"][:4])
    assert a["ducts"]["VE3"]["q"] == a["plant"]["q"]
    assert a["plant"]["fan_electric_kw"][0] == pytest.approx(
        a["plant"]["q"] * a["plant"]["static_pa"][0] / 3600000 / b["fan_eff"]
    )
    assert all(abs(a["balance_pa"][k]) < 0.01 for k in a["critical"])
    a["input_sha256"] = ["x", "y"]
    with pytest.raises(ValueError, match="differ"):
        issue.validated(m, b, a, ["z", "y"])
    a["spec"]["flow"][0] += 5
    a["spec"]["flow"][1] -= 5
    with pytest.raises(ValueError, match="Flow"):
        issue.validated(m, b, a, ["x", "y"])
    b["profiles"]["office"][0] += 10
    assert duty.zones(m, b)[0]["q"] > a["zones"][0]["q"]
    b["access_m"] = 2
    with pytest.raises(ValueError, match="service envelope"):
        design.plan(m, b)


def specimen(m, a):
    items = {}
    labels = []
    for k, t in a["nodes"].items():
        items[k] = dict(uid=k, mark=k, pinned=False, ports=[], xyz=t["xyz"])
        if t["kind"] == "terminal":
            d = a["ducts"]["B" + k]
            items[k].update(airflow=d["q"], writable_flow=True)
            labels.append(f"{k} D{d['mm']} {d['q']} m3/h")
    for k, d in a["ducts"].items():
        items[k] = dict(
            uid=k,
            mark=k,
            pinned=False,
            ports=[],
            system="AT-" + d["system"],
            q=d["q"],
            mm=d["mm"],
            m=d["m"],
        )
        for u, v, w in ((d["a"], k, "start"), (k, d["b"], "end")):
            for key, owner, direction in ((u, v, "Out"), (v, u, "In")):
                items[key]["ports"].append(
                    dict(
                        owners=[owner],
                        direction=direction,
                        connected=True,
                        flow=d["q"],
                        mm=d["mm"],
                        xyz=d[w],
                    )
                )
    n = m["storeys"]
    return dict(
        items=items,
        labels=labels,
        views=list(range(n + 2)),
        warnings=[],
        alerts=[],
        editable=len(items),
        walls=6 * n + 4,
        floors=n + 2,
        fields=["Mark", "System", "Diameter", "Flow", "Length"],
    )


def test_physical_break_wrong_classification_and_wrong_distribution(tmp_path):
    m, b = pair()
    a = design.plan(m, b)
    data = specimen(m, a)
    r = readback.audit(m, b, a, data)
    assert r["traced"] == 24
    assert (
        performance.publish(tmp_path / "performance.pdf", m, b, a["zones"], r, {}) > 5
    )
    for i in range(m["storeys"]):
        doc = sheet.drawing(m, b, r, i)
        model, _ = issue.drawing_document.author(doc)
        frame, = model.modelspace().query('LWPOLYLINE[layer=="BSA_DOC_FRAME"]')
        bottom = min(p[1] for p in frame.get_points("xy"))
        frame_notes = model.modelspace().query('TEXT[layer=="BSA_DOC_FRAME"]')
        assert min(t.dxf.height for t in frame_notes) / doc["sheet"]["scale"] == 2.5
        rules = model.modelspace().query('LINE[layer=="H-GRID"]')
        assert min(p.y for line in rules for p in (line.dxf.start, line.dxf.end)) == bottom
    for fault in ("break", "system", "aggregate", "label", "unknown", "locked"):
        observed = copy.deepcopy(data)
        if fault == "unknown":
            observed["items"]["S11"]["ports"][0]["owners"] = [None]
        if fault == "locked":
            observed["items"]["S11"]["writable_flow"] = False
        if fault == "break":
            observed["items"]["VE1"]["ports"][0]["owners"] = []
        if fault == "system":
            observed["items"]["VE1"]["system"] = "AT-S"
        if fault == "label":
            observed["labels"].pop()
        if fault == "aggregate":
            observed["items"]["BS11"]["q"] -= 10
            observed["items"]["BS12"]["q"] += 10
        with pytest.raises(ValueError, match="Reopened"):
            readback.audit(m, b, a, observed)


def test_footprint_and_access_are_constraints():
    m, b = pair()
    a = design.plan(m, b)
    a["spec"]["stations"][1][0] = a["spec"]["shaft_x"]
    with pytest.raises(ValueError):
        network.evaluate(m, b, a["spec"], a["zones"])
    m["height_m"] = 9.0
    with pytest.raises(ValueError, match="clearance"):
        design.plan(m, b)


def test_independent_plant_referee_rejects_thermal_and_duct_faults():
    import runpy

    ref = runpy.run_path(str(ROOT / "benchmarks" / "plant" / "judge.py"))["review"]
    m, b = pair()
    for width in (18, 14):
        m["outline"] = [
            [-width / 2, -6],
            [width / 2, -6],
            [width / 2, 6],
            [-width / 2, 6],
            [-width / 2, -6],
        ]
        hashes = ["model", "brief"]
        p = design.plan(m, b)
        p["input_sha256"] = hashes
        result = ref(m, b, p, hashes)
        assert result["all_pass"] and result["length_m"] == pytest.approx(
            p["length_m"], abs=0.001
        )
        p["plant"]["cooling_coil_kw"] *= 0.8
        assert ref(m, b, p, hashes)["failures"] == ["coil"]
        del p["spec"]["mm"]["ME11"]
        assert "distribution network" in ref(m, b, p, hashes)["failures"]


def test_survey_origin_residual_never_changes_drawing_extents():
    m, b = pair()
    m["outline"] = [[x - 0.0015, y - 0.0011] for x, y in m["outline"]]
    p = design.plan(m, b)
    import runpy

    ref = runpy.run_path(str(ROOT / "benchmarks" / "plant" / "judge.py"))["review"]
    p["input_sha256"] = ["shell", "brief"]
    assert ref(m, b, p, p["input_sha256"])["all_pass"]
    assert sum(z["area_m2"] for z in p["zones"]) == pytest.approx(208.5 * 3)
    doc = sheet.drawing(m, b, p, 0)
    import math

    dims = [
        math.dist(e["p1"], e["p2"]) for e in doc["entities"] if e["kind"] == "dimension"
    ]
    assert dims[:2] == pytest.approx([18000, 12000])
    m["outline"] = [[x + 0.05, y] for x, y in m["outline"]]
    with pytest.raises(ValueError, match="centred"):
        design.plan(m, b)


def test_independent_station_recovery_and_economy():
    # Synthetic mirrored setbacks exercise both sides of the shared supply/extract pair.
    import math
    import shapely as sh

    m, b = pair()
    b["terminal_distance_m"] = 6.7
    for sign in (-1, 1):
        m["outline"] = [
            [sign * x, y]
            for x, y in [
                (-12, 5),
                (-12, 0.7),
                (-8.15, 0.7),
                (-8.15, -5),
                (12, -5),
                (12, 5),
                (-12, 5),
            ]
        ]
        plan = design.plan(m, b)
        assert len({o["spec"]["shaft_x"] for o in plan["options"]}) == 3
        assert all(
            o["max_reach_m"] <= b["terminal_distance_m"] for o in plan["options"]
        )
        # Nominal station and 640 mm uniform inset both put a fitting outside.
        west = plan["spec"]["stations"][0 if sign == 1 else -1]
        assert sign * west[0] >= -8.15 + 0.60 - 1e-5
        p = sh.Polygon(m["outline"])
        for k, t in plan["nodes"].items():
            if k.startswith("J"):
                x, y, _ = t["xyz"]
                assert p.covers(sh.box(x - 0.6, y - 0.6, x + 0.6, y + 0.6))
        assert math.isclose(
            sum(d["m"] for d in plan["ducts"].values()), plan["length_m"]
        )
    m["outline"] = [[-10, -6], [10, -6], [10, 6], [-10, 6], [-10, -6]]
    plan = design.plan(m, b)
    control = {
        "shaft_x": 0,
        "stations": [[x, 3] for x in (-7.5, -2.5, 2.5, 7.5)],
        "flow": plan["spec"]["flow"],
    }
    central = network.evaluate(m, b, control, plan["zones"], select=True)
    assert plan["length_m"] < central["length_m"]
    assert max(plan["plant"]["static_pa"]) <= max(central["plant"]["static_pa"])
    b["terminal_distance_m"] = 1
    with pytest.raises(ValueError, match="reachable station"):
        design.plan(m, b)
