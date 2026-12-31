"""Routed dispatch and rollback in the project deliver-hvac entry."""

import hashlib
import json
from pathlib import Path

import pytest

from bsa.plant import routed_delivery as route
from bsa import workspace


def test_default_mcp_and_cli_route():
    from bsa.mcp_worker import OPERATIONS

    assert "bsa.plant.routed_delivery.run" in OPERATIONS


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(
        workspace, "allowed", lambda path: Path(path).is_relative_to(tmp_path)
    )
    monkeypatch.setattr(
        workspace, "intake_output", lambda path: Path(path).is_relative_to(tmp_path)
    )
    model = tmp_path / "building.ifc"
    weather = tmp_path / "site.epw"
    brief = tmp_path / "brief.json"
    model.write_bytes(b"ifc")
    weather.write_bytes(b"weather")
    brief.write_text(json.dumps(dict(schema="bsa.routed-layout/1", simulation={})))
    return dict(
        model=model,
        weather=weather,
        brief=brief,
        out=tmp_path / "Ready",
        revit="r",
        runner="b",
        autocad="c",
    )


def test_existing_roomair_intake(inputs, monkeypatch):
    inputs["brief"].write_text('{"schema":"bsa.room-air/1"}')
    monkeypatch.setattr(
        route.delivery, "run", lambda model, brief, out, **kw: (model, brief, out, kw)
    )
    result = route.run(**inputs, siting_seed="preserve")
    assert result[3]["siting_seed"] == "preserve"
    assert result[:3] == tuple(inputs[n] for n in ("model", "brief", "out"))


def test_routed_collection_requires_the_same_drawing_replay(tmp_path, monkeypatch):
    data = dict(controls={})
    record = dict(
        report=dict(annual_simulation=True, sha256="report"),
        measurement_plan=dict(sha256="test"),
        layout_sha256="layout", design_sha256="design",
        annual=dict(initial_sha256="initial", sha256="annual"),
        design_accepted=False, construction_approved=False, native_review={},
        drawings={"M-101": dict(dwg_sha256="dwg", pdf_sha256="pdf")},
    )
    annual = dict(trials=[], combined={}, issued={})
    monkeypatch.setattr(route, "read_json", lambda p: annual if p.name == "annual.json" else record)
    monkeypatch.setattr(route.routed_revision, "sealed", lambda *args: (data, data, {}))
    monkeypatch.setattr(route.issue_audit, "certificate", lambda *args, **kwargs: {})
    monkeypatch.setattr(route.routed_annual, "FILES", ())
    monkeypatch.setattr(route.transmittal, "retain", lambda *args: None)

    def reject(files, root, key, dwg, pdf):
        assert (root, key, dwg, pdf) == (tmp_path, "M-101", "dwg", "pdf")
        raise ValueError("Changed plot")

    monkeypatch.setattr(route.transmittal, "retain_drawing", reject)
    with pytest.raises(ValueError, match="Changed plot"):
        route.collect(tmp_path, "receipt", tmp_path / "delivery", "model")


def test_reject_ambiguous_scopes_before_a_host(inputs):
    for extra in [
        dict(siting_seed="seed"),
        dict(revise_from=inputs["model"].parent),
        dict(previous_sha256="a" * 64),
        dict(work=inputs["out"] / "scratch"),
    ]:
        with pytest.raises(ValueError):
            route.run(**inputs, **extra)
    inputs["brief"].write_text('{"schema":"bsa.routed-layout/1"}')
    with pytest.raises(ValueError, match="simulation"):
        route.run(**inputs)
    assert not inputs["out"].exists()


def test_bound_revision_checks_both_tokens(inputs, monkeypatch):
    folder = inputs["out"].parent / "Prior"
    folder.mkdir()
    inputs["brief"].write_text(
        json.dumps(dict(schema="bsa.routed-load-change/1", previous_sha256="a" * 64))
    )
    monkeypatch.setattr(route.transmittal, "verify", lambda *args: True)
    (folder / "transmittal.json").write_text(
        json.dumps(
            dict(
                system="routed",
                source_sha256=route.digest(inputs["model"]),
                sha256={"routed-issue.json": "b" * 64},
            )
        )
    )
    with pytest.raises(ValueError, match="Different prior"):
        route.run(**inputs, revise_from=folder, previous_sha256="c" * 64)
    assert not inputs["out"].exists()


