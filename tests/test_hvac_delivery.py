"""Unit-level transaction/fault checks. Actual hosts run separately on the development pair."""

import json

import pytest

from bsa.coordination_tools import catalogue
from bsa.mcp_worker import OPERATIONS
from bsa.roomair import delivery as job


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))
    return job.sha(path)


def change(path, edit):
    value = job.read(path)
    edit(value)
    return put(path, value)


def test_registered():
    assert "bsa.plant.routed_delivery.run" in OPERATIONS
    assert "bsa.roomair.delivery.run" not in OPERATIONS
    assert any(
        row["cli"] == "bsa coordination deliver-hvac"
        and row["mcp"] == "bsa_deliver_hvac"
        for row in catalogue()
    )


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    args = dict(
        model=tmp_path / "model.ifc",
        brief=tmp_path / "brief.json",
        weather=tmp_path / "weather.epw",
        out=tmp_path / "First",
        revit="revit",
        runner="runner",
        autocad="console",
    )
    for k in ("model", "brief", "weather"):
        put(args[k], k)

    def issue(model, brief, out, **options):
        put(out / "Air.rvt", "model")
        put(out / "Performance.pdf", "report")
        annual = out / "energy"
        folder = annual / "base"
        hashes = {
            name: put(folder / name, name)
            for name in (
                "in.idf",
                "model.idf",
                "climate.epw",
                "eplusout.sql",
                "completion.json",
                "engine.log",
                "eplusout.end",
                "eplusout.err",
            )
        }
        put(
            annual / "annual.json",
            dict(
                base=dict(
                    idf_sha256=hashes["model.idf"], sql_sha256=hashes["eplusout.sql"]
                ),
                weather_sha256=hashes["climate.epw"],
            ),
        )
        put(out / "M-101/Drawing.dwg", "dwg")
        put(out / "M-101/Drawing.dxf", "expected")
        put(out / "M-101/Drawing.pdf", "plot")
        put(
            out / "NativeReview/services.json",
            dict(
                air_tables=[{"flow": "410"}],
                elements=[
                    dict(id=23, connectors=[dict(id=1, flow=410), dict(id=2, flow=410)])
                ],
            ),
        )
        counts = dict(
            sha256=job.sha(out / "Air.rvt"),
            ports=2,
            physical_pairs=1,
            traced_to_equipment=1,
            condensate_routes=0,
            air_schedules=1,
            warnings=0,
        )
        put(
            out / "NativeReview/check.json",
            dict(
                native=counts,
                checked_ports=2,
                terminal_routes=1,
                condensate_routes=0,
                flow_cells={"DuctTerminal": 1},
            ),
        )
        return dict(native_review={"corrections": 2}, report_pages=1)

    def inspect(root, model, folder, previous):
        files = {
            p: job.sha(p) for p in root.rglob("*")
            if p.is_file() and p.suffix != ".rfa" and p.name != "progress.txt"
        }
        return (
            "split",
            ["M-101"],
            files,
            {"visual_review": "pending", "outdoor_wind_review": "review"},
        )

    def reopen(model, out, *, drawings, **hosts):
        native = model.parent / "NativeReview"
        assert drawings == [model.parent / "M-101/Drawing.dwg"]
        meta = job.read(native / "check.json")["native"]
        data = job.read(native / "services.json")
        data["elements"][0]["connectors"].reverse()
        checksum = put(out / "services.json", data)
        digest = put(out / "physical-paths.json", dict(capture_sha256=checksum))
        put(out / "service-intersections.json", dict(capture_sha256=checksum))
        meta.update(
            revit_exit_code=0,
            air_terminal_ports=1,
            paths_sha256=digest,
            interference_sha256=digest,
            capture_sha256=checksum,
            unreadable_air_schedules=0,
            open_ports=0,
            assigned_but_zero_terminal_ports=0,
            continuity_faults=0,
            continuity_holds=0,
            straight_overlaps=0,
            skipped_runs=0,
            condensate_ambiguous_ports=0,
            condensate_untraced_ports=0,
            condensate_faults=0,
            condensate_holds=0,
            condensate_warning_leads=0,
        )
        export = "sheet-01/source-export.dxf"
        result = dict(
            model=meta,
            sheets=[
                dict(
                    export=export,
                    export_sha256=put(out / export, "expected"),
                    sha256=job.sha(drawings[0]),
                )
            ],
        )
        put(out / "reopen.json", result)
        return result

    def audit(a, b):
        if a.read_bytes() != b.read_bytes():
            raise ValueError("Changed dimension")
        return {"model_entities": 91}

    monkeypatch.setattr(job.issue, "run", issue)
    monkeypatch.setattr(job.transmittal, "inspect", inspect)
    monkeypatch.setattr(job.revit_services, "run", reopen)
    monkeypatch.setattr(job.drawing_document, "audit", audit)
    return args


