"""Check local review copies on disposable fixtures. No host acceptance is inferred."""

import json
import shutil

import pytest

from bsa.coordination_tools import catalogue
from bsa.mcp_worker import OPERATIONS
from bsa.roomair import transmittal as tr


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        value if isinstance(value, str) else json.dumps(value), encoding="utf8"
    )
    return path


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root = tmp_path / "issued"
    model = write(tmp_path / "model.ifc", "original")
    files = {}
    for name in (
        "Air.rvt",
        "Performance.pdf",
        "M-101/Drawing.dwg",
        "M-101/Drawing.pdf",
        "inputs/brief.json",
        "energy/base/eplusout.sql",
        "energy/base/model.idf",
        "energy/base/in.idf",
        "energy/base/climate.epw",
        "energy/base/completion.json",
        "energy/base/engine.log",
        "energy/base/eplusout.err",
        "energy/base/eplusout.end",
    ):
        p = write(root / name, name)
        files[p] = tr.sha(p)
    base = root / "energy/base"
    receipt = write(
        root / "energy/annual.json",
        dict(
            base=dict(
                idf_sha256=files[base / "model.idf"],
                sql_sha256=files[base / "eplusout.sql"],
            ),
            weather_sha256=files[base / "climate.epw"],
        ),
    )
    files[receipt] = tr.sha(receipt)
    for name in (
        "host/runner.py",
        "NativeReview/submitted.rvt",
        "M-101/reopened/source-copy.dwg",
        "unrelated.txt",
    ):
        write(root / name, "not deliverable")
    data = dict(
        revision=dict(
            status="hold",
            findings=["Outdoor wind and discharge"],
            previous_issue_sha256="7" * 64,
        ),
        visual_review="pending",
        services_review="pass",
        outdoor_wind_review="review",
        cooling_rating_review="review",
        coordination=dict(topics=2),
    )
    p = write(root / "issue.json", data)
    files[p] = tr.sha(p)
    monkeypatch.setattr(tr, "inspect", lambda *a: ("split", ["M-101"], files, data))
    return model, root, tmp_path / "review"


def test_methods_registered_on_both_interfaces():
    commands = {c["cli"]: c["mcp"] for c in catalogue()}
    assert commands["bsa coordination package-hvac"] == "bsa_package_hvac"
    assert commands["bsa coordination verify-hvac-package"] == "bsa_verify_hvac_package"
    assert all("bsa.roomair.transmittal." + v in OPERATIONS for v in ("run", "verify"))


def test_drawing_copy_includes_the_plot_record_and_detects_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root, out = tmp_path / "issued", tmp_path / "copy"
    sheet = root / "M-101"
    spec = write(root / "M-101.json", dict(sheet=dict(number="M-101")))
    dwg = write(sheet / "Drawing.dwg", "dwg")
    pdf = write(sheet / "Drawing.pdf", "pdf")
    for name in ("drawing-result.json", "Drawing.dxf", "reopened/source-export.dxf"):
        write(sheet / name, name)
    plot = dict(pdf_reference_pass=True, pdf_sha256=tr.sha(pdf))
    row = dict(sheet="M-101", reopened=True, plot=plot)
    issue = dict(sheets=[row], sha256={"M-101": tr.sha(dwg)})
    with pytest.raises(ValueError, match="Drawing.json"):
        tr.sheets(root, issue, {})

    def verify(project, path):
        assert (project, path) == (spec, sheet)
        return dict(native_reopen_pass=True)

    monkeypatch.setattr(tr.drawing_document, "verify", verify)
    sidecar = write(sheet / "Drawing.json", plot)
    files = {}
    assert tr.sheets(root, issue, files) == ["M-101"]
    copied = tr.copy(root, out, files)
    assert copied["M-101/Drawing.json"] == tr.sha(sidecar) == tr.sha(out / "M-101/Drawing.json")
    write(sidecar, {})
    with pytest.raises(ValueError, match="Drawing.json"):
        tr.copy(root, tmp_path / "changed", files)


