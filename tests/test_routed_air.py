"""Round-duct authoring. Physical host observations are recorded separately."""

import copy
import itertools
import json
import math
import os
from pathlib import Path

import pytest
import shapely as sh

from bsa.coordination_tools import catalogue
from bsa.mcp_worker import OPERATIONS
from bsa.plant import (
    air_tables,
    native,
    routed_air as net,
    routed_context as site,
    routed_issue as issue,
    routed_revision as revision,
    routed_sheets,
)
from bsa.field.routes import section


@pytest.fixture
def design():
    def node(kind, x, y, q=None):
        n = dict(
            xyz=[x, y, 2.65], size=[0.4] * 3, kind=kind, floor="Floor", selection=kind
        )
        if q is not None:
            n.update(duty_m3h=q, loss_pa=4, room="101", label=[x + 0.3, y + 0.6, 2.65])
        return n

    def d(a, b):
        return dict(a=a, b=b, k=0.5)

    def tree(system, **ducts):
        return dict(
            system=system, unit="Unit", ducts=ducts, fixed_pa=8, available_pa=60
        )

    return dict(
        schema="bsa.routed-air/1",
        ifc_sha256="1" * 64,
        source="test assumptions",
        nodes=dict(
            Unit=node("AHU", 1, 4),
            Tap=node("joint", 5, 4),
            Red=node("terminal", 5, 6, 110),
            Blue=node("terminal", 9, 4, 125),
            AirBack=node("terminal", 1, 1, 235),
        ),
        circuits=dict(
            Primary=tree(
                "S", Short=d("Tap", "Red"), Main=d("Unit", "Tap"), Far=d("Tap", "Blue")
            ),
            Return=tree("E", Inlet=d("AirBack", "Unit")),
        ),
        limits=dict(
            sizes_mm=[125, 160, 200, 250, 315],
            max_velocity_ms=6,
            max_pa_m=6,
            rho=1.20,
            roughness_mm=0.09,
            kinematic_viscosity=1.51e-5,
        ),
        rooms={"101": dict(guid="A", use="Office")},
        clearance=dict(
            free_m=2.1, clearance_m=0.02, opening_margin_m=0.035, opening_head_m=0.05
        ),
    )


def survey():
    area = dict(
        id="area",
        floor="Floor",
        category="area",
        kind="UNASSIGNED",
        guid="A",
        z=0,
        h=3.2,
        wkt=sh.box(0, 0, 10, 8).wkt,
    )
    return dict(elements=[area], rooms={"A": {}}, pending=[])


def adjoining_rooms(design):
    survey_data = survey()
    original = survey_data["elements"].pop()
    design["rooms"] = {}
    for mark, key, guid, box in (
        ("AirBack", "101", "A", (0, 0, 4, 8)),
        ("Blue", "102", "B", (4, 0, 10, 5)),
        ("Red", "103", "C", (4, 5, 10, 8)),
    ):
        design["rooms"][key] = dict(guid=guid, use="Office")
        design["nodes"][mark]["room"] = key
        survey_data["rooms"][guid] = {}
        survey_data["elements"].append(
            dict(original, guid=guid, id=key, wkt=sh.box(*box).wkt)
        )
    a = net.compile_network(design)
    return site.context(a, survey_data, design)


def test_shared_edges_split_at_t_junction_without_changing_survey(design):
    from bsa.roomair import frame

    plan = adjoining_rooms(design)
    job = native.payload({}, {}, plan, Path("."), Path("."))
    before = copy.deepcopy(job)
    prepared = frame.internal(job)
    assert job == before
    assert prepared["project_angle"] == 0
    edges = prepared["levels"][0]["separators"]
    assert len(edges) == 10
    assert [[4.0, 0.0], [4.0, 5.0]] in edges and [[4.0, 5.0], [4.0, 8.0]] in edges
    basis = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]

    def observe(i, pair):
        points = [[*p, 0] for p in pair]
        return dict(uid=str(i), internal_m=points, shared_m=points)

    data = dict(basis_m=basis, edges=[observe(i, row) for i, row in enumerate(edges)])
    assert frame.verify(plan["levels"], 0, data)["edges"] == 10
    data["edges"].append(observe(10, [[4.0, 0.0], [4.0, 8.0]]))
    with pytest.raises(ValueError, match="separation"):
        frame.verify(plan["levels"], 0, data)
    plan["levels"][0]["boundaries"][1]["ring"] = list(
        map(list, sh.box(3.9, 0, 10, 8).exterior.coords)
    )
    with pytest.raises(ValueError, match="Overlapping room"):
        frame.separators(plan["levels"][0])


@pytest.mark.skipif(
    not (os.environ.get("BSA_TEST_REVIT") and os.environ.get("BSA_TEST_PYREVIT")),
    reason="Requires a dedicated licensed Revit session and pinned batch runner",
)
def test_adjoining_rooms_reopen_with_unique_shared_separators(tmp_path, design):
    from bsa.plant.issue import save

    design["ceiling_reserves"] = {
        "103": dict(
            soffit_m=3.2,
            depth_m=0.15,
            basis="assumption",
            source="Test | owner <note> / overhead",
        )
    }
    plan = adjoining_rooms(design)
    save(tmp_path / "plan.json", plan)
    receipt, status = native.author(
        {},
        {},
        plan,
        tmp_path,
        Path(os.environ["BSA_TEST_REVIT"]),
        Path(os.environ["BSA_TEST_PYREVIT"]),
    )
    assert status == 0
    assert not receipt["warnings"] and not receipt["alerts"]
    assert len(receipt["survey"]["frame"]["edges"]) == 10
    assert receipt["survey"]["areas"] == pytest.approx(
        {"101": 32, "102": 30, "103": 18}
    )
    assert issue.verify(plan, receipt)["rooms"] == 3
    certificate = issue.issue_audit.certificate(tmp_path)
    assert set(certificate["enclosures"]) == {
        "101",
        "102",
        "103",
    }
    cap = certificate["ceiling_reserves"]["103"]
    assert cap["underside_m"] == pytest.approx(3.05)
    assert cap["volume_m3"] == pytest.approx(2.7)
    capture = issue.read_json(tmp_path / "NativeReview/services.json")
    for t in capture["air_tables"]:
        if t["role"] in ("DuctTerminal", "DuctCurves"):
            assert t["flow_format"]["factor_m3h"] == pytest.approx(3.6)
    for e in capture["elements"]:
        if e["role"] in ("DuctTerminal", "DuctCurves"):
            assert e["displayed_flow"]["format"]["factor_m3h"] == pytest.approx(3.6)


def test_metric_and_internal_levels_print_the_same_millimetre():
    a = 5.4375
    assert (
        routed_sheets.elevation(math.nextafter(a, 0))
        == routed_sheets.elevation(a)
        == "+5.438"
    )
    assert routed_sheets.elevation(a - 0.0001) == "+5.437"


def test_registered():
    assert "bsa.plant.routed_issue.run" in OPERATIONS
    assert any(
        row["mcp"] == "bsa_author_air_network"
        and row["cli"] == "bsa coordination author-air-network"
        for row in catalogue()
    )


def test_arbitrary_marks_reach_both_native_views(design, monkeypatch):
    monkeypatch.setattr(issue.ifc_survey, "survey", lambda model, sha: survey())
    source = copy.deepcopy(design)
    plan = issue.build(None, design, design["ifc_sha256"])
    assert source == design
    assert plan["unit_m3h"] == {"Unit": {"S": 235, "E": 235}}
    assert plan["pressure"]["Return"]["final"]["paths"] == {"AirBack": ["Inlet"]}
    assert plan["pressure"]["Primary"]["final"]["paths"]["Red"] == ["Main", "Short"]
    assert plan["ducts"]["Main"]["m"] == pytest.approx(3.6)
    job = native.payload({}, {}, plan, Path("local"), Path("templates"))
    assert job["nodes"]["Red"]["branch"] == "Short"
    assert job["nodes"]["AirBack"]["branch"] == "Inlet"
    assert "branch" not in design["nodes"]["Red"]
    for name, doc in routed_sheets.drawings(
        plan, {"items": {**plan["nodes"], **plan["ducts"]}}
    ):
        assert name in ("M-101", "M-201", "M-601")
        assert doc["units"] == "mm"
        texts = [r["text"] for r in doc["entities"] if r["kind"] == "text"]
        assert {"Red", "Blue", "AirBack", "Short", "Inlet"} <= set(texts)
        if name == "M-101":
            assert sum(e["kind"] == "dimension" for e in doc["entities"]) == 4
            assert {"Rm 101 / Short", "Rm 101 / Far", "Rm 101 / Inlet"} <= {
                " ".join(s.split()) for s in texts
            }


def test_failed_plot_never_promotes_rvt(tmp_path, design, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    project = tmp_path / "source.ifc"
    project.write_text("test")
    design["ifc_sha256"] = issue.digest(project)
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(design))
    out = tmp_path / "attempt"
    monkeypatch.setattr(issue.ifc_survey, "survey", lambda *args: survey())

    def staged(_, __, plan, folder, *args, stage_only):
        assert stage_only
        (folder / "host").mkdir()
        (folder / "host/Unissued.rvt").write_bytes(b"test")
        return dict(items={**plan["nodes"], **plan["ducts"]}), 0

    def failed(*args, **kwargs):
        raise ValueError("Failed plot")

    monkeypatch.setattr(native, "author", staged)
    monkeypatch.setattr(issue, "verify", lambda *args, weather=None: {})
    monkeypatch.setattr(
        issue.issue_audit, "certificate", lambda folder, staged: {"staged": staged}
    )
    monkeypatch.setattr(issue.drawing_document, "run", failed)
    with pytest.raises(ValueError, match="Failed plot"):
        issue.run(project, spec, out, revit=None, runner=None, autocad=None)
    assert (out / "host/Unissued.rvt").read_bytes() == b"test"
    assert issue.read_json(out / "hold.json")["stage"] == "drawings"
    assert not (out / "Air.rvt").exists() and not (out / "routed-issue.json").exists()


