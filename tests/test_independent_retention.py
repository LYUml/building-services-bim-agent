"""Fault injection for geometric review of retained services and port families."""

from copy import deepcopy
from pathlib import Path
import hashlib
import json

import pytest

ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac"


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    import check_retained_services

    return check_retained_services


def test_freecad_hvac_adaptation_has_pinned_notice_and_original_license():
    ref = json.loads((ROOT / "hvac_junction.json").read_text(encoding="utf8"))
    assert ref["license"] == "LGPL-2.1-or-later"
    assert ref["revision"] == "51a213484826f16f23e8d85aee73cfbc5b854705"
    assert (
        ref["upstream_files"]["freecad/HVAC/core/NetworkParser.py"]
        == "9813a8ca01591803f2ef6df8dc6e11082a439b94d9e77b37d71df4e3d9c28f59"
    )
    assert (
        hashlib.sha256((ROOT / "hvac_junction.LICENSE").read_bytes()).hexdigest()
        == ref["upstream_files"]["LICENSE"]
    )
    s = (ROOT / "hvac_junction.py").read_text(encoding="utf8")
    assert ref["copyright"] in s and ref["license"] in s and ref["modifications"]


@pytest.mark.parametrize(
    "last,expected",
    [
        ([0, 2, 0], ("tee", 2)),
        ([0, 0, -1], ("tee", 2)),
        ([1, 1, 0], ("lateral_tee", 2)),
        ([-4, 0, 0], ("generic", None)),
    ],
)
def test_freecad_port_families(reader, last, expected):
    assert reader.classify([(3, 0, 0), (-1, 0, 0), last]) == expected
    assert reader.classify([(1, 1, 0), (-1, 1, 0), (0, -1, 0)]) == ("wye", None)
    assert reader.classify([(0, -1, 0), (-1, 0, 0), (1, 0, 0)]) == ("tee", 0)


@pytest.mark.parametrize("last", [[0, 0, 0], [float("nan"), -1, 0], [0, 1]])
def test_invalid_vectors_cannot_certify_a_fitting(reader, last):
    with pytest.raises(ValueError):
        reader.classify([(1, 0, 0), (-1, 0, 0), last])


def joined(supply):
    ports = []
    links = {}
    items = {"J": dict(role="DuctFitting", connectors=ports)}
    for mark, x, y, origin, other, flow in [
        ("1", 1, 0, "J", "T", 71),
        ("2", 0, -1, "Unit", "J", 147),
        ("3", -1, 0, "J", "R", 76),
    ]:
        if mark != "2":
            items[other] = dict(connectors=[dict(domain="DomainHvac")])
        links[mark] = dict(a=origin, b=other) if supply else dict(a=other, b=origin)
        reference = dict(
            api_connected_to=True,
            reciprocal_reference=True,
            owner_unique_id="id" + mark,
        )
        ports.append(
            dict(
                normal=[x, y, 0],
                references=[reference],
                origin_m=[x, y, 1],
                flow_m3h=flow,
                direction="In" if (mark == "2") == supply else "Out",
            )
        )
        items[mark] = dict(
            unique_id="id" + mark, axis_m=[[2 * x, 2 * y, 1], [x, y, 1]], flow_m3h=flow
        )
    return dict(unit="Unit", system="S" if supply else "E", ducts=links), items


@pytest.mark.parametrize("side", [True, False])
@pytest.mark.parametrize(
    "fault",
    [
        "link",
        "direction",
        "lost",
        "zero",
        "tilt",
        "lateral",
        "trunk",
        "trace",
        "role",
        "missing",
    ],
)
def test_tee_faults_are_detected_even_with_identical_report_fields(reader, side, fault):
    spec, items = joined(side)
    assert reader.tee(spec, "Unit", items) == "J"
    ports = items["J"]["connectors"]
    if fault == "link":
        ports[1]["references"][0]["reciprocal_reference"] = False
    if fault == "direction":
        ports[1]["direction"] = ports[0]["direction"]
    if fault == "lost":
        ports[1]["flow_m3h"] = items["2"]["flow_m3h"] = 149
    if fault == "zero":
        ports[2]["flow_m3h"] = 0
    if fault == "tilt":
        ports[2]["normal"][2] = 0.1
    if fault == "lateral":
        ports[1]["normal"] = [0.6, -0.8, 0]
        items["2"]["axis_m"][0] = [0.6, -1.8, 1]
    if fault == "trunk":
        for k in ("normal", "origin_m"):
            ports[1][k], ports[0][k] = ports[0][k], ports[1][k]
        items["2"]["axis_m"], items["1"]["axis_m"] = (
            items["1"]["axis_m"],
            items["2"]["axis_m"],
        )
    if fault == "trace":
        items["2"]["axis_m"][1][2] += 0.029
    if fault == "role":
        items["J"]["role"] = "Terminal"
    if fault == "missing":
        spec["ducts"].pop("3")
    with pytest.raises(ValueError):
        reader.tee(spec, "Unit", items)


