"""Exercise prior issue binding, protected rooms and the printed annual changes."""

from copy import deepcopy
from pathlib import Path
import json

from pypdf import PdfReader
import pytest

from bsa.plant import routed_impact as impact, routed_report
from bsa.plant.issue import digest, save


@pytest.fixture
def project(tmp_path):
    def zone(tag):
        trial = dict(inside_hours=2860, hours=3285, unavailable_hours=0, vr_ms=0.1)
        return dict(
            people=1,
            targets={"summer": 24},
            required_outdoor_lps=7,
            modelled_outdoor_lps=7.1,
            units=dict(Local=dict(tag=tag)),
            issues=[],
            pending=[],
            comfort=trial,
            sensitivity=dict(trial, vr_ms=0.2),
            hvac_kwh=122,
            peak_kw=1.2,
            unmet_h=2.25,
        )

    result = dict(
        hours=8760,
        occupied_h=3285,
        on_h=4745,
        rooms=dict(N=zone("V1"), S=zone("V2")),
        hvac_kwh=244,
        peak_kw=1.94,
        missing_paths=["S"],
        missing_plant=[],
        wet_without_drain=["V2"],
        failed=[],
    )
    result["rooms"]["S"]["pending"].append("outdoor path")
    annual = {
        name: dict(engine="2" * 64, result=deepcopy(result))
        for name in ("declared", "outdoors")
    }
    old = dict(epw_sha256="a" * 64, issued=annual)
    before, after = tmp_path / "prior", tmp_path / "candidate"
    for folder in [before, after]:
        folder.mkdir()
    save(before / "annual.json", old)
    save(
        before / "routed-issue.json",
        dict(annual=dict(sha256=digest(before / "annual.json"))),
    )
    order = dict(
        previous_sha256=digest(before / "routed-issue.json"), loads={"N": {"people": 4}}
    )
    trial = dict(epw_sha256="a" * 64, combined=deepcopy(annual))
    for case in trial["combined"].values():
        updated = case["result"]
        updated.update(hvac_kwh=279, peak_kw=2.08)
        n = updated["rooms"]["N"]
        n.update(
            hvac_kwh=157, peak_kw=1.41, people=4, modelled_outdoor_lps=22.1, unmet_h=1
        )
        n["comfort"]["inside_hours"] += 5
        n["sensitivity"]["inside_hours"] -= 9
    return after, before, order, trial


@pytest.mark.parametrize(
    "fault", ["extra", "missing_paths", "missing_plant", "wet_without_drain"]
)
def test_stops_on_protected_or_missing_services_and_retains_prior(project, fault):
    after, before, order, annual = project
    a = annual["combined"]["outdoors"]["result"]
    if fault == "extra":
        a["rooms"]["S"]["issues"].append("sensitivity")
    else:
        a[fault].append("V1" if fault == "wet_without_drain" else "N")
    signature = digest(before / "annual.json")
    with pytest.raises(ValueError, match="impact-hold"):
        impact.evaluate(*project)
    data = json.loads((after / "impact-hold.json").read_text())
    assert data["holds"].keys() == {"outdoors"}
    assert data["previous_sha256"] == order["previous_sha256"]
    assert data["previous_annual_sha256"] == digest(before / "annual.json") == signature
    if fault == "extra":
        assert data["holds"]["outdoors"] == [
            dict(
                room="S",
                unit="V2",
                reason="New thermal failures",
                items=["sensitivity"],
            )
        ]
    else:
        assert data["holds"]["outdoors"][0]["reason"] == fault
    assert not (after / "Air.rvt").exists()


