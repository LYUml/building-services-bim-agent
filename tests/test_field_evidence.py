"""One measurement contract for direct, shared and routed air systems."""

from copy import deepcopy

import pytest

from bsa.plant import bank_measurements, routed_measurements
from bsa.split_system import air_log, air_samples, field, field_checks, field_stations


def test_project_screens_have_one_owner():
    assert field.assess is field_checks.assess
    assert field.traverse is field_stations.traverse
    assert air_log.reduce_log is air_samples.reduce_log
    assert bank_measurements.coverage is field_checks.coverage
    for comparison in (bank_measurements.Balance, routed_measurements.Balance):
        assert issubclass(comparison, field_checks.Residuals)


def test_false_is_not_a_zero_coordinate_or_an_instrument_value():
    blank = dict(
        schema="bsa.split-traverse/1", basis={}, conditions="Test", rooms={},
        windows={"A": dict(xyz_m=[0, 1, 2], dba=None)}, measured=False,
        instruments=None, record_sha256=None, calibration_due=None, date=None,
    )
    incorrect = deepcopy(blank)
    incorrect["windows"]["A"]["xyz_m"][0] = False
    with pytest.raises(ValueError, match="Changed window A"):
        field.assess(blank, incorrect, {}, 55)

    spec = dict(template_sha256="T")
    summary = dict(
        first="2024-01-01T12:00:00",
        channels={"window/A/dba": dict(average=0, unit="dBA", missing=0)},
    )
    expected = air_log.bind(blank, spec, summary, "R", "T")
    expected["windows"]["A"]["dba"] = False
    with pytest.raises(ValueError, match="differ"):
        air_log.check_log(blank, expected, spec, summary, "R", "T")


def test_no_unit_or_identity_substitution_and_no_duplicate_targets():
    targets = [("A", "L/s", "uid")]
    channel = dict(target="A", unit="m3/h", station_id="uid")
    assert air_samples.stations(targets, [channel]) == {"A": ("L/s", "uid")}
    for bad in (dict(unit="m/s"), dict(station_id="other"), dict(target="B")):
        with pytest.raises(ValueError, match="station"):
            air_samples.stations(targets, [dict(channel, **bad)])
    with pytest.raises(ValueError, match="Duplicate station"):
        air_samples.stations(targets * 2, [channel])


@pytest.mark.parametrize(
    "raw", [
        '{"schema":"bsa.air-log/1","unit":"m/s","unit":"L/s"}',
        '{"schema":"bsa.air-log/1","tolerance_s":1e500}',
    ],
)
def test_map_must_be_unambiguous_before_aggregation(tmp_path, raw):
    mapping = tmp_path / "channels.json"
    mapping.write_text(raw, encoding="utf8")
    with pytest.raises(ValueError, match="Duplicate|Nonfinite"):
        air_samples.read_map(mapping)


def test_invalid_comparison_never_creates_a_passing_residual():
    meter = field_checks.Residuals()
    for observed, expected, tolerance in [
        (float("nan"), 1, 2), (1, float("inf"), 2), (1, 1, -1)
    ]:
        with pytest.raises(ValueError, match="comparison"):
            meter.check("12:00", "zone", observed, expected, tolerance)
    assert not meter.results
