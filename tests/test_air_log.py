"""Log parsing controls. No synthetic row is evidence of site performance."""

from copy import deepcopy
import json
from pathlib import Path

import pytest

from bsa.split_system import air_log, field, sound


def log(tmp, rows, headings="time,q,v,t,p,w"):
    f = tmp / "raw.csv"
    f.write_text(headings + "\n" + rows, encoding="utf-8-sig")
    return f


def mapping():
    return dict(
        schema=air_log.FORMAT,
        time_column="time",
        interval_s=10,
        tolerance_s=1,
        channels=[
            dict(column=k, unit=u, target=v)
            for k, u, v in [
                ("q", "m3/h", "Z001/supply_lps"),
                ("v", "ft/min", "Z001/1/speed_ms"),
                ("t", "degF", "Z001/1/temperature_c"),
                ("p", "kPa", "Z001/static_pa"),
                ("w", "dBA", "window/w/dba"),
            ]
        ],
    )


def test_sample_means_and_interval_exceptions(tmp_path):
    f = log(
        tmp_path,
        "2024-06-01 15:00:00,522,30,75.2,0.03,40\n2024-06-01 15:00:11,522,40,75.2,0.032,60\n",
    )
    data = air_log.reduce_log(f, mapping())
    assert not air_log.concerns(data)
    assert [c["average"] for c in data["channels"].values()] == pytest.approx(
        [145, 0.1778, 24, 31, 57.0329137812]
    )
    assert sound.dbmean([50, 50]) == 50 and sound.dbsum([50, 50]) > 53
    with pytest.raises(ValueError):
        sound.dbmean([])
    spec = mapping()
    spec["channels"][0]["unit"] = "cfm"
    assert air_log.reduce_log(f, spec)["channels"]["Z001/supply_lps"][
        "average"
    ] == pytest.approx(522 * 0.4719474432)
    other = log(
        tmp_path,
        "2024-06-01 23:59:50,522,30,75.2,0.03,40\n2024-06-02 00:18:22,,40,75.2,0.032,60\n",
    )
    reduced = air_log.reduce_log(other, mapping())
    assert reduced["gaps"][0]["seconds"] == 1112
    assert len(air_log.concerns(reduced)) == 3
    assert reduced["channels"]["Z001/supply_lps"]["missing"] == 1


@pytest.mark.parametrize("bad", ["nan", "inf", "-5", "invalid"])
def test_invalid_speed(tmp_path, bad):
    f = log(
        tmp_path,
        f"2024-06-01 15:00:00,522,{bad},75.2,0.03,40\n2024-06-01 15:00:10,522,40,75.2,0.032,60\n",
    )
    with pytest.raises(ValueError):
        air_log.reduce_log(f, mapping())


def test_reject_alias_and_timestamp_faults(tmp_path):
    f = log(
        tmp_path,
        "2024-06-01 15:00:00,522,30,75.2,0.03,40\n2024-06-01 15:00:00,522,40,75.2,0.032,60\n",
    )
    with pytest.raises(ValueError, match="increase"):
        air_log.reduce_log(f, mapping())
    with pytest.raises(ValueError, match="duplicate"):
        air_log.reduce_log(log(tmp_path, "", "time,q,v,t,p,q"), mapping())
    for k in ["column", "target"]:
        m = mapping()
        m["channels"][0][k] = m["channels"][1][k]
        with pytest.raises(ValueError, match="unique"):
            air_log.reduce_log(f, m)
    with pytest.raises(ValueError, match="interval"):
        air_log.reduce_log(f, dict(mapping(), interval_s=None))


def test_binding_and_hidden_speed(tmp_path):
    t = dict(
        rooms={
            "Z001": dict(
                traverse=[dict(speed_ms=None, temperature_c=None)],
                supply_lps=None,
                return_lps=None,
                static_pa=None,
                control_c=None,
                drain_test_ok=None,
                receptor_verified=None,
            )
        },
        windows={"w": dict(dba=None)},
    )
    m = dict(mapping(), template_sha256="T")
    s = air_log.reduce_log(
        log(
            tmp_path,
            "2024-06-01 15:00:00,522,5,75.2,0.03,40\n2024-06-01 15:00:10,522,77,75.2,0.032,56\n",
        ),
        m,
    )
    doc = air_log.bind(t, m, s, "R", "T")
    assert t["rooms"]["Z001"]["supply_lps"] is None
    assert doc["rooms"]["Z001"]["supply_lps"] == 145
    assert doc["rooms"]["Z001"]["traverse"][0]["speed_ms"] < 0.35
    flags = air_log.excursions(
        s,
        dict(
            criteria=dict(field.CRITERIA, window_dba=55),
            rooms={"Z001": dict(target_lps=145, fan_pa=30)},
        ),
    )
    assert flags == [
        "Check individual samples at Z001/1/speed_ms",
        "Check individual samples at window/w/dba",
    ]
    doc["rooms"]["Z001"]["drain_test_ok"] = True
    assert not air_log.check_log(t, doc, m, s, "R", "T")
    doc["rooms"]["Z001"]["supply_lps"] = 145.1
    with pytest.raises(ValueError, match="differ"):
        air_log.check_log(t, doc, m, s, "R", "T")
    with pytest.raises(ValueError, match="another"):
        air_log.bind(t, m, s, "R", "wrong")
    invalid = deepcopy(s)
    invalid["channels"]["Z001/supply_lps"]["unit"] = "m/s"
    with pytest.raises(ValueError, match="dimensions"):
        air_log.bind(t, m, invalid, "R", "T")
    invalid = deepcopy(s)
    invalid["channels"]["Z001/supply_lps"]["missing"] = 1
    assert air_log.bind(t, m, invalid, "R", "T")["rooms"]["Z001"]["supply_lps"] is None


