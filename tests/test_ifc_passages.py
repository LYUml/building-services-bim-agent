"""Opposing voids in two independently bounded wall sections."""

from copy import deepcopy

import pytest
import shapely as sh
from shapely import affinity

from bsa.plant import bank_annotation, bank_sheet, routed_openings, routed_sheets
from bsa.split_system import ifc_cells, ifc_passages
from bsa import drawing_document


def example(angle=0):
    def shape(x, y, u, v):
        return affinity.rotate(sh.box(x, y, u, v), angle, origin=(0, 0)).wkt

    data = dict(elements=[], pending=[], rooms={}, void_review={})
    section = dict(cells=[], walls=[], openings=[], pending=[], cut_m=1.2)
    data["enclosure_review"] = {"Level": section}
    for k, x, a, b in [("A", 0, -3, 0), ("B", 0.16, 0.26, 4)]:
        wall = "w" + k
        outline = shape(x, -1, x + 0.1, 3)
        body = shape(x, 0, x + 0.1, 1.25)
        data["void_review"][k] = dict(
            host=wall,
            wkt=body,
            representation="Body",
            status="exclude",
            z=0,
            h=2.05,
            floor="Level",
            id="v" + k,
        )
        section["walls"].append(dict(guid=wall, wkt=outline))
        for guid, kind, wkt, h in [
            (k, "WALL_VOID", body, 2.05),
            (wall, "WALL", outline, 3),
        ]:
            data["elements"].append(
                dict(
                    id=guid,
                    guid=guid,
                    kind=kind,
                    category="separator",
                    z=0,
                    h=h,
                    floor="Level",
                    wkt=wkt,
                )
            )
        info = dict(
            status="bounded",
            height_m=3,
            floor=dict(z_m=0, complete=True, sources=["base"]),
            soffit=dict(z_m=3, complete=True, sources=["top"]),
        )
        section["cells"].append(
            dict(
                id="Cell" + k,
                vertical=info,
                walls=[wall],
                windows=[],
                doors=["d" + k],
                holes=0,
                wkt=shape(a, -1, b, 3),
            )
        )
        section["openings"].append(
            dict(
                guid="d" + k,
                kind="DOOR",
                adjacent=["Cell" + k, "unbounded"],
                wkt=shape(a, -1, b, -0.95),
            )
        )
    return data


def inspect(data):
    probes = []

    def check(entry, z, shape):
        probes.append(entry[0])
        assert z == 1.2 and shape.area == pytest.approx(0.26 * 1.25)

    data["paired_openings"] = ifc_passages.inspect(data, check)
    return probes


def cells():
    return {k: dict(cell="Cell" + k, basis="Test only", use="Study") for k in "AB"}


@pytest.mark.parametrize("rotation", [0, 28, -112, 90])
def test_preserve_both_walls_and_restrict_to_joint_scope(rotation):
    d = example(rotation)
    assert inspect(d) == ["A", "B"]
    (row,) = d["paired_openings"]["Level"]
    assert row["status"] == "aligned" and row["cavity_m"] == 0.06
    assert not row["transfer_credit"] and not row["construction_approved"]
    assert ifc_cells.screen(d) == 0
    for cell in d["enclosure_review"]["Level"]["cells"]:
        assert cell["coordination"]["status"] == "needs_group"
        assert cell["coordination"]["select_together"] == ["CellA", "CellB"]
    with pytest.raises(ValueError, match="unfilled wall void"):
        ifc_cells.resolve(d, {"A": cells()["A"]})
    original = deepcopy(d)
    profiles, evidence, remaining = ifc_cells.resolve(d, cells())
    assert not remaining and profiles.keys() == cells().keys()
    assert evidence["B"]["reserved_voids"] == ["B"]
    model, tests = routed_openings.context(d, dict(reserved_openings=[row]), "Level")
    assert sum(e["category"] == "opening" for e in model["elements"]) == 2
    assert len(tests) == 2 and d == original and d["rooms"] == {}


