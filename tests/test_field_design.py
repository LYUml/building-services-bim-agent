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


def test_adjacent_rooms_need_evidence_and_fire_review():
    m, b = fixture()
    el = spaces.parse(m)["A"]
    a, other = el[:2]
    duties = {"a": ("S", 105), "b": ("E", 105)}
    air = b["air"]

    def check(*extra):
        return routes.transfers([a, other, *extra], [a, other], duties, air)

    assert check()["remaining_m3h"] == 105
    wall = dict(el[-1], id="wall", kind="WALL", p=box(0, 4, 4, 4.1))
    t = check(wall)
    assert t["shortfall_m3h"] == 105 and t["remaining_m3h"] == 0
    assert t["approval_required"] and len(t["proposed_openings"]) == 1
    p = t["proposed_openings"][0]
    assert p["wall_ids"] == ["wall"] and p["additional_free_cm2"] == 195
    assert t["projected_transfers"] == [
        dict(origin="a", destination="b", opening=p["door"], flow_m3h=105)
    ]
    air["protected_ids"] = ["wall"]
    assert check(wall)["remaining_m3h"] == 105
    air["protected_ids"] = []
    assert check(dict(wall, kind="SHAFT"))["remaining_m3h"] == 105
    other["p"] = box(0, 4, 4, 8)
    assert check()["proposed_openings"][0]["kind"] == "verify clear passage"
    air["door_ms"] = 0
    assert check()["remaining_m3h"] == 105


def test_unroutable_transfer_is_a_design_failure():
    m, b = fixture()
    b["air"]["protected_ids"] = ["a"]
    assert any("insufficient transfer" in msg for msg in design.plan(m, b)["failures"])


def test_transfer_identifier_and_sized_proposal_reach_the_plan():
    from bsa.field import sheet

    m, b = fixture()
    b["air"]["door_free_mm"] = 8
    p = design.plan(m, b)
    proposals = p["units"][0]["transfer"]["proposed_openings"]
    assert proposals and proposals[0]["mark"] == "T1"
    doc = sheet.drawing(m, b, p, 0)
    values = [e["text"] for e in doc["entities"] if e["kind"] == "text"]
    assert any(e["layer"] == "H-TRANSFER" for e in doc["entities"])
    for candidate in proposals:
        assert candidate["mark"] in values
        assert any(
            str(candidate["additional_free_cm2"]) + " cm2" in val for val in values
        )


def test_wall_strip_search_keeps_end_clearance():
    for width in (1.0, 1.22, 1.8, 4.8, 20.0):
        positions = [
            x * width
            for x in design.wall_fractions(width)
            if min(x, 1 - x) * width >= 0.49
        ]
        assert max(positions) <= width - 0.49 and min(positions) >= 0.49
        assert len(positions) <= 36
        if 1.22 <= width < 6:
            assert max(y - x for x, y in zip(positions, positions[1:])) <= 0.211
