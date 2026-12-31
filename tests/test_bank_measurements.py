"""Synthetic shared-system measurement regressions. No installed duty is inferred."""

from copy import deepcopy
import csv
import pytest
import shapely as sh

from bsa import drawing_document
from bsa.plant import (
    bank_field,
    bank_measurements as reader,
    bank_schematic,
    bank_sheet,
    banks,
)
from test_shared_air import brief, geometry


def test_shared_review_is_discoverable():
    from bsa.coordination_tools import catalogue
    from bsa.mcp_worker import OPERATIONS

    assert "bsa.plant.bank_measurements.run" in OPERATIONS
    assert any(
        item["mcp"] == "bsa_check_shared_measurements"
        and item["cli"] == "bsa coordination check-shared-measurements"
        for item in catalogue()
    )


@pytest.fixture(scope="module")
def system():
    m = geometry()
    v = banks.plan(m, brief(), ["a", "b"])
    net = v["banks"][0]["network"]
    elements = {}
    for k, n in net["nodes"].items():
        term = n["kind"] == "terminal"
        elements[k] = dict(
            uid=k + "-id",
            mark=k,
            xyz=n["xyz"],
            category="Air Terminals" if term else "Other",
            airflow=net["ducts"]["B" + k]["q"] if term else None,
        )
    r = {"items": elements}
    h = {key: "0" * 64 for key in ("Model", "Brief", "Readback", "Revit", "Duties")}
    plan = bank_field.measurement_plan(m, v, r, h)
    return m, v, r, h, plan


def test_duct_speed_note_keeps_clear_of_title_and_panel(system):
    model, live, _, _, plan = deepcopy(system)
    live["measurement_plan"] = plan
    live["weather_review"] = dict(
        openings={
            row["weather"]["mark"]: dict(duct_ms=1.2)
            for unit in plan["units"].values()
            for row in unit["sides"].values()
        }
    )
    sheet = bank_schematic.sheets(live)["M-201"](model, None, live)
    drawing_document.validate(sheet)
    cad, _ = drawing_document.author(sheet)
    labels = [v.dxf for v in cad.modelspace().query("TEXT") if v.dxf.layer == "H-NOTE"]
    assert sum(x.text == "Duct 1.20 m/s" for x in labels) == 2
    rows = sorted(
        (x.insert.y, x.height)
        for x in labels
        if x.text.startswith(
            ("Field checks", "Use the native marks", "Duct speeds use")
        )
    )
    assert len(rows) == 3
    cursor = 49
    for y, h in rows:
        assert y >= cursor + 4
        cursor = y + h
    assert cursor <= 102 - 4


def test_measurement_plan_and_native_labels(system, tmp_path):
    model, v, r, h, plan = deepcopy(system)
    assert bank_field.summary(plan) == dict(
        handlers=1, zones=5, terminals=10, points=60, incomplete=[], measured=False
    )
    assert plan["rooms"]["Z001"]["traverse"][0]["speed_ms"] is None
    v["measurement_plan"] = plan
    draw = bank_schematic.sheets(v)
    assert set(draw) == {"M-201"}
    doc = draw["M-201"](model, None, v)
    drawing_document.validate(doc)
    cad, ref = drawing_document.author(doc)
    d = tmp_path / "panel.dxf"
    cad.saveas(d)
    assert bank_sheet.verify(doc, d) > 60
    assert doc["sheet"]["not_to_scale"] is True
    assert doc["sheet"]["scale"] == 1
    labels = [e.dxf.text for e in cad.modelspace().query("TEXT")]
    assert [t for t in labels if t.startswith("M-201")] == ["M-201    /    NTS"]
    assert labels.count(doc["sheet"]["title"]) == 1
    assert "50 mm on paper" in labels
    bar = cad.entitydb[ref].dxf
    assert bar.layer == "BSA_DOC_REFERENCE" and bar.end.x - bar.start.x == 50
    title = next(t for t in cad.modelspace().query("TEXT") if t.dxf.text == "M-201    /    NTS")
    title.dxf.text = "M-201 | 1:1 | mm"
    changed = tmp_path / "changed.dxf"
    cad.saveas(changed)
    with pytest.raises(ValueError, match="entity or symbol mismatch"):
        drawing_document.audit(d, changed)
    title.dxf.text = "M-201    /    NTS"
    label = next(
        t for t in cad.modelspace().query("TEXT") if t.dxf.text.startswith("MS003A")
    )
    label.dxf.text = "U / wrong main"
    cad.saveas(d)
    with pytest.raises(ValueError, match="DWG text"):
        bank_sheet.verify(doc, d)
    r["items"]["S003A"]["uid"] = r["items"]["S002A"]["uid"]
    with pytest.raises(ValueError, match="Duplicate"):
        bank_field.measurement_plan(model, v, r, h)


