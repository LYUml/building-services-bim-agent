"""A previous design is evidence, not permission to break current limits."""

import itertools
import json
import math
import numpy as np
import pytest
import shapely as sh

from bsa.plant.issue import digest
from bsa.split_system import joint, revision, siting


def option(x, score=80, energy=1, keep=False):
    return dict(
        ok=True,
        retained=keep,
        energy=np.array([energy * 10**3.5]),
        score=score,
        footprint=sh.box(x, 0, x + 0.5, 0.5),
    )


def test_revision_preserves_a_dominated_but_still_compliant_design():
    old = option(0, 60, 3, True)
    new = option(1, 80, 1)
    got, summary = joint.choose([[new, old]], 55, preserve=True)
    assert summary["minimum_replacements"] == 0
    assert got[0] is old
    assert joint.choose([[old, new]], 55)[0][0] is new


@pytest.mark.parametrize("conflict", ["sound", "space"])
def test_minimum_changes_are_subordinate_to_global_serviceability(conflict):
    a, b = option(0, 74, 58, True), option(1, 75, 59, True)
    if conflict == "space":
        b.update(footprint=a["footprint"], energy=np.array([1e4]))
    groups = [[a, option(2, 70, 5)], [b, option(3, 78, 6)]]
    selected, summary = joint.choose(groups, 55, preserve=True)

    def cost(pair):
        energy = sum(float(v["energy"][0]) for v in pair)
        if joint.overlap(*pair) or energy > 10**5.5:
            return (math.inf, math.inf)
        return (
            sum(not v["retained"] for v in pair),
            10 * math.log10(energy) - sum(v["score"] for v in pair) / 2,
        )

    assert cost(selected) == min(map(cost, itertools.product(*groups)))
    assert summary["minimum_replacements"] == 1
    with pytest.raises(ValueError, match="feasible revision"):
        joint.choose([[a], [b]], 55, preserve=True)


def test_rebind_by_coordinates_and_orientation(monkeypatch):
    stale = dict(anchor=[0, 0], along=[1, 0], setback_m=1.2)
    z = dict(id="site-room", floor="L", key="Z001", z=0, h=3)
    prior = dict(zone=z, slot=stale, choice=dict(mount=0))

    def select(zone, b, slot, choice, scene, windows):
        assert slot == stale and choice == dict(mount=1, setback_m=1.2)
        return dict(choice=choice, ok=True)

    assert revision.retain is siting.retain
    assert revision.layout.select is siting.select
    monkeypatch.setattr(siting, "select", select)
    slots = [dict(stale, along=[0, 1]), stale]
    group = []
    revision.retain(prior, z, slots, {}, [], {}, group)
    assert group[0]["retained"]
    for candidates in ([stale, stale], slots[:1]):
        old = dict(zone=z, slot=stale, choice=dict(mount=0))
        revision.retain(old, z, candidates, {}, [], {}, group)
        assert "ambiguous" in old["reason"]
    revision.retain(prior, dict(z, h=2.85), slots, {}, [], {}, group)
    assert len(group) == 1 and "elevation" in prior["reason"]


def issue(tmp_path):
    root = tmp_path / "issued"
    root.mkdir()
    paths = {
        "Proposal": "plan.json",
        "Revit": "Air.rvt",
        "Readback": "reopened.json",
        "Annual": "energy/annual.json",
        "Services": "services.json",
        "BCF": "Coordination/Coordination.bcf",
        "Brief": "inputs/brief.json",
        "Model": "inputs/building.json",
        "Traverse": "field-template.json",
        "Logger map": "logger-map.json",
        "M-001": "M-001/Drawing.dwg",
        "M-501": "M-501/Drawing.dwg",
        "Revision": "revision.json",
    }
    for name in [
        *paths.values(),
        "M-001/Drawing.pdf",
        "M-501/Drawing.pdf",
        "Performance.pdf",
    ]:
        p = root / name
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(b"{}")
    (root / "plan.json").write_text(
        json.dumps(
            {"input_sha256": [digest(root / paths[k]) for k in ("Model", "Brief")]}
        )
    )
    manifest = dict(
        sha256={k: digest(root / v) for k, v in paths.items()},
        revit_exit=0,
        report_sha256=digest(root / "Performance.pdf"),
        sheets=[
            dict(
                sheet=label,
                reopened=True,
                plot=dict(pdf_sha256=digest(root / label / "Drawing.pdf")),
            )
            for label in ("M-001", "M-501")
        ],
    )
    (root / "issue.json").write_text(json.dumps(manifest))
    return root