def mock_reopened(plan):
    items = {k: dict(mm=r["mm"], q=r["q"], m=r["m"]) for k, r in plan["ducts"].items()}
    for k, n in plan["nodes"].items():
        if n["kind"] == "joint":
            items[k] = dict(xyz=list(n["xyz"]), pinned=False)
    for mark in air_tables.terminal_branches(plan):
        node = plan["nodes"][mark]
        items[mark] = dict(
            xyz=list(node["xyz"]),
            airflow=node["duty_m3h"],
            displayed_flow=dict(text=str(node["duty_m3h"])),
        )
    return dict(items=items)


def dual_pressure(design):
    spec = dict(
        basis="assumption",
        source="Fictitious test curve",
        efficiency=0.45,
        minimum_speed_ratio=0.2,
        input_limit_w=25,
        curve=[[0, 60], [0.1, 35], [0.175, 5]],
    )
    drive = dict(
        basis="assumption",
        source="Test controls",
        circuits=["Primary", "Return"],
        pressure_basis="path_total_pa",
        control="variable_speed_constant_volume",
        rho=1.2,
        added_filter_pa=5,
        options={"Small": spec},
    )
    design["fans"] = {"Fan": drive}
    return drive


def test_loaded_branches_have_distinct_operating_points(design, monkeypatch):
    """Reference calculation by nested scalar intersections with hand-set paths."""
    from scipy.optimize import brentq
    from fluids.friction import Colebrook

    dual_pressure(design)
    design["nodes"]["Red"]["loss_curve"] = dict(
        source="test", basis="assumption", points=[[20, 1], [110, 4], [130, 7]]
    )
    saved = copy.deepcopy(design)
    monkeypatch.setattr(issue.ifc_survey, "survey", lambda *_: survey())
    plan = issue.build(None, design, design["ifc_sha256"])
    assert saved == design
    fan = plan["fans"]["Fan"]
    trial = plan["filter_response"]["Fan"]
    point = trial["unchanged_speed"]
    assert trial["status"] == "solved" and not trial["field_verified"]
    assert trial["boundary"] == "series"
    assert not trial["input_over_limit"]
    assert point["max_head_error_pa"] < 1e-6
    assert point["max_flow_error_m3h"] < 1e-5

    def drop(edge, volume):
        duct = plan["ducts"][edge]
        dia = duct["mm"] * 0.001
        velocity = volume / (900 * math.pi * dia**2)
        reynolds = velocity * dia / 1.51e-5
        assert reynolds > 4000
        f = Colebrook(reynolds, 0.00009 / dia, tol=1e-12)
        return (f * duct["m"] / dia + 0.5) * 0.6 * velocity**2

    trim = drop("Far", 125) - drop("Short", 110)
    speed = fan["clean"]["speed_ratio"]
    assert trim > 0

    def split(q):
        def error(red):
            blue = q - red
            a = drop("Short", red) + (1 + (red - 20) / 30) + trim * (red / 110) ** 2
            b = drop("Far", blue) + 4 * (blue / 125) ** 2
            return a - b

        return brentq(error, q - 125, 110)

    def balance(q):
        blue = q - split(q)
        required = (5 + 8 + 8 + 4) * (q / 235) ** 2
        required += (
            drop("Main", q)
            + drop("Inlet", q)
            + drop("Far", blue)
            + 4 * (blue / 125) ** 2
        )
        assert q / 3600 / speed < 0.1
        return (60 - 250 * q / 3600 / speed) * speed**2 - required

    q = brentq(balance, 200, 235)
    red = split(q)
    assert point["q_m3h"] == pytest.approx(q, abs=1e-6)
    assert point["terminal_m3h"] == pytest.approx(
        {"AirBack": q, "Red": red, "Blue": q - red}, abs=1e-6
    )
    assert abs(trial["retained"]["Red"] - trial["retained"]["Blue"]) > 1e-4
    assert point["circuits"]["Primary"]["duct_m3h"]["Main"] == pytest.approx(q)
    assert point["circuits"]["Return"]["duct_m3h"]["Inlet"] == pytest.approx(q)
    assert trial["clean"]["terminal_m3h"] == trial["reset"]["terminal_m3h"]
    assert trial["reset"]["speed_ratio"] > speed


@pytest.mark.parametrize("minimum", [110, 109.99])
def test_loaded_response_stops_at_terminal_data_limit(design, minimum):
    dual_pressure(design)
    design["nodes"]["Red"]["loss_curve"] = dict(
        source="test", basis="brief", points=[[minimum, 4], [115, 4], [130, 6]]
    )
    trial = net.compile_network(design)["filter_response"]["Fan"]
    assert trial["status"] == "pending"
    assert "unchanged_speed" not in trial
    assert trial["reset"]["q_m3h"] == 235
    assert "Red" in trial.get("bounds", [trial.get("limited_by")])


def test_control_replay_rejects_inconsistent_schedule(design):
    from bsa.plant import routed_response

    fan = dual_pressure(design)
    fan["added_filter_pa"] = 0
    plan = net.compile_network(design)
    test = plan["filter_response"]["Fan"]
    assert test["status"] == "no_increment"
    assert set(test["retained"].values()) == {1}
    plan["fans"]["Fan"]["loaded"]["pressure_pa"] += 1
    with pytest.raises(ValueError, match="Controlled fan"):
        routed_response.evaluate(design, plan)


def test_paired_fan_resets_require_equal_pressure_at_each_end(design):
    from bsa.plant import routed_response

    dual_pressure(design)
    plan = net.compile_network(design)
    plan["pressure"]["Primary"]["final"]["balance_pa"]["Red"] += 0.1
    with pytest.raises(ValueError, match="Controlled fan"):
        routed_response.evaluate(design, plan)


def test_tiny_numeric_variation_on_unaffected_plenum_fan(design):
    drive = dual_pressure(design)
    drive["circuits"] = ["Primary"]
    design["fans"]["ReturnFan"] = dict(drive, circuits=["Return"])
    before = net.compile_network(design)
    orders = dict(Red=dict(xyz=[5, 6.08, 2.65]))
    command = dict(
        source="Move one terminal", previous_sha256="a" * 64, terminals=orders
    )
    amended, automatic = revision.amend(design, before, orders)
    after = net.compile_network(amended)

    def compare():
        return revision.compare(
            (design, before, mock_reopened(before)),
            after,
            mock_reopened(after),
            command,
            automatic,
        )

    results = after["filter_response"]["ReturnFan"]["unchanged_speed"]["terminal_m3h"]
    results["AirBack"] += 1.0e-10
    assert "ReturnFan" not in compare().get("filter_changes", {})
    results["AirBack"] += 0.1
    with pytest.raises(ValueError, match="Unexpected filter response"):
        compare()


def test_loaded_single_tree_has_its_own_pressure_boundary(design):
    drive = dual_pressure(design)
    drive["circuits"] = ["Primary"]
    design["fans"]["ReturnFan"] = dict(drive, circuits=["Return"], added_filter_pa=8)
    results = net.compile_network(design)["filter_response"]
    supply, ret = results["Fan"], results["ReturnFan"]
    assert supply["boundary"] == ret["boundary"] == "fixed_plenum"
    assert supply["unchanged_speed"]["q_m3h"] != ret["unchanged_speed"]["q_m3h"]
    assert set(supply["retained"]) == {"Red", "Blue"}
    assert set(ret["retained"]) == {"AirBack"}


def test_series_fan_compared_with_all_bores(design):
    fan = dual_pressure(design)
    fan["options"]["Flat"] = dict(fan["options"]["Small"], curve=[[0, 20], [0.1, 0]])
    fan["options"]["Slow"] = dict(fan["options"]["Small"], efficiency=0.3)
    original = copy.deepcopy(design)
    plan = net.compile_network(design)
    assert design == original
    result = plan["fans"]["Fan"]
    assert result["selected"] == "Small" and not result["field_verified"]
    assert result["candidates"]["Flat"]["shortfall_pa"] > 0
    assert result["clean"]["pressure_pa"] == pytest.approx(38.197454)
    head = 60 - 250 * 235 / 3600
    assert all(s["initial"]["required_pa"] < head for s in plan["pressure"].values())
    assert result["initial_clean_pa"] > head
    assert 0 < result["spare_pa"] < 0.5
    assert result["loaded"]["electric_w"] == pytest.approx(
        43.197454 * 235 / 3600 / 0.45
    )
    for state in ("clean", "loaded"):
        r = result[state]["speed_ratio"]
        assert (60 * r * r - 250 * 235 / 3600 * r) == pytest.approx(
            result[state]["pressure_pa"]
        )
    names = ["Main", "Short", "Far", "Inlet"]
    options = []
    for bores in itertools.product(design["limits"]["sizes_mm"], repeat=4):
        costs = []
        skin = 0
        for k, d in zip(names, bores, strict=True):
            run = plan["ducts"][k]
            speed, dyn, grad, _ = section(run["q"], d, False, design["limits"])
            if speed > 6 or grad > 6:
                break
            costs.append(run["m"] * grad + 0.5 * dyn)
            skin += run["m"] * d
        if len(costs) == 4 and 24 + costs[0] + max(costs[1:3]) + costs[-1] + 5 <= head:
            options.append(skin)
    actual = sum(run["m"] * run["mm"] for run in plan["ducts"].values())
    assert actual == pytest.approx(min(options))


@pytest.mark.parametrize(
    "fault",
    [
        "low",
        "speed",
        "power",
        "out-of-range",
        "density",
        "missing",
        "duplicate",
        "static",
        "rise",
        "source",
        "nan",
        "reserve",
    ],
)
def test_fan_hold_before_host(design, fault):
    fan = dual_pressure(design)
    option = fan["options"]["Small"]
    if fault == "low":
        fan["added_filter_pa"] = 50
    elif fault == "speed":
        option["minimum_speed_ratio"] = 0.99
    elif fault == "power":
        option["input_limit_w"] = 1
    elif fault == "out-of-range":
        option["curve"] = [[0, 80], [0.05, 40]]
    elif fault == "density":
        fan["rho"] = 1.25
    elif fault == "missing":
        fan["circuits"] = ["Return"]
    elif fault == "duplicate":
        design["fans"]["Other"] = fan
    elif fault == "static":
        fan["pressure_basis"] = "static"
    elif fault == "rise":
        option["curve"][1][1] = 100
    elif fault == "source":
        option["source"] = " "
    elif fault == "nan":
        fan["added_filter_pa"] = math.nan
    else:
        design["circuits"]["Return"]["reserve_pa"] = 22
    with pytest.raises(ValueError):
        net.compile_network(design)