def test_branch_accessory_does_not_replace_or_reorder_mains(system):
    v = deepcopy(system[1])
    b = v["banks"][0]
    n = b["network"]
    s = b["performance"]["sides"]["S"]
    d = n["ducts"]["BS001A"]
    n["ducts"]["up"] = dict(d, b="heater")
    d["a"] = "heater"
    n["nodes"]["heater"] = dict(kind="heater", heater_w=500)
    s["paths"]["S001A"].insert(-1, "up")
    result = list(bank_field.takeoffs(n, s, "S"))
    assert result[0] == ("S001A", "MS001A", ["up", "BS001A"], ["heater"])
    assert result[1][:2] == ("S002A", "MS002A")
    d["a"] = "wrong"
    with pytest.raises(ValueError, match="Discontinuous"):
        list(bank_field.takeoffs(n, s, "S"))
    d["a"] = "heater"
    n["ducts"]["MS001A"]["q"] -= 1
    with pytest.raises(ValueError, match="volume"):
        list(bank_field.takeoffs(n, s, "S"))


def test_traverse_excludes_columns_at_seated_level(system):
    room = system[0]["zones"][0]
    column = dict(kind="COLUMN", p=sh.box(0.72, 0.9, 1.28, 1.33), z=room["z"], h=2.5)
    samples = bank_field.stations(room, [column])
    assert samples and all(
        not column["p"].covers(sh.Point(*p["xyz_m"][:2])) for p in samples
    )
    assert bank_field.stations(room, [dict(column, p=sh.box(-1, -1, 7, 8))]) == []


def samples(system):
    plan = deepcopy(system[4])
    spec = reader.channel_map(plan, "abc")
    spec["test_curves"] = reader.fan_limits(plan, brief(), system[1])
    spec.update(
        instruments="Synthetic",
        interval_s=10,
        tolerance_s=0,
        calibration_due="2026-01-01",
        conditions_confirmed=True,
    )
    values = {}
    for ah, u in plan["units"].items():
        for code, s in u["sides"].items():
            values[f"{ah}/{code}/flow_lps"] = s["target_lps"]
            values[f"{ah}/{code}/static_pa"] = s["required_pa"]
            values[s["weather"]["mark"] + "/flow_lps"] = s["weather"]["target_lps"]
            for k, v in s["terminals"].items():
                values[k + "/flow_lps"] = v["target_lps"]
    for key, r in plan["rooms"].items():
        values[key + "/control_c"] = 24
        for i in range(1, len(r["traverse"]) + 1):
            values[f"{key}/{i}/temperature_c"] = 24
            values[f"{key}/{i}/speed_ms"] = 0.15
    return (
        plan,
        spec,
        [dict(values, timestamp="2025-01-01T09:00:" + t) for t in ["00", "10"]],
    )


def result(tmp_path, case):
    plan, spec, rows = case
    raw = tmp_path / "readings.csv"
    with raw.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return reader.review(plan, "abc", raw, spec, spec["test_curves"])


def test_unit_conversion_and_cooling_readings(system, tmp_path):
    case = samples(system)
    plan, spec, rows = case
    ch = next(c for c in spec["channels"] if c["target"] == "S001A/flow_lps")
    ch["unit"] = "m3/h"
    for row in rows:
        row[ch["target"]] *= 3.6
    assert result(tmp_path, case)["status"] == "within_screen"
    for j in (2, 3, 6):
        rows[1][f"Z003/{j}/speed_ms"] = 0.41
    detail = result(tmp_path, case)
    assert detail["status"] == "fail"
    assert detail["failures"]["Z003/cooling_distribution"]["below_limit"] == 1


def test_recheck_the_fan_at_measured_flow_and_never_extrapolate(system, tmp_path):
    case = samples(system)
    plan, spec, rows = case
    ah = next(iter(plan["units"]))
    product = spec["test_curves"][ah]
    key = f"{ah}/E"
    pa = rows[0][key + "/static_pa"] + product["fan_reserve_pa"]
    q = rows[0][key + "/flow_lps"] / 1000
    product["fan_curves"]["E"] = [[0, pa + 25], [q, pa + 8], [q * 1.02, pa - 10]]
    rows[1][key + "/flow_lps"] *= 1.015
    r = result(tmp_path, case)
    assert r["status"] == "fail"
    assert r["failures"][key + "/pressure_margin_pa"]["outside"] == 1
    assert key + "/flow_lps" not in r["failures"]
    rows[1][key + "/flow_lps"] = q * 1025
    r = result(tmp_path, case)
    assert r["status"] == "pending"
    assert r["outside_fan_curves"][key]["time"] == rows[1]["timestamp"]
    rows[1][key + "/flow_lps"] = q * 1070
    r = result(tmp_path, case)
    assert r["status"] == "fail"
    assert key + "/cabinet_margin_lps" in r["failures"]
    assert key in r["outside_fan_curves"]


