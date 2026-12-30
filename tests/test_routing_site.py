"""A gap, two walls, low and high obstructions, and strict source replay."""

import json
import os
from copy import deepcopy
from pathlib import Path

import pytest

pytest.importorskip("shapely")
import shapely as sh
from bsa.model_adapters import ADAPTERS, Host
from bsa.readback import ArchitecturalPart, Model, Space
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash

from bsa import routing_site, work_area, workspace

EXAMPLE = workspace.ROOT / "examples/routing-site"


@pytest.fixture
def work(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def loops(x1, y1, x2, y2, z=0.0):
    return (((x1, y1, z), (x2, y1, z), (x2, y2, z), (x1, y2, z)),)


def fixture(*, height=2.0, clear_width=1.0, extra=()):
    a = Space(uid="hall", number="01", loops_m=loops(0, 0, 3.75, 4), height_m=3.0)
    b = Space(uid="office", number="02", loops_m=loops(4, 0, 8, 4), height_m=3.0)

    def part(uid, kind, profile, h):
        return ArchitecturalPart(uid=uid, source_uid="src-" + uid, kind=kind, loops_m=profile, height_m=h)

    parts = (
        part("W", "wall", loops(3.75, 0, 4, 4), 3.0),
        part("D", "door_opening", loops(3.74, 2 - clear_width / 2, 4.01, 2 + clear_width / 2), height),
        part("C", "column", loops(5.75, 1.25, 6.25, 2.75), 3.0),
        part("L", "column", loops(6.75, 1.25, 7.25, 2.75), 1.2),
    )
    return Model(frame="test", spaces=(a, b), elements=(), architecture=parts + tuple(extra))


def project(root, model=None, adapter="exchange"):
    a = ADAPTERS[adapter]
    path = root / ("site-source" + a.extension)
    a.write(model or fixture(), path, host=Host())
    brief = load_json(EXAMPLE / "swiss-supply.json")
    brief["model"] = dict(
        adapter=adapter,
        sha256=file_hash(path),
        frame="test",
        kinds_by_uid={"hall": "CORRIDOR", "office": "WORK"},
    )
    brief["service"].update(by_kind_l_s={"WORK": 11.5}, source="Test allocation, one office")
    brief["layer"].update(above_floor_m=2.45, grid_step_m=0.5, align="model")
    return path, brief


@pytest.mark.parametrize("adapter", ["ifc", "sketchup", "blender"])
def test_reopen_building_before_compiling_identical_graph(work, adapter):
    if adapter == "ifc":
        pytest.importorskip("ifcopenshell")
        pytest.importorskip("manifold3d")
    elif os.environ.get("BSA_TEST_" + adapter.upper()) != "1":
        pytest.skip("native host opt-in")
    ref, cfg = project(work)
    path, settings = project(work, adapter=adapter)
    control = routing_site.build(cfg, model=ref)
    actual = routing_site.build(settings, model=path)
    assert actual["reachability"] == control["reachability"]
    assert actual["nodes"] == control["nodes"]
    assert actual["sources"] == control["sources"] and actual["terminals"] == control["terminals"]
    assert len(actual["edges"]) == len(control["edges"])
    for a, b in zip(actual["edges"], control["edges"], strict=True):
        for k, v in a.items():
            if k in ("clear_width_m", "wall_span_m", "door_head_clearance_m"):
                assert v == pytest.approx(b[k], abs=2e-6)
            else:
                assert v == b[k]
    assert not actual["failures"]
    assert routing_site.verify(settings, model=path, site=actual) == actual


def test_covered_sweeps_portals_and_non_overlapping_boxes(work):
    path, cfg = project(work)
    saved = deepcopy(cfg)
    result = routing_site.build(cfg, model=path)
    assert saved == cfg and json.loads(json.dumps(result, allow_nan=False)) == result
    assert not result["design_accepted"] and not result["failures"]
    index = {n["id"]: n["xyz_m"] for n in result["nodes"]}
    spans = []
    col = sh.box(5.75, 1.25, 6.25, 2.75)
    low = sh.box(6.75, 1.25, 7.25, 2.75)
    over = False
    for edge in result["edges"]:
        start, end = index[edge["a"]], index[edge["b"]]
        line = sh.LineString([start, end])
        assert line.length == pytest.approx(edge["length_m"])
        assert line.distance(col) > 0.125
        if line.intersects(low):
            over = True
        if line.intersects(sh.box(3.75, 0, 4, 4)):
            assert edge["penetrations"] == ["W"] and edge["penetration_opening"] == "D"
            assert edge["clear_width_m"] == pytest.approx(1.0)
            assert edge["door_head_clearance_m"] == pytest.approx(0.325)
            assert line.interpolate(edge["wall_span_m"][0]).x == pytest.approx(3.75)
            assert line.interpolate(edge["wall_span_m"][1]).x == pytest.approx(4.0)
            spans.append(edge)
        else:
            assert not edge["penetrations"]
    assert over and len(spans) == 1
    assert {row["flow_l_s"] for row in result["terminals"]} == {11.5}
    assert set(result["reachability"]["without_new_penetrations"]) == {"s001", "s002", "s003"}
    assert all(not v for v in result["reachability"]["without_new_penetrations"].values())
    assert all(len(v) == 2 for v in result["reachability"]["with_declared_options"].values())
    result["brief"]["layer"]["grid_step_m"] = 0.1
    assert saved == cfg


@pytest.mark.parametrize(
    "scenario", ["control", "gap", "no_sleeve", "blocked", "double", "narrow", "tall", "new_column", "small"]
)
def test_infeasible_scenarios_are_visible(work, scenario):
    extra = []
    if scenario in ("double", "blocked", "new_column"):
        extent = loops(3.74, 1.5, 4.01, 2.5)
        if scenario == "new_column":
            extent = loops(3.61, 0, 3.72, 4)
        extra.append(
            ArchitecturalPart(
                uid="extra",
                kind="door_opening" if scenario == "double" else "column",
                source_uid="BAD",
                loops_m=extent,
                height_m=2.0 if scenario == "double" else 3.0,
            )
        )
    model = fixture(
        height=2.33 if scenario == "tall" else 2.0,
        clear_width=0.20 if scenario == "narrow" else 1.0,
        extra=extra,
    )
    path, cfg = project(work, model)
    if scenario == "no_sleeve":
        cfg["layer"]["crossing"] = "none"
    if scenario == "gap":
        cfg["layer"]["crossing"] = "open-boundary"
    if scenario == "small":
        cfg["connections"]["terminal_box_m"] = [4.0, 4.0, 0.3]
    site = routing_site.build(cfg, model=path)
    if scenario == "control":
        assert not site["failures"]
    else:
        assert site["failures"]
        if scenario == "small":
            assert site["failures"] == ["No terminal position in office"]
        else:
            assert not any(e["penetrations"] for e in site["edges"])


def test_even_thin_obstruction_between_two_clear_grid_points(work):
    extra = ArchitecturalPart(
        uid="sliver", kind="column", source_uid="nc", loops_m=loops(4.72, 0, 4.76, 4), height_m=3.0
    )
    path, cfg = project(work, fixture(extra=[extra]))
    result = routing_site.build(cfg, model=path)
    x = {n["id"]: n["xyz_m"][0] for n in result["nodes"]}
    assert {4.5, 5.0} <= set(x.values())
    assert not any(x[e["a"]] < 4.72 < x[e["b"]] for e in result["edges"])


@pytest.mark.parametrize(
    "section,key,value",
    [
        ("service", "source", ""),
        ("service", "classification", "measured"),
        ("layer", "grid_step_m", 0),
        ("layer", "grid_step_m", 0.01),
        ("layer", "max_outer_diameter_m", False),
        ("layer", "clearance_m", -0.001),
        ("layer", "crossing", "all-walls"),
        ("layer", "above_floor_m", 3),
        ("connections", "source_count", True),
        ("connections", "terminal_box_m", [0.1, 0.2, 0.2]),
        ("service", "transit_kinds", ["WORK"]),
        ("service", "by_kind_l_s", {"WORK": float("nan")}),
        ("service", "by_kind_l_s", {"MISSING": 10}),
        ("model", "sha256", "0" * 64),
        ("model", "adapter", "automatic"),
        ("model", "kinds_by_uid", {"unknown": "WORK"}),
        ("model", "path", "somewhere-else.json"),
        ("model", "frame", "other"),
    ],
)
def test_invalid_and_unbound_parameters_are_errors(work, section, key, value):
    path, cfg = project(work)
    cfg[section][key] = value
    with pytest.raises(ValueError):
        routing_site.build(cfg, model=path)


def test_file_replay_and_tampering(work):
    from bsa import routing_review

    path, cfg = project(work)
    brief = work / "brief.json"
    brief.write_text(json.dumps(cfg), encoding="utf8")
    out = work / "issued"
    options = dict(adapter="exchange", brief=brief)
    with pytest.raises(ValueError, match="adapter"):
        routing_review.run(path, out, adapter="ifc", brief=brief)
    result = routing_review.run(path, out, **options)

    def inventory():
        return {p.name: (p.stat().st_mtime_ns, file_hash(p)) for p in out.iterdir()}

    before = inventory()
    assert routing_review.verify(path, out, **options) == dict(result, replayed=True)
    assert before == inventory()
    assert len(before) == 5
    for name in result["artifacts"]:
        p = out / name
        original = p.read_bytes()
        p.write_bytes(b"{}" if p.suffix == ".json" else original + b"Changed")
        with pytest.raises(ValueError):
            routing_review.verify(path, out, **options)
        p.write_bytes(original)
    study = load_json(out / "site.json")
    for key in ("room", "obstacle", "wall", "feed", "access", "fake"):
        copy = deepcopy(study)
        if key == "room":
            copy["rooms"][0]["flow_l_s"] = 1.0
        if key == "obstacle":
            copy["obstacles"].pop()
        if key == "wall":
            next(e for e in copy["edges"] if e["penetrations"])["wall_span_m"][1] += 0.01
        if key == "feed":
            copy["sources"][0]["first_nodes"].pop()
        if key == "access":
            copy["reachability"]["with_declared_options"]["s001"].clear()
        if key == "fake":
            copy["design_accepted"] = 0
        with pytest.raises(ValueError, match="measurements"):
            routing_site.verify(cfg, model=path, site=copy)
    with pytest.raises(ValueError, match="fresh"):
        routing_review.run(path, out, **options)
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="SHA-256"):
        routing_review.verify(path, out, **options)