@pytest.mark.parametrize(
    "fault",
    [
        "wide",
        "offset",
        "same_wall",
        "intrusion",
        "wrong_level",
        "conflict",
        "partial",
        "reference",
    ],
)
def test_disputed_pairs_do_not_unlock_section_use(fault):
    d = example()
    v = d["void_review"]["B"]
    if fault == "wide":
        v["wkt"] = sh.box(0.9, 0, 1, 1.25).wkt
    if fault == "offset":
        v["wkt"] = sh.box(0.16, 0.02, 0.26, 1.27).wkt
    if fault == "same_wall":
        v["host"] = "wA"
    if fault == "wrong_level":
        v["floor"] = "Below"
    if fault == "reference":
        v["representation"] = "Reference"
    if fault == "intrusion":
        d["elements"].append(
            dict(
                guid="X",
                wkt=sh.box(0.11, 1, 0.12, 1.1).wkt,
                z=0.02,
                h=2,
                category="separator",
            )
        )
    if fault == "conflict":
        d["void_review"]["other"] = dict(v, status="hold", floor="Elsewhere")
    if fault == "partial":
        d["enclosure_review"]["Level"]["cells"][0]["vertical"]["status"] = "review"
    assert not inspect(d)
    assert not ifc_passages.jointly_reserved(d, {"CellA", "CellB"})
    with pytest.raises(ValueError):
        ifc_cells.resolve(d, cells())


def test_hollow_envelope_is_insufficient():
    d = example()

    def invalid(entry, z, shape):
        raise ValueError("No subtraction")

    (row,) = ifc_passages.inspect(d, invalid)["Level"]
    assert row["status"] == "review" and row["reason"] == "No subtraction"


def test_pair_screen_preserves_other_holds():
    d = example()
    inspect(d)
    first, second = d["enclosure_review"]["Level"]["cells"]
    second["vertical"]["status"] = "review"
    assert ifc_cells.screen(d) == 0
    assert (
        first["coordination"]["status"] == second["coordination"]["status"] == "review"
    )


def test_no_balancing_through_these_cuts():
    d = example()
    inspect(d)
    _, evidence, _ = ifc_cells.resolve(d, cells())
    plan = dict(room_cells=evidence, source_pending=[], nodes={}, ducts={})
    for k in "AB":
        for mode in "SE":
            node = mode + k
            plan["nodes"][node] = dict(kind="terminal", room=k)
            a, b = ("unit", node) if mode == "S" else (node, "unit")
            plan["ducts"]["D" + node] = dict(a=a, b=b, q=115)
    bad = deepcopy(plan)
    bad["ducts"]["DSA"]["q"] += 10
    bad["ducts"]["DEB"]["q"] += 10
    with pytest.raises(ValueError, match="transfer"):
        routed_openings.reserve(bad, d)
    (body,) = routed_openings.reserve(plan, d)
    assert body["kind"] == "WALL_VOID" and body["p"].covers(sh.Point(0.13, 1))
    _, tests = routed_openings.context(d, plan, "Level")
    plan["levels"] = [dict(service_openings=tests)]
    values = {
        entry["probe"]: [1.25, 2.06, 0, 0.1, 0.1, 0, 0.1, 0, 0, 0, 0] for entry in tests
    }
    routed_openings.verify(plan, dict(service_openings=values))
    for i in range(11):
        x = deepcopy(values)
        x["A"][i] += 0.005
        with pytest.raises(ValueError, match="wall cut"):
            routed_openings.verify(plan, dict(service_openings=x))
    values.pop("B")
    with pytest.raises(ValueError, match="probes"):
        routed_openings.verify(plan, dict(service_openings=values))


