"""A room-level installation hold may lead to a whole-floor shared design."""

from copy import deepcopy
import json

import pytest

from bsa.plant import bank_requirements, system_choice as pick
from bsa.split_system import ifc_survey


def facade():
    return dict(code="no_direct_split_axis", guid="guid-a", key="Z002")


@pytest.mark.parametrize(
    "reasons,ok",
    [
        ([], False),
        (["service_sheet_capacity"], False),
        (["no_direct_split_axis"], True),
        (["service_sheet_capacity", "no_direct_split_axis"], True),
        (["space_area", "no_direct_split_axis"], False),
        (["geometry_pending", "no_direct_split_axis"], False),
        (["room_use", "no_direct_split_axis"], False),
        (["paired_capacity", "no_direct_split_axis"], False),
    ],
)
def test_only_installation_holds_lead_to_automatic_substitution(reasons, ok):
    assert pick.allowed(dict(issues=[dict(code=k) for k in reasons])) is ok


def inputs():
    return dict(
        shared_alternative=dict(
            source="Permitted in test", basis="assumption", shared_air={"units": [1]}
        ),
        split=dict(window_dba=52),
        room_program=dict(uses=["a", "b"]),
        simulation=dict(operating_hours=[1, 2, 3], awake_hours=[2], heat_c=20),
    )


def test_alternative_cannot_rewrite_the_programme_or_schedule(monkeypatch):
    config = inputs()
    validated = []
    monkeypatch.setattr(bank_requirements, "validate", lambda b: validated.append(b))
    resolved = pick.project(config)
    assert "split" not in resolved and resolved["shared_air"] == dict(units=[1])
    assert validated == [resolved]
    resolved["simulation"]["awake_hours"].append(3)
    resolved["room_program"]["uses"].clear()
    assert config == inputs()
    for field, value in (
        ("room_program", {}),
        ("simulation", {}),
        ("source", " "),
        ("basis", "unknown"),
    ):
        invalid = inputs()
        invalid["shared_alternative"][field] = value
        with pytest.raises(ValueError, match="sourced"):
            pick.project(invalid)


def system():
    prog = dict(
        people=4,
        use="Living",
        outdoor_lps=27,
        sensible_w=280,
        latent_w=180,
        components_lps={"people": 20, "area": 7},
    )
    prior = dict(
        sensible_w=1300,
        latent_w=600,
        heating_w=1700,
        cooling_w=1900,
        program=dict(
            prog, outdoor_sensible_w=300, outdoor_latent_w=400, outdoor_heating_w=850
        ),
    )
    duty = dict(
        sensible_w=1000, latent_w=200, heating_w=850, cooling_w=1200, program=prog
    )
    src = dict(
        id="room",
        status="selected",
        use="Living",
        floor="F",
        number="101",
        section_m2=24,
    )
    scope = dict(
        rooms={"guid-a": src},
        building_guid="B",
        storey="F",
        ifc_sha256="a",
        brief_sha256="b",
    )
    report = dict(deepcopy(scope), issues=[facade()])
    report["rooms"]["guid-a"].update(candidate_axes=0, key="Z002", duty=deepcopy(prior))
    model = dict(ifc_scope=scope, ifc_rooms={"room": dict(guid="guid-a", number="101")})
    unit = dict(
        rooms={"Z002": dict(id="room", duty=duty, flow_lps=120)},
        tag="Supply",
        network=dict(air_balance=dict(delivered_lps={"Z002": 32})),
    )
    return model, report, unit


def test_match_original_space_before_sizing():
    m, r, u = system()
    r["rooms"]["guid-a"]["floor"] = "Other"
    with pytest.raises(ValueError, match="Room inputs"):
        pick.bind(m["ifc_scope"], r, inputs())
    m, r, u = system()
    r["rooms"]["guid-a"]["candidate_axes"] = 5
    with pytest.raises(ValueError, match="installation evidence"):
        pick.bind(m["ifc_scope"], r, inputs())


def test_full_readback_enum_and_report():
    m, r, u = system()
    pick.bind(m["ifc_scope"], r, inputs())
    pick.check(m, [u])
    assert pick.summary(m)["system_choice"]["no_direct_axis"] == 1
    labels = []

    def text(*args):
        pass

    pick.pages(
        m, dict(banks=[u]), text, text, lambda y, cols, row, *a: labels.append(row), []
    )
    assert labels[1] == [
        "101",
        "Z002",
        "0",
        "4",
        "27.00",
        "32.00",
        "1900.0",
        "700.0",
        "1200.0",
        "AHSupply",
    ]
    u["network"] = {}
    pick.check(m, [u])
    with pytest.raises(ValueError, match="Incomplete"):
        pick.check(m, [])
    with pytest.raises(ValueError, match="Duplicate"):
        pick.check(m, [u, u])


@pytest.mark.parametrize(
    "test",
    [
        "ventilation",
        "delivery",
        "occupancy",
        "heat",
        "double",
        "cooling",
        "latent",
        "removed",
    ],
)
def test_sizing_refuses_a_missing_or_doubled_load(test):
    m, r, u = system()
    pick.bind(m["ifc_scope"], r, inputs())
    duty = u["rooms"]["Z002"]["duty"]
    if test == "ventilation":
        duty["program"]["outdoor_lps"] = 24
    if test == "delivery":
        u["network"]["air_balance"]["delivered_lps"]["Z002"] = 26
    if test == "occupancy":
        duty["program"]["people"] = 3
    if test == "heat":
        duty["heating_w"] = 830
    if test == "double":
        duty["sensible_w"] = 1300
    if test == "cooling":
        duty["cooling_w"] = 1099
    if test == "latent":
        duty["latent_w"] = 220
    if test == "removed":
        u["rooms"].clear()
    with pytest.raises(ValueError):
        pick.check(m, [u])


def test_unchanged_input_and_explicit_permission_before_switch(tmp_path, monkeypatch):
    from bsa.plant.issue import digest

    model = tmp_path / "source.ifc"
    brief = tmp_path / "brief.json"
    model.write_text("IFC test")
    brief.write_text("{}")
    out = tmp_path / "out"
    data = dict(ifc_sha256=digest(model), brief_sha256=digest(brief), pending=[])
    report = dict(issues=[facade()])
    monkeypatch.setattr(ifc_survey, "inspect", lambda *a: (out, data, None, report))
    monkeypatch.setattr(ifc_survey, "store", lambda *a: dict(status="review"))

    def route():
        return ifc_survey.dispatch(
            "issue", model, brief, out, None, shared=lambda: "shared"
        )

    assert route()["issue"] is None
    brief.write_text(json.dumps(inputs()))
    with pytest.raises(ValueError, match="changed"):
        route()
    data["brief_sha256"] = digest(brief)
    assert route() == "shared"
    report["issues"].append(dict(code="space_area"))
    assert route()["issue"] is None