def test_siting_seed_is_a_pinned_fresh_project_input(setup, tmp_path, monkeypatch):
    seed = tmp_path / "candidate.json"
    with pytest.raises(ValueError, match="siting seed"):
        job.run(**setup, siting_seed=seed)
    expected = put(seed, {"choices": []})
    first = job.run(**setup, siting_seed=seed)
    assert first["inputs"]["siting_seed"] == expected
    with pytest.raises(ValueError, match="siting seed"):
        job.run(
            **dict(setup, out=tmp_path / "Other"),
            siting_seed=seed,
            revise_from=setup["out"],
            previous_sha256=first["manifest_sha256"],
        )
    original = job.revit_services.run

    def change_seed(*args, **kw):
        answer = original(*args, **kw)
        put(seed, {"choices": ["late"]})
        return answer

    monkeypatch.setattr(job.revit_services, "run", change_seed)
    with pytest.raises(ValueError, match="input changed"):
        job.run(**dict(setup, out=tmp_path / "Other"), siting_seed=seed)
    assert not (tmp_path / "Other").exists()
    assert (tmp_path / "Other-work/hold.json").is_file()


def test_reopen_and_revision(setup, tmp_path):
    first = job.run(**setup)
    assert first["status"] == "delivered_for_review" and first["review_required"]
    assert first["review_items"]["outdoor_wind_review"] == "review"
    assert (
        first["readback"]["editable_entities"] == {"M-101": 91}
        and first["corrections"] == 2
    )
    assert not first["construction_approved"] and first["visual_review"] == "pending"
    assert (tmp_path / "First-work/readback.json").is_file()
    assert not (tmp_path / "First-work/package").exists()
    assert first["cleanup"]["removed"] >= 5
    assert (tmp_path / "First-work/check/reopen.json").is_file()
    assert not (tmp_path / "First-work/issue/Air.rvt").exists()
    assert not (tmp_path / "First-work/issue/M-101/Drawing.dwg").exists()
    args = dict(
        setup,
        out=tmp_path / "Revision",
        revise_from=setup["out"],
        previous_sha256=first["manifest_sha256"],
    )
    reissue = job.run(**args)
    assert reissue["inputs"]["previous"] == first["manifest_sha256"]
    job.transmittal.verify(setup["out"], first["manifest_sha256"])
    with pytest.raises(ValueError, match="different|Different"):
        job.run(**dict(args, out=tmp_path / "Other", previous_sha256="a" * 64))
    assert not (tmp_path / "Other-work").exists()


def test_caller_keeps_explicit_work(setup, tmp_path):
    staging = tmp_path / "archive"
    job.run(**setup, work=staging)
    assert (staging / "issue/Air.rvt").is_file()
    assert (staging / "issue/M-101/Drawing.dwg").is_file()


def test_retirement_checks_copies_and_ignores_unknown_files(setup, tmp_path, monkeypatch):
    work = tmp_path / "First-work"
    publish = job.transmittal.publish

    def edit_after_handoff(package, out, token, check_inputs):
        publish(package, out, token, check_inputs)
        if out == setup["out"]:
            put(work / "issue/Performance.pdf", "new local changes")
            put(work / "issue/comment.txt", "review notes")
            put(work / "check/submitted.rvt", "model")
            put(work / "issue/NativeReview/submitted.rvt", "different")

    monkeypatch.setattr(job.transmittal, "publish", edit_after_handoff)
    result = job.run(**setup)
    job.transmittal.verify(setup["out"], result["manifest_sha256"])
    assert job.read(work / "issue/Performance.pdf") == "new local changes"
    assert job.read(work / "issue/comment.txt") == "review notes"
    assert job.read(work / "issue/NativeReview/submitted.rvt") == "different"
    assert not (work / "check/submitted.rvt").exists()
    assert result["cleanup"]["retained"] == 2


def test_no_retirement_if_published_receipt_no_longer_matches(setup, tmp_path, monkeypatch):
    publish = job.transmittal.publish

    def damage(package, out, token, check_inputs):
        publish(package, out, token, check_inputs)
        if out == setup["out"]:
            put(out / "Air.rvt", "changed")

    monkeypatch.setattr(job.transmittal, "publish", damage)
    with pytest.raises(ValueError, match="incomplete package"):
        job.run(**setup)
    assert job.read(tmp_path / "First-work/hold.json")["step"] == "verify_handoff"
    assert (tmp_path / "First-work/issue/Air.rvt").is_file()


