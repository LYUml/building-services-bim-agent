"""Protect the standalone review after an actual host issue."""

import json
import sqlite3
from contextlib import closing

import pytest

from bsa import energy_completion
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
        con.execute(
            "CREATE TABLE Simulations(EnergyPlusVersion,Completed,CompletedSuccessfully)"
        )
        con.execute(
            "INSERT INTO Simulations VALUES(?, ?, ?)",
            (energy_completion.KNOWN_BUILD, "FALSE", "FALSE"),
        )
        con.commit()

    (d / "engine.log").write_text("EnergyPlus Completed Successfully.\n")
    (d / "eplusout.err").write_text("** Warning ** Check fixture\n")
    (d / "eplusout.end").write_text(
        "EnergyPlus Completed Successfully-- 1 Warning; 0 Severe Errors;\n"
    )
    proof = energy_completion.inspect(
        d, 0, energy_completion.KNOWN_BUILD, energy_completion.KNOWN_EXE_SHA256
    )
    assert proof["completion_verified"]
    (d / "completion.json").write_text(json.dumps(proof))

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
            warnings=["** Warning ** Check fixture"],
            completion=proof["status"],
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


@pytest.mark.parametrize(
    ("file", "content"),
    [
        ("engine.log", "EnergyPlus Completed Successfully.\nEnergyPlus Terminated"),
        (
            "eplusout.end",
            "EnergyPlus Completed Successfully-- 1 Warning; 1 Severe Errors;",
        ),
        (
            "eplusout.err",
            "** Warning ** Check fixture\n ** Severe ** Invalid coil sizing",
        ),
        ("eplusout.err", "** Warning ** Check fixture\n ** Fatal ** Unexpected"),
        ("eplusout.err", "** Warning ** Another component"),
        ("eplusout.end", None),
        ("completion.json", None),
    ],
)
def test_failures_survive_receipt_rehash(tmp_path, study, file, content):
    folder = tmp_path / "base"
    log = folder / file
    receipt = folder / "completion.json"
    if content is None:
        log.unlink()
    else:
        log.write_text(content)
        proof = json.loads(receipt.read_text())
        proof["artifacts"][file] = annual.sha(log)
        receipt.write_text(json.dumps(proof))
    with pytest.raises(ValueError, match="EnergyPlus"):
        annual.replay_base(tmp_path, [], [], {"simulation": {"shgc": 0.5}}, study)


@pytest.mark.parametrize(
    "bad", ["binary", "version", "sql", "completion", "warnings", "engine changed"]
)
def test_rebuild_diagnostics_for_control_trials(tmp_path, study, bad, monkeypatch):
    folder = tmp_path / "base"
    receipt = folder / "completion.json"
    proof = json.loads(receipt.read_text())
    case = study["base"]
    if bad == "binary":
        proof["engine_sha256"] = "0" * 64
    elif bad == "version":
        proof["engine_version"] = "25.2.0-other"
    elif bad == "sql":
        sql = folder / "eplusout.sql"
        with closing(sqlite3.connect(sql)) as con:
            con.execute("UPDATE Simulations SET Completed='TRUE'")
            con.commit()
        proof["artifacts"][sql.name] = case["sql_sha256"] = annual.sha(sql)
    elif bad == "engine changed":

        def changed(*args):
            (folder / "engine.log").write_text("changed after completion check")
            return dict(hours=8760)

        monkeypatch.setattr(annual, "summary", changed)
    else:
        case.pop(bad)
    receipt.write_text(json.dumps(proof))
    with pytest.raises(ValueError, match="EnergyPlus|Annual evidence"):
        annual.replay_base(tmp_path, [], [], {"simulation": {"shgc": 0.5}}, study)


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


@pytest.mark.parametrize(
    "fault",
    [None, "exit", "log", "end", "sql", "completion", "version", "input", "changed during review"],
)
def test_handler_reconstruction_checks_the_native_record_after_resealing(
    tmp_path, study, monkeypatch, fault
):
    from bsa.plant import bank_annual, bank_case, bank_evidence, bank_review

    d, safe = bank_evidence.inside(tmp_path / "base")
    saved = dict(status="fail", warnings=study["base"]["warnings"], failed={"Z001": ["heating"]})
    (d / "balance.json").write_text(json.dumps(saved))
    receipt = d / "completion.json"
    original = json.loads(receipt.read_text())
    if fault == "exit":
        original["process_returncode"] = 1
    elif fault == "completion":
        original["completion_verified"] = 1
    elif fault == "version":
        original["engine_version"] = "25.2.0-other"
    elif fault in ("log", "end", "sql"):
        name = {"log": "engine.log", "end": "eplusout.end", "sql": "eplusout.sql"}[fault]
        if fault == "sql":
            with closing(sqlite3.connect(d / name)) as con:
                con.execute("UPDATE Simulations SET Completed='TRUE'")
                con.commit()
        else:
            (d / name).write_text("Engine failed")
        original["artifacts"][name] = annual.sha(d / name)
    elif fault == "input":
        (d / "model.idf").write_text("other geometry")
    receipt.write_text(json.dumps(original))
    proof = dict(
        status=original["status"],
        engine=original["engine_sha256"],
        version=bank_case.energy.VERSION,
        sha256={name: annual.sha(d / name) for name in bank_case.ARTIFACTS},
    )
    (d / "proof.json").write_text(json.dumps(proof))

    def review(*args, **kwargs):
        if fault == "changed during review":
            (d / "engine.log").write_text("changed after SQL verification")
        elif fault:
            pytest.fail("Contradictory evidence reached the performance check")
        return saved

    monkeypatch.setattr(bank_case, "validate", lambda _: None)
    monkeypatch.setattr(bank_case.energy, "weather", lambda *args: [])
    monkeypatch.setattr(bank_case.bank_control, "model", lambda *args: "fixture")
    monkeypatch.setattr(bank_case, "review", review)
    assert bank_review.simulation is bank_annual.replay
    if fault:
        with pytest.raises(ValueError, match="EnergyPlus|Shared issue mismatch"):
            bank_annual.replay(d, [], [], {"simulation": {}}, safe)
    else:
        assert bank_annual.replay(d, [], [], {"simulation": {}}, safe) == saved
