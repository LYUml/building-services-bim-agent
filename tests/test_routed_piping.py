"""Mechanical service geometry and readback. Explicit study assumptions only."""

from copy import deepcopy
import math
from pathlib import Path

import ezdxf
import pytest
import shapely as sh

from bsa import drawing_document
from bsa.plant import (
    native,
    routed_context,
    routed_piping,
    routed_details,
    routed_revision,
)
from bsa.split_system import audit


@pytest.fixture
def project():
    def pipe(mark, y, z, size, bore, od):
        return dict(
            mark=mark,
            tap_m=[-1.0, y, z],
            nominal_mm=size,
            bore_mm=bore,
            od_mm=od,
            insulation_mm=10,
        )

    shared = dict(basis="assumption", source="isolated test", access_m=0.2)
    dx = dict(
        **shared,
        target="HeatPump",
        selection="Mock DX",
        size=[0.6, 1.0, 1.2],
        L=pipe("Copper", -0.18, 2.0, 9.52, 7.92, 9.52),
        G=pipe("Vapor", 0.18, 2.0, 15.88, 14.28, 15.88),
        runs_m=[3.0, 0.6, 2.4],
        minimum_m=2.0,
        maximum_m=4.0,
    )
    drain = dict(
        **shared,
        target="Gap",
        selection="Proposed air break",
        size=[0.15, 0.15, 0.2],
        C=pipe("Waste", 1.4, 1.3, 25, 24, 32),
        runs_m=[0.1, 1.25],
        boundary="trapped_outlet_to_proposed_air_break",
        grade=0.02,
        manning_n=0.011,
        density_kg_m3=1000,
        latent_j_kg=2450000,
        cooling_kw_th=12,
    )
    unit = dict(
        kind="AHU",
        xyz=[0.0, 0.0, 2.0],
        size=[2.0, 4.0, 2.0],
        angle=0.0,
        floor=0,
        selection="Mock unit",
    )
    return (
        dict(
            nodes=dict(Unit=unit),
            ducts={},
            source_pending=[],
            ifc_sha256="a" * 64,
            storeys=["F"],
            storey_names={"F": "Platform"},
        ),
        dict(Unit=dict(dx=dx, drain=drain)),
    )


def layout(plan, groups, objects=()):
    def check(ends, lines):
        routed_context.pipe_space(
            plan, ends, lines, objects, dict(clearance_m=0.02, opening_margin_m=0.03)
        )

    plan["pipe_checks"] = routed_piping.route(plan, groups, check)
    return plan["pipe_checks"]


def test_choose_pair_and_receiver_from_project_lengths(project):
    plan, g = project
    source = deepcopy(g)
    result = layout(plan, g)
    assert source == g
    assert result["HeatPump"]["total_m"] == pytest.approx(4.8)
    assert result["Gap"]["fall_mm"] == pytest.approx(25)
    assert result["Gap"]["half_full_lph"] == pytest.approx(345.680342)
    assert result["Gap"]["duty_lph"] == pytest.approx(17.632653)
    attempts = plan["service_design"]["attempts"]
    assert [v["run_m"] for v in attempts if "reason" in v] == [0.1, 0.6]
    assert plan["source_pending"]
    job = native.payload({}, {}, dict(plan, levels=[]), Path("."), Path("templates"))
    assert job["routed_services"] and len(job["families"]) == 3
    assert len(job["pipes"]) == 3
    assert job["nodes"]["Unit"]["pipe_ports"][-1][2] == [-1.0, 0.0, -0.02]
    assert job["nodes"]["Gap"]["pipe_ports"][0][2] == [1.0, 0.0, 0.02]
    assert job["pipes"]["Waste"]["bore_mm"] == 24


def test_rotated_taps_remain_local(project):
    plan, g = project
    plan["nodes"]["Unit"]["angle"] = math.pi / 2
    for kind, key in (("dx", "L"), ("dx", "G"), ("drain", "C")):
        x, y, z = g["Unit"][kind][key]["tap_m"]
        g["Unit"][kind][key]["tap_m"] = [-y, x, z]
    layout(plan, g)
    lines = plan["services"]["pipes"]
    assert lines["Copper"]["end"] == pytest.approx([0.18, -3.4, 2.0])
    assert lines["Waste"]["end"] == pytest.approx([-1.4, -2.25, 1.275])
    assert plan["nodes"]["Unit"]["pipe_ports"][-1][2] == [-1.0, 0.0, -0.02]


