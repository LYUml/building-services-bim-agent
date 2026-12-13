"""Protect the standalone review after an actual host issue."""

import json
import sqlite3
from contextlib import closing

import pytest

from bsa.roomair import annual, program
from bsa.spatial_review import review
from bsa.split_system import wind


@pytest.fixture
def study(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    d = tmp_path / "base"
    d.mkdir()
    for name in ("in.idf", "model.idf", "climate.epw"):
        (d / name).write_text("fixture")
    with closing(sqlite3.connect(d / "eplusout.sql")) as con:
        con.execute("CREATE TABLE results (hours INTEGER)")
        con.execute("INSERT INTO results VALUES(8760)")
        con.commit()

    def summary(con, *args):
        with pytest.raises(sqlite3.OperationalError):
            con.execute("DELETE FROM results")
        return dict(hours=con.execute("SELECT hours FROM results").fetchone()[0])

    monkeypatch.setattr(annual, "weather", lambda *args: [])
    monkeypatch.setattr(annual, "summary", summary)
    monkeypatch.setattr(annual, "idf", lambda *args: "fixture")
    return dict(
        weather_sha256=annual.sha(d / "climate.epw"),
        base=dict(
            solar_targets=[],
            hours=8760,
            idf_sha256=annual.sha(d / "model.idf"),
            sql_sha256=annual.sha(d / "eplusout.sql"),
        ),
    )


@pytest.mark.parametrize(
    "bad", [None, "in.idf", "model.idf", "eplusout.sql", "climate.epw", "summary"]
)
def test_hourly_replay(tmp_path, study, bad):
    def run():
        annual.replay_base(tmp_path, [], [], {"simulation": {"shgc": 0.5}}, study)

    if not bad:
        run()
        return
    if bad == "summary":
        study["base"]["hours"] -= 1
    else:
        (tmp_path / "base" / bad).write_bytes(b"tamper")
    with pytest.raises(ValueError, match="annual replay|simulation"):
        run()


def test_replay_uses_actual_wind_result_and_room_program(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    d = tmp_path / "issued"
    (d / "energy").mkdir(parents=True)
    p = dict(people=2, outdoor_lps=10, use="OFFICE")
    recovered = {"Z001": ["OFFICE", program.comment(p)]}
    receipt = dict(survey=dict(program=recovered))
    report = dict(base={})
    source = dict(
        Model=("model.json", {}),
        Brief=("brief.json", {"room_program": {}}),
        Proposal=("plan.json", {}),
        Revit=("Air.rvt", {}),
        Readback=("reopened.json", receipt),
        Annual=("energy/annual.json", report),
        Services=("services.json", dict(wind={"hours": 5})),
    )

    def check():
        hashes = {}
        for label, (path, value) in source.items():
            target = d / path
            target.write_text(json.dumps(value))
            hashes[label] = annual.sha(target)
        (d / "issue.json").write_text(json.dumps(dict(sha256=hashes)))
        return review.run(d / "model.json", d / "brief.json", d, tmp_path / "out")

    monkeypatch.setattr(review.design, "validate", lambda *a: None)
    monkeypatch.setattr(review.survey, "prepare", lambda *a: [])
    monkeypatch.setattr(
        review.integration,
        "compile_submission",
        lambda *a: ([dict(key="Z001", program=p)], {}),
    )
    monkeypatch.setattr(review.integration, "replay", lambda *a: ([], {"rooms": {}}))
    monkeypatch.setattr(review.integration, "lookup", lambda *a: {})
    monkeypatch.setattr(review, "evaluate", lambda *a: dict(services=a[-1]["services"]))
    monkeypatch.setattr(review, "publish", lambda d, name, analysis, lookup: analysis)
    source["Model"][1]["building"] = "Building"
    source["Services"][1]["rooms"] = {}
    monkeypatch.setattr(annual, "replay_base", lambda *a: None)
    monkeypatch.setattr(wind, "evaluate", lambda *a: dict(hours=4))
    with pytest.raises(ValueError, match="Stale service review"):
        check()
    source["Services"][1]["wind"]["hours"] = 4
    assert check()["services"]["wind"] == {"hours": 4}
    recovered["Z001"][1] = "Wrong flow"
    with pytest.raises(ValueError, match="outdoor air"):
        check()
