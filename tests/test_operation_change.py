"""A retained layout can still require a new operating programme."""

from copy import deepcopy

import ezdxf
import pytest

from bsa.roomair import control_report, program
from bsa.split_system import operation_change as change, revision


def issue(count=5, startup=False):
    config = dict(awake_hours=list(range(9, 18)), operating_hours=list(range(6, 19)))
    brief = dict(simulation=config, loads=dict(cool_c=24), control_study={})
    times = program.periods(config)
    n = 3285
    gains = dict(
        use="OFFICE",
        people=count,
        outdoor_lps=5 * count + 13.15,
        sensible_w=70 * count,
        latent_w=45 * count,
        fan_pa=100,
        fan_efficiency=0.5,
        duty_periods=times,
        occupied_hours=n,
        min_on_lps=5 * count + 13.15,
    )
    zone = dict(
        heat_c=23,
        program=gains,
        unmet_heating_h=4,
        unmet_cooling_h=1.75,
        comfort=dict(inside_hours=2800, hours=n),
        sensitivity=dict(inside_hours=2700, hours=n),
    )
    note = "Heat 23 C / Cool 24 C / Proposed"
    if startup:
        zone["preheat"] = dict(period="05-08", heat_c=23.9)
        note += " / Preheat 05-08 local at 23.9 C"
    base = dict(
        zones={"Z008": zone},
        operation=dict(occupied_h=n, periods=times),
        hvac_kwh=5072.08,
        hvac_peak_hour_kw=3.34472,
    )
    native = dict(
        survey=dict(
            control={"Z008": note}, program={"Z008": ["OFFICE", program.comment(gains)]}
        )
    )
    return dict(annual=dict(base=base), brief=brief, native=native)


def test_pressure_change_is_separate_from_thermostat_and_bound_to_native_note():
    current = issue()
    current["brief"].update(
        control_study=dict(ventilation_pressure=dict(trim_pa=2)),
        room_program=dict(uses=dict(OFFICE=dict(outdoor=dict(fan_pa=100)))),
    )
    gains = current["annual"]["base"]["zones"]["Z008"]["program"]
    gains.update(fan_pa=91, sizing_fan_w=gains["outdoor_lps"] * 0.2)
    controls = current["native"]["survey"]["control"]
    with pytest.raises(ValueError, match="thermostat"):
        change.compare(issue(), **current)
    controls["Z008"] += " / OA 91 Pa"
    data = change.compare(issue(), **current)["operation"]
    assert data["changed"] == dict(program=["Z008"], controls=[])
    assert "Z008 100 to 91" in list(change.summary(data, ["Z008"]))[-1]
    gains["fan_pa"] = 105
    with pytest.raises(ValueError, match="fan pressure"):
        change.compare(issue(), **current)


def changes(count, startup):
    return dict(
        change.compare(issue(), **issue(count, startup)),
        rooms={"Z008": dict(retained=True)},
        previous_issue_sha256="a" * 64,
        review=[],
    )


@pytest.mark.parametrize(
    "count, startup", [(5, False), (5, True), (4, False), (4, True)]
)
def test_duty_and_startup_do_not_count_as_physical_replacement(count, startup):
    delta = changes(count, startup)
    note = revision.disposition(delta, [], [], [], dict(status="pass"), dict(topics=0))
    assert note["retained"] == ["Z008"] and note["modified"] == []
    assert note["program_changed"] == (["Z008"] if count != 5 else [])
    assert note["controls_changed"] == (["Z008"] if startup else [])
    assert note["status"] == "awaiting_visual_review"


def test_change_summary_cannot_suppress_control_only_change():
    change_record = changes(5, True)
    change_record["operation"]["changed"]["controls"] = []
    with pytest.raises(ValueError, match="inventory"):
        change.labels(change_record)
    with pytest.raises(ValueError, match="scope"):
        change.changed(dict(rooms={}), change_record["operation"]["current"])


def test_schedule_rejects_different_room_and_timestep_evidence():
    source = issue(4, True)
    z = source["annual"]["base"]["zones"]["Z008"]
    z["comfort"].update(hours=8760)
    with pytest.raises(ValueError, match="comfort hours"):
        change.snapshot(**source)
    z["comfort"].update(hours=3285)
    z["program"].update(min_on_lps=31)
    with pytest.raises(ValueError, match="outdoor air"):
        change.snapshot(**source)
    source = issue(4, True)
    source["brief"]["simulation"]["operating_hours"].append(19)
    with pytest.raises(ValueError, match="occupancy hours"):
        change.snapshot(**source)


@pytest.mark.parametrize("key", ["program", "control"])
def test_prior_revit_values_must_track_both_simulation_and_schedule(key):
    old = issue()
    old["native"]["survey"][key] = issue(4, True)["native"]["survey"][key]
    with pytest.raises(ValueError, match="reopened revision"):
        change.compare(old, **issue(4, True))


def test_summary_counts_thermal_rooms_and_verifies_pdf_rows_and_peak():
    delta = changes(4, True)["operation"]
    lines = []
    change.pages(
        delta,
        lambda title, _: lines.append(title),
        lambda y, x, vals, *rest: lines.append(" ".join(vals)),
        lambda x, y, value, *rest: lines.append(value),
        "",
        "",
    )
    body = " ".join(" ".join(lines).split())
    assert "Z008 After 4 33.15 23 / 24 05-08 at 23.9 2700 / 3285 5.75" in body
    change.verify_report(body, delta)
    for before in ("After 4", "38.15", "23.9", "3.345", "Room programme"):
        with pytest.raises(ValueError, match="Operating"):
            change.verify_report(body.replace(before, "omitted"), delta)
    with pytest.raises(ValueError, match="Operating comparison row"):
        change.verify_report(
            body + " " + " ".join(next(change.rows(delta, ["Z008"]))), delta
        )


def test_preheat_line_belongs_to_each_circuit_and_legacy_cannot_be_issued(tmp_path):
    source = issue(4, True)
    annual = source["annual"]
    level = dict(rooms=[dict(key=k, zone_key="Z008") for k in ("Z008", "Z017")])
    sheet = dict(number="M-001", window=[0, 0], scale=1)
    path = tmp_path / "out.dxf"

    def draw(legacy=False):
        file = ezdxf.new()
        for x, y, s in control_report.schedule(level, annual, legacy=legacy):
            file.modelspace().add_text(s, dxfattribs=dict(insert=(x, y)))
        file.saveas(path)
        return file

    draw(legacy=True)
    control_report.verify_sheet(path, sheet, level, annual, legacy=True)
    with pytest.raises(ValueError, match="thermostat"):
        control_report.verify_sheet(path, sheet, level, annual)
    doc = draw()
    control_report.verify_sheet(path, sheet, level, annual)
    entries = [v for v in doc.modelspace().query("TEXT") if v.dxf.insert.y == 404]
    assert len(entries) == 2
    entries[-1].dxf.text = "04-08 23.9 C"
    doc.saveas(path)
    with pytest.raises(ValueError, match="thermostat"):
        control_report.verify_sheet(path, sheet, level, annual)


def test_handoff_recomputes_the_previous_issue(monkeypatch):
    expected = changes(4, True)
    current = dict(issue(4, True), info=dict(distribution={}), plan={}, service={})
    monkeypatch.setattr(revision, "compare", lambda *args: expected)
    revision.verify_pair(issue(), current, deepcopy(expected))
    stale = deepcopy(expected)
    stale["operation"]["previous"]["rooms"]["Z008"]["controls"]["heat_c"] = 22
    with pytest.raises(ValueError, match="Replayed split revision"):
        revision.verify_pair(issue(), current, stale)
