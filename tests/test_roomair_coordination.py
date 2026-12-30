"""Two-room fixture. Exercise neutral model assembly with no external survey files."""

import csv
import os
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest
from bsa.readback import ArchitecturalPart, CoordinationBox, Element, Model, Port
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from bsa import readback, routing_review, routing_site, work_area, workspace
from bsa.roomair import coordination as joint
from bsa.roomair.coordination import penetrations, systems
from bsa.roomair.optimization import choices, planning


@pytest.fixture
def work(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def _fixture(root):
    demo = workspace.ROOT / "examples/optimization"
    source = load_json(demo / "dwelling.json")
    for elem in source["elements"]:
        if elem["category"] == "wall":
            elem["category"] = "separator"
    path = root / "building.json"
    dump_json(path, source)
    config = load_json(demo / "roomair-config.json")
    candidate = config["baseline"]
    brief, rank = choices.resolve(config, candidate)
    _, plan = planning.plan(source, brief, rank)
    route = load_json(workspace.ROOT / "examples/routing-site/swiss-supply.json")
    route["model"].update(floor="L01", unit="A", sha256=file_hash(path))
    route["service"].update(
        source="Test allocation only",
        by_kind_l_s={"BEDROOM": 10},
        transit_kinds=["LIVING_ROOM"],
        source_kinds=["LIVING_ROOM"],
    )
    route["layer"].update(align="model", source="Test layer through the internal wall")
    route["connections"].update(source_box_m=[0.2, 0.2, 0.24], source="Test spigot and terminal")
    site = routing_site.build(route, model=path)
    return source, config, candidate, plan, site


def _supply(occ, *, feed=4.4, y=0.8, diameter=0.10):
    terminal = 3.2
    z = occ.z
    a, b = (feed - 0.1, y, z), (terminal + 0.15, y, z)

    def port(origin, side, peer):
        label = "out" if side < 0 else "in"
        opposite = "in" if side < 0 else "out"
        return Port(
            id=label,
            origin_m=origin,
            normal=(side, 0, 0),
            shape="round",
            size_m=(diameter,),
            service="supply_air",
            system="s001",
            direction=label,
            flow_l_s=10,
            connected=True,
            peers=((peer, opposite),),
        )

    def asset(mark, role, x, w, end):
        return Element(
            uid=mark,
            mark=mark,
            role=role,
            ports=(end,),
            origin_m=(x, y, z),
            flow_l_s=10,
            box=CoordinationBox(kind=role, size_m=(w, w, 0.24), x_axis=(1, 0, 0)),
        )

    members = (
        asset("s001", "equipment", feed, 0.2, port(a, -1, "D")),
        Element(
            uid="D",
            role="duct",
            mark="D",
            axis_m=(a, b),
            length_m=a[0] - b[0],
            flow_l_s=10,
            ports=(port(a, 1, "s001"), port(b, -1, "t001")),
        ),
        asset("t001", "terminal", terminal, 0.30, port(b, 1, "D")),
    )
    from bsa.roomair.projection.building import CONTEXT

    walls = tuple(
        ArchitecturalPart(
            uid="ref-" + p.id,
            source_uid=p.id,
            kind=CONTEXT[p.kind],
            loops_m=(tuple((x, y, p.z) for x, y in list(p.p.exterior.coords)[:-1]),),
            height_m=p.h,
        )
        for p in occ.scope.references.values()
    )
    return Model(frame=occ.frame, elements=members, spaces=occ.floor.model.spaces, architecture=walls)


def test_supply_reservations_ignore_flow_bore_changes_and_preserve_candidates(work):
    args = _fixture(work)
    occ = joint.occupancy(*args)
    model = _supply(occ)
    first = joint.interferences(occ, model)
    assert first["checks"] == 30 and not first["failures"]
    assert first["minimum_gap_m"] == pytest.approx(0.06608047378)
    assert first["nearest"] == dict(supply="s001", room_air="R002")
    assert first == joint.interferences(occ, _supply(occ, diameter=0.2))
    assert occ.shape(model.elements[1]).top == pytest.approx(2.44)
    assert occ.query.cache_info().hits >= 3
    with pytest.raises(ValueError, match="connector"):
        joint.interferences(occ, _supply(occ, diameter=0.21))
    raw = args[-1]
    copy = deepcopy(raw)
    site, summary = joint.filter_site(occ, raw)
    assert raw == copy and summary["reservations"] == 10
    assert (
        routing_site.verify(raw["brief"], model=work / "building.json", site=site, occupied=occ.floor.model)
        == site
    )
    with pytest.raises(ValueError, match="coordinates"):
        joint.interferences(occ, replace(model, frame="other"))
    with pytest.raises(ValueError, match="routing layer"):
        joint.interferences(replace(occ, z=occ.z - 0.01), model)


@pytest.mark.parametrize(
    "change", ["building", "units", "frame", "height", "flow", "pressure", "rank", "load"]
)
def test_input_is_bound_to_scope(work, change):
    data, cfg, candidate, plan, site = _fixture(work)
    if change == "building":
        site["scope"]["building"] = "wrong"
    if change == "units":
        site["units"] = {"length": "m", "electrical": "kW"}
    if change == "frame":
        site["to_model"]["x_axis"][0] *= -1
    if change == "height":
        site["rooms"][0]["height_m"] += 0.2
    if change == "flow":
        site["rooms"][0]["flow_l_s"] += 0.5
    if change == "pressure":
        cfg["outdoor_air"] = dict(
            source="supply",
            background_ach=0.7,
            zones={"Z001": dict(flow_l_s=10, pressure_pa=120, total_efficiency=0.6)},
        )
    if change == "rank":
        candidate = dict(candidate, equipment="reserve")
    if change == "load":
        plan["rooms"][0]["latent_w"] += 1
    with pytest.raises(ValueError):
        joint.occupancy(data, cfg, candidate, plan, site)


def test_bind_services_to_room_and_approved_search_space(work):
    occ = joint.occupancy(*_fixture(work))
    m = _supply(occ)
    b, assigned = systems.duties(occ, m)
    assert len(b["branches"]) == 3
    assert assigned["deliveries"] == [
        dict(room="L01-A", zone="Z001", terminal="t001", source="s001", flow_l_s=10)
    ]
    (sleeve,) = penetrations.review(occ, m)
    assert sleeve["thickness_on_axis_m"] == pytest.approx(0.15)
    assert (sleeve["wall"], sleeve["opening_below"]) == ("W5", "D2")
    with pytest.raises(ValueError, match="outside"):
        penetrations.review(occ, _supply(occ, y=0.9))
    with pytest.raises(ValueError, match="reference"):
        systems.assemble(occ, replace(m, architecture=m.architecture[:-1]))
    bad = replace(m.spaces[0], height_m=2.1)
    with pytest.raises(ValueError, match="elevation"):
        systems.assemble(occ, replace(m, spaces=(bad, m.spaces[1])))
    with pytest.raises(ValueError, match="Annual outdoor airflow"):
        systems.duties(replace(occ, brief={"_intake": {"zones": {"Z001": {"flow_l_s": 11}}}}), m)
    with pytest.raises(ValueError):
        systems.duties(occ, replace(m, elements=m.elements[:2]))


@pytest.mark.parametrize("feed,clashes", [(4.4, 0), (5.2, 3)])
def test_native_ifc_reopened_before_report_and_read_only_verification(work, feed, clashes):
    pytest.importorskip("ifcopenshell")
    pytest.importorskip("manifold3d")
    occ = joint.occupancy(*_fixture(work))
    supply = _supply(occ, feed=feed)
    p = work / "joint"
    r = joint.issue(occ, supply, p)

    def snapshot():
        return {f.name: (f.stat().st_mtime_ns, file_hash(f)) for f in p.iterdir()}

    before = snapshot()
    assert joint.issue(occ, supply, p, verify=True) == r
    assert snapshot() == before
    assert r["air"]["status"] == "pass"
    assert not (r["wall_openings_cut"] or r["design_accepted"] or r["construction_approved"])
    assert len(r["failures"]) == clashes and r["counts"]["ports"] == 20
    assert len(r["sleeves"]) == 1 and r["counts"]["references"] == 17
    assert r["ifc"]["swept_envelopes_checked"] == 13
    with (p / "clearance.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 30 and sum(row["status"] != "clear" for row in rows) == clashes
    for name in (
        "coordination.json",
        "combined.json",
        "duties.json",
        "clearance.csv",
        "sleeves.csv",
        "combined.ifc",
    ):
        path = p / name
        original = path.read_bytes()
        if name == "combined.ifc":
            path.write_bytes(original.replace(b"'D'", b"'changed'"))
            assert path.read_bytes() != original
        else:
            path.write_bytes(b"{}")
        with pytest.raises(ValueError):
            joint.issue(occ, supply, p, verify=True)
        path.write_bytes(original)
    (p / "extra.csv").write_text("unlisted")
    with pytest.raises(ValueError, match="Unexpected"):
        joint.issue(occ, supply, p, verify=True)


def test_occupied_review_rejects_stale_reservations(work):
    args = _fixture(work)
    occ = joint.occupancy(*args)
    path = work / "building.json"
    options = dict(brief=work / "brief.json", adapter="swiss", occupied=work / "reservations.json")
    dump_json(options["brief"], args[-1]["brief"])
    readback.write(occ.floor.model, options["occupied"])
    root = work / "result"
    issued = routing_review.run(path, root, **options)
    assert issued["occupied"]["reservations"] == 10 and issued["demand_l_s"] == 10
    assert issued["occupied"]["blocked_edges"] > 0
    assert routing_review.verify(path, root, **options) == dict(issued, replayed=True)
    assert "exclusions.csv" in issued["artifacts"]
    assert b"occupied/" in (root / "exclusions.csv").read_bytes()
    with pytest.raises(ValueError):
        routing_review.verify(path, root, **dict(options, occupied=None))
    with options["occupied"].open("a") as f:
        f.write("\n")
    with pytest.raises(ValueError, match="review.json"):
        routing_review.verify(path, root, **options)


@pytest.mark.skipif(not os.getenv("BSA_TEST_ROOM_AIR_DATA"), reason="Local Swiss Dwellings survey required")
def test_real_roomair_graph_and_sleeves(work):
    data = load_json(Path(os.environ["BSA_TEST_ROOM_AIR_DATA"]) / "building.json")
    cfg = load_json(workspace.ROOT / "examples/optimization/roomair-low-static.json")
    selection = dict(
        cooling="base", equipment="minimum", **{f"heating.Z{i:03d}": "base" for i in range(1, 8)}
    )
    brief, rank = choices.resolve(cfg, selection)
    _, plan = planning.plan(data, brief, rank)
    import shutil

    path = work / "building.json"
    shutil.copyfile(Path(os.environ["BSA_TEST_ROOM_AIR_DATA"]) / "building.json", path)
    route = load_json(workspace.ROOT / "examples/routing-site/swiss-supply.json")
    original = routing_site.build(route, model=path)
    occ = joint.occupancy(data, cfg, selection, plan, original)
    assert len(occ.fixed) == 30 and len(occ.scope.references) == 106
    assert len(occ.scope.crossings) == 8
    site, diag = joint.filter_site(occ, original)
    assert [len(site[k]) for k in ("nodes", "edges", "sources", "terminals")] == [234, 379, 3, 6]
    assert len(diag["blocked_nodes"]) == 55 and len(diag["blocked_edges"]) == 138
    assert occ.scope.duties == {"39204-1371184": 10, "39204-1371203": 10, "39204-1371238": 15}
    assert routing_site.verify(route, model=path, site=site, occupied=occ.floor.model) == site


def test_occupied_electrical_duties_keep_their_units_through_review(work):
    args = _fixture(work)
    occ = joint.occupancy(*args)
    path = work / "building.json"
    route = deepcopy(args[-1]["brief"])
    del route["service"]["by_kind_l_s"]
    route["service"].update(by_kind_kw={"BEDROOM": 0.42}, source="Synthetic kW interface test")
    options = dict(brief=work / "power.json", adapter="swiss", occupied=work / "existing.json")
    dump_json(options["brief"], route)
    readback.write(occ.floor.model, options["occupied"])
    root = work / "power"
    result = routing_review.run(path, root, **options)
    assert result["demand_kw"] == 0.42 and "demand_l_s" not in result
    assert routing_review.verify(path, root, **options) == dict(result, replayed=True)
    rows = (root / "connections.csv").read_text(encoding="utf-8-sig")
    assert "electrical_kw" in rows and "flow_l_s" not in rows and "0.42" in rows
    with pytest.raises(ValueError, match="supply flow"):
        joint.occupancy(*args[:-1], load_json(root / "site.json"))

def _slim(root):
    source, _, _, _, site = _fixture(root)
    config = load_json(workspace.ROOT / "examples/optimization/roomair-low-static.json")
    config.pop("heating_groups", None)
    config.pop("cooling_groups", None)
    candidate = config["baseline"]
    brief, rank = choices.resolve(config, candidate)
    _, plan = planning.plan(source, brief, rank)
    return joint.occupancy(source, config, candidate, plan, site)


def test_service_hand_is_separate_from_physical_gap_and_cached_by_occupancy(work):
    occ = _slim(work)
    model = _supply(occ, feed=4.85, y=1.85)
    assert not joint.interferences(occ, model)["failures"]
    records = joint.service_access(occ, model)
    assert not records["both_hands_clear"] and records["any_hand_each_room"]
    assert records["zones"]["Z002"] == dict(assessed=True, clear_hands=["right"])
    assert records["conflicts"] == [
        dict(zone="Z002", hand="left", panel="B", inside_room=True, overlaps=["D", "s001"])
    ]
    assert not records["hand_confirmed"] and not records["ceiling_verified"]
    assert not records["design_accepted"]
    records["conflicts"].clear()
    assert joint.service_access(occ, model)["conflicts"]
    assert joint.service_access(occ, _supply(occ, y=1.85))["both_hands_clear"]
    assert not joint.service_access(occ, _supply(occ, feed=4.85, y=1.65))["any_hand_each_room"]
    with pytest.raises(ValueError, match="coordinates"):
        joint.service_access(occ, replace(model, frame="another"))


def test_unlisted_access_profile_never_passes_implicitly(work):
    occ = joint.occupancy(*_fixture(work))
    answer = joint.service_access(occ, _supply(occ, y=1.85))
    assert not answer["both_hands_clear"] and not answer["any_hand_each_room"]
    assert all(not z["assessed"] for z in answer["zones"].values())
    assert all("no reviewed access profile" in x for x in answer["failures"])