def test_congested_leader_and_reopened_linework(tmp_path):
    page = bank_sheet.Page(
        dict(
            source="Test",
            credit="Study",
            ifc_scope=dict(storey="Test"),
            building="Test",
        ),
        "M-101",
        "Test",
        1,
        (0, 0),
        register=True,
    )
    page.poly([(95, 95), (105, 95), (105, 105), (95, 105)], "H-UNIT")
    wall = sh.box(84, 84, 116, 116).difference(sh.box(94, 94, 106, 106))
    dim = sh.box(116, 66, 220, 115)
    args = dict(offsets={"T": 7}, captions={"T": ["SA  T", "D125   80.0"]})
    where = {"T": (100, 100)}
    frame = (18, 54, 240, 190)
    with pytest.raises(ValueError, match="No clear label"):
        bank_annotation.tags(page, where, frame, [wall, dim], **args)
    protected = bank_annotation.leaders(page, where, frame, [wall], [dim], **args)
    assert len(protected) == 1 and protected[0].disjoint(dim)
    cad, _ = drawing_document.author(page.doc)
    export = tmp_path / "callout.dxf"
    cad.saveas(export)
    assert routed_sheets.check_marks(page.doc, export) == 3
    shaft = next(x for x in cad.modelspace().query("LINE") if x.dxf.layer == "H-NOTE")
    shaft.dxf.end = (17, 38, 0)
    cad.saveas(export)
    with pytest.raises(ValueError, match="leader"):
        routed_sheets.check_marks(page.doc, export)


def test_independent_wall_replay_rejects_infill_missing_jamb_and_moved_dwg(monkeypatch):
    from pathlib import Path
    import ezdxf

    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_wall_leaves as check

    opening = sh.box(0, 0, 1.2, 0.1)
    parts = [
        (sh.box(-1, 0, 0, 0.1), 0, 3),
        (sh.box(1.2, 0, 2, 0.1), 0, 3),
        (sh.box(0, 0, 1.2, 0.1), 2.1, 3),
    ]
    assert check.leaf(parts, opening, 0, 2.1) == pytest.approx((1.2, 0.1))
    with pytest.raises(ValueError, match="Infill"):
        check.leaf([*parts, (sh.box(0.2, 0, 0.4, 0.1), 0.352, 0.356)], opening, 0, 2.1)
    for i in range(3):
        with pytest.raises(ValueError, match="jamb or head"):
            check.leaf(parts[:i] + parts[i + 1 :], opening, 0, 2.1)
    cad = ezdxf.new()
    m = cad.modelspace()
    props = dict(layer="H-CUT")
    m.add_lwpolyline(
        [(0, 0), (1200, 0), (1200, 100), (0, 100)], close=True, dxfattribs=props
    )
    m.add_line((0, 0), (1200, 100), dxfattribs=props)
    line = m.add_line((0, 100), (1200, 0), dxfattribs=props)
    check.compare_marks(cad, [opening])
    line.dxf.end = (1201, 0, 0)
    with pytest.raises(ValueError, match="CAD location"):
        check.compare_marks(cad, [opening])


def test_independent_floor_table_rejects_stale_length(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    from check_routed_air import terminal_table

    texts = {
        12: list(
            enumerate(["Room", "Terminal", "Branch", "Dia", "m3/h", "Run mm", "CL m"])
        ),
        6: list(enumerate(["1", "T1", "D1", "125", "70.0", "385.0", "+2.234"])),
    }
    args = (
        texts,
        dict(nodes={"T1": {"kind": "terminal"}}),
        {"D1": ["K", "AH", "T1", 125, 70, 0.385]},
        dict(T1=dict(origin_m=[1, 2, 2.234])),
    )
    assert terminal_table(*args)["T1"]["length_mm"] == 385
    # Plan tags in a side-by-side drawing may share the header ordinate
    # or sit between two entries but must never be read as table cells.
    texts[12].insert(0, (-9, "RA  R02A"))
    texts[8] = [(-10, "D125  70.0")]
    texts[6].append((-11, "SA  T1"))
    assert terminal_table(*args)["T1"]["length_mm"] == 385
    texts[6][5] = (5, "365.0")
    with pytest.raises(ValueError, match="Terminal table measurements T1"):
        terminal_table(*args)
