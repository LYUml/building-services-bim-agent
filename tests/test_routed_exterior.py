"""Analytic limits and routing decisions for a hypothetical exterior screen."""

from copy import deepcopy
from datetime import datetime, timedelta
import hashlib
import math

import numpy as np
import pytest
import shapely as sh

from bsa.plant import bank_annotation, bank_sheet, routed_exterior as ext, routed_report


def criteria():
    return dict(
        basis="assumption",
        source="Synthetic upper screen",
        limit_dba=70,
        reserve_db=1,
        near_m=0.5,
        directivity=2,
        intake_gap_m=1,
        max_aligned_h=8760,
        epw_sha256="a" * 64,
        powers_dba=dict(OA={"A": 40}, EA={"A": 40}, outdoor={"B": 60}),
    )


def equipment():
    def obj(k, x, y):
        return dict(
            kind=k,
            selection="B" if k == "outdoor" else "A",
            size=[0.4, 0.3, 0.2],
            xyz=[x, y, 2],
        )

    return (
        dict(
            nodes={"in": obj("hood", 2, 2), "out": obj("hood", 2, -2)},
            ducts=dict(
                feed=dict(system="OA", a="in", q=50),
                relief=dict(system="EA", b="out", q=50),
            ),
        ),
        dict(unit=obj("outdoor", 4, 2)),
    )


def scene():
    return [
        dict(
            id="w",
            level="L",
            xyz=[0, 0, 1.5],
            prism=dict(wkt=sh.box(-1, -1, 1, 1).wkt, low=0, high=3),
        )
    ]


def station():
    # Wind from east for the first hour, from south for two, otherwise calm.
    return np.array([90.0, 180, 180] + [270.0] * 8757), np.array(
        [2.0, 4, 3] + [0.0] * 8757
    )


def evaluate(**changes):
    cfg = dict(criteria(), **changes)
    ext.validate(cfg)
    return ext.evaluate(cfg, scene(), station(), ext.inventory(*equipment(), cfg))


def test_prism_combines_different_nearest_points_and_plan_exposure(tmp_path):
    r = evaluate()
    # Distances squared 2, 2 and 10 at three individual minima.
    expected = 10 * math.log10((1e4 / 2 + 1e4 / 2 + 1e6 / 10) / (2 * math.pi))
    assert r["peak_dba"] == pytest.approx(expected)
    assert r["headroom_db"] == pytest.approx(69 - expected)
    assert r["minimum_gap_m"] == 1.5 and r["calm_h"] == 8757
    assert {p["source"]: p["hours"] for p in r["paths"]} == {
        "out": [0, 2, 2, 2, 0],
        "unit": [1] * 5,
    }
    assert not r["field_verified"] and not r["reentry_verified"]
    book = routed_report.Book(
        tmp_path / "screen.pdf", dict(ifc_sha256="1" * 64, design_sha256="a" * 64)
    )
    routed_report.exterior_rows(book, r)
    assert book.finish() >= 1


@pytest.mark.parametrize(
    "changes,why",
    [
        (dict(near_m=1.42), "near field"),
        (dict(max_aligned_h=1), "alignment"),
        (dict(intake_gap_m=1.51), "gap"),
        (dict(limit_dba=43), "budget"),
        (dict(max_aligned_h=True), "hours"),
        (dict(max_aligned_h=8761), "hours"),
        (dict(directivity=9), "directivity"),
        (dict(reserve_db=70), "budget"),
        (dict(basis="measured"), "assumptions"),
        (dict(epw_sha256="bad"), "fingerprint"),
        (dict(near_m=float("nan")), "near_m"),
        (dict(source=" "), "assumptions"),
    ],
)
def test_holds(changes, why):
    with pytest.raises(ValueError, match=why):
        evaluate(**changes)


def test_coverage_and_degenerate_inputs():
    plan, units = equipment()
    c = criteria()
    with pytest.raises(ValueError, match="sound power"):
        ext.inventory(plan, dict(unit=dict(units["unit"], selection="other")), c)
    sources = ext.inventory(plan, units, c)
    with pytest.raises(ValueError, match="windows"):
        ext.evaluate(c, [], station(), sources)
    with pytest.raises(ValueError, match="exposure"):
        ext.exposure(sources, (np.ones(8760), np.zeros(8760)))
    sources["unit"]["xyz"] = [2.2, 2, 2]
    with pytest.raises(ValueError, match="exposure"):
        ext.exposure(sources, station())
    plan["nodes"]["unused"] = plan["nodes"]["in"]
    with pytest.raises(ValueError, match="every intake"):
        ext.inventory(plan, units, c)
    plan["ducts"]["feed"]["q"] = 0
    with pytest.raises(ValueError, match="dedicated"):
        ext.inventory(plan, units, c)