def test_revision_switches_fan_and_retains_prior_issue(design, tmp_path, monkeypatch):
    from bsa.plant import routed_report
    from bsa import drawing_document
    from pypdf import PdfReader

    fan = dual_pressure(design)
    spec = fan["options"]["Small"]
    fan["options"]["Large"] = dict(spec, curve=[[0, 85], [0.22, 12]], efficiency=0.35)
    spec["input_limit_w"] = 6.3
    before = net.compile_network(design)
    assert before["fans"]["Fan"]["selected"] == "Small"
    order = dict(
        source="Higher duty",
        previous_sha256="a" * 64,
        terminals=dict(Red={"duty_m3h": 210}),
    )
    source, auto = revision.amend(design, before, order["terminals"])
    after = site.context(net.compile_network(source), survey(), source)
    after.update(design_sha256="b" * 64, ifc_sha256=source["ifc_sha256"])
    live = mock_reopened(after)
    live["items"]["Unit"] = after["nodes"]["Unit"].copy()
    delta = revision.compare(
        (design, before, mock_reopened(before)), after, live, order, auto
    )
    r = delta["fan_changes"]["Fan"]
    dist = delta["filter_changes"]["Fan"]
    assert (
        dist["before"]["terminal_m3h"]["Blue"] != dist["after"]["terminal_m3h"]["Blue"]
    )
    assert r["before"]["selected"] == "Small" and r["after"]["selected"] == "Large"
    assert r["after"]["q_m3h"] == 335
    assert "Fan Large" in live["items"]["Unit"]["selection"]
    assert "Fan Small" in before["nodes"]["Unit"]["selection"]
    assert source["nodes"]["Unit"]["selection"] == "AHU"
    name, doc = next(routed_sheets.fan_schedules(after, live))
    assert name == "M-701"
    drawing_document.validate(doc)
    proof = dict(
        enclosures={"101": {}},
        checked_ports=16,
        terminal_routes=3,
        condensate_routes=0,
        sha256="0" * 64,
    )
    pdf = tmp_path / "review.pdf"
    routed_report.publish(pdf, after, live, proof, {name: {}}, delta)
    words = " ".join(p.extract_text() for p in PdfReader(pdf).pages)
    assert all(s in words for s in ["Fan changes", "Small", "Large", "335.0", "loaded"])
    assert "Predicted branch response" in words
    trial = after["filter_response"]["Fan"]
    assert f"{trial['retained']['Blue']:.2%}" in words
    assert f"{trial['unchanged_speed']['terminal_m3h']['Red']:.1f}" in words
    assert before["filter_response"]["Fan"]["reset"]["q_m3h"] == 235
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_routed_fans as audit

    fields = [" ".join(x.split()) for x in words.splitlines()]
    observed = {"Unit": dict(comment=live["items"]["Unit"]["selection"])}
    heads = {k: v["final"]["path_pa"] for k, v in after["pressure"].items()}
    rows = {}
    for mode in ("clean", "loaded"):
        state = r["after"][mode]
        rows["Fan", mode] = [
            "Fan",
            "Unit",
            "Large",
            "Primary + Return",
            mode,
            "335.0",
            f"{state['pressure_pa']:.2f}",
            f"{state['speed_ratio']:.1%}",
            f"{state['electric_w']:.2f}",
            "assumption",
        ]

    def verify():
        return audit.verify(source, observed, heads, {"Fan": "Large"}, rows, fields)

    assert verify()["Fan"]["loaded"]["speed_ratio"] == pytest.approx(
        r["after"]["loaded"]["speed_ratio"]
    )
    from check_routed_air import hydraulic

    readback = {
        name: dict(connectors=[dict(diameter_mm=u["mm"])], length_m=u["m"])
        for name, u in after["ducts"].items()
    }
    brief = dict(
        Fan=dict(
            status="solved",
            worst=trial["worst"],
            field_verified=False,
            input_over_limit=False,
            minimum_fraction=min(trial["retained"].values()),
        )
    )

    def response():
        return audit.response(
            source,
            readback,
            heads,
            verify(),
            after["filter_response"],
            brief,
            fields,
            hydraulic,
        )

    assert response()["Fan"]["ends"] == 3
    readback["Main"]["length_m"] += 0.05
    with pytest.raises(ValueError, match="Unequal branch pressures"):
        response()
    readback["Main"]["length_m"] -= 0.05
    flows = trial["unchanged_speed"]["terminal_m3h"]
    flows["Blue"] += 1
    flows["Red"] -= 1
    with pytest.raises(ValueError, match="Duct totals"):
        response()
    flows["Blue"] -= 1
    flows["Red"] += 1
    text = f"{trial['retained']['Blue']:.2%}"
    n = fields.index(text)
    fields[n] = "99.99%"
    with pytest.raises(ValueError, match="Branch response report"):
        response()
    fields[n] = text
    for idx in (5, 6, 7, 8):
        row = rows["Fan", "loaded"]
        old = row[idx]
        row[idx] = "80%" if idx == 7 else "0"
        with pytest.raises(ValueError, match="Fan schedule"):
            verify()
        row[idx] = old
    observed["Unit"]["comment"] = "old fan"
    with pytest.raises(ValueError, match="Reopened equipment"):
        verify()
    live["items"]["Unit"]["selection"] = "stale"
    with pytest.raises(ValueError, match="fan setting"):
        next(routed_sheets.fan_schedules(after, live))


@pytest.mark.parametrize("duty", [200, 220, 240, 250, 260])
def test_selected_series_bores_survive_replay(design, duty):
    fan = dual_pressure(design)
    fan["options"]["Small"]["input_limit_w"] = 6.3
    fan["options"]["Large"] = dict(
        fan["options"]["Small"],
        curve=[[0, 85], [0.22, 12]],
        efficiency=0.35,
        input_limit_w=30,
    )
    initial = net.compile_network(design)
    new, _ = revision.amend(design, initial, {"Red": dict(duty_m3h=duty)})
    plan = net.compile_network(new)
    required = sum(r["final"]["required_pa"] for r in plan["pressure"].values())
    assert plan["fans"]["Fan"]["clean"]["pressure_pa"] == pytest.approx(required)


def test_new_resistance_for_manual_supply_and_matched_return(design):
    for tag in ("Red", "AirBack"):
        node = design["nodes"][tag]
        q = node["duty_m3h"]
        node["loss_curve"] = dict(
            basis="assumption", source="Test point", points=[[q, 4], [q + 80, 10]]
        )
    initial = net.compile_network(design)
    order = dict(
        source="Test revision",
        previous_sha256="a" * 64,
        terminals=dict(Red=dict(duty_m3h=150)),
    )
    new, auto = revision.amend(design, initial, order["terminals"])
    final = net.compile_network(new)
    record = revision.compare(
        (design, initial, mock_reopened(initial)),
        final,
        mock_reopened(final),
        order,
        auto,
    )
    for tag in ("Red", "AirBack"):
        assert design["nodes"][tag]["loss_pa"] == 4
        assert new["nodes"][tag]["loss_pa"] == 7
        assert record["end_losses"][tag] == dict(
            before_pa=4, after_pa=7, basis="assumption"
        )
    with pytest.raises(ValueError, match="curve"):
        revision.amend(design, initial, dict(Red=dict(duty_m3h=195)))
    new["nodes"]["AirBack"]["loss_pa"] = 4
    with pytest.raises(ValueError, match="Scheduled"):
        net.compile_network(new)


def two_returns(design):
    nodes = design["nodes"]
    nodes["AirBack"].update(duty_m3h=100)
    nodes["Other"] = dict(
        nodes["AirBack"], xyz=[3, 2, 2.65], label=[3.3, 2.6, 2.65], duty_m3h=135
    )
    nodes["Splitter"] = dict(nodes["Tap"], xyz=[1, 2, 2.65])
    runs = design["circuits"]["Return"]["ducts"]
    runs["Inlet"]["a"] = "Splitter"
    runs["NearBack"] = dict(a="AirBack", b="Splitter", k=0.55)
    runs["FarBack"] = dict(a="Other", b="Splitter", k=0.62)
    for mark, lo, hi in (("AirBack", 95, 112), ("Other", 55, 210)):
        nodes[mark]["loss_curve"] = dict(
            basis="assumption",
            source="Return range test",
            points=[[lo, 2], [nodes[mark]["duty_m3h"], 4], [hi, 6]],
        )
    return net.compile_network(design)


@pytest.mark.parametrize(
    "supply,first,other,bound",
    [
        (175, 112, 188, "maximum"),
        (45, 95, 75, "minimum"),
        (120, 104.3, 140.7, None),
        (100, 95.7, 129.3, None),
    ],
)
def test_multiple_returns_respect_individual_curve_limits(
    design, supply, first, other, bound, monkeypatch
):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_routed_change as audit

    prior = two_returns(design)
    original = copy.deepcopy(design)
    request = {"Red": dict(duty_m3h=supply)}
    changed, automatic = revision.amend(design, prior, request)
    assert design == original
    assert automatic["AirBack"]["bound"] == bound
    assert automatic["AirBack"]["after_m3h"] == first
    assert automatic["Other"]["after_m3h"] == other
    assert changed["nodes"]["Other"]["loss_pa"] != 4
    result = net.compile_network(changed)
    assert result["ducts"]["Inlet"]["q"] == pytest.approx(supply + 125)
    assert result["pressure"]["Return"]["final"]["paths"]["AirBack"] == [
        "Inlet",
        "NearBack",
    ]
    devices = {m: ("Unit", "E") for m in ("AirBack", "Other")}
    fields = [
        s
        for m in sorted(automatic)
        for s in (
            m,
            "Unit",
            "101",
            f"{automatic[m]['before_m3h']:.1f}",
            f"{automatic[m]['after_m3h']:.1f}",
            "assumption",
            automatic[m]["bound"] or "-",
        )
    ]
    audit.check_returns(design, changed, devices, request, [], automatic, fields)
    fields[4] = "99.5"
    with pytest.raises(ValueError, match="Printed return allocation"):
        audit.check_returns(design, changed, devices, request, [], automatic, fields)
    # Preserve the total but bias the two returns by one cubic metre per hour.
    sign = 1 if bound == "minimum" else -1
    changed["nodes"]["AirBack"]["duty_m3h"] += sign
    changed["nodes"]["Other"]["duty_m3h"] -= sign
    with pytest.raises(ValueError, match="Proportional return"):
        audit.check_returns(design, changed, devices, request, [], automatic, fields)


