"""Model-derived geometric evidence is independent of scheduled supply duties."""

import pytest
from bsa.model_adapters import revit
from bsa.observed_air import review
from bsa.readback.codec import from_document, load_json
from bsa.readback.primitives import straight

from bsa import workspace


@pytest.fixture
def office():
    case = workspace.ROOT / "examples/model-readback"
    doc, brief = [load_json(case / p) for p in ("model.json", "duties.json")]
    rows = {e["uid"]: e for e in doc["elements"]}
    return rows, lambda: review(from_document(doc), brief)


def _result(run, check):
    return [f for f in run["branches"][0]["findings"] if f["check"] == check]


@pytest.mark.parametrize(
    ("edit", "status", "reason"),
    [
        (dict(length_m=5), "fail", "straight_length_disagrees"),
        (dict(length_m=0.5), "fail", "length_shorter_than_chord"),
        (dict(length_m=None), "pending", "missing_run_length"),
        (dict(axis_m=[]), "pending", "missing_run_axis"),
        (dict(axis_m=[[1.1, 3, 2.6], [3.8, 3, 2.6]]), "fail", "axis_misses_end_port"),
        (dict(axis_m=[[1, 3, 2.6], [1, 3, 2.6]]), "fail", "degenerate_run_axis"),
    ],
)
def test_invalid_run_cannot_be_hidden_by_linked_ports(office, edit, status, reason):
    items, check = office
    items["trunk"].update(edit)
    verdict = check()
    assert verdict["status"] == status
    assert verdict["checks"] == dict(duties="pass", geometry=status, connectivity="pass")
    row = next(f for f in _result(verdict, "run_geometry") if f["components"] == ["trunk"])
    assert reason in row["evidence"]["failures"] + row["evidence"]["pending"]


def test_both_joint_normals_inverted(office):
    items, check = office
    for id in ("unit", "trunk"):
        port = items[id]["ports"][0]
        port["normal"] = [-v for v in port["normal"]]
    verdict = check()
    assert all(f["status"] == "pass" for f in _result(verdict, "joint"))
    assert verdict["checks"]["geometry"] == "fail"
    assert any("end_normal_off_axis" in f["evidence"]["failures"] for f in _result(verdict, "run_geometry"))


def test_curved_route_may_be_longer_and_axis_may_be_reversed(office):
    items, check = office
    trunk = items["trunk"]
    trunk["axis_m"].reverse()
    assert check()["status"] == "pass"
    trunk.update(role="flex_duct", length_m=3.28)
    trunk["axis_m"].insert(1, [2, 3.5, 2.6])
    assert check()["status"] == "pass"
    trunk["length_m"] = 2.7
    assert check()["status"] == "fail"


def test_non_round_interfaces_need_rotation_evidence(office):
    items, check = office
    for item in items.values():
        for p in item["ports"]:
            p.update(shape="rectangular", size_m=[0.3, 0.2], width_axis=[0, 0, 1])
    assert check()["status"] == "pass"
    p = items["unit"]["ports"][0]
    del p["width_axis"]
    p["size_m"].reverse()
    verdict = check()
    assert verdict["checks"]["geometry"] == "pending" and verdict["checks"]["duties"] == "pass"
    p["size_m"] = [0.21, 0.3]
    assert check()["status"] == "fail"


def test_revit_native_axes_can_recover_an_unoriented_square():
    ports = [
        dict(
            id=i,
            xyz_mm=[1000 * i, 0, 0],
            axis=[sign, 0, 0],
            shape="Rectangular",
            size_mm=[200, 200],
            axes=[[0, 1, 0], [0, 0, sign], [sign, 0, 0]],
            connected=False,
            peers=[],
        )
        for i, sign in enumerate((-1, 1))
    ]
    element = dict(
        id=3,
        uid="d",
        category="OST_DuctCurves",
        path_mm=[[0, 0, 0], [1000, 0, 0]],
        bounds_mm=[[0, -100, -100], [1000, 100, 100]],
        ports=ports,
    )
    data = dict(schema="bsa.air-design-observation/1", elements=[element], architecture=dict(rooms=[]))

    def sweep():
        return straight(revit.project(data, frame="test").elements[0])

    assert sweep().size == (0.2, 0.2)
    ports[0]["axes"][2] = [1, 0, 0]
    with pytest.raises(ValueError, match="contradicts"):
        sweep()
    ports[0]["axes"][2] = [0, 1, 0]
    with pytest.raises(ValueError, match="axes"):
        sweep()
    del ports[0]["axes"]
    assert sweep() is None