def test_generated_families_require_log_and_reopened_model(setup, tmp_path, monkeypatch):
    issue = job.issue.run

    def generate(model, brief, out, **options):
        put(out / "AT-joint-001.rfa", "generated")
        put(out / "AT-joint-002.rfa", "not embedded")
        put(out / "AT-joint-003.rfa", "not generated")
        (out / "progress.txt").write_text("AT-joint-001\nAT-joint-002\nreopen\n")
        result = issue(model, brief, out, **options)
        capture = out / "NativeReview/services.json"
        data = job.read(capture)
        data["elements"][0]["family"] = "AT-joint-001"
        put(capture, data)
        return result

    monkeypatch.setattr(job.issue, "run", generate)
    result = job.run(**setup)
    work = tmp_path / "First-work/issue"
    assert not (work / "AT-joint-001.rfa").exists()
    assert (work / "AT-joint-002.rfa").is_file()
    assert (work / "AT-joint-003.rfa").is_file()
    job.transmittal.verify(setup["out"], result["manifest_sha256"])


@pytest.mark.parametrize(
    "fault",
    [
        "model",
        "port",
        "repeat",
        "schedule",
        "dwg",
        "plot",
        "source",
        "path",
        "open",
        "zero",
        "exit",
        "overlap",
        "sheet",
        "receipt",
        "readback",
    ],
)
def test_delivery_withheld(setup, tmp_path, monkeypatch, fault):
    original = job.revit_services.run

    def corrupt(model, check, **options):
        reply = original(model, check, **options)
        counts = reply["model"]
        if fault in ("port", "repeat", "schedule"):

            def edit(doc):
                if fault == "schedule":
                    doc["air_tables"][0]["flow"] = "0"
                else:
                    doc["elements"][0]["connectors"][0].update(
                        {"id": 1} if fault == "repeat" else {"flow": 0}
                    )

            checksum = change(check / "services.json", edit)
            counts.update(
                capture_sha256=checksum,
                paths_sha256=put(
                    check / "physical-paths.json", dict(capture_sha256=checksum)
                ),
                interference_sha256=put(
                    check / "service-intersections.json", dict(capture_sha256=checksum)
                ),
            )
        elif fault in ("exit", "zero", "open", "overlap"):
            counts[
                {
                    "exit": "revit_exit_code",
                    "zero": "assigned_but_zero_terminal_ports",
                    "open": "open_ports",
                    "overlap": "straight_overlaps",
                }[fault]
            ] = 1
        elif fault == "model":
            put(model, "different")
        elif fault == "dwg":
            put(options["drawings"][0], "another")
        elif fault == "plot":
            put(model.parent / "M-101/Drawing.pdf", "other")
        elif fault == "source":
            put(setup["weather"], "another year")
        elif fault == "path":
            counts["paths_sha256"] = put(
                check / "physical-paths.json", dict(capture_sha256="stale")
            )
        elif fault == "sheet":
            reply["sheets"][0]["export_sha256"] = put(
                check / "sheet-01/source-export.dxf", "wrong dimension"
            )
        elif fault == "receipt":
            put(model.parent / "transmittal.json", "changed")
        put(check / "reopen.json", {} if fault == "readback" else reply)
        return reply

    monkeypatch.setattr(job.revit_services, "run", corrupt)
    with pytest.raises(ValueError):
        job.run(**setup)
    assert not setup["out"].exists()
    step = "handoff" if fault in ("receipt", "source", "plot") else "compare"
    assert job.read(tmp_path / "First-work/hold.json")["step"] == step
    assert (tmp_path / "First-work/issue/Air.rvt").is_file()


def test_hold_before_any_native_issue(setup, tmp_path, monkeypatch):
    monkeypatch.setattr(
        job.issue, "run", lambda *a, **kw: dict(status="hold", reason="unmet")
    )
    result = job.run(**setup)
    assert result["status"] == "hold" and result["design"]["reason"] == "unmet"
    assert job.read(tmp_path / "First-work/hold.json") == result
    assert not setup["out"].exists()


def test_room_survey_review_has_no_model_to_package(setup, tmp_path, monkeypatch):
    review = dict(
        status="review", issue=None, issues=4, pending=2, survey="issue/survey.json"
    )
    monkeypatch.setattr(job.issue, "run", lambda *a, **kw: review)
    result = job.run(**setup)
    assert result["status"] == "hold" and result["design"] == review
    assert not setup["out"].exists()


def test_no_writes_inside_previous_or_existing_outputs(setup, tmp_path):
    prior = tmp_path / "Previous"
    prior.mkdir()
    for edit in (
        dict(work=setup["out"] / "study"),
        dict(out=prior),
        dict(work=prior),
        dict(revise_from=prior, out=prior / "new"),
        dict(revise_from=prior, work=prior / "test"),
        dict(previous_sha256="a" * 64),
        dict(revise_from=prior),
        dict(out=tmp_path.parent / "outside"),
    ):
        with pytest.raises(ValueError):
            job.run(**dict(setup, **edit))
    assert not list(prior.iterdir())
    assert not setup["out"].exists()