def test_automatic_return_preserves_a_protected_or_manual_duty(design):
    prior = two_returns(design)
    edit = dict(Red=dict(duty_m3h=130))
    changed, auto = revision.amend(design, prior, edit, fixed_returns=["AirBack"])
    assert set(auto) == {"Other"}
    assert auto["Other"]["after_m3h"] == 155
    assert changed["nodes"]["AirBack"] == design["nodes"]["AirBack"]
    edit["AirBack"] = dict(duty_m3h=107)
    changed, auto = revision.amend(design, prior, edit)
    assert set(auto) == {"Other"}
    assert auto["Other"]["after_m3h"] == 148
    assert changed["nodes"]["AirBack"]["duty_m3h"] == 107
    assert net.compile_network(changed)["unit_m3h"]["Unit"]["E"] == 255
    with pytest.raises(ValueError, match="fixed return"):
        revision.amend(design, prior, edit, fixed_returns=["AirBack"])


@pytest.mark.parametrize(
    "locks", [["AirBack", "Other"], ["Tap"], ["Red"], ["Other", "Other"], "Other", None]
)
def test_infeasible_return_or_invalid_lock_keeps_source(design, locks):
    before = two_returns(design)
    original = copy.deepcopy(design)
    edit = dict(Red=dict(duty_m3h=120))
    with pytest.raises(ValueError, match="return"):
        revision.amend(design, before, edit, fixed_returns=locks)
    with pytest.raises(ValueError, match="Return curve limits"):
        revision.amend(design, before, dict(Red=dict(duty_m3h=200)))
    assert original == design


def test_multiple_returns_with_no_curve_keep_unverified_basis_and_total(design):
    from bsa.plant import return_balance
    from fractions import Fraction
    from hashlib import sha256

    folder = Path(return_balance.__file__).parent
    reference = json.loads((folder / "return_balance.json").read_text(encoding="utf8"))
    assert (
        reference["sha256"]["LICENSE.txt"]
        == sha256((folder / "return_balance.LICENSE").read_bytes()).hexdigest()
    )
    for order in ("ABC", "CBA"):
        nodes = {m: dict(duty_m3h=100) for m in order}
        result = return_balance.allocate(nodes, order, Fraction(1, 10), "test")
        assert list(result) == ["A"]
        assert result["A"]["after_m3h"] == 100.1
        assert result["A"]["curve_basis"] == "unverified"
    two_returns(design)
    for name in ("Other", "AirBack"):
        del design["nodes"][name]["loss_curve"]
    before = net.compile_network(design)
    new, auto = revision.amend(design, before, dict(Red=dict(duty_m3h=125)))
    assert auto["AirBack"]["after_m3h"] == 106.4
    assert auto["Other"]["after_m3h"] == 143.6
    assert net.compile_network(new)["unit_m3h"]["Unit"]["E"] == 250


def test_linked_terminal_revision(design):
    before = net.compile_network(design)
    n = design["nodes"]["Red"]
    x, y, z = n["xyz"]
    order = dict(
        source="Controlled change",
        previous_sha256="a" * 64,
        terminals=dict(Red=dict(xyz=[x, y + 0.25, z], duty_m3h=170)),
    )
    baseline = copy.deepcopy(design)
    after, auto = revision.amend(design, before, order["terminals"])
    assert design == baseline
    assert after["nodes"]["Red"]["label"][1] == pytest.approx(n["label"][1] + 0.25)
    assert after["nodes"]["AirBack"]["duty_m3h"] == 295
    assert set(auto) == {"AirBack"}
    result = net.compile_network(after)
    old = (design, before, mock_reopened(before))
    live = mock_reopened(result)
    proof = revision.compare(old, result, live, order, auto)
    assert proof["unchanged_terminals"] == 1
    assert set(proof["ducts"]) == {"Short", "Inlet", "Main"}
    assert proof["ducts"]["Main"]["after"]["flow_m3h"] == 295
    assert proof["affected_circuits"] == ["Primary", "Return"]
    assert set(proof["pressure"]) == {"Primary", "Return"}
    for mark, field, value in (
        ("Blue", "airflow", 0),
        ("Blue", "xyz", [0, 0, 0]),
        ("Blue", "displayed_flow", {"text": "0"}),
        ("Far", "mm", 80),
        ("Far", "q", 0),
        ("Far", "m", 1.5),
    ):
        bad = copy.deepcopy(live)
        bad["items"][mark][field] = value
        with pytest.raises(ValueError, match=mark):
            revision.compare(old, result, bad, order, auto)


@pytest.mark.parametrize(
    "problem",
    ["other_room", "ambiguous", "manual", "zero", "same", "unknown", "off_axis"],
)
def test_unsupported_terminal_change_keeps_original(design, problem):
    before = net.compile_network(design)
    requests = dict(Red=dict(duty_m3h=130))
    if problem == "other_room":
        design["nodes"]["AirBack"]["room"] = "202"
    if problem == "ambiguous":
        before["nodes"]["Extra"] = copy.deepcopy(before["nodes"]["AirBack"])
        design["nodes"]["Extra"] = copy.deepcopy(design["nodes"]["AirBack"])
        before["ducts"]["ExtraReturn"] = dict(before["ducts"]["Inlet"], a="Extra")
    if problem == "manual":
        requests["AirBack"] = dict(duty_m3h=200)
    if problem == "zero":
        requests["Red"]["duty_m3h"] = 0
    if problem == "same":
        requests["Red"]["duty_m3h"] = 110
    if problem == "unknown":
        requests["Fake"] = requests.pop("Red")
    if problem == "off_axis":
        # This forces a shift of the fixed air handler. A lateral Red
        # move along the main can be accommodated by a travelling tee.
        requests["Blue"] = dict(xyz=[9, 4.1, 2.65])
    baseline = copy.deepcopy(design)
    with pytest.raises(ValueError):
        changed, _ = revision.amend(design, before, requests)
        net.compile_network(changed)
    assert design == baseline


def test_lateral_move_shifts_tee_and_reopens_unchanged_neighbors(design):
    before = net.compile_network(design)
    nodes = design["nodes"]
    prev = copy.deepcopy(design)
    order = dict(
        source="Lateral instruction",
        previous_sha256="d" * 64,
        terminals=dict(Red=dict(xyz=[5.1, 6, 2.65])),
    )
    new, auto = revision.amend(design, before, order["terminals"])
    assert not auto and design == prev
    assert new["nodes"]["Tap"]["xyz"] == pytest.approx([5.1, 4, 2.65])
    assert new["nodes"]["Blue"] == nodes["Blue"]
    after = site.context(net.compile_network(new), survey(), new)
    assert after["ducts"]["Main"]["m"] == pytest.approx(
        before["ducts"]["Main"]["m"] + 0.1
    )
    assert after["ducts"]["Far"]["m"] == pytest.approx(
        before["ducts"]["Far"]["m"] - 0.1
    )
    assert after["ducts"]["Short"]["m"] == pytest.approx(before["ducts"]["Short"]["m"])
    assert after["ducts"]["Short"]["start"][0] == pytest.approx(5.1)
    live = mock_reopened(after)
    prev = (design, before, mock_reopened(before))
    result = revision.compare(prev, after, live, order, auto)
    assert result["moved_joints"] == {
        "Tap": dict(
            before=[5, 4, 2.65], after=[5.1, 4, 2.65], ducts=["Far", "Main", "Short"]
        )
    }
    assert set(result["ducts"]) == {"Far", "Main", "Short"}
    assert result["untouched_circuits"] == ["Return"]
    for changes in (dict(pinned=True), dict(xyz=[5, 4, 2.65])):
        bad = copy.deepcopy(live)
        bad["items"]["Tap"].update(changes)
        with pytest.raises(ValueError, match="Tap"):
            revision.compare(prev, after, bad, order, auto)


def test_eccentric_tap_and_terminal_move_in_rotated_survey(design):
    angle = math.radians(32)

    def rotate(p):
        x, y, z = p
        return [
            math.cos(angle) * x - math.sin(angle) * y,
            math.sin(angle) * x + math.cos(angle) * y,
            z,
        ]

    branch = design["circuits"]["Primary"]["ducts"]["Short"]
    branch.update(start=rotate([5.02, 4.2, 2.65]), end=rotate([5.02, 5.8, 2.65]))
    for node in design["nodes"].values():
        node["angle"] = angle
        node["xyz"] = rotate(node["xyz"])
        if "label" in node:
            node["label"] = rotate(node["label"])
    before = net.compile_network(design)
    new, _ = revision.amend(
        design, before, dict(Red=dict(xyz=rotate([5.3, 6.25, 2.65])))
    )
    after = net.compile_network(new)
    assert after["nodes"]["Tap"]["xyz"] == pytest.approx(rotate([5.3, 4, 2.65]))
    assert after["ducts"]["Short"]["start"] == pytest.approx(rotate([5.32, 4.2, 2.65]))
    assert after["ducts"]["Short"]["end"] == pytest.approx(rotate([5.32, 6.05, 2.65]))
    assert after["ducts"]["Short"]["m"] == pytest.approx(1.85)


def test_travel_across_multiple_joints_retains_instructions(design):
    from bsa.plant import routed_motion

    def run(a, b):
        x, y = [nodes[k]["xyz"] for k in (a, b)]
        return dict(a=a, b=b, start=x, end=y, m=math.dist(x, y))

    nodes = design["nodes"]
    nodes["Upper"] = dict(nodes["Tap"], xyz=[5, 5, 2.65])
    nodes["Side"] = dict(nodes["Blue"], xyz=[9, 5, 2.65])
    ducts = dict(
        left=run("Unit", "Tap"),
        right=run("Tap", "Blue"),
        base=run("Tap", "Upper"),
        end=run("Upper", "Red"),
        top=run("Upper", "Side"),
    )
    plan = dict(ducts=ducts, nodes=nodes)
    targets = dict(Red=[5.2, 6.3, 2.65], Side=[9.1, 5.25, 2.65])
    for order in itertools.permutations(targets):
        result = routed_motion.displaced(plan, {k: targets[k] for k in order})
        assert result["Tap"] == pytest.approx([0.2, 0, 0])
        assert result["Upper"] == pytest.approx([0.2, 0.25, 0])
    with pytest.raises(ValueError, match="Conflicting"):
        routed_motion.displaced(plan, targets, ["Tap"])
    nodes["Blue"]["xyz"] = [5, 4, 6.65]
    ducts["right"] = run("Tap", "Blue")
    with pytest.raises(ValueError, match="Conflicting"):
        routed_motion.displaced(plan, targets)
    assert routed_motion.displaced(plan, {"Blue": [5, 4, 6.9]}) == {}