@pytest.mark.parametrize(
    "fault", ["native", "weather", "model", "none", "explicit", "raw"]
)
def test_only_publish_after_independent_comparison(inputs, monkeypatch, fault):
    monkeypatch.delenv("BSA_KEEP_ENERGY_RAW", raising=False)
    work = inputs["out"].with_name("Ready-work")
    if fault == "explicit":
        inputs["work"] = work
    if fault == "raw":
        monkeypatch.setenv("BSA_KEEP_ENERGY_RAW", "1")

    def put(path, val):
        path.write_bytes(val)
        return hashlib.sha256(val).hexdigest()

    def issue(model, brief, folder, weather, **kw):
        folder.mkdir()
        put(folder / "Air performance.pdf", b"report")
        put(folder / "Performance.pdf", b"report")  # Not the routed source.
        put(folder / "Air.rvt", b"model")
        route.save(folder / "annual.json", dict(epw_sha256=route.digest(weather)))
        return dict(
            receipt_sha256="a" * 64,
            layout_sha256=route.digest(brief),
            ifc_sha256=route.digest(model),
            annual={},
            visual_review="pending",
            native_review=dict(corrections=0),
            report=dict(pages=1),
        )

    def package(root, token, target, model_sha256, previous):
        target.mkdir()
        (target / "M-901").mkdir()
        files = {
            "Air.rvt": put(target / "Air.rvt", b"model"),
            "Performance.pdf": put(target / "Performance.pdf", b"report"),
            "M-901/Drawing.dwg": put(target / "M-901/Drawing.dwg", b"dwg"),
            "M-901/Drawing.pdf": put(target / "M-901/Drawing.pdf", b"plot"),
        }
        manifest = dict(
            schema="bsa.hvac-transmittal/1",
            system="routed",
            sheets=["M-901"],
            sha256=files,
            review_required=True,
            construction_approved=False,
            review_items={"open": 1},
        )
        route.save(target / "transmittal.json", manifest)
        return manifest, route.digest(target / "transmittal.json")

    def reopen(model, folder, drawings, **kw):
        assert not inputs["out"].exists()
        assert drawings == [model.parent / "M-901/Drawing.dwg"]
        folder.mkdir()
        put(folder / "submitted.rvt", b"model")
        route.save(folder / "reopen.json", {})
        return {}

    def compare(stage, check, labels, capture):
        if fault == "native":
            raise ValueError("Native readback")
        if fault == "weather":
            inputs["weather"].write_bytes(b"different")
        if fault == "model":
            (stage / "Air.rvt").write_bytes(b"different")
        return dict(reopen_sha256=route.digest(check / "reopen.json"))

    monkeypatch.setattr(route.routed_issue, "run", issue)
    monkeypatch.setattr(route, "package", package)
    monkeypatch.setattr(route.revit_services, "run", reopen)
    monkeypatch.setattr(route.delivery, "compare", compare)
    if fault in {"none", "explicit", "raw"}:
        result = route.run(**inputs)
        if fault == "none":
            assert result["cleanup"]["removed"] == 3
        assert (work / "readback.json").is_file()
        assert (
            result["status"] == "delivered_for_review" and not result["design_accepted"]
        )
        assert (
            route.transmittal.verify(inputs["out"], result["manifest_sha256"])["files"]
            == 4
        )
    else:
        with pytest.raises(ValueError):
            route.run(**inputs)
        assert not inputs["out"].exists()
        assert (inputs["out"].with_name("Ready-work") / "hold.json").is_file()
    assert (work / "issue/Performance.pdf").is_file()
    for name in ("issue/Air.rvt", "issue/Air performance.pdf", "check/submitted.rvt"):
        assert (work / name).exists() == (fault != "none")
