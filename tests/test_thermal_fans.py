"""Check every room's assigned pressure even when total ventilation electricity agrees."""

from contextlib import closing
import os
from pathlib import Path
import sqlite3

import pytest

from bsa import work_area, workspace
from bsa.annual_evaluator import build
from bsa.engine import ProjectError
from bsa.readback.codec import load_json
from bsa.thermal_operation import audit, extract, fractions, validate

EXAMPLES = workspace.ROOT / "examples"
WEATHER = EXAMPLES / "annual-energy/USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw.gz"
ZONES = {"Annex": (135, .72, .012), "East": (127, .6, .015), "Office": (120, .6, .024)}


def _assigned():
    config = load_json(EXAMPLES / "optimization/annual-config.json")
    vent = config["project"]["building"]["operation"]["ventilation"]
    del vent["fan_pressure_rise_pa"], vent["fan_total_efficiency"]
    vent["fans_by_zone"] = {
        zone: dict(fan_pressure_rise_pa=p, fan_total_efficiency=eff)
        for zone, (p, eff, _) in ZONES.items()
    }
    return config


@pytest.mark.parametrize("error", ["type", "dual", "missing", "extra", "field", "pressure", "eff", "bool", "inf"])
def test_reject_ambiguous_fan_commands(error):
    operation = _assigned()["project"]["building"]["operation"]
    ventilation = operation["ventilation"]
    records = ventilation["fans_by_zone"]
    assert validate(operation, ZONES) == operation
    {
        "type": lambda: ventilation.update(type="Exhaust"),
        "dual": lambda: ventilation.update(fan_pressure_rise_pa=110, fan_total_efficiency=.65),
        "missing": lambda: records.pop("East"),
        "extra": lambda: records.update(West=records["Office"]),
        "field": lambda: records["Office"].pop("fan_pressure_rise_pa"),
        "pressure": lambda: records["Office"].update(fan_pressure_rise_pa=-1),
        "eff": lambda: records["Annex"].update(fan_total_efficiency=1.2),
        "bool": lambda: records["East"].update(fan_total_efficiency=True),
        "inf": lambda: records["East"].update(fan_pressure_rise_pa=float("inf")),
    }[error]()
    with pytest.raises(ProjectError):
        validate(operation, ZONES)


@pytest.mark.skipif(not os.getenv("BSA_TEST_ENERGYPLUS"), reason="Requires EnergyPlus 25.2")
def test_three_assignments_match_sql_and_detect_zone_swap(monkeypatch):
    import openstudio as sdk

    config = _assigned()
    project = config["project"]
    operation = project["building"]["operation"]
    weekly = operation["ventilation"]["weekly_fraction"]
    year = project["calendar_year"]
    hours = sum(fractions(weekly, year))
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        runner = build(config, epw=WEATHER, energyplus=Path(os.environ["BSA_TEST_ENERGYPLUS"]))
        out = root / "study"
        result = runner.evaluate(runner.baseline, out)
        assert runner.verify(runner.baseline, out) == result
        expected = {z.upper(): p * q / eff * hours / 1000 for z, (p, eff, q) in ZONES.items()}
        assert result["metrics"]["ventilation_fan_kwh"] == pytest.approx(sum(expected.values()))
        assert sum(expected.values()) == pytest.approx(27.75065)
        model = sdk.model.Model.load(sdk.path(str(out / "model.osm"))).get()
        items = model.getZoneVentilationDesignFlowRates()
        assert {v.thermalZone().get().nameString(): v.fanPressureRise() for v in items} == {
            z: x[0] for z, x in ZONES.items()
        }
        items[0].setFanPressureRise(items[1].fanPressureRise())
        with pytest.raises(ProjectError):
            audit(model, operation)

        sql = out / "eplusout.sql"
        with closing(sqlite3.connect(sql)) as con:
            rows = con.execute("""
                SELECT KeyValue, COUNT(*), SUM(Value)/3600000
                FROM ReportData JOIN ReportDataDictionary USING (ReportDataDictionaryIndex)
                WHERE Name='Zone Ventilation Fan Electricity Energy' AND Units='J' GROUP BY KeyValue
            """).fetchall()
            assert all(row[1] == 8760 for row in rows)
            assert {z: kwh for z, _, kwh in rows} == pytest.approx(expected)
            # Exchange labels only. Every building-hour sum is exactly conserved.
            con.execute("""
                UPDATE ReportDataDictionary SET KeyValue=CASE KeyValue
                  WHEN 'ANNEX' THEN 'EAST' ELSE 'ANNEX' END
                WHERE Name='Zone Ventilation Fan Electricity Energy' AND KeyValue IN ('ANNEX','EAST')
            """)
            con.commit()
        observed, _ = extract(sql, operation, load_json(out / "geometry.json"), year, project["solver"])
        assert observed["checks"]["ventilation_hourly_balance"]
        assert observed["checks"]["ventilation_annual_integral"]
        assert not observed["checks"]["ventilation_per_zone_hourly_balance"]
        assert not observed["calculated_checks_pass"]