@pytest.mark.parametrize(
    "fixed", [["Tap"], ["Unit"], ["Missing"], ["Tap", "Tap"], "Tap", None]
)
def test_locked_or_invalid_joint_travel_holds(design, fixed):
    before = net.compile_network(design)
    requests = dict(Red=dict(xyz=[5.35, 6, 2.65]))
    with pytest.raises(ValueError, match="Conflicting|fixed joint"):
        revision.amend(design, before, requests, fixed_joints=fixed)
    assert design["nodes"]["Tap"]["xyz"] == [5, 4, 2.65]


@pytest.mark.parametrize(
    "xyz", [[5, 3, 2.65], [5, 4.401, 2.65], [5, 6, 3.15], [9.45, 6, 2.65]]
)
def test_reversed_or_tilted_branch_never_changes_faces(design, xyz):
    before = net.compile_network(design)
    with pytest.raises(ValueError, match="reverse"):
        revision.amend(design, before, dict(Red=dict(xyz=xyz)))
    assert design["nodes"]["Tap"]["xyz"] == [5, 4, 2.65]


def test_independent_change_review_checks_offsets_and_printed_travel(
    design, monkeypatch
):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_routed_change as auditor

    def capture(plan):
        data = {
            k: dict(unique_id="element-" + k, origin_m=v["xyz"])
            for k, v in plan["nodes"].items()
        }
        for k, r in plan["ducts"].items():
            ends = [
                dict(
                    origin_m=list(r[point]),
                    references=[
                        dict(
                            owner_unique_id=data[r[side]]["unique_id"],
                            api_connected_to=True,
                            reciprocal_reference=True,
                        )
                    ],
                )
                for point, side in (("end", "b"), ("start", "a"))
            ]
            data[k] = dict(connectors=ends)
        return data

    order = dict(
        terminals={"Red": dict(xyz=[5.2, 6, 2.65], duty_m3h=120)},
        previous_sha256="a" * 64,
        source="instruction",
        preserve_room_balance=True,
    )
    before = net.compile_network(design)
    new, auto = revision.amend(design, before, order["terminals"])
    after = net.compile_network(new)
    delta = revision.compare(
        (design, before, mock_reopened(before)),
        after,
        mock_reopened(after),
        order,
        auto,
    )
    pair = [capture(before), capture(after)]
    report = [
        "Tap",
        "3",
        "+200.0",
        "+0.0",
        "200.0",
        "AirBack",
        "Unit",
        "101",
        "235.0",
        "245.0",
        "unverified",
        "-",
    ]

    def replay():
        return auditor.compare_values(design, new, order, delta, pair, report)

    assert replay()["duct_axes"] == 4
    report[2] = "+210.0"
    with pytest.raises(ValueError, match="Printed"):
        replay()
    report[2] = "+200.0"
    pair[1]["Short"]["connectors"][1]["origin_m"][0] += 0.003
    with pytest.raises(ValueError, match="connector offset"):
        replay()
    pair[1] = capture(after)
    new["circuits"]["Primary"]["fixed_pa"] = 0
    with pytest.raises(ValueError, match="conditions"):
        replay()


def test_move_explicit_terminal_port_at_the_same_offset(design):
    branch = design["circuits"]["Primary"]["ducts"]["Short"]
    plan = net.compile_network(design)
    for field in ("start", "end"):
        branch[field] = list(plan["ducts"]["Short"][field])
        branch[field][0] += 0.02
    before = net.compile_network(design)
    after, auto = revision.amend(design, before, dict(Red=dict(xyz=[5, 6.2, 2.65])))
    new = net.compile_network(after)["ducts"]["Short"]
    assert not auto
    assert new["start"] == branch["start"]
    assert new["end"][0] == branch["end"][0]
    assert new["m"] == pytest.approx(before["ducts"]["Short"]["m"] + 0.2)


@pytest.mark.parametrize(
    "tamper",
    ["receipt", "drawing", "design", "model", "comparison", "nested", "performance"],
)
def test_prior_issue_binding(tmp_path, monkeypatch, design, tamper):
    monkeypatch.setattr(revision.workspace, "allowed", lambda p: True)
    monkeypatch.setattr(
        revision.issue_audit, "certificate", lambda p: {"status": "model"}
    )
    folder = tmp_path / "prior"
    folder.mkdir()

    def file(name, data):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        return revision.digest(path)

    sha = file("design.json", design)
    model = design["ifc_sha256"]
    plan = dict(design_sha256=sha, ifc_sha256=model)
    file("reopened.json", {})
    sheet = dict(
        dwg_sha256=file("M-101/Drawing.dwg", "a"),
        pdf_sha256=file("M-101/Drawing.pdf", "b"),
    )
    report = dict(
        schema="bsa.routed-air-issue/1",
        status="issued_for_review",
        design_sha256=sha,
        ifc_sha256=model,
        plan_sha256=file("plan.json", plan),
        native_review={"status": "model"},
        report={"sha256": file("Air performance.pdf", "bound")},
        drawings={"M-101": sheet},
        revision=dict(
            order_sha256=file("change.json", {}),
            comparison_sha256=file("revision.json", {}),
        ),
    )
    order = dict(
        schema="bsa.routed-air-change/1",
        source="Test",
        terminals=dict(Red=dict(duty_m3h=120)),
        preserve_room_balance=True,
        previous_sha256=file("routed-issue.json", report),
    )
    out = tmp_path / "next"
    assert revision.bind(folder, out, model, order) == (design, plan, {})
    if tamper == "model":
        model = "wrong"
    elif tamper == "nested":
        out = folder / "next"
    else:
        file(
            {
                "drawing": "M-101/Drawing.dwg",
                "design": "design.json",
                "receipt": "routed-issue.json",
                "performance": "Air performance.pdf",
                "comparison": "revision.json",
            }[tamper],
            "altered",
        )
    with pytest.raises(ValueError):
        revision.bind(folder, out, model, order)


def test_revise_from_terminal_demands(design):
    before = net.compile_network(design)
    design["nodes"]["Red"]["duty_m3h"] += 60
    design["nodes"]["AirBack"]["duty_m3h"] += 60
    design["nodes"]["Red"]["xyz"][1] += 0.25
    after = net.compile_network(design)
    assert after["ducts"]["Far"] == before["ducts"]["Far"]
    for key in ["Main", "Short", "Inlet"]:
        assert after["ducts"][key]["q"] == before["ducts"][key]["q"] + 60
    assert after["ducts"]["Short"]["m"] == pytest.approx(
        before["ducts"]["Short"]["m"] + 0.25
    )
    assert after["ducts"]["Main"]["mm"] > before["ducts"]["Main"]["mm"]


def test_protect_project_reserve_before_selecting_sections(design):
    tree = design["circuits"]["Primary"]
    tree.update(available_pa=31, reserve_pa=8)
    plan = net.compile_network(design)
    study = plan["pressure"]["Primary"]
    assert study["reserve_pa"] == 8 and study["available_pa"] == 31
    assert study["initial"]["required_pa"] > 23 >= study["final"]["required_pa"]
    for value in (-1, True, 31, 32):
        tree["reserve_pa"] = value
        with pytest.raises(ValueError, match="reserve"):
            net.compile_network(design)


def test_surface_compared_to_all_feasible_sizes(design):
    design["circuits"]["Primary"]["available_pa"] = 23
    plan = net.compile_network(design)
    summary = plan["pressure"]["Primary"]
    assert (
        summary["initial"]["required_pa"] > 23 and summary["final"]["required_pa"] <= 23
    )
    group = ["Main", "Short", "Far"]

    def cost(mm):
        return sum(d * plan["ducts"][k]["m"] for k, d in zip(group, mm))

    offers = []
    for mm in itertools.product(design["limits"]["sizes_mm"], repeat=3):
        drops = []
        for key, diam in zip(group, mm):
            d = plan["ducts"][key]
            v, dyn, grad, _ = section(d["q"], diam, False, design["limits"])
            if v > 6 or grad > 6:
                break
            drops.append(d["m"] * grad + 0.5 * dyn)
        if len(drops) == 3 and 12 + drops[0] + max(drops[1:]) <= 23:
            offers.append(cost(mm))
    assert cost([plan["ducts"][k]["mm"] for k in group]) == pytest.approx(min(offers))


