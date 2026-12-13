import copy
import json
import hashlib
from pathlib import Path
import pytest
from shapely.geometry import box
from bsa.field import design, spaces, routes

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    rows = []

    def add(key, category, kind, rect, h=2.6):
        rows.append(
            dict(
                id=key,
                category=category,
                kind=kind,
                unit="101",
                floor="A",
                usage="RESIDENTIAL",
                wkt=box(*rect).wkt,
                z=0,
                h=h,
            )
        )

    add("a", "area", "BEDROOM", (0, 0, 4, 4))
    add("b", "area", "ROOM", (0, 4.1, 4, 8))
    add("c", "area", "CORRIDOR", (4.1, 0, 6, 8))
    add("d", "area", "KITCHEN", (6.1, 0, 9, 4))
    add("e", "area", "BATHROOM", (6.1, 4.1, 9, 8))
    add("win", "opening", "WINDOW", (-0.2, 0.5, 0, 2), 1.6)
    for x in [4, 6]:
        for y in [2, 6]:
            add("d" + str(x) + str(y), "opening", "DOOR", (x, y, x + 0.1, y + 0.75), 2)
    return dict(site="trial", building="synthetic", elements=rows), json.loads(
        (ROOT / "benchmarks/field/brief.json").read_bytes()
    )


def test_equivalent_changes_and_faults(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "benchmarks" / "field"))
    from judge import review

    m, b = fixture()
    b["air"]["door_free_mm"] = 8
    p = design.plan(m, b)
    u = p["units"][0]
    assert not p["failures"] and len(u["alternatives"]) >= 3
    assert review(m, b, p)["all_pass"]
    assert u["transfer"]["shortfall_m3h"] > 0 and u["transfer"]["remaining_m3h"] == 0
    assert u["transfer"]["proposed_openings"]
    # Single fault, correct aggregate flow but wrong room duties.
    q = copy.deepcopy(p)
    first, second = [r for r in q["units"][0]["branches"] if r["service"] == "S"]
    first["flow"] -= 4
    second["flow"] += 4
    result = review(m, b, q)["failed_by_type"]
    assert "balance" not in result and result["duty"] == 2
    first["points"][0] = [15, 15]
    assert review(m, b, q)["failed_by_type"]["air_path"]
    b["supply_m3h"]["BEDROOM"] = 72
    new = design.plan(m, b)
    assert len(new["units"][0]["branches"]) > len(u["branches"])
    assert new["performance"]["peak_heat_w"] > p["performance"]["peak_heat_w"]
    assert review(m, b, new)["all_pass"]


def test_missing_wet_rooms_never_pass():
    m, b = fixture()
    m["elements"] = [r for r in m["elements"] if r["kind"] not in b["extract_m3h"]]
    assert design.plan(m, b)["failures"]


def test_checked_index_and_units():
    d = Path(spaces.__file__).parent
    meta = json.loads((d / "screened.json").read_bytes())
    assert (
        hashlib.sha256((d / "screened.csv").read_bytes()).hexdigest() == meta["sha256"]
    )
    rows = [r for group in spaces.cases().values() for r, s in group if r.get("scope")]
    assert len(rows) == meta["unique_room_patterns"] >= 500
    assert all(
        int(hashlib.sha256(("bsa-site-v1/" + r["site"]).encode()).hexdigest(), 16) % 10
        < 6
        for r in rows
    )
    assert routes.factor(2400, 0.001)[1] == "transition allowance"
    assert routes.factor(1500, 0.001)[0] == pytest.approx(64 / 1500)