def test_failed_option_is_not_published_and_reopen_is_checked(monkeypatch):
    plan, units = equipment()
    c = dict(criteria(), limit_dba=45)
    groups = dict(fan=dict(dx={"target": "unit"}, drain={"target": "drain"}))
    source = dict(services=groups, exterior=c)
    item = dict(
        kind="WINDOW", section="void", id="w", wkt=scene()[0]["prism"]["wkt"], z=0, h=3
    )
    data = dict(
        inventory={"WINDOW": 1}, elements=[item], pending=[], exposure_weather=station()
    )
    floors = {"L": [dict(item, p=sh.from_wkt(item["wkt"]))]}
    data["exposure_station"] = {"station_id": "Test", "city": "Test", "country": "Test"}
    check = ext.prepare(plan, source, floors, data)
    check(dict(drain=dict(kind="airbreak")), {})
    assert "exterior" not in plan
    devices = dict(units, drain=dict(kind="airbreak"))

    def line(x):
        return {"L": dict(service="L", b="unit", start=[0, 0, 2], end=[x, 0, 2])}

    with pytest.raises(ValueError, match="budget"):
        check(dict(devices, unit=dict(units["unit"], xyz=[2, 0, 2])), line(2))
    assert "exterior" not in plan
    check(devices, line(4))
    assert [v["selected"] for v in plan["exterior"]["options"]] == [False, True]
    plan.update(service_design=dict(groups=groups), services=dict(equipment=devices))
    receipt = dict(items=deepcopy(plan["nodes"]), services=dict(items=deepcopy(units)))
    monkeypatch.setattr(ext, "weather", lambda *_: station())
    monkeypatch.setattr(ext, "location", lambda *_: data["exposure_station"])
    assert ext.verify(plan, receipt, None)["maximum_h"] == 2
    receipt["services"]["items"]["unit"]["xyz"][0] += 0.005
    with pytest.raises(ValueError):
        ext.verify(plan, receipt, None)
    with pytest.raises(ValueError, match="ambiguous window"):
        ext.prepare(plan, source, floors, dict(data, pending=[dict(kind="IfcWindow")]))


def test_epw_pinning_and_missing_wind(tmp_path):
    cfg = criteria()
    p = tmp_path / "project.epw"
    start = datetime(2025, 1, 1)

    def write(value):
        with p.open("w") as f:
            print("LOCATION,X,X,X,X,X,1,1,1,1" + "\n" * 7, file=f)
            for i in range(8760):
                at = start + timedelta(hours=i)
                print(
                    ",".join(
                        map(
                            str,
                            [2025, at.month, at.day, at.hour + 1, 60, 0, 22, 0, 50]
                            + [0] * 11
                            + [value if i == 2 else 270, 2],
                        )
                    ),
                    file=f,
                )
        return hashlib.sha256(p.read_bytes()).hexdigest()

    source = dict(exterior=cfg, services=dict(u=dict(dx={})))
    cfg["epw_sha256"] = write(180)
    assert ext.weather(source, p)[0][2] == 180
    bad = write(999)
    with pytest.raises(ValueError, match="hash"):
        ext.weather(source, p)
    cfg["epw_sha256"] = bad
    with pytest.raises(ValueError, match="directions"):
        ext.weather(source, p)
    with pytest.raises(ValueError, match="station EPW"):
        ext.weather(source, None)
    with pytest.raises(ValueError, match="criteria"):
        ext.weather({}, p)


def test_parallel_untagged_lines_get_a_unique_centreline_leader():
    page = bank_sheet.Page(
        dict(
            source="Study",
            credit="Study",
            ifc_scope=dict(storey="Test"),
            building="Test",
        ),
        "M-501",
        "Test",
        1,
        (0, 0),
        register=True,
    )
    pair = ((70, 100), (170, 100))
    page.line(*pair[0], *pair[1], "H-PIPE-G")
    page.line(70, 94, 170, 94, "H-PIPE-L")
    blocker = sh.box(88, 91, 152, 125)
    args = (page, {"G": (120, 100)}, (18, 54, 240, 190), [blocker], [])
    opts = dict(offsets={"G": 3.5}, captions={"G": ["G"]})
    with pytest.raises(ValueError, match="centreline"):
        bank_annotation.leaders(
            *args, **opts, line_targets=dict(G=((70, 99), (170, 99)))
        )
    shapes = bank_annotation.leaders(*args, **opts, line_targets=dict(G=pair))
    assert shapes[0].intersects(sh.Point(120, 100))
    assert shapes[0].disjoint(sh.LineString([(70, 94), (170, 94)]))
    assert (
        len(
            [
                e
                for e in page.doc["entities"]
                if e["kind"] == "line" and e["layer"] == "H-NOTE"
            ]
        )
        == 3
    )