def test_room_ceiling_change_reselects_crossing_main_and_reopens_solid(
    design, monkeypatch, tmp_path
):
    from bsa.plant import routed_report, ceiling_reserve
    from pypdf import PdfReader

    data = survey()
    region = sh.union_all([sh.box(0, 0, 4, 2), sh.box(2.5, 2, 3.5, 5)])
    room = data["elements"][0]
    room["wkt"] = region.wkt
    data["elements"].append(
        dict(room, id="next", guid="B", wkt=sh.box(0, 0, 10, 8).difference(region).wkt)
    )
    data["rooms"]["B"] = {}
    design["rooms"]["102"] = dict(guid="B", use="Office")
    for k in ("Red", "Blue"):
        design["nodes"][k]["room"] = "102"
    design["nodes"]["AirBack"]["size"][2] = 0.175
    design["circuits"]["Primary"].update(available_pa=31, reserve_pa=12)
    monkeypatch.setattr(issue.ifc_survey, "survey", lambda *args: data)
    before = issue.build(None, design, design["ifc_sha256"])
    basis = dict(
        soffit_m=2.91,
        depth_m=0.15,
        basis="brief",
        source="Client | ceiling <zone> / test",
    )
    order = dict(
        previous_sha256="a" * 64,
        source="Ceiling only",
        terminals={},
        ceiling_reserves={"101": basis},
    )
    after, auto = revision.amend(
        design, before, {}, ceiling_reserves=order["ceiling_reserves"]
    )
    assert not auto and "ceiling_reserves" not in design
    plan = issue.build(None, after, design["ifc_sha256"])
    assert plan["section_recovery"]["changes"]["Main"] == dict(
        before_mm=200, after_mm=160
    )
    assert plan["pressure"]["Primary"]["final"]["required_pa"] <= 19
    record = plan["ceiling_reserves"]["101"]
    assert record["mark"] == "AT Floor 1 CZ-101"
    assert {"AirBack", "Inlet", "Main"} == set(record["checked"])
    assert record["clearance_m"] >= 0.02
    live = mock_reopened(plan)
    delta = revision.compare(
        (design, before, mock_reopened(before)), plan, live, order, auto
    )
    assert delta["affected_circuits"] == ["Primary", "Return"]
    assert delta["ceiling_changes"]["101"]["before"] is None
    assert delta["unchanged_terminals"] == 3
    ring = plan["levels"][0]["objects"]["CZ-101"][0]["rings"][0]
    shape = dict(
        mark=record["mark"],
        id=42,
        name=record["mark"],
        volume_m3=region.area * 0.15,
        lower=[[*p, 2.76] for p in ring],
        upper=[[*p, 2.91] for p in reversed(ring)],
    )
    evidence = ceiling_reserve.verify(plan, [shape])
    assert evidence["101"]["underside_m"] == 2.76
    for invalid in (
        [],
        [shape, shape],
        [dict(shape, name="bad")],
        [dict(shape, volume_m3=2)],
        [dict(shape, lower=shape["upper"])],
        [dict(shape, upper=[[x + 0.01, y, z] for x, y, z in shape["upper"]])],
    ):
        with pytest.raises(ValueError, match="ceiling"):
            ceiling_reserve.verify(plan, invalid)
    plan["design_sha256"] = "f" * 64
    proof = dict(
        enclosures={"101": {}, "102": {}},
        checked_ports=16,
        terminal_routes=3,
        condensate_routes=0,
        sha256="a" * 64,
        ceiling_reserves=evidence,
    )
    name, drawing = next(routed_sheets.ceiling_schedules(plan))
    assert name == "M-801"
    issue.drawing_document.validate(drawing)
    path = tmp_path / "report.pdf"
    routed_report.publish(path, plan, live, proof, {name: {}}, delta)
    text = " ".join(page.extract_text() for page in PdfReader(path).pages)
    assert "Overhead exclusions by room" in text and "150.0" in text
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    from check_routed_air import ceiling_check

    segments = [[[*a, 0], [*b, 0]] for a, b in zip(ring, ring[1:])]
    capture = dict(
        enclosures=[dict(number="101", kind="Room", level_m=0, loops=[segments])],
        ceiling_reserves=[shape],
        elements=[dict(mark=k, origin_m=n["xyz"]) for k, n in after["nodes"].items()]
        + [
            dict(
                mark=k,
                native_class="Duct",
                axis_m=[r["start"], r["end"]],
                diameter_mm=r["mm"],
            )
            for k, r in plan["ducts"].items()
        ],
    )
    cells = [
        entity["text"]
        for entity in drawing["entities"]
        if entity["kind"] == "text" and entity["insert"][1] == 454
    ]
    fields = [token.strip() for token in text.splitlines()]

    def replay():
        return ceiling_check(
            after, capture, plan["room_numbers"], {"101": cells}, fields
        )

    assert replay()["101"]["members"] == 3
    cells[4] = "120.0"
    with pytest.raises(ValueError, match="Ceiling schedule"):
        replay()
    cells[4] = "150.0"
    fields[fields.index("150.0", fields.index("Overhead exclusions by room"))] = "140.0"
    with pytest.raises(ValueError, match="Ceiling report"):
        replay()
    next(e for e in capture["elements"] if e["mark"] == "Main")["diameter_mm"] = 200
    with pytest.raises(ValueError, match="Ceiling headroom"):
        replay()


@pytest.mark.parametrize(
    "field,value",
    [
        ("depth_m", 0),
        ("depth_m", True),
        ("source", ""),
        ("basis", "guessed"),
        ("soffit_m", 3.25),
        ("soffit_m", 2.2),
        ("soffit_m", float("nan")),
    ],
)
def test_reject_unverified_ceiling(design, field, value):
    limits = dict(soffit_m=3.2, depth_m=0.15, basis="brief", source="test")
    limits[field] = value
    design["ceiling_reserves"] = {"101": limits}
    with pytest.raises(ValueError, match="soffit|ceiling|Ceiling"):
        site.context(net.compile_network(design), survey(), design)


def test_ceiling_zone_cannot_move_fixed_equipment(design):
    design["ceiling_reserves"] = {
        "101": dict(soffit_m=3, depth_m=0.15, basis="brief", source="test")
    }
    with pytest.raises(ValueError, match="Ceiling reserve 101 / Unit"):
        issue.fit(net.size_network(design), survey(), design)


def captured_assembly(plan):
    observed = mock_reopened(plan)
    for tag, row in plan["nodes"].items():
        observed["items"].setdefault(tag, dict(xyz=row["xyz"][:]))
    for row in observed["items"].values():
        row["pinned"] = False
    return observed


def released_assembly(design):
    branch = design["circuits"]["Primary"]["ducts"]["Short"]
    branch.update(start=[5.02, 4.2, 2.65], end=[5.02, 5.8, 2.65])
    before = issue.fit(net.size_network(design), survey(), design)
    prior = (design, before, captured_assembly(before))
    order = dict(
        previous_sha256="a" * 64,
        source="Test changed soffit",
        terminals={},
        preserve_room_balance=True,
        max_drop_m=dict(Unit=0.1),
        ceiling_reserves={
            "101": dict(basis="brief", source="Test", soffit_m=3.2, depth_m=0.3903)
        },
    )
    return prior, order


def test_minimal_drop_moves_all_released_nodes_and_eccentric_faces(design):
    from bsa.plant import routed_levels

    prior, o = released_assembly(design)
    original = copy.deepcopy(prior)
    base, auto = revision.amend(
        design, prior[1], {}, ceiling_reserves=o["ceiling_reserves"]
    )
    proposed, correction = routed_levels.adjust(base, prior, o)
    assert prior == original
    assert base["nodes"]["Unit"]["xyz"][2] == 2.65
    assert correction["Unit"]["drop_m"] == 0.061
    assert correction["Unit"]["after_m"] == pytest.approx(0.0207)
    after = issue.fit(net.size_network(proposed), survey(), proposed)
    after["lowering"] = correction
    for k, n in after["nodes"].items():
        assert n["xyz"][2] == pytest.approx(2.589)
        if "label" in n:
            assert n["label"][2] == pytest.approx(2.589)
    assert after["ducts"]["Short"]["start"] == pytest.approx([5.02, 4.2, 2.589])
    assert after["pressure"] == prior[1]["pressure"]
    live = captured_assembly(after)
    delta = revision.compare(prior, after, live, o, auto)
    assert delta["affected_circuits"] == ["Primary", "Return"]
    assert delta["unchanged_terminals"] == 0
    assert delta["moved_joints"]["Tap"]["after"][2] == pytest.approx(2.589)
    live["items"]["Blue"]["xyz"][2] += 0.002
    with pytest.raises(ValueError, match="native elevation"):
        revision.compare(prior, after, live, o, auto)


@pytest.mark.parametrize(
    "reason",
    [
        "allowance",
        "headroom",
        "pipe",
        "pinned",
        "fixed",
        "explicit",
        "unknown",
        "bad",
        "empty",
        "riser",
    ],
)
def test_lowering_stops_at_anchors_or_insufficient_authority(design, reason):
    from bsa.plant import routed_levels

    prior, o = released_assembly(design)
    if reason == "allowance":
        o["max_drop_m"]["Unit"] = 0.0603
    if reason == "headroom":
        o["ceiling_reserves"]["101"]["depth_m"] = 0.7
        o["max_drop_m"]["Unit"] = 0.5
    if reason == "pipe":
        design["services"] = {"Unit": {}}
    if reason == "pinned":
        prior[2]["items"]["Far"]["pinned"] = True
    if reason == "fixed":
        o["fixed_joints"] = ["Tap"]
    if reason == "explicit":
        o["terminals"] = {"Blue": dict(xyz=[9.1, 4, 2.65])}
    if reason == "unknown":
        o["max_drop_m"] = {"Other": 0.1}
    if reason == "bad":
        o["max_drop_m"]["Unit"] = True
    if reason == "empty":
        o["max_drop_m"] = {}
    if reason == "riser":
        design["nodes"]["Blue"]["xyz"] = [5, 4, 4.5]
    frozen = copy.deepcopy(prior)
    with pytest.raises(ValueError):
        routed_levels.adjust(design, prior, o)
    assert prior == frozen


def test_no_deficit_retains_existing_level(design):
    from bsa.plant import routed_levels

    prior, o = released_assembly(design)
    o["ceiling_reserves"]["101"]["depth_m"] = 0.2
    assert routed_levels.adjust(design, prior, o) == (design, {})


@pytest.mark.parametrize("angle", [0, 0.5, math.pi / 2])
def test_reopened_family_includes_collars_and_protects_design_envelope(angle):
    from bsa.plant import ceiling_reserve

    n = dict(xyz=[1, 2, 2.4], size=[0.5, 0.2, 0.22], angle=angle)

    def vertices(x, y, z):
        c, s = math.cos(angle), math.sin(angle)
        return [
            [1 + a * c - b * s, 2 + a * s + b * c, 2.4 + h]
            for a, b, h in itertools.product((-x, x), (-y, y), (-z, z))
        ]

    points = vertices(0.238, 0.088, 0.098)
    air = dict(
        service_body=dict(solids=2, vertices_m=points + vertices(0.25, 0.08, 0.08))
    )
    duct = dict(axis_m=[[0, 2, 2.4], [0.75, 2, 2.4]], diameter_mm=160)
    record = dict(checked=["Unit", "DA"], minimum_clearance_m=0.020, clearance_m=0.030)
    plan = dict(nodes={"Unit": n})
    info = ceiling_reserve.model_clearance(plan, dict(Unit=air, DA=duct), record, 2.54)
    assert info["gap_m"] == pytest.approx(0.042)
    assert info["governing"] == ["Unit"]
    for bad in [
        None,
        [],
        vertices(0.238, 0.088, 0.112),
        vertices(0.252, 0.088, 0.098),
        vertices(0.13, 0.08, 0.05),
        points + [[0, 0, math.nan]],
    ]:
        body = (
            {"solids": 1, "vertices_m": bad}
            if bad is not None
            else {"unavailable": "curved"}
        )
        with pytest.raises(ValueError, match="family"):
            ceiling_reserve.family_top(n, dict(service_body=body), "Unit")
    with pytest.raises(ValueError, match="service clearance"):
        ceiling_reserve.model_clearance(plan, dict(Unit=air, DA=duct), record, 2.51)