def test_saved_ifc_and_reservations_match_the_office_study(work):
    ifc = pytest.importorskip("ifcopenshell")
    pytest.importorskip("manifold3d")
    from bsa import obstacle_projection

    path = EXAMPLE / "office.ifc"
    cfg = load_json(EXAMPLE / "office-supply.json")
    original = workspace.ROOT / "docs/evidence/thermal-binding/model.ifc"
    model = ifc.open(str(path))
    assert all(str(model.by_id(row.id())) == str(row) for row in ifc.open(str(original)))
    site = routing_site.build(cfg, model=path)
    assert routing_site.verify(cfg, model=path, site=site) == site
    assert not site["failures"]
    assert {r["kind"]: r["flow_l_s"] for r in site["rooms"]} == {"Office": 24, "East": 15, "Annex": 12}
    assert set(site["scope"]["ifc_products"]) == {
        p.GlobalId for p in model.by_type("IfcElement") + model.by_type("IfcSpace")
    }
    assert [len(site[k]) for k in ("nodes", "edges", "sources", "terminals")] == [523, 966, 3, 6]
    assert len({p["node"] for p in site["sources"] + site["terminals"]}) == 9
    assert sum(map(len, site["reachability"]["without_new_penetrations"].values())) == 18
    assert sum(p["in_layer"] for p in site["obstacles"]) == 3
    points = {n["id"]: n["xyz_m"] for n in site["nodes"]}
    lines = sh.MultiLineString([[points[e["a"]], points[e["b"]]] for e in site["edges"]])
    assert lines.distance(sh.box(5.5, 1.25, 6.2, 4.75)) > 0.125
    assert lines.distance(sh.box(11.25, 2.5, 11.95, 6.0)) > 0.125
    assert lines.distance(sh.box(2.0, 3.0, 2.6, 3.6)) > 0.125
    assert lines.intersects(sh.box(14.25, 1.5, 15.25, 4.0))
    obstacle_projection.extract(path, EXAMPLE / "office-reservations.json", ["X", "Y"])