@pytest.mark.parametrize(
    "name",
    [
        "Air.rvt",
        "inputs/building.json",
        "inputs/brief.json",
        "plan.json",
        "Performance.pdf",
        "M-001/Drawing.dwg",
        "M-501/Drawing.pdf",
        "energy/annual.json",
        "services.json",
        "revision.json",
    ],
)
def test_any_changed_source_or_issued_file_stops_reuse(tmp_path, monkeypatch, name):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root = issue(tmp_path)
    snapshot = revision.snapshot(root, tmp_path / "new")
    (root / name).write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed previous issue"):
        revision.check_manifest(snapshot)
    with pytest.raises(ValueError, match="Changed previous issue"):
        revision.snapshot(root, tmp_path / "new")


def test_previous_thermostat_trials_are_retained(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root = issue(tmp_path)
    folder = root / "Control" / "0"
    folder.mkdir(parents=True)
    old = folder.parent / "original.json"
    old.write_text("{}")
    data = {"weather_sha256": digest(old)}
    for mode in ("base", "near_rating"):
        data[mode] = dict(idf_sha256=digest(old), sql_sha256=digest(old))
        (folder / mode).mkdir()
        for file in ("model.idf", "eplusout.sql", "climate.epw"):
            (folder / mode / file).write_bytes(old.read_bytes())
    annual = folder / "annual.json"
    annual.write_text(json.dumps(data))
    decision = dict(
        original_sha256=digest(old),
        attempts=[
            dict(cases={}, annual_sha256=digest(annual)),
            dict(reasons=["capacity"]),
        ],
    )
    files = {}
    revision.bind_controls(root, decision, files)
    assert len(files) == 8
    revision.check_manifest({"files": files})
    (folder / "near_rating/eplusout.sql").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed previous issue"):
        revision.check_manifest({"files": files})
    annual.write_text("{}")
    with pytest.raises(ValueError, match="previous control study"):
        revision.bind_controls(root, decision, {})


def test_sibling_rollback_and_path_selection(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root = issue(tmp_path)
    with pytest.raises(ValueError, match="separate"):
        revision.snapshot(root, root / "candidate")
    manifest = json.loads((root / "issue.json").read_bytes())
    manifest["sheets"][0]["sheet"] = "../unknown"
    (root / "issue.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="reopened drawing"):
        revision.snapshot(root, tmp_path / "new")


def test_airflow_and_diameter_are_part_of_a_retained_installation():
    from copy import deepcopy

    old = {"items": {}}
    for p in ("U", "R", "S"):
        old["items"][p + "002"] = dict(xyz=[1, 2, 3], airflow=520, selection=p)
    for p in ("BR", "BS"):
        old["items"][p + "002"] = dict(m=0.45, q=520, mm=254)
    assert revision.air_consistent(old, deepcopy(old), "Z002")
    for tag, field, value in [
        ("S", "airflow", 400),
        ("U", "selection", "changed"),
        ("R", "xyz", [1, 2, 3.1]),
        ("BS", "mm", 300),
        ("BR", "q", 510),
        ("BR", "m", 0.46),
    ]:
        new = deepcopy(old)
        new["items"][tag + "002"][field] = value
        assert not revision.air_consistent(old, new, "Z002")


def test_review_never_promotes_an_unverified_change():
    change = dict(
        review=[],
        rooms={"Z001": {"retained": False}, "Z002": {"retained": True}},
        previous_issue_sha256="a" * 64,
    )

    def run(**kw):
        opts = dict(
            change=change,
            failed=[],
            uncertain=[],
            alerts=[],
            service={"status": "pass"},
            coordination={"topics": 0},
        )
        return revision.disposition(**(opts | kw))

    assert run()["status"] == "awaiting_visual_review"
    for opts in (
        dict(failed=["Z001"]),
        dict(uncertain=["Z002"]),
        dict(alerts=["warning"]),
        dict(service={"status": "review"}),
        dict(coordination={"topics": 1}),
        dict(change=dict(change, open_evidence=["Cooling rating basis"])),
        dict(change=dict(change, review=["Z002 loaded airflow"])),
    ):
        assert run(**opts)["status"] == "hold"


def test_outstanding_evidence_is_independent_of_physical_replay():
    service = dict(
        rooms={"X": dict(air={})}, wind=dict(status="pass", site_verified=False)
    )
    annual = dict(cooling_basis=dict(status="review", verified_rating=False))
    assert revision.open_evidence(service, annual) == [
        "Outdoor wind and discharge",
        "Cooling rating basis",
        "X low fan duty",
    ]
    service["wind"]["site_verified"] = True
    annual["cooling_basis"].update(status="pass", verified_rating=True)
    assert revision.open_evidence(service, annual) == ["X low fan duty"]