def test_private_artifacts_remain_behind_and_holds_follow_the_package(setup):
    model, source, out = setup
    result = tr.run(model, source, out)
    assert len(list(out.rglob("*.rvt"))) == len(list(out.rglob("*.dwg"))) == 1
    assert not (out / "host").exists() and not (out / "unrelated.txt").exists()
    assert (source / "NativeReview/submitted.rvt").is_file()
    assert result["review_required"] and not result["construction_approved"]
    assert result["review_items"]["revision"]["status"] == "hold"
    assert result["review_items"]["coordination_topics"] == 2
    assert result["review_items"]["cooling_rating_review"] == "review"
    assert "services_review" not in result["review_items"]
    dest = out.with_name("relocated")
    shutil.copytree(out, dest)
    receipt = result["manifest_sha256"]
    assert tr.verify(dest, receipt)["review_items"] == result["review_items"]
    with pytest.raises(ValueError, match="Different"):
        tr.verify(dest, "0" * 64)
    with pytest.raises(ValueError, match="separate"):
        tr.run(model, source, out)
    with pytest.raises(ValueError, match="separate"):
        tr.run(model, source, source / "bundle")


@pytest.mark.parametrize(
    "action", ["add", "remove", "rename", "edit", "receipt", "link"]
)
def test_changed_package_never_verifies(setup, action):
    model, source, out = setup
    token = tr.run(model, source, out)["manifest_sha256"]
    d = out / "Air.rvt"
    if action == "add":
        write(out / "another.rvt", "more")
    if action == "remove":
        d.unlink()
    if action == "rename":
        d.rename(out / "other.rvt")
    if action == "edit":
        write(out / "energy/base/eplusout.sql", "changed")
    if action == "receipt":
        write(out / "transmittal.json", {})
    if action == "link":
        (source / "linked.rvt").hardlink_to(d)
    with pytest.raises(ValueError):
        tr.verify(out, token)


@pytest.mark.parametrize(
    "action", ["transient", "persistent", "other", "appears", "input", "copy"]
)
def test_rename_revalidates_without_overwriting(setup, monkeypatch, action):
    model, root, out = setup
    rename = tr.Path.rename
    waits = []
    monkeypatch.setattr(tr.time, "sleep", waits.append)

    def attempt(path, dest):
        if action == "transient" and waits:
            return rename(path, dest)
        if action == "appears":
            write(dest / "user.txt", "keep")
        if action == "input":
            write(root / "Air.rvt", "changed")
        if action == "copy":
            write(path / "Air.rvt", "changed")
        failure = PermissionError("busy")
        failure.winerror = 17 if action == "other" else 5
        raise failure

    monkeypatch.setattr(tr.Path, "rename", attempt)
    if action == "transient":
        result = tr.run(model, root, out)
        assert len(waits) == 1
        assert tr.verify(out, result["manifest_sha256"])["status"] == "verified_copy"
        return
    with pytest.raises((PermissionError, ValueError)):
        tr.run(model, root, out)
    if action == "appears":
        assert (out / "user.txt").read_text() == "keep"
        assert not (out / "Air.rvt").exists()
    else:
        assert not out.exists()
    assert len(waits) == {"persistent": 6, "other": 0}.get(action, 1)


def test_race_has_no_visible_delivery_or_lost_original(setup, monkeypatch):
    model, root, out = setup
    f = root / "Air.rvt"
    copy = tr.shutil.copyfileobj

    def update(*a):
        copy(*a)
        if a[0].name.endswith("Performance.pdf"):
            write(f, "different model")

    monkeypatch.setattr(tr.shutil, "copyfileobj", update)
    with pytest.raises(ValueError, match="Changed issue"):
        tr.run(model, root, out)
    assert not out.exists() and f.read_text() == "different model"
    assert not list(out.parent.glob("hvac-*"))


def test_model_and_source_must_be_within_project(setup):
    _, root, out = setup
    with pytest.raises(ValueError, match="project"):
        tr.run(root.parent.parent / "another.ifc", root, out)
    with pytest.raises(ValueError, match="external"):
        tr.original(root, root.parent / "model.ifc")
    with pytest.raises(ValueError, match="drawing set"):
        tr.sheets(root, {"sheets": [dict(sheet="../host")], "sha256": {}}, {})