def test_unknown_ifc_body_blocks_instead_of_disappearing(work):
    ifc = pytest.importorskip("ifcopenshell")
    pytest.importorskip("manifold3d")
    saved = ifc.open(str(EXAMPLE / "office.ifc"))
    saved.by_type("IfcBuildingElementProxy")[0].Representation = None
    changed = work / "bad.ifc"
    saved.write(str(changed))
    cfg = load_json(EXAMPLE / "office-supply.json")
    cfg["model"]["sha256"] = file_hash(changed)
    with pytest.raises(ValueError, match="one IFC solid"):
        routing_site.build(cfg, model=changed)


def test_swiss_rotated_wall_and_forbidden_opening_control(work):
    src = os.environ.get("BSA_TEST_ROOM_AIR_DATA")
    if not src:
        pytest.skip("External Swiss Dwellings fixture")
    path = work / "building.json"
    path.write_bytes((Path(src) / "building.json").read_bytes())
    cfg = load_json(EXAMPLE / "swiss-supply.json")
    site = routing_site.build(cfg, model=path)
    assert [len(site[k]) for k in ("nodes", "edges", "sources", "terminals", "obstacles")] == [
        290,
        517,
        3,
        6,
        131,
    ]
    assert not site["failures"]
    assert sum(p["flow_l_s"] for p in site["rooms"]) == 35
    assert all(len(v) == 6 for v in site["reachability"]["with_declared_options"].values())
    assert all(not v for v in site["reachability"]["without_new_penetrations"].values())
    assert routing_site.verify(cfg, model=path, site=site) == site
    from shapely.affinity import affine_transform

    # Independently map every route back into the original WKT. Use a
    # round-capped tube here as a second check on the conservative boxes.
    tr = site["to_model"]
    coords = [*tr["x_axis"][:2], *tr["y_axis"][:2]]
    a, c, b, d = coords
    matrix = [a, b, c, d, *tr["origin_m"][:2]]
    assert 0.3 < c < 0.4 and a * d - b * c == pytest.approx(1.0)
    shapes = {r["id"]: sh.from_wkt(r["wkt"]) for r in load_json(path)["elements"] if r["floor"] == "39204"}
    for item in site["rooms"] + site["transit_rooms"] + site["obstacles"]:
        ring = sh.Polygon(item["loops_m"][0], item["loops_m"][1:])
        assert (
            affine_transform(sh.force_2d(ring), matrix).symmetric_difference(shapes.pop(item["id"])).area
            < 1e-10
        )
    assert not shapes
    source = load_json(path)["elements"]
    polygons = {r["id"]: sh.from_wkt(r["wkt"]) for r in source if r["floor"] == "39204"}
    obstacles = [
        r["id"]
        for r in source
        if r["floor"] == "39204" and r["category"] != "area" and r["z"] <= 5.365 and r["z"] + r["h"] >= 5.115
    ]
    index = {n["id"]: n for n in site["nodes"]}
    for edge in site["edges"]:
        left, right = (index[edge[k]] for k in ("a", "b"))
        line = sh.LineString([left["xyz_m"][:2], right["xyz_m"][:2]])
        body = affine_transform(line, matrix).buffer(0.125)
        hits = {k for k in obstacles if polygons[k].intersects(body)}
        assert hits == set(edge["penetrations"])
        if hits:
            wall = polygons[edge["penetrations"][0]]
            door = polygons[edge["penetration_opening"]]
            assert door.covers(body.intersection(wall))
            assert edge["clear_width_m"] >= 0.25 and edge["door_head_clearance_m"] > 0
            assert (edge["wall_span_m"][1] - edge["wall_span_m"][0]) == pytest.approx(
                affine_transform(line, matrix).intersection(wall).length
            )
        else:
            assert polygons[left["room"]].covers(body)
    cfg["layer"]["crossing"] = "none"
    blocked = routing_site.build(cfg, model=path)
    assert blocked["nodes"] == site["nodes"]
    assert blocked["edges"] == [e for e in site["edges"] if not e["penetrations"]]
    assert len(blocked["failures"]) == 3
    assert all(not v for v in blocked["reachability"]["with_declared_options"].values())