def test_log_review_cannot_claim_site_pass(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    f = log(
        tmp_path,
        "2024-06-01 15:00:00,522,30,75.2,0.03,40\n2024-06-01 15:00:10,522,40,75.2,0.032,60\n",
    )
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(mapping()))
    out = tmp_path / "out"
    result = air_log.run(f, path, out)
    assert result["status"] == "review" and result["measurements"] is None
    assert json.loads(Path(result["summary"]).read_bytes())[
        "record_sha256"
    ] == air_log.sha(f)
    with pytest.raises(ValueError):
        air_log.run(f, path, out)
    with pytest.raises(ValueError):
        air_log.run(f, path, tmp_path.parent / "outside")
    with pytest.raises(ValueError):
        field.run(f, path, out, f, tmp_path / "test", mapping=path)


def test_pair_only_same_timestamp_and_apply_project_limit_only_when_bound(tmp_path):
    p = log(
        tmp_path,
        "2024-06-01 15:00:00,388.8,92\n2024-06-01 15:00:10,331.2,108\n"
        "2024-06-01 15:00:20,,101\n2024-06-01 15:00:30,356.4,\n",
        "time,q,r",
    )
    m = mapping()
    m["channels"][1:] = [dict(column="r", unit="L/s", target="Z001/return_lps")]
    raw = air_log.reduce_log(p, m)["simultaneous"]["flow"]["Z001"]
    assert raw["samples"] == raw["incomplete"] == 2
    assert raw["mean_signed_lps"] == pytest.approx(0)
    assert raw["mean_absolute_lps"] == pytest.approx(16)
    assert abs(raw["peak"]["difference_lps"]) == pytest.approx(16)
    assert "limit_lps" not in raw
    service = {"rooms": {"Z001": {"air": {"target_lps": 100}}}}
    checked = air_log.reduce_log(p, m, service=service)
    assert checked["simultaneous"]["flow"]["Z001"]["above_limit"] == 2
    assert "Check simultaneous supply and return at Z001" in air_log.concerns(checked)
    # No pairing across different rows or between sensors of different dimensions.
    p = log(tmp_path, "2024-06-01 15:00:00,,108\n2024-06-01 15:00:10,360,\n", "time,q,r")
    absent = air_log.reduce_log(p, m, service=service)["simultaneous"]["flow"]["Z001"]
    assert absent["samples"] == 0 and absent["mean_signed_lps"] is None
    assert absent["peak"] is None
    m["channels"][1]["unit"] = "m/s"
    assert air_log.reduce_log(p, m)["simultaneous"]["flow"] == {}


def test_synchronous_traverse_detects_hidden_excursion_without_filling(tmp_path):
    template = dict(
        rooms={"Z001": {"traverse": [{} for _ in range(12)]}}, windows={}
    )
    m = air_log.suggested(template, "T")
    m.update(interval_s=60, tolerance_s=0)
    rows = []
    for i in range(3):
        row = [f"2025-02-01T11:0{i}:00", "105", "95", "40", "24"]
        for j in range(12):
            temperature = (22, 26, 24)[i] if j < 3 else 24
            row.extend([str(temperature), "" if (i, j) == (2, 10) else "0.15"])
        rows.append(",".join(row))
    p = log(
        tmp_path,
        "\n".join(rows),
        ",".join(["timestamp", *(c["column"] for c in m["channels"])]),
    )
    service = {"rooms": {"Z001": {"air": {"target_lps": 100}}}}
    result = air_log.reduce_log(p, m, service=service)
    assert result["channels"]["Z001/2/temperature_c"]["average"] == 24
    assert result["simultaneous"]["flow"]["Z001"]["above_limit"] == 0
    c = result["simultaneous"]["cooling"]["Z001"]
    assert c["samples"] == c["below_limit"] == 2 and c["incomplete"] == 1
    assert c["worst"] == dict(
        time="2025-02-01T11:00:00", fraction=0.75, outside=[1, 2, 3]
    )
    assert "Check simultaneous cooling distribution at Z001" in air_log.concerns(result)
    assert air_log.reduce_log(p, m)["simultaneous"]["cooling"] == {}