@pytest.mark.parametrize(
    "field,value,match",
    [
        ("grade", 0.009, "slope"),
        ("basis", "approved", "assumptions"),
        ("source", " ", "service source"),
        ("cooling_kw_th", 10000, "full latent duty"),
        ("access_m", 2.0, "clash"),
        ("target", "unit", "Repeated"),
        ("density_kg_m3", False, "Invalid"),
        ("boundary", "unknown", "boundary"),
        ("runs_m", [0], "Invalid"),
    ],
)
def test_invalid_drains_cannot_start_a_host(project, field, value, match):
    plan, g = project
    g["Unit"]["drain"][field] = value
    with pytest.raises(ValueError, match=match):
        layout(plan, g)
    assert "services" not in plan and "pipe_ports" not in plan["nodes"]["Unit"]


@pytest.mark.parametrize(
    "key,value",
    [
        ("mark", "copper"),
        ("tap_m", [0.34, 0.3, 2.0]),
        ("tap_m", [-1.0, -0.18, 2.0]),
        ("tap_m", [1.0, 0.18, 2.0]),
        ("nominal_mm", 9.52),
        ("od_mm", 13),
        ("insulation_mm", -1),
    ],
)
def test_reject_missing_or_conflicting_ports(project, key, value):
    plan, g = project
    g["Unit"]["dx"]["G"][key] = value
    with pytest.raises(ValueError):
        layout(plan, g)


def test_clearance_and_foreign_survey_area(project):
    plan, g = project
    block = dict(
        z=1,
        h=2,
        id="Next",
        kind="WALL",
        category="frame",
        p=sh.box(-2.1, -0.06, -1.9, 0.06),
    )
    layout(deepcopy(plan), g, [block])
    g["Unit"]["dx"]["G"]["insulation_mm"] = 125
    with pytest.raises(ValueError, match="Obstruction"):
        layout(plan, g, [block])
    block.update(category="area")
    with pytest.raises(ValueError, match="against Next"):
        layout(plan, g, [block])


@pytest.mark.parametrize("y,z", [(-0.18, 2), (0.18, 2), (1.4, 1.28)])
def test_disputed_ifc_opening_reserves_its_insulated_pipe_corridor(project, y, z):
    from bsa.split_system import ifc_voids

    plan, groups = project
    record = dict(
        floor="Other",
        representation="Body",
        status="hold",
        wkt=sh.box(-1.61, y - 0.01, -1.59, y + 0.01).wkt,
        z=z - 0.03,
        h=0.06,
    )
    scene = list(ifc_voids.held_bodies(dict(void_review=dict(guid=record))))
    with pytest.raises(ValueError, match="unresolved opening"):
        layout(plan, groups, scene)


def test_joint_search_backtracks_and_keeps_rejected_reasons(project):
    plan, g = project
    g["Unit"]["drain"]["runs_m"] = [0.8, 1.25]

    def reject(ends, lines):
        if len(ends) == 2 and lines["Waste"]["end"][0] > -2:
            raise ValueError("occupied access zone")

    routed_piping.route(plan, g, reject)
    assert plan["service_design"]["selected"]["Gap"]["run_m"] == 1.25
    assert "remaining" in plan["service_design"]["attempts"][0]["reason"]
    assert len(plan["nodes"]["Unit"]["pipe_ports"]) == 3
    with pytest.raises(ValueError, match="pipe layout"):
        routed_revision.compare(({}, plan, {}), {}, {}, {}, {})


def receipt(plan):
    items = {}
    sv = plan["services"]
    for tag, n in {**plan["nodes"], **sv["equipment"]}.items():
        items[tag] = dict(
            mark=tag,
            uid=tag,
            ports=[],
            angle=n["angle"],
            xyz=n["xyz"],
            comment=n["selection"],
        )
    for mark, line in sv["pipes"].items():
        kind = line["service"]
        item = items[mark] = dict(
            line,
            uid=mark,
            mark=mark,
            penetrations=0,
            m=math.dist(line["start"], line["end"]),
            system={"G": "SS Gas", "L": "SS Liquid", "C": "SS Condensate"}[kind],
            ports=[],
        )
        for end, point, direction in (("a", "start", "Out"), ("b", "end", "In")):
            name = line[end]
            direction = direction if kind == "C" else "Bidirectional"
            port = dict(connected=True, xyz=line[point], mm=line["nominal_mm"])
            items[name]["ports"].append(
                dict(
                    port,
                    owners=[mark],
                    direction=direction,
                    assigned_direction=direction,
                )
            )
            item["ports"].append(dict(port, owners=[name]))
    return dict(
        items={"Unit": items["Unit"]},
        services=dict(
            items=items,
            editable=len(items) - 1,
            fields=["Mark", "System Type", "Diameter", "Length", "Comments"],
        ),
    )


