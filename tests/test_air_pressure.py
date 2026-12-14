"""Independent hand checks on a four-port project example. No product ratings."""

from copy import deepcopy
import math

import pytest

from bsa.plant import air_pressure, air_tables, wenta


@pytest.fixture
def rig():
    # Identical legs each carry 0.01 m3/s. A large bore gives laminar flow.
    rows = {}
    items = []
    ports = {}
    targets = {}
    routes = {}
    for i, (name, service) in enumerate(
        zip("SEIX", ("supply", "extract", "intake", "discharge"))
    ):
        rows[name] = dict(mark=name, equipment="Fan", service=service, flow_lps=10)
        duct = "D" + name
        keys = [("Fan", i), (duct, 1), (name, 1)]
        routes[name] = keys
        for key in keys:
            ports[key] = dict(shape="Round", diameter_mm=500, flow_m3h=36)
            targets[key] = 10
        items.append(
            dict(mark=duct, id=i, unique_id=duct, length_m=5, role="DuctCurves")
        )
    cfg = dict(
        equipment={"Fan": "A"},
        basis="Test",
        rho=1.2,
        roughness_mm=0.1,
        kinematic_viscosity=1.6e-5,
        fan_eff=0.5,
        max_pa_m=2,
        velocity_ms=dict(main=3, runout=2, weather=4),
        unit_pa=[80, 60],
        fan_reserve_pa=20,
        terminal_pa=10,
        k=dict(feed=2, weather=3, bend=0.5, transition=0.2, main=0.4, terminal=1),
        families={"Elbow": "bend", "Tee": "tee"},
        units=[
            dict(
                id="A",
                basis="assumption",
                source="Test input",
                limits_m3h=120,
                fan_curves=dict(
                    basis="design_path_pa",
                    source="Test",
                    S=[[0, 225], [0.1, 125]],
                    E=[[0, 200], [0.1, 100]],
                ),
            )
        ],
    )
    plan = dict(ports=ports, targets=targets, routes=routes)
    return dict(elements=items), plan, rows, cfg


def test_pressure_geometry_speed_reserve_and_power(rig):
    live = air_pressure.evaluate(*rig, observed=True)
    assert live["supported"]
    fan = live["equipment"]["Fan"]
    v = 0.01 / (math.pi * 0.5**2 / 4)
    dynamic = 0.6 * v * v
    friction = 64 / (v * 0.5 / 1.6e-5) * dynamic * 5 / 0.5
    for key, intercept, internal in [("S", 225, 80), ("E", 200, 60)]:
        side = fan["sides"][key]
        required = internal + 20 + 10 + 6 * dynamic + 2 * friction
        assert side["loaded_pa"] == pytest.approx(required)
        assert side["fan_w"] == pytest.approx(0.01 * required / 0.5)
        op = fan["selection"]["choices"][0]["checks"][key]
        ratio = op["speed_ratio"]
        assert 0 < ratio <= 1
        assert intercept * ratio**2 - 10 * ratio == pytest.approx(required)
        assert op["margin_pa"] == pytest.approx(intercept - 10 - required)
    assert not side["damper_verified"]


def test_speed_bounds_and_preference():
    a, b, c = [[0, 10], [1, 0]], [[0, 100], [0.2, 90]], [[0, 100], [1, 50]]
    assert wenta.pick_fan([a, b, c], 0.5, 70) == 2
    assert wenta.pick_fan([c, a, b], 0.5, 75) == 0
    assert wenta.pick_fan([c], 0.5, 76) is None
    for flow, head in [(1.1, 10), (0.8, 70), (0.8, 1)]:
        assert air_pressure.speed_ratio(c, flow, head) is None
    with pytest.raises(ValueError, match="increasing"):
        air_pressure.speed_ratio([[0, 1], [1, 20]], 0.5, 5)
    with pytest.raises(ValueError, match="fan flow"):
        air_pressure.speed_ratio(c, 0, 5)


def test_straight_run_allows_empty_mapping_but_rejects_unknown_classes(rig):
    cfg = rig[-1]
    cfg["families"] = {}
    planned = air_pressure.evaluate(*rig, observed=False)
    observed = air_pressure.evaluate(*rig, observed=True)
    air_pressure.compare(planned, observed)
    observed["equipment"]["Fan"]["sides"]["E"]["weather"]["mark"] = "I"
    with pytest.raises(ValueError, match="pressure replay"):
        air_pressure.compare(planned, observed)
    cfg["families"]["coil"] = "other"
    with pytest.raises(ValueError, match="Classify"):
        air_pressure.validate(cfg)