def test_independent_audit_requires_limit_evidence_and_smallest_travel(
    design, monkeypatch
):
    from bsa.plant import routed_levels

    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    from check_routed_change import check_lowering

    prior, order = released_assembly(design)
    changed, _ = revision.amend(
        design, prior[1], {}, ceiling_reserves=order["ceiling_reserves"]
    )
    source, moves = routed_levels.adjust(changed, prior, order)
    after = issue.fit(net.size_network(source), survey(), source)
    frames = []
    for p in [prior[1], after]:
        rows = {k: dict(pinned=False, origin_m=v["xyz"]) for k, v in p["nodes"].items()}
        rows.update(
            {
                k: dict(pinned=False, axis_m=[v["start"], v["end"]])
                for k, v in p["ducts"].items()
            }
        )
        frames.append(rows)
    critical = moves["Unit"]["mark"]
    fields = ["Unit", "101", critical, "-40.3", "20.0", "61.0", "100.0", "20.7"]

    def replay(gap=0.0207):
        return check_lowering(
            design,
            order,
            dict(lowering=moves),
            frames,
            fields,
            {"101": "101"},
            {"101": {critical: gap}},
        )

    assert replay() == dict.fromkeys(design["nodes"], 0.061)
    with pytest.raises(ValueError, match="Minimum"):
        replay(0.0217)
    fields[-1] = "21.7"
    with pytest.raises(ValueError, match="Printed"):
        replay()
    frames[0]["Main"]["pinned"] = True
    with pytest.raises(ValueError, match="Protected"):
        replay()


def test_recover_from_blocked_upsize_without_reducing_reserve(
    design, monkeypatch, tmp_path
):
    from bsa.plant import routed_report
    from pypdf import PdfReader

    data = survey()
    data["elements"].append(
        dict(
            id="Pier",
            floor="Floor",
            category="separator",
            kind="COLUMN",
            guid="C",
            z=0,
            h=3,
            wkt=sh.box(2.9, 4.124, 3.1, 4.21).wkt,
        )
    )
    monkeypatch.setattr(issue.ifc_survey, "survey", lambda *args: data)
    design["circuits"]["Primary"].update(available_pa=31, reserve_pa=12)
    frozen = copy.deepcopy(design)
    plan = issue.build(None, design, design["ifc_sha256"])
    assert frozen == design
    recovery = plan["section_recovery"]
    assert recovery["attempts"][0]["conflict_mm"] == {"Main": 200}
    assert recovery["changes"]["Main"] == dict(before_mm=200, after_mm=160)
    assert "Pier" in recovery["attempts"][0]["reason"]
    assert plan["pressure"]["Primary"]["final"]["required_pa"] <= 19
    assert plan["no_reserve_comparison"]["required_pa"]["Primary"] > 19
    path = tmp_path / "review.pdf"
    plan["design_sha256"] = "a" * 64
    receipt = mock_reopened(plan)
    proof = dict(
        enclosures={"101": {}},
        checked_ports=16,
        terminal_routes=3,
        condensate_routes=0,
        sha256="0" * 64,
    )
    pages = routed_report.publish(path, plan, receipt, proof, {"M-101": {}}, None)
    content = " ".join(p.extract_text() for p in PdfReader(path).pages)
    assert pages >= 2 and "Pier" in content and "Pressure recovery" in content
    assert "18.90" in content and "12.00" in content
    design["circuits"]["Primary"]["ducts"]["Short"]["sizes_mm"] = [125]
    with pytest.raises(ValueError, match="No feasible section layout"):
        issue.build(None, design, design["ifc_sha256"])


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("zero", "terminal flow"),
        ("duty", "Unbalanced"),
        ("reverse", "reversed duct"),
        ("wrong", "misses"),
        ("overlap", "Overlapping equipment"),
        ("pressure", "No remaining bore"),
        ("collar", "No permitted diameter"),
        ("alias", "Repeated mark"),
        ("unknown", "Expected fields"),
        ("angle", "normal"),
        ("missing", "circuit"),
        ("inf", "coordinates"),
        ("nan", "loss coefficient"),
    ],
)
def test_reject_before_revit(design, fault, reason):
    s = design["circuits"]["Primary"]
    if fault == "zero":
        design["nodes"]["Red"]["duty_m3h"] = 0
    if fault == "duty":
        design["nodes"]["Blue"]["duty_m3h"] += 1
    if fault == "reverse":
        s["ducts"]["Main"].update(a="Tap", b="Unit")
    if fault == "wrong":
        s["ducts"]["Main"].update(start=[1.25, 4, 2.65], end=[4.8, 4, 2.65])
    if fault == "overlap":
        design["nodes"]["Red"]["xyz"][1] = 4.1
    if fault == "pressure":
        s["available_pa"] = 11
    if fault == "collar":
        s["ducts"]["Main"]["sizes_mm"] = [400]
    if fault == "alias":
        s["ducts"]["unit"] = s["ducts"].pop("Main")
    if fault == "unknown":
        s["ducts"]["Short"]["q"] = 12
    if fault == "angle":
        design["nodes"]["Tap"]["angle"] = math.pi / 9
    if fault == "missing":
        design["nodes"]["Ghost"] = dict(design["nodes"]["Tap"])
    if fault == "inf":
        design["nodes"]["Blue"]["xyz"][0] = float("inf")
    if fault == "nan":
        s["ducts"]["Main"]["k"] = float("nan")
    with pytest.raises(ValueError, match=reason):
        net.compile_network(design)


def test_named_label_cannot_override_ambiguous_branch(design):
    plan = net.compile_network(design)
    plan["ducts"]["BRed"] = plan["ducts"]["Short"]
    with pytest.raises(ValueError, match="ambiguous"):
        air_tables.terminal_branches(plan)


def test_room_limits_and_exclusions(design):
    plan = net.compile_network(design)
    plan["nodes"]["Blue"]["xyz"][0] = 10.1
    with pytest.raises(ValueError, match="outside"):
        site.context(plan, survey(), design)
    data = survey()
    data["elements"].append(
        dict(
            id="col",
            floor="Floor",
            category="separator",
            kind="COLUMN",
            guid="C",
            z=0,
            h=3,
            wkt=sh.box(2.9, 3.94, 3.1, 4.2).wkt,
        )
    )
    with pytest.raises(ValueError, match="Obstruction Main"):
        site.context(net.compile_network(design), data, design)


def test_second_crossing_independent_readback_key(design):
    data = survey()
    for i in (2, 3):
        data["elements"].append(
            dict(
                id=str(i),
                floor="Floor",
                category="separator",
                kind="WALL",
                guid=str(i),
                z=0,
                h=3.2,
                wkt=sh.box(i, 2, i + 0.2, 6).wkt,
            )
        )
    plan = site.context(net.compile_network(design), data, design)
    assert [v["probe"] for v in plan["levels"][0]["air_openings"]] == [
        "Main@2",
        "Main@3",
    ]


def test_stale_ifc_leaves_hold(tmp_path, monkeypatch, design):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    model, src, out = tmp_path / "in.ifc", tmp_path / "d.json", tmp_path / "result"
    model.write_bytes(b"other")
    src.write_text(json.dumps(design))
    with pytest.raises(ValueError, match="digest"):
        issue.run(model, src, out, revit=None, runner=None, autocad=None)
    assert json.loads((out / "hold.json").read_bytes())["stage"] == "design"
    assert not (out / "routed-issue.json").exists()


@pytest.mark.parametrize(
    "fault", ["ok", "shift", "other_floor", "override", "factor", "short", "missing"]
)
def test_oblique_dimensions_match_reopened_ports(tmp_path, fault):
    import ezdxf

    dwg = ezdxf.new(setup=True, units=4)
    if fault != "missing":
        delta = 30 if fault == "shift" else 0
        line = dwg.modelspace().add_aligned_dim(
            (600 + delta, 800),
            (delta, 0),
            120,
            override={"dimlfac": 2 if fault == "factor" else 1},
        )
        line.render()
        if fault == "override":
            line.dimension.dxf.text = "1000"
    path = tmp_path / "source-export.dxf"
    dwg.saveas(path)
    nodes = {k: dict(floor=int(fault == "other_floor")) for k in ("T", "U")}
    plan = dict(nodes=nodes, ducts={"R": dict(a="U", b="T")})
    run = dict(
        m=0.8 if fault == "short" else 1,
        ports=[dict(xyz=[0, 0, 3]), dict(xyz=[0.6, 0.8, 3])],
    )
    receipt = dict(items={"R": run})
    if fault == "ok":
        proof = routed_sheets.check_dimensions(plan, receipt, 0, path)
        assert proof == {"R": pytest.approx(1000)}
    else:
        with pytest.raises(ValueError, match="dimension"):
            routed_sheets.check_dimensions(plan, receipt, 0, path)


def cell_survey(design):
    design["rooms"] = {
        "101": dict(
            cell="Floor-C001",
            use="Test room",
            basis="Assumed use for branch coordination",
        )
    }
    cell = dict(
        id="Floor-C001",
        wkt=sh.box(0, 0, 10, 8).wkt,
        holes=0,
        doors=["D"],
        windows=[],
        walls=["W"],
        vertical=dict(
            status="bounded",
            height_m=3.2,
            floor=dict(z_m=0, sources=[dict(guid="S")], complete=True),
            soffit=dict(z_m=3.2, sources=[dict(guid="R")], complete=True),
        ),
    )
    wall = dict(
        id="w1",
        guid="W",
        kind="WALL",
        category="separator",
        floor="Floor",
        wkt=sh.box(-0.1, 0, 0, 8).wkt,
        z=0,
        h=3.2,
    )
    return dict(
        elements=[wall],
        rooms={},
        pending=[],
        vertical_review=dict(pending=[]),
        enclosure_review=dict(
            Floor=dict(
                cut_m=1.2,
                cells=[cell],
                pending=[],
                openings=[
                    dict(kind="DOOR", guid="D", adjacent=["Floor-C001", "unbounded"])
                ],
            )
        ),
    )


