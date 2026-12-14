from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from bsa.plant.placement import check_placement


def fixture():
    # Illustrative dimensions only. The DX unit has two service domains.
    nodes = dict(
        DX=dict(xyz=[-7, 4, 8]),
        S=dict(xyz=[-5, 4, 8]),
        OD=dict(xyz=[-7, 8, 9]),
    )
    duct = dict(a="DX", b="S", start=[-6.8, 4, 8], end=[-5.1, 4, 8], mm=200)
    pipe = dict(a="DX", b="OD", start=[-7, 4.1, 8], end=[-7, 7.9, 9], nominal_mm=9.525)
    job = dict(nodes=nodes, ducts={"D1": duct}, pipes={"G1": pipe})
    observed = deepcopy(nodes)
    observed["DX"]["ends"] = [
        dict(kind="pipes", id=3, xyz=[-7, 4.1, 8], mm=9.525),
        dict(kind="ducts", id=1, xyz=[-6.8, 4, 8], mm=200),
    ]
    observed["S"]["ends"] = [dict(kind="ducts", id=1, xyz=[-5.1, 4, 8], mm=200)]
    observed["OD"]["ends"] = [dict(kind="pipes", id=2, xyz=[-7, 7.9, 9], mm=9.525)]
    return job, observed


def test_order_independent_internal_coordinates_and_local_ids():
    job, observed = fixture()
    before = deepcopy(observed)
    result = check_placement(job, observed)
    assert result["issues"] == []
    assert result["instances"] == 3
    assert result["planned"] == len(result["matched"]) == 4
    assert [(x["mark"], x["run"], x["port"]) for x in result["matched"]] == [
        ("DX", "D1", 1),
        ("DX", "G1", 3),
        ("OD", "G1", 2),
        ("S", "D1", 1),
    ]
    observed["DX"]["ends"].reverse()
    assert check_placement(job, observed) == result
    observed["DX"]["ends"].reverse()
    assert observed == before


def test_moved_instances_and_misplaced_port_with_correct_insertion():
    job, observed = fixture()
    for mark in ("S", "DX"):
        observed[mark]["xyz"] = [0, 0, 19]
        for port in observed[mark]["ends"]:
            port["xyz"] = [0, 0, 19]
    observed["OD"]["ends"][0]["xyz"][0] -= 0.002
    result = check_placement(job, observed)
    missing = [r for r in result["issues"] if r["issue"] == "missing"]
    assert len(missing) == 4
    assert result["matched"] == []
    assert {r["mark"] for r in result["issues"] if r["issue"] == "insertion"} == {
        "DX",
        "S",
    }
    assert next(r for r in missing if r["mark"] == "OD")["nearest_mm"] == pytest.approx(
        2
    )


@pytest.mark.parametrize(
    "changes,expected",
    [
        ({"kind": "ducts"}, "missing"),
        ({"mm": 6.35}, "diameter"),
        ({"xyz": [-7, 4.10007, 8]}, "missing"),
    ],
)
def test_wrong_domain_bore_or_origin(changes, expected):
    job, observed = fixture()
    observed["DX"]["ends"][0].update(changes)
    rows = check_placement(job, observed)["issues"]
    assert any(
        x["issue"] == expected and x["mark"] == "DX" and x["run"] == "G1" for x in rows
    )


def test_no_ambiguous_or_unplanned_ends_and_no_reuse():
    job, observed = fixture()
    end = observed["S"]["ends"][0]
    observed["S"]["ends"].append(dict(end, id=2))
    rows = check_placement(job, observed)["issues"]
    assert {r["issue"] for r in rows} == {"ambiguous", "unassigned"}
    observed["S"]["ends"].pop()
    job["ducts"]["D2"] = dict(job["ducts"]["D1"])
    result = check_placement(job, observed)
    assert [r["issue"] for r in result["issues"]] == ["reused", "reused"]
    del observed["DX"]
    with pytest.raises(ValueError, match="inventory"):
        check_placement(job, observed)


@pytest.mark.skipif(
    not (os.environ.get("BSA_TEST_REVIT") and os.environ.get("BSA_TEST_PYREVIT")),
    reason="Requires a dedicated licensed Revit session and pinned batch runner",
)
def test_private_batch_rejects_displaced_terminal_before_creating_runs(
    tmp_path, monkeypatch
):
    from bsa.plant import design, native

    model = dict(
        building="Placement check",
        source="Development fixture",
        attribution="Synthetic",
        use="office",
        storeys=3,
        height_m=12.0,
        outline=[[-9, -6], [9, -6], [9, 6], [6, 6], [6, 5.5], [-9, 5.5], [-9, -6]],
    )
    root = Path(__file__).resolve().parents[1]
    brief = json.loads((root / "benchmarks/plant/brief.json").read_bytes())
    plan = design.plan(model, brief)
    key = next(k for k, n in plan["nodes"].items() if n["kind"] == "terminal")
    original = native.payload

    def displace(*args):
        job = original(*args)
        # Move only the family target after compiling its local connector geometry.
        xyz = list(job["nodes"][key]["xyz"])
        xyz[0] += 0.002
        job["nodes"][key]["xyz"] = xyz
        return job

    monkeypatch.setattr(native, "payload", displace)
    with pytest.raises(ValueError, match="Port placement before routing"):
        native.author(
            model,
            brief,
            plan,
            tmp_path,
            Path(os.environ["BSA_TEST_REVIT"]),
            Path(os.environ["BSA_TEST_PYREVIT"]),
        )
    result = json.loads((tmp_path / "reopened.json").read_bytes())["placement"]
    missing = [r for r in result["issues"] if r["issue"] == "missing"]
    assert len(missing) == 1 and missing[0]["mark"] == key
    assert missing[0]["nearest_mm"] == pytest.approx(2, abs=0.002)
    assert len(result["matched"]) == result["planned"] - 1
    assert not (tmp_path / "Air.rvt").exists()
    log = (tmp_path / "progress.txt").read_text(encoding="utf8").splitlines()
    assert set(plan["ducts"]).isdisjoint(log)