def test_native_services_must_match_by_id_direction_bore_and_grade(project):
    plan, g = project
    layout(plan, g)
    read = receipt(plan)
    assert routed_piping.verify(plan, read)["pipes"] == 3
    for case in ("reverse", "open", "bore", "grade", "route", "wrong_uid"):
        sample = deepcopy(read)
        items = sample["services"]["items"]
        if case == "reverse":
            items["Gap"]["ports"][0]["assigned_direction"] = "Out"
        if case == "open":
            items["Vapor"]["ports"][0]["connected"] = False
        if case == "bore":
            items["Waste"]["bore_mm"] = 20
        if case == "grade":
            items["Waste"]["end"][2] += 0.02
        if case == "route":
            items["Copper"]["ports"][0]["owners"] = ["Gap"]
        if case == "wrong_uid":
            sample["items"]["Unit"] = {"uid": "wrong"}
        with pytest.raises(ValueError):
            audit.trace(plan, sample)
    held = deepcopy(read)["services"]["items"]
    held["Waste"]["end"][2] += 0.0001
    with pytest.raises(ValueError, match="fall"):
        routed_piping.evaluate(plan, held)


def test_displayed_pipe_cells_must_match_the_model(project):
    plan, g = project
    layout(plan, g)
    tags = receipt(plan)["services"]["items"]
    rows = []
    for mark, line in plan["services"]["pipes"].items():
        obj = tags[mark]
        obj.update(comment=routed_piping.label(plan, line), length_m=obj["m"])
        rows.append(
            dict(
                mark=mark,
                comment=obj["comment"],
                service=obj["system"],
                length=f"{obj['m'] * 1000:.2f} mm",
                diameter=str(line["nominal_mm"]),
            )
        )
    table = dict(
        name="Split systems - Pipe schedule",
        rows=rows,
        diameter_mm=True,
        length_mm=True,
    )
    routed_piping.schedule(plan, tags, [table])
    for key, val in (
        ("length", "1.25 m"),
        ("diameter", "0"),
        ("mark", "phantom"),
        ("service", "Other"),
    ):
        wrong = deepcopy(table)
        wrong["rows"][0][key] = val
        with pytest.raises(ValueError):
            routed_piping.schedule(plan, tags, [wrong])


def test_design_change_recalculates_condensate_and_blocks_insufficient_duty(project):
    plan, groups = project
    g = groups["Unit"]["drain"]
    g["coil"] = dict(
        stream="all_supply",
        dry_air_kg_m3=1.18,
        entering_kg_kg=0.012,
        leaving_kg_kg=0.008,
    )
    plan["unit_m3h"] = {"Unit": {"S": 1746}}
    layout(plan, groups)
    pipes = plan["services"]["pipes"]
    plan["ducts"] = {
        "main": dict(system="S", a="Unit"),
        "oa": dict(system="OA", a="Outside"),
    }
    assert plan["pipe_checks"]["Gap"]["coil_lph"] == pytest.approx(8.24112)
    assert "Coil 8.24 L/h" in routed_piping.label(plan, pipes["Waste"])
    plan["unit_m3h"]["Unit"]["S"] = 1782
    with pytest.raises(ValueError, match="coil airflow"):
        routed_piping.evaluate(plan, pipes, {"main": {"q": 1746}})
    p = routed_piping.evaluate(plan, pipes, {"main": {"q": 1782}})["Gap"]
    assert p["coil_lph"] == pytest.approx(8.41104)
    assert p["latent_kw_th"] == pytest.approx(5.72418)
    assert p["duty_lph"] == plan["pipe_checks"]["Gap"]["duty_lph"]
    g["cooling_kw_th"] = 5.7
    with pytest.raises(ValueError, match="Latent load"):
        routed_piping.evaluate(plan, pipes)


def test_detail_checks_native_linework_and_dimensions(project, tmp_path):
    plan, g = project
    layout(plan, g)
    read = receipt(plan)
    ((name, doc),) = routed_details.drawings(plan, read)
    drawing_document.validate(doc)
    assert name == "M-501"
    texts = [e["text"] for e in doc["entities"] if e["kind"] == "text"]
    assert {"24.00", "9.52", "32.00", "25.0"} <= set(texts)
    assert any("2.00%" in t and "345.7 L/h" in t for t in texts)
    dxf = ezdxf.new("R2018", units=4)
    m = dxf.modelspace()
    for e in doc["entities"]:
        if e["kind"] == "line" and e["layer"].startswith("H-PIPE-"):
            m.add_line(e["start"], e["end"], dxfattribs={"layer": e["layer"]})
        if e["kind"] == "dimension":
            m.add_aligned_dim(e["p1"], e["p2"], distance=e["distance"]).render()
    path = tmp_path / "reopened.dxf"
    dxf.saveas(path)
    assert routed_details.check(plan, read, name, path)
    m.query("LINE").first.dxf.layer = "H-PIPE-z"
    dxf.saveas(path)
    with pytest.raises(ValueError, match="centreline"):
        routed_details.check(plan, read, name, path)