def test_assumed_cell_never_becomes_source_space(design, monkeypatch):
    data = cell_survey(design)
    original = copy.deepcopy(data)
    monkeypatch.setattr(issue.ifc_survey, "survey", lambda model, sha: data)
    plan = issue.build(None, design, design["ifc_sha256"])
    assert data == original
    assert not plan["room_guids"] and not plan["design_accepted"]
    assert plan["room_cells"]["101"]["cell"] == "Floor-C001"
    assert plan["room_areas_m2"] == {"101": 80}
    assert (
        plan["source_pending"]
        and "wall sections" in routed_sheets.cover(plan)["credit"]
    )
    assert plan["levels"][0]["boundaries"][0]["key"] == "101"


def ceiling_cell(design):
    data = cell_survey(design)
    data["vertical_review"].update(ceiling_surfaces=[dict(guid="A", z_m=3.1)])
    row = data["enclosure_review"]["Floor"]["cells"][0]["vertical"]
    row.update(
        status="limited",
        reasons=[],
        below_ceiling_m=3.1,
        overhead_bodies=[dict(low_m=3.12)],
        ceiling_limit=dict(
            complete=True, z_m=3.1, uncovered_m2=0, sources=[dict(guid="A")]
        ),
    )
    return data


def test_inferred_reserve_survives_change_and_cannot_be_relaxed(design, monkeypatch):
    from bsa.split_system import ifc_cells

    data = ceiling_cell(design)
    assert ifc_cells.screen(data) == 1
    c = data["enclosure_review"]["Floor"]["cells"][0]["coordination"]
    assert c["ceiling_reserve"]["depth_m"] == pytest.approx(0.1)
    monkeypatch.setattr(issue.ifc_survey, "survey", lambda *args: data)
    before = issue.build(None, design, design["ifc_sha256"])
    row = before["ceiling_reserves"]["101"]
    assert "ceiling_reserves" not in design
    assert row["basis"] == "survey" and row["underside_m"] == 3.1
    assert row["mark"] == "AT Floor 1 CZ-101" and row["clearance_m"] == pytest.approx(
        0.25
    )
    new = dict(c["ceiling_reserve"], basis="brief", source="Change", depth_m=0.25)
    order = dict(
        previous_sha256="a" * 64,
        source="Lower",
        terminals={},
        ceiling_reserves={"101": new},
    )
    changed, auto = revision.amend(
        design, before, {}, ceiling_reserves=order["ceiling_reserves"]
    )
    after = issue.build(None, changed, design["ifc_sha256"])
    comparison = revision.compare(
        (design, before, mock_reopened(before)),
        after,
        mock_reopened(after),
        order,
        auto,
    )
    assert comparison["ceiling_changes"]["101"]["before"] == row
    assert after["ceiling_reserves"]["101"]["clearance_m"] == pytest.approx(0.1)
    for offset, depth in [(0, 0.05), (-0.05, 0.15), (0, 0.39)]:
        updated = dict(
            design,
            ceiling_reserves={"101": dict(new, soffit_m=3.2 + offset, depth_m=depth)},
        )
        with pytest.raises(ValueError, match="[Cc]eiling"):
            issue.build(None, updated, design["ifc_sha256"])


@pytest.mark.parametrize(
    "fault", ["id", "height", "status", "cover", "below", "overlap"]
)
def test_refuse_unproven_ceiling_limit(design, fault):
    data = ceiling_cell(design)
    v = data["enclosure_review"]["Floor"]["cells"][0]["vertical"]
    if fault == "id":
        data["vertical_review"]["ceiling_surfaces"] = []
    if fault == "height":
        data["vertical_review"]["ceiling_surfaces"][0]["z_m"] -= 0.002
    if fault == "status":
        v["status"] = "bounded"
    if fault == "cover":
        v["ceiling_limit"]["uncovered_m2"] = 0.1
    if fault == "below":
        v["below_ceiling_m"] += 0.1
    if fault == "overlap":
        v["overhead_bodies"][0]["low_m"] = 2.99
    with pytest.raises(ValueError, match="ceiling surface"):
        site.context(net.compile_network(design), data, design)


@pytest.mark.parametrize(
    "fault",
    [
        "door",
        "height",
        "basis",
        "identity",
        "geometry",
        "void",
        "storey",
        "ambiguous",
        "links",
    ],
)
def test_unverified_cell_withholds_model(design, fault):
    data = cell_survey(design)
    cell = data["enclosure_review"]["Floor"]["cells"][0]
    if fault == "door":
        cell["doors"] = []
    if fault == "height":
        cell["vertical"]["soffit"]["complete"] = False
    if fault == "basis":
        design["rooms"]["101"]["basis"] = " "
    if fault == "identity":
        data["rooms"] = {"real": {}}
    if fault == "geometry":
        cell["vertical"]["floor"]["z_m"] = 0.7
    if fault == "void":
        data["void_review"] = {"pending": dict(status="hold", host="W")}
    if fault == "storey":
        for node in design["nodes"].values():
            node["xyz"][2] += 4
    if fault == "ambiguous":
        data["enclosure_review"]["Floor"]["cells"].append(cell)
    if fault == "links":
        data["enclosure_review"]["Floor"]["openings"] = []
    with pytest.raises(ValueError):
        site.context(net.compile_network(design), data, design)


def misplaced_body(data, z=4):
    record = dict(
        status="hold",
        host="W",
        floor="Floor",
        representation="Body",
        z=z,
        h=2,
        wkt=sh.box(-0.1, 2, 0, 3).wkt,
        host_review=dict(
            declared_range_m=[0, 3.2],
            body_range_m=[z, z + 2],
            gap_m=max(z - 3.2, -z - 2, 0),
            section_contacts=[],
        ),
    )
    data["void_review"] = {"opening": record}
    return record


@pytest.mark.parametrize("z,gap", [(4, 0.8), (-2.1, 0.1)])
def test_clear_only_the_separated_cell_and_record_both_gaps(design, z, gap):
    from bsa.split_system import ifc_cells

    data = cell_survey(design)
    misplaced_body(data, z)
    assert ifc_cells.screen(data) == 1
    cell = data["enclosure_review"]["Floor"]["cells"][0]
    assert cell["coordination"]["status"] == "needs_use"
    original = copy.deepcopy(data)
    plan = net.compile_network(design)
    site.context(plan, data, design)
    assert original == data and plan["room_guids"] == {}
    proof = plan["room_cells"]["101"]["separated_openings"]
    assert proof == cell["coordination"]["separated_openings"]
    assert proof["opening"] == dict(
        wall="W", wall_gap_m=pytest.approx(gap), room_gap_m=pytest.approx(gap)
    )


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "reference",
        "incomplete",
        "stale",
        "offset",
        "host",
        "limit",
        "gap",
        "room",
    ],
)
def test_stale_or_insufficient_height_evidence_keeps_review(design, fault):
    from bsa.split_system import ifc_cells

    data = cell_survey(design)
    v = misplaced_body(data)
    if fault == "missing":
        del v["host_review"]
    if fault == "reference":
        v["representation"] = "Reference"
    if fault == "incomplete":
        del v["host_review"]["gap_m"]
    if fault == "stale":
        data["elements"][0]["h"] = 5
    if fault == "offset":
        v["z"] += 0.1
    if fault == "host":
        v["floor"] = "Other"
    if fault == "limit":
        misplaced_body(data, 3.201)
    if fault == "gap":
        v["host_review"]["gap_m"] = 0.15
    if fault == "room":
        limits = data["enclosure_review"]["Floor"]["cells"][0]["vertical"]
        limits["soffit"]["z_m"] = limits["height_m"] = 4.2
    assert ifc_cells.screen(data) == 0
    with pytest.raises(ValueError, match="Confirm wall opening"):
        site.context(net.compile_network(design), data, design)


@pytest.mark.parametrize("case", ["inside", "frontage", "remote", "uncertain"])
def test_secondary_contact_checks_only_proven_frontages(design, case):
    from bsa.split_system import ifc_cells

    data = cell_survey(design)
    v = misplaced_body(data, 0.4)
    v.update(host="Other", floor="Other")
    section = data["enclosure_review"]["Floor"]
    if case == "inside":
        v["wkt"] = sh.box(1, 2, 2, 3).wkt
    else:
        v["host_review"]["section_contacts"] = [dict(wall="W")]
        y = 2 if case == "frontage" else 9
        v["wkt"] = sh.box(-0.08, y, -0.03, y + 1).wkt
        if case != "uncertain":
            section["walls"] = [dict(guid="W", wkt=sh.box(-0.1, 0, 0, 11).wkt)]
    assert ifc_cells.screen(data) == int(case == "remote")
    if case != "remote":
        with pytest.raises(ValueError, match="Check misplaced opening"):
            site.context(net.compile_network(design), data, design)


@pytest.mark.parametrize("x,tag", [(1, "Unit"), (3, "Main")])
def test_reserve_body_on_actual_level_even_for_named_rooms(design, x, tag):
    data = survey()
    v = misplaced_body(data, 2.5)
    v.update(floor="Other", wkt=sh.box(x - 0.1, 3.9, x + 0.1, 4.1).wkt)
    with pytest.raises(
        ValueError, match="Obstruction " + tag + " / unresolved opening"
    ):
        site.context(net.compile_network(design), data, design)


def test_oblique_dimension_follows_endpoints_on_either_flow_direction():
    from bsa.plant import bank_annotation
    from bsa.plant.bank_sheet import Page

    endpoints = [(320, 300), (360, 330)]
    for pair in (endpoints, endpoints[::-1]):
        page = Page(
            routed_sheets.cover(dict(ifc_sha256="a" * 64)), "M-101", "Test", 20, (0, 0)
        )
        ink = bank_annotation.dimensions(
            page, [pair], (30, 200, 600, 500), oblique=True
        )
        (dim,) = [e for e in page.doc["entities"] if e["kind"] == "dimension"]
        assert math.dist(dim["p1"], dim["p2"]) == pytest.approx(1000)
        assert dim["p1"] < dim["p2"]
        mid = sh.Point(
            340 - 0.6 * dim["distance"] / 20, 315 + 0.8 * dim["distance"] / 20
        )
        assert all(p.covers(mid) for p in ink)
