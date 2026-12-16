"""Independent recirculation sizing and routing checks on hypothetical loads."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest
import shapely as sh
from shapely import affinity

from bsa.plant import room_layout as layout, room_trees, routed_issue, routed_sheets
from bsa.plant.route_options import RouteOptions

PIN = "1" * 64


def inputs(p=None):
    if p is None:
        p = sh.box(0, 0, 8, 4)
    data = dict(
        elements=[
            dict(
                id="x",
                guid="space",
                floor="L",
                category="area",
                kind="UNASSIGNED",
                z=0,
                h=3,
                wkt=p.wkt,
            )
        ],
        rooms={"space": {}},
        pending=[],
    )
    spec = dict(
        schema="bsa.routed-layout/1",
        ifc_sha256=PIN,
        service="local_recirculation_only",
        source="Illustrative only.",
        rooms={"T": dict(guid="space", use="Study")},
        loads={"T": dict(sensible_w_m2=32, fixed_sensible_w=0, min_m3h=30)},
        cp_j_kgk=1000,
        delta_k=10,
        reserve_fraction=0.1,
        max_plan_distance_m=4.8,
        min_separation_m=1.2,
        min_run_m=0.2,
        run_k=0.35,
        clearance=dict(
            free_m=2.1, clearance_m=0.025, opening_head_m=0.05, opening_margin_m=0.035
        ),
        limits=dict(
            rho=1.2,
            sizes_mm=[125, 160, 200, 250],
            roughness_mm=0.09,
            kinematic_viscosity=1.51e-5,
            max_velocity_ms=5,
            max_pa_m=2,
        ),
        terminal=dict(
            min_m3h=30,
            max_m3h=170,
            loss_pa=8,
            size=[0.4, 0.4, 0.3],
            selection="Test end",
        ),
        joint=dict(size=[0.4, 0.4, 0.3], selection="Test joint"),
        units=[
            dict(
                size=[0.6, 0.6, 0.3],
                selection="Test " + str(n),
                sensible_w=n,
                max_m3h=550,
                available_pa=55,
                fixed_pa=8,
                reserve_pa=8,
                access_m=0.32,
            )
            for n in [650, 1300, 2200]
        ],
    )
    return data, spec


def compile_rooms(data, spec):
    record = {}
    actual = layout.develop(data, spec, PIN, record)
    plan = routed_issue.build(None, actual, PIN, survey=data)
    layout.audit(data, record, plan)
    return actual, plan, record


def test_route_options_share_stems_and_reject_reconvergence():
    paths = {4: [[1, 2, 4], [1, 3, 2, 4]], 5: [[1, 2, 5], [1, 3, 2, 5]]}
    study = RouteOptions(1, paths, {5: 90, 4: 175})
    options = list(study.create_graph_options())
    assert len(options) == 2
    for tree in options:
        assert tree[2, 4] == 175 and tree[2, 5] == 90
        assert sum(q for (a, _), q in tree.items() if a == 1) == 265
    with pytest.raises(ValueError, match="budget"):
        list(study.create_graph_options(limit=3))
    paths[4] = [[1, 2, 1, 4]]
    with pytest.raises(ValueError, match="Invalid path"):
        RouteOptions(1, paths, {4: 1, 5: 2})


def test_route_options_attribution():
    folder = Path(layout.__file__).parent
    meta = json.loads((folder / "route_options.json").read_text())
    ref = meta["upstream_files"]["LICENSE"]
    assert (
        hashlib.sha256(
            (folder / "route_options.LICENSE").read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        == ref
    )


@pytest.mark.parametrize("a", [0, 31, -77])
def test_no_supplied_points_and_two_end_pairs(a):
    data, spec = inputs(affinity.rotate(sh.box(0, 0, 8, 4), a))
    copy = deepcopy(spec)
    source, plan, study = compile_rooms(data, spec)
    assert spec == copy and not {"circuits", "nodes"} & spec.keys()
    assert (
        len(source["circuits"]) == 2
        and len(plan["levels"][0]["objects"]["MA-U01"]) == 1
    )
    unit = study["issued"]["T"]
    assert unit["selection"] == "Test 1300" and unit["pairs"] == 2
    assert study["rooms"]["T"]["required_w"] == pytest.approx(1126.4)
    assert unit["scheduled_m3h"] == pytest.approx(307.2)
    assert unit["joints"] == 6
    assert all(row["m"] >= 0.2 - 1e-6 for row in plan["ducts"].values())
    assert plan["unit_m3h"]["U01"] == pytest.approx({"S": 307.2, "E": 307.2})
    assert study["rooms"]["T"]["trials"] >= 2
    assert unit["max_plan_distance_m"] <= spec["max_plan_distance_m"]
    assert unit["worst_pa"] <= 47


def test_two_stations_chosen_for_coverage_even_when_duty_fits_one():
    data, spec = inputs()
    spec["loads"]["T"]["sensible_w_m2"] = 10
    src, plan, study = compile_rooms(data, spec)
    assert study["issued"]["T"]["pairs"] == 2
    assert study["issued"]["T"]["selection"] == "Test 650"
    assert len(src["nodes"]) == 11


def test_unequal_orders_check_actual_footprint(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_room_layout

    shape = sh.box(0, 0, 9, 6).difference(sh.box(6, 3, 10, 7))
    sites = [(1, 1), (2, 4), (7, 2)]
    assert room_trees.reach(shape, sites) == pytest.approx(
        check_room_layout.farthest(shape, sites)
    )


def test_access_solid_is_measured_after_reopen():
    data, spec = inputs()
    _, plan, study = compile_rooms(data, spec)
    item = study["issued"]["T"]["access"]
    p = sh.from_wkt(item["wkt"])

    def ring(z):
        return [[x, y, z] for x, y in list(p.exterior.coords)[:-1]]

    block = dict(
        name=item["mark"],
        mark=item["mark"],
        id=111,
        volume_m3=p.area * item["height_m"],
        lower=ring(item["z_m"]),
        upper=ring(item["z_m"] + item["height_m"]),
    )
    assert layout.verify_bays(plan, [block])["T"]["id"] == 111
    block["upper"][0][0] += 0.005
    with pytest.raises(ValueError, match="Misplaced"):
        layout.verify_bays(plan, [block])
    with pytest.raises(ValueError, match="Missing"):
        layout.verify_bays(plan, [])


def test_signed_basis_is_enforced_after_a_change():
    data, spec = inputs()
    src, plan, study = compile_rooms(data, spec)
    for n in src["nodes"].values():
        if n["kind"] == "terminal":
            n["duty_m3h"] = 142
    less = routed_issue.build(None, src, PIN, survey=data)
    with pytest.raises(ValueError, match="duty or capacity"):
        layout.audit(data, study, less)


@pytest.mark.parametrize(
    "case",
    [
        "no_load",
        "capacity",
        "reserve",
        "height",
        "wrong_service",
        "transfer",
        "access",
        "air",
    ],
)
def test_holds(case):
    data, spec = inputs()
    if case == "no_load":
        spec["loads"].clear()
    if case == "capacity":
        spec["units"] = spec["units"][:1]
    if case == "reserve":
        for u in spec["units"]:
            u["reserve_pa"] = 100
    if case == "access":
        for u in spec["units"]:
            u["access_m"] = 15
    if case == "height":
        data["elements"][0]["h"] = 2.3
    if case == "wrong_service":
        spec["service"] = "outside_air"
    if case == "transfer":
        spec["transfers"] = []
    if case == "air":
        spec["loads"]["T"]["min_m3h"] = 1200
    with pytest.raises(ValueError):
        compile_rooms(data, spec)


@pytest.mark.parametrize("drift", [False, True])
def test_compact_plan_dimensions_connecting_faces(tmp_path, drift, monkeypatch):
    import ezdxf
    from bsa import drawing_document

    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_room_layout

    data, spec = inputs(affinity.rotate(sh.box(0, 0, 3, 4), 17))
    src, plan, study = compile_rooms(data, spec)
    receipt = {"items": {**plan["nodes"], **plan["ducts"]}}
    doc = routed_sheets.floor(plan, receipt, 0, "M-101")
    drawing_document.validate(doc)
    (dim,) = [e for e in doc["entities"] if e["kind"] == "dimension"]
    items = {}
    native = {}
    for k, r in plan["ducts"].items():
        a, b = r["start"], r["end"]
        mark, pt = (r["b"], b) if r["system"] == "S" else (r["a"], a)
        items[mark] = dict(ports=[dict(xyz=pt)])
        items[k] = dict(ports=[dict(xyz=a), dict(xyz=b)], m=r["m"])
        native[k] = dict(axis_m=[a, b])
        native[mark] = dict(connectors=[dict(origin_m=pt)])
    ms = ezdxf.new(setup=True, units=4)
    if drift:
        dim["p1"][0] += 1
        dim["p2"][0] += 1
    ms.modelspace().add_aligned_dim(
        dim["p1"], dim["p2"], 120, override={"dimlfac": 1}
    ).render()
    path = tmp_path / "floor.dxf"
    ms.saveas(path)
    expected = dict(dimensioned_ducts_mm={}, terminal_spans_mm={"U01": 1000})
    if drift:
        with pytest.raises(ValueError, match="dimension"):
            routed_sheets.check_dimensions(plan, dict(items=items), 0, path)
        with pytest.raises(ValueError, match="dimension"):
            check_room_layout.check_dimensions(ms, expected, "L", src, native)
    else:
        result = routed_sheets.check_dimensions(plan, dict(items=items), 0, path)
        assert result == {"span/U01": pytest.approx(1000, abs=0.01)}
        check_room_layout.check_dimensions(ms, expected, "L", src, native)


def test_balance_register_pages():
    assert [
        list(map(len, t)) for t in routed_sheets.register_pages(range(16), range(8))
    ] == [[16, 8]]
    for n, m in [(24, 6), (24, 7), (35, 10), (100, 52), (77, 43)]:
        rows = list(routed_sheets.register_pages(list(range(n)), list(range(m))))
        assert all(
            len(a) <= 24 and 12.7 * len(a) + 10 * len(b) <= 364.81 for a, b in rows
        )
        for i, count in enumerate([n, m]):
            assert [v for page in rows for v in page[i]] == list(range(count))