def test_separate_logs_use_their_own_pressure_basis(system, tmp_path):
    case = samples(system)
    plan, spec, rows = case
    assert spec["filter_state"] == "clean"
    spec["filter_state"] = "loaded"
    with pytest.raises(ValueError, match="Unsupported filter state"):
        result(tmp_path, case)
    for ah, unit in plan["units"].items():
        for code, side in unit["sides"].items():
            extra = 7 if code == "S" else 0
            side.update(filter_pa=extra, loaded_pa=side["required_pa"] + extra)
    detail = result(tmp_path, case)
    assert detail["status"] == "fail"
    assert set(detail["failures"]) == {f"{ah}/S/static_pa"}
    for r in rows:
        r[f"{ah}/S/static_pa"] += 7
    assert result(tmp_path, case)["status"] == "within_screen"
    del spec["filter_state"]
    with pytest.raises(ValueError, match="Identify clean or loaded"):
        result(tmp_path, case)
    spec["filter_state"] = "clean"
    assert result(tmp_path, case)["status"] == "fail"


def test_loaded_readings_bound_to_issued_pressure_source(system):
    from test_shared_air import loading_spec

    m, _, receipt, h, _ = deepcopy(system)
    b = brief()
    b["shared_air"]["filter_loading"] = loading_spec()
    v = banks.plan(m, b, ["a", "b"])
    plan = bank_field.measurement_plan(m, v, receipt, h)
    assert reader.fan_limits(plan, b, v)
    v["measurement_plan"] = plan
    doc = bank_schematic.sheets(v)["M-201"](m, None, v)
    drawing_document.validate(doc)
    cad, _ = drawing_document.author(doc)
    values = [t.dxf.text for t in cad.modelspace().query("TEXT")]
    for ah, unit in plan["units"].items():
        for side in unit["sides"].values():
            assert (
                "%.1f / %.1f / %.1f"
                % (side["required_pa"], side["loaded_pa"], side["available_pa"])
                in values
            )
    b["shared_air"]["filter_loading"]["added_pa"]["E"] += 1
    with pytest.raises(ValueError, match="loaded pressure"):
        reader.fan_limits(plan, b, v)


def test_different_reserve_rejects_given_plan(system):
    model, live, r, h, plan = system
    brief_data = brief()
    air = brief_data["shared_air"]
    air["fan_reserve_pa"] = air.get("fan_reserve_pa", 0) + 1
    with pytest.raises(ValueError, match="reserve"):
        reader.fan_limits(plan, brief_data, live)


def test_totals_and_means_do_not_conceal_branch_fault(system, tmp_path):
    case = samples(system)
    rows = case[2]
    for row, adjust in zip(rows, [-20, 20]):
        row["S001A/flow_lps"] += adjust
        row["S002A/flow_lps"] -= adjust
    r = result(tmp_path, case)
    assert r["status"] == "fail"
    assert r["failures"]["S001A/flow_lps"]["outside"] == 2
    assert r["failures"]["S002A/flow_lps"]["outside"] == 2
    assert not any("sum_residual" in key for key in r["failures"])


@pytest.mark.parametrize("fault", ["stale", "units", "uid", "duplicate", "negative"])
def test_invalid_map_or_sample_rejected(fault, system, tmp_path):
    case = samples(system)
    plan, spec, rows = case
    channel = spec["channels"][0]
    if fault == "stale":
        spec["template_sha256"] = "another"
    elif fault == "units":
        channel["unit"] = "Pa"
    elif fault == "uid":
        channel["station_id"] = "a-different-native-mark"
    elif fault == "duplicate":
        spec["channels"].append(channel)
    else:
        rows[0]["E001A/flow_lps"] = -1
    with pytest.raises(ValueError):
        result(tmp_path, case)


@pytest.mark.parametrize(
    "fault",
    ["blank", "time", "sampling", "calibration", "conditions", "instrument", "omitted"],
)
def test_missing_readings_never_sign_off(fault, system, tmp_path):
    case = samples(system)
    plan, spec, rows = case
    if fault == "blank":
        rows[0]["E001A/flow_lps"] = ""
    elif fault == "time":
        rows[1]["timestamp"] = "2025-01-01T09:00:12"
    elif fault == "sampling":
        rows[1]["Z002/1/speed_ms"] = ""
    elif fault == "calibration":
        spec["calibration_due"] = "2024-11-05"
    elif fault == "conditions":
        spec["conditions_confirmed"] = False
    elif fault == "omitted":
        spec["channels"].pop(0)
    else:
        spec["instruments"] = None
    assert result(tmp_path, case)["status"] == "pending"