@pytest.mark.parametrize(
    "fault", ["run", "mark", "missing", "extra", "move", "audit", "deleted", "unlock"]
)
def test_horizontal_distance_and_bay_are_derived_from_native_evidence(reader, fault):
    old = dict(
        services=dict(
            W=dict(
                drain=dict(
                    target="End",
                    C=dict(mark="Pipe"),
                    passage=dict(room="West", via=[dict(room="Core")]),
                )
            )
        )
    )
    before = dict(
        Pipe=dict(axis_m=[[4, 1, 2.3], [1, 5, 2.2]]), Unit=dict(origin_m=[0, 0, 2.35])
    )
    after = deepcopy(before)
    audit = dict(
        anchored=True,
        before_xyz=[0, 0, 2.35],
        after_xyz=[0, 0, 2.35],
        fixed=["Held-End", "Held-Pipe"],
    )
    study = dict(
        retained_service_runs=dict(End=5),
        issued=dict(Core=dict(unit="Unit")),
        rooms=dict(
            Core=dict(retention=audit, selected=73, options=[dict(candidate=73)])
        ),
    )
    printed = []

    def check():
        return reader.review(
            old, {}, {"Core"}, study, [before, after], {"Core": "L4"}, printed.append
        )

    assert check()["runs_m"] == dict(Pipe=5)
    assert printed == [["L4", "Unit", "Local tree", "0.0", k] for k in ("End", "Pipe")]
    if fault == "run":
        after["Pipe"]["axis_m"][0][0] -= 0.1
    if fault == "mark":
        audit["fixed"][1] = "Held-C"
    if fault == "missing":
        audit["fixed"].pop()
    if fault == "extra":
        study["retained_service_runs"]["Q"] = 1
    if fault == "move":
        after["Unit"]["origin_m"][0] = 0.005
    if fault == "audit":
        audit["after_xyz"][0] = 0.003
    if fault == "deleted":
        del study["rooms"]["Core"]["retention"]
    if fault == "unlock":
        del study["retained_service_runs"]
    with pytest.raises(ValueError):
        check()


@pytest.mark.parametrize(
    "fault", ["missing", "air", "people", "hours", "sum", "speed", "targets", "length"]
)
def test_protected_room_impact_is_reported_under_common_conditions(reader, fault):
    from check_change_effect import impact

    comfort = dict(hours=365, inside_hours=300, vr_ms=0.1)
    r = dict(
        people=1,
        targets={"winter": 21},
        required_outdoor_lps=8,
        modelled_outdoor_lps=8.1,
        hvac_kwh=100,
        peak_kw=2,
        unmet_h=0,
        comfort=comfort,
        sensitivity=dict(comfort, vr_ms=0.2),
        issues=[],
    )
    old = dict(
        hours=8760,
        occupied_h=365,
        on_h=730,
        hvac_kwh=200,
        peak_kw=3,
        rooms=dict(T=r, Other=deepcopy(r)),
    )
    new = deepcopy(old)
    new.update(hvac_kwh=225, peak_kw=3.2)
    new["rooms"]["T"].update(people=2, hvac_kwh=126, peak_kw=3)
    other = new["rooms"]["Other"]
    other.update(issues=["sensitivity"], unmet_h=0.25, hvac_kwh=99)
    other["sensitivity"]["inside_hours"] -= 36
    result = impact(old, new, {"T"})
    assert result["protected_new_failures"] == ["Other"]
    assert result["rooms"]["Other"]["delta_compliant_h"] == dict(
        comfort=0, sensitivity=-36
    )
    assert result["rooms"]["Other"]["delta_unmet_h"] == 0.25
    assert result["delta_coincident_peak_kw"] == pytest.approx(0.2)
    assert result["protected_kwh_change"] == -1 and result["delta_kwh"] == 25
    if fault == "missing":
        new["rooms"].pop("Other")
    if fault == "air":
        other["modelled_outdoor_lps"] += 1
    if fault == "people":
        other["people"] = 5
    if fault == "hours":
        new["on_h"] = 7300
    if fault == "sum":
        new["hvac_kwh"] += 29
    if fault == "speed":
        other["sensitivity"]["vr_ms"] = 0.19
    if fault == "targets":
        other["targets"]["winter"] = 25
    if fault == "length":
        other["comfort"]["hours"] -= 1
    with pytest.raises(ValueError):
        impact(old, new, {"T"})