def _occupied(center, size=(0.24, 0.24, 0.24)):
    from bsa.readback import CoordinationBox, Element

    box = CoordinationBox(kind="equipment", size_m=size, x_axis=(1, 0, 0))
    unit = Element(uid="unit", role="equipment", ports=(), origin_m=tuple(center), box=box)
    return Model(frame="test", elements=(unit,), spaces=fixture().spaces)


def test_reservations_reselect_connections_and_replay_only_with_same_assets(work):
    from bsa.routing_site.occupied import prune

    path, cfg = project(work)
    raw = routing_site.build(cfg, model=path)
    original = deepcopy(raw)
    node = raw["terminals"][0]["node"]
    position = next(n["xyz_m"] for n in raw["nodes"] if n["id"] == node)
    occupied = _occupied(position)
    site = routing_site.build(cfg, model=path, occupied=occupied)
    assert raw == original
    assert prune(raw, occupied) == site
    assert routing_site.verify(cfg, model=path, site=site, occupied=occupied) == site
    assert node not in {n["id"] for n in site["nodes"]}
    assert len(site["terminals"]) == len(raw["terminals"])
    assert node not in {n["node"] for n in site["terminals"]}
    assert len(site["edges"]) < len(raw["edges"])
    report = site["occupancy"]
    assert report["blocked_nodes"][node] == ["occupied/unit"]
    assert report["blocked_box_nodes"]["terminal"][node] == ["occupied/unit"]
    assert report["blocked_edges"] and report["reservations"] == 1
    with pytest.raises(ValueError):
        routing_site.verify(cfg, model=path, site=site)
    with pytest.raises(ValueError, match="once"):
        prune(site, occupied)
    other = _occupied([*position[:2], 0.6])
    low = routing_site.build(cfg, model=path, occupied=other)
    assert low["terminals"] == original["terminals"] and low["edges"] == original["edges"]
    with pytest.raises(ValueError):
        routing_site.verify(cfg, model=path, site=site, occupied=other)