def test_no_single_side_promotion_or_extrapolation(rig):
    cfg = rig[-1]
    b = deepcopy(cfg["units"][0])
    b["id"] = "B"
    cfg["units"].append(b)
    cfg["units"][0]["fan_curves"]["E"] = [[0, 60], [0.1, 45]]
    run = air_pressure.evaluate(*rig, observed=False)
    selection = run["equipment"]["Fan"]["selection"]
    assert not run["supported"]
    assert selection["first_curve_with_headroom"] == {"S": "A", "E": "B"}
    assert selection["alternative"] == "B"
    b["limits_m3h"] = 30
    run = air_pressure.evaluate(*rig, observed=False)
    assert run["equipment"]["Fan"]["selection"]["alternative"] is None


def test_crosscheck_and_hold(rig):
    before = air_pressure.evaluate(*rig, observed=False)
    live = air_pressure.evaluate(*rig, observed=True)
    air_pressure.compare(before, live)
    rig[0]["elements"][0]["length_m"] = 5000
    with pytest.raises(ValueError, match="pressure replay"):
        air_pressure.compare(before, air_pressure.evaluate(*rig, observed=True))
    rig[-1]["velocity_ms"]["weather"] = 0.01
    assert not air_pressure.evaluate(*rig, observed=True)["supported"]


@pytest.mark.parametrize(
    "fault",
    [
        "zero",
        "equipment",
        "shape",
        "service",
        "velocity",
        "basis",
        "efficiency",
        "curve",
        "unknown",
    ],
)
def test_missing_or_invalid_evidence(rig, fault):
    cap, plan, rows, cfg = rig
    if fault == "zero":
        plan["ports"]["DS", 1]["flow_m3h"] = 0
    if fault == "equipment":
        cfg["equipment"]["Fan"] = "Unknown"
    if fault == "shape":
        plan["ports"]["DS", 1]["shape"] = "Oval"
    if fault == "service":
        rows["E"]["service"] = "return"
    if fault == "velocity":
        cfg["velocity_ms"]["runout"] = -4
    if fault == "basis":
        cfg["basis"] = ""
    if fault == "efficiency":
        cfg["fan_eff"] = 1.2
    if fault == "curve":
        cfg["units"][0]["fan_curves"]["S"] = [[0, 60], [0, 60]]
    if fault == "unknown":
        cap["elements"][1]["role"] = "DuctAccessory"
    with pytest.raises(ValueError):
        air_pressure.evaluate(*rig, observed=True)


def test_only_two_bound_pressure_fields(rig):
    unit = air_pressure.evaluate(*rig, observed=True)["equipment"]["Fan"]
    fields = "loaded supply 90.0 Pa and loaded extract 70.0 Pa"
    assert (
        air_tables.pressure_text(fields, unit)
        == "loaded supply 110.0 Pa and loaded extract 90.0 Pa"
    )
    for text in ("Measured " + fields, fields + " " + fields, "loaded supply 85.0 Pa"):
        with pytest.raises(ValueError):
            air_tables.pressure_text(text, unit)


def test_generated_register_and_report(rig, tmp_path):
    from bsa.plant import air_register, air_report
    from bsa.drawing_document import validate

    data = dict(
        before=air_pressure.evaluate(*rig, observed=True),
        after=air_pressure.evaluate(*rig, observed=True),
        model_sha256="a" * 64,
        design_sha256="b" * 64,
        capture_sha256="c" * 64,
    )
    (sheet,) = air_register.drawings(data)
    validate(sheet)
    assert sheet["sheet"]["number"] == "M-610"
    notes = [e["text"] for e in sheet["entities"] if e["kind"] == "text"]
    # The straight-duct and local losses contribute 0.01059 Pa in this rig.
    assert "110.01" in notes and "90.01" in notes and notes.count("INDEX") == 2
    assert (
        air_report.publish(
            tmp_path / "report.pdf",
            data,
            dict(after=dict(warnings=0), other_findings=0),
        )
        == 1
    )
