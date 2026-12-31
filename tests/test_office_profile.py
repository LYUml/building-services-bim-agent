"""Generate the annual and distribution data without authored room IDs or routes."""

import asyncio
from types import SimpleNamespace

import pytest

from bsa import building_design_workflow as building, work_area, workspace
from bsa.building_design_workflow import profile
from bsa.mep_design import office
from bsa.model_adapters import ADAPTERS, Host
from bsa.readback.codec import dump_json, load_json
from bsa.readback.model import ArchitecturalPart, Model, Space
from bsa.service_routes import paths
from bsa.services_model.discovery import _orientation
from bsa.system_design import thermal_input

OFFICE = workspace.ROOT / "examples/routing-site/office.ifc"


@pytest.fixture
def home(monkeypatch):
    pytest.importorskip("ifcopenshell")
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def write_floor(path, widths=(3.6, 5.2, 4.6, 4.0), z=.4, depth=5.35, height=3.15, obstacles=True):
    def rect(x, y, w, d, floor=z):
        return (((x, y, floor), (x + w, y, floor), (x + w, y + d, floor), (x, y + d, floor)),)

    x = -4
    rooms = []
    for i, w in enumerate(widths, 1):
        rooms.append(Space(uid=f"area-{i}", number=f"OFF-{i}", loops_m=rect(x, 3, w, depth), height_m=height))
        x += w
    items = ()
    if obstacles:
        items = (ArchitecturalPart(uid="OB1", source_uid="SRC1", kind="obstacle",
                                   loops_m=rect(.8, 4.8, .5, 2.3, z + 2.1), height_m=.8),
                 ArchitecturalPart(uid="COL2", source_uid="SRC2", kind="column",
                                   loops_m=rect(7.1, 3.25, .4, .5), height_m=height))
    value = Model(frame="research-office", elements=(), spaces=tuple(rooms), architecture=items)
    ADAPTERS["ifc"].write(value, path, host=Host())


def test_measured_four_room_model_with_nonzero_origin_and_custom_ids(home):
    model = home / "model.ifc"
    write_floor(model)
    out = home / "inputs-review"
    request = dict(profile="office", prepare_only=True)
    result = building.run(model, out, **request)
    assert result == building.verify(model, out, **request)
    assert result["room_count"] == 4
    assert result["selected_id"] is None and not result["design_accepted"]
    data = load_json(out / "inputs/profile.json")
    assert data["schema"] == "bsa.building-profile/3"
    assert data["coordination"]["method"] == "strict_dominance"
    limits = result["limits"]
    assert limits["service_variants"] == dict(air=162, water=1452, power=726)
    assert limits["distinct_annual_jobs_max"] == 162 and limits["pooled"] == 162 * 1452 * 726
    assert limits["issued_models_max"] == 35 and limits["issued_water_trees_max"] == 105
    for name in ("water", "power"):
        for row in result["routing"][name]:
            info = row["shortlist"]
            assert info["requested"]["layouts_per_source_count"] is None
            assert info["after_assignment_limit"] == info["admitted"] == row["layouts"] == 121
            assert info["valid_before_shortlists"] > info["admitted"]
    supply = result["routing"]["air"][0]["shortlist"]
    assert supply["requested"]["layouts_per_source_count"] == 3
    assert supply["after_assignment_limit"] == 121 and supply["admitted"] == 9
    observed, estimates = data["observed"], data["assumptions"]
    assert observed["frame"] == "research-office" and observed["measurements"]["complete_space_coverage"]
    assert observed["spaces"][0]["origin_m"] == pytest.approx([-4, 3, .4])
    assert observed["spaces"][1]["size_m"] == pytest.approx([5.2, 5.35, 3.15])
    assert sum(estimates["air_l_s"].values()) == pytest.approx(.5 * 17.4 * 5.35)
    for room, values in estimates["power"].items():
        raw = sum(v for k, v in values.items() if k.endswith("_w"))
        assert 0 <= values["electrical_kw"] * 1000 - raw < 100
    assert result["routing"]["air"][0]["z_m"] == pytest.approx(3.22)
    assert all(v["layouts"] > 0 for rows in result["routing"].values() for v in rows)
    site = load_json(out / "air-1-site.json")
    assert {k["id"] for k in site["obstacles"]} == {"OB1", "COL2"}
    annual = load_json(out / "inputs/annual.json")
    op = load_json(out / "inputs/air.json")["distribution"]["operation"]
    thermal_input.office(annual, site, op)
    assert {r["guid"] for r in annual["binding"]["spaces"]} == {
        value["guid"] for value in observed["identities"].values()}
    assert not any(r["guid"].startswith("area-") for r in annual["binding"]["spaces"])
    routes = load_json(out / "air-1-routes.json")
    assert not routes["exhaustive_on_grid"] and len(routes["layouts"]) <= 9
    assert {uid for row in routes["allocations"] for uid in row["retained"]} == routes["layouts"].keys()
    assert any(row["before_source_count_limit"] > len(row["retained"]) for row in routes["allocations"])
    (out / "inputs/brief.json").write_text("{}")
    with pytest.raises(ValueError, match="inventory"):
        building.verify(model, out, **request)