def test_mask_checks_between_free_nodes_and_rejects_unregistered_frame(work):
    from dataclasses import replace

    path, cfg = project(work)
    raw = routing_site.build(cfg, model=path)
    nodes = {n["id"]: n["xyz_m"] for n in raw["nodes"]}
    a, b = next((e["a"], e["b"]) for e in raw["edges"] if not e["penetrations"])
    center = tuple((x + y) / 2 for x, y in zip(nodes[a], nodes[b], strict=True))
    unit = _occupied(center, (0.04, 0.04, 0.2))
    site = routing_site.build(cfg, model=path, occupied=unit)
    report = site["occupancy"]
    assert a not in report["blocked_nodes"] and b not in report["blocked_nodes"]
    assert {"a": a, "b": b, "occupied": ["occupied/unit"]} in report["blocked_edges"]
    wrong = replace(unit.spaces[-1], loops_m=loops(4.01, 0, 8, 4))
    for model in (
        replace(unit, frame="other"),
        replace(unit, spaces=(wrong,)),
        replace(unit, spaces=unit.spaces[:1]),
        replace(unit, elements=()),
    ):
        with pytest.raises(ValueError):
            routing_site.build(cfg, model=path, occupied=model)


def test_connection_box_is_stricter_than_centreline(work):
    path, cfg = project(work)
    cfg["connections"]["terminal_box_m"] = [0.48, 0.48, 0.24]
    raw = routing_site.build(cfg, model=path)
    key = raw["terminals"][0]["node"]
    x, y, z = next(n["xyz_m"] for n in raw["nodes"] if n["id"] == key)
    site = routing_site.build(cfg, model=path, occupied=_occupied((x + 0.23, y, z), (0.02, 0.02, 0.2)))
    report = site["occupancy"]
    assert key in {n["id"] for n in site["nodes"]}
    assert key in report["blocked_box_nodes"]["terminal"]
    assert key not in {t["node"] for t in site["terminals"]}