@pytest.mark.parametrize(
    "fault",
    [
        "index",
        "prior",
        "weather",
        "engine",
        "hours",
        "occupied",
        "unit",
        "outdoor",
        "kwh",
        "NaN",
        "speed",
        "missing",
        "unknown",
        "undeclared",
        "rooms",
        "setpoint",
    ],
)
def test_incompatible_annual_evidence_fails_closed(project, fault):
    after, before, order, annual = project
    a = annual["combined"]["declared"]
    info = a["result"]
    p = info["rooms"]["S"]
    if fault == "index":
        (before / "annual.json").write_text("{}")
    if fault == "prior":
        order["previous_sha256"] = "f" * 64
    if fault == "weather":
        annual["epw_sha256"] = "b" * 64
    if fault == "engine":
        a["engine"] = "c" * 64
    if fault == "hours":
        info["hours"] = 8784
    if fault == "occupied":
        info["occupied_h"] -= 1
    if fault == "unit":
        p["units"]["Local"]["tag"] = "V7"
    if fault == "outdoor":
        p["modelled_outdoor_lps"] = 5
    if fault == "kwh":
        p["hvac_kwh"] = 123
    if fault == "NaN":
        info["hvac_kwh"] = float("nan")
    if fault == "speed":
        p["sensitivity"]["vr_ms"] = 0.15
    if fault == "missing":
        del annual["combined"]["outdoors"]
    if fault == "unknown":
        p["comfort"]["unavailable_hours"] = 3250
    if fault == "undeclared":
        order["loads"] = {"Q": {}}
    if fault == "rooms":
        del info["rooms"]["N"]
    if fault == "setpoint":
        p["targets"]["summer"] = 25
    with pytest.raises(ValueError):
        impact.evaluate(*project)


def test_room_failures_remain_visible_and_coincident_peak_is_separate(project):
    first, _, _, candidate = project
    info = candidate["combined"]["declared"]["result"]["rooms"]["N"]
    info["issues"].append("humidity")
    v = impact.evaluate(*project)["cases"]["declared"]
    assert not (first / "impact-hold.json").exists()
    assert v["protected_new_failures"] == [] and v["protected_kwh_change"] == 0
    assert v["delta_kwh"] == 35
    assert v["delta_coincident_peak_kw"] == pytest.approx(0.14)
    assert v["rooms"]["N"]["new_failures"] == ["humidity"]
    assert v["rooms"]["N"]["delta_room_peak_kw"] == pytest.approx(0.21)
    assert v["rooms"]["N"]["delta_unmet_h"] == -1.25
    assert v["rooms"]["N"]["delta_compliant_h"] == dict(comfort=5, sensitivity=-9)
    assert impact.signed(-1.2e-5, 3) == "0.000"


@pytest.mark.parametrize(
    "fault",
    [
        "title",
        "room",
        "gap",
        "peak",
        "link",
        "prior",
        "total",
        "evidence",
        "hidden",
        "trial",
    ],
)
def test_two_issue_report_is_rederived_from_separate_annual_sources(
    project, monkeypatch, fault
):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac")
    )
    import check_change_effect as review

    out, prev, order, candidate = project
    evidence = impact.evaluate(*project)
    saved = dict(epw_sha256=candidate["epw_sha256"], issued=candidate["combined"])
    save(out / "annual.json", saved)
    save(
        out / "routed-issue.json", dict(annual=dict(sha256=digest(out / "annual.json")))
    )
    pdf = out / "change.pdf"
    cfg = dict(vr_ms=0.1, sensitivity_ms=0.2)
    plan = dict(
        room_layout=dict(brief=dict(simulation=cfg)),
        ifc_sha256="a" * 64,
        design_sha256="b" * 64,
    )
    book = routed_report.Book(pdf, plan)
    impact.pages(book, plan, saved, evidence)
    assert book.finish() == 1
    printed = [
        " ".join(v.split()) for v in PdfReader(pdf).pages[0].extract_text().splitlines()
    ]
    printed.extend(
        c + " / Control trials within this issue" for c in ["Declared", "Outdoors"]
    )
    detail = dict(annual_change=deepcopy(evidence))
    link = dict(previous_annual_sha256=digest(prev / "annual.json"))

    def check():
        return review.compare(
            prev, out, order["loads"], delta=detail, link=link, fields=printed
        )

    assert check() == evidence["cases"]
    if fault == "title":
        printed.remove("Effect of the room load order")
    if fault == "room":
        printed.remove("+5")
    if fault == "gap":
        printed.remove("Review")
    if fault == "peak":
        printed.remove("+0.140")
    if fault == "link":
        link.clear()
    if fault == "prior":
        link["previous_annual_sha256"] = "a" * 64
    if fault == "total":
        detail["annual_change"]["cases"]["outdoors"]["delta_kwh"] = 77
    if fault == "evidence":
        detail.clear()
    if fault == "hidden":
        detail.clear()
        link.clear()
    if fault == "trial":
        printed.pop()
    with pytest.raises(ValueError):
        check()