def test_mcp_preparation_does_not_need_executable_paths(home):
    pytest.importorskip("mcp")
    from bsa.mcp_server import create_server

    model = home / "area.ifc"
    write_floor(model, (4.25,), obstacles=False)

    async def check():
        server = create_server()
        params = dict(model="area.ifc", profile="office", prepare_only=True)
        _, run = await server.call_tool("bsa_optimize_building", dict(params, out="desk"))
        _, verified = await server.call_tool("bsa_verify_building_optimization", dict(params, run_dir="desk"))
        assert run["routing"] == verified["routing"]
        assert run["room_count"] == 1
        assert run["routing"]["air"][0]["source_counts"] == [1]
        assert run["limits"] == verified["limits"]
        assert run["limits"]["distinct_annual_jobs_max"] <= 54

    asyncio.run(check())


@pytest.mark.parametrize("version", [1, 2])
def test_saved_office_scope_and_sampling_are_preserved(home, version):
    model = home / "room.ifc"
    write_floor(model, (3.7,), obstacles=False)
    specs, info, _, _ = profile.compile_inputs(model, "office", first_sampling=version == 1,
                                                first_shortlist=version == 2)
    assert info["schema"] == f"bsa.building-profile/{version}"
    assert "coordination" not in specs["brief"]
    for name in ("water", "power"):
        assert specs["brief"][name]["routing"]["layouts_per_source_count"] == 2
    expected = home / "historical" / "inputs"
    expected.mkdir(parents=True)
    for k, v in dict(specs, profile=info).items():
        dump_json(expected / f"{k}.json", v)
    _, old, _, _ = profile.prepare(model, "office", expected.parent, True)
    assert old == info
    fresh, _, _, _ = profile.compile_inputs(model, "office")
    assert fresh["air"] == specs["air"] and fresh["annual"] == specs["annual"]
    assert "layouts_per_source_count" not in fresh["brief"]["power"]["routing"]


@pytest.mark.parametrize("rooms", [5, 6])
def test_office_utility_shortlists_are_bounded_for_larger_floors(rooms):
    brief = load_json(profile.DEMO / "office-services.json")
    office.coordinate_utilities(brief, rooms)
    for name in ("water", "power"):
        settings = brief[name]["routing"]
        assert settings["layouts_per_source_count"] == 81
        paths.check(settings)


def test_profile_boundary_and_missing_weather(home):
    source = home / "seven.ifc"
    write_floor(source, (3,) * 7, obstacles=False)
    with pytest.raises(ValueError, match="six"):
        building.run(source, home / "denied", profile="office", prepare_only=True)
    with pytest.raises(ValueError, match="either"):
        building.run(OFFICE, home / "denied", profile="office", air=source, prepare_only=True)
    with pytest.raises(ValueError, match="building profile"):
        building.run(OFFICE, home / "denied", profile="unexpected", prepare_only=True)
    bad = home / "unknown.epw"
    bad.write_text("missing")
    with pytest.raises(ValueError, match="EPW"):
        building.run(OFFICE, home / "denied", profile="office", prepare_only=True, epw=bad)
    assert not (home / "denied").exists()


def test_y_axis_clockwise_from_north_and_map_precedence():
    ctx = SimpleNamespace(TrueNorth=None)
    assert _orientation(ctx)["north_axis_deg"] == 0
    ctx.TrueNorth = SimpleNamespace(DirectionRatios=(1, 0))
    assert _orientation(ctx)["north_axis_deg"] == 270
    ctx.HasCoordinateOperation = [SimpleNamespace(
        is_a=lambda: "IfcMapConversion", XAxisAbscissa=0, XAxisOrdinate=-1)]
    assert _orientation(ctx)["north_axis_deg"] == 90
    ctx.HasCoordinateOperation[0].XAxisAbscissa = None
    with pytest.raises(ValueError, match="components"):
        _orientation(ctx)


@pytest.mark.parametrize("value", [0, -4, True, 10001, None])
def test_limits_on_route_shortlists(value):
    config = load_json(profile.DEMO / "office-annual-distribution.json")["routing"]
    with pytest.raises(ValueError, match="cap per source"):
        paths.check(dict(config, layouts_per_source_count=value))
    with pytest.raises(ValueError, match="shortlist"):
        paths.check(dict(config, layouts_per_source_count=1, mode="all",
                         layouts_per_assignment=None, paths_per_exit=None))
