"""Check the measured shell independently of the absolute drawing datum."""

import os
from types import SimpleNamespace

import pytest
from bsa.model_adapters import read_model
from bsa.moosas_case import inputs, job
from bsa.moosas_case.native import envelope
from bsa.readback.codec import dump_json, load_json

from bsa import moosas_study, work_area, workspace

DEMO = workspace.ROOT / "examples/model-readback"


@pytest.fixture
def room():
    model = read_model("exchange", DEMO / "glazed-office.json", frame="office-local")
    g = inputs.bind(model, load_json(DEMO / "moosas-glazing.json"), external=False)
    geometry = job._thermal_geometry(dict(g, idf_zone_origin_z_m=-3, floor_m=3))
    rule = SimpleNamespace(Coordinate_System="Relative", Vertex_Entry_Direction="Counterclockwise")
    zone = SimpleNamespace(
        Name="Space-1",
        Direction_of_Relative_North=0,
        X_Origin=0,
        Y_Origin=0,
        Z_Origin=0,
        Multiplier=1,
        Floor_Area=48,
        Volume=144,
        Ceiling_Height=4,
    )
    surfaces = []
    for name, (kind, points) in geometry["idf_faces"].items():
        floor = kind == "floor"
        surfaces.append(
            SimpleNamespace(
                Name=name,
                Surface_Type=kind.title(),
                Zone_Name=zone.Name,
                Outside_Boundary_Condition="Ground" if floor else "Outdoors",
                Sun_Exposure="NoSun" if floor else "SunExposed",
                Wind_Exposure="NoWind" if floor else "WindExposed",
                coords=points[1:] + points[:1],
            )
        )
    idf = SimpleNamespace(
        idfobjects={"ZONE": [zone], "GLOBALGEOMETRYRULES": [rule], "BUILDINGSURFACE:DETAILED": surfaces}
    )
    return idf, geometry, zone, surfaces


def test_bind_relative_zone_preserves_native_vertices(room):
    idf, geometry, zone, surfaces = room
    coordinates = [list(s.coords) for s in surfaces]
    result = envelope.bind(idf, geometry)
    assert result == dict(
        ground_contact_datum_m=3, zone_origin_z_m=-3, ceiling_height_m=3, upstream_ceiling_height_m=4
    )
    assert zone.Z_Origin == -3 and zone.Ceiling_Height == 3
    envelope.check(idf, geometry)
    assert [s.coords for s in surfaces] == coordinates
    assert {z for s in surfaces for x, y, z in s.coords} == {3, 6}


@pytest.mark.parametrize(
    "fault",
    [
        "world",
        "origin",
        "ceiling",
        "displaced",
        "ground",
        "wind",
        "flipped",
        "swap",
        "removed",
        "duplicate",
        "direction",
    ],
)
def test_reject_inconsistent_receiving_shell(room, fault):
    idf, g, zone, surfaces = room
    envelope.bind(idf, g)
    if fault == "world":
        idf.idfobjects["GLOBALGEOMETRYRULES"][0].Coordinate_System = "World"
    if fault == "direction":
        idf.idfobjects["GLOBALGEOMETRYRULES"][0].Vertex_Entry_Direction = "Clockwise"
    if fault == "origin":
        zone.Z_Origin = 0
    if fault == "ceiling":
        zone.Ceiling_Height = 4
    if fault == "displaced":
        surfaces[3].coords = [(x + 0.01, y, z) for x, y, z in surfaces[3].coords]
    if fault == "ground":
        surfaces[0].Outside_Boundary_Condition = "Outdoors"
    if fault == "wind":
        surfaces[0].Wind_Exposure = "WindExposed"
    if fault == "flipped":
        surfaces[2].coords.reverse()
    if fault == "swap":
        surfaces[2].coords, surfaces[4].coords = surfaces[4].coords, surfaces[2].coords
    if fault == "removed":
        surfaces.pop()
    if fault == "duplicate":
        surfaces.append(surfaces[-1])
    with pytest.raises(ValueError, match="IDF"):
        envelope.check(idf, g)


def test_outward_window_direction_is_not_just_a_set_of_corners():
    points = [(0, 0, 1), (1, 0, 1), (1, 0, 2), (0, 0, 2)]
    assert envelope.oriented(points[2:] + points[:2], points)
    assert not envelope.oriented(list(reversed(points)), points)
    assert not envelope.oriented([points[0], *points[2:], points[1]], points)
    assert not envelope.oriented(points[:-1], points)


@pytest.mark.skipif(os.getenv("BSA_TEST_MOOSAS_UBUNTU") != "1", reason="MOOSAS and Ubuntu EnergyPlus needed")
def test_translated_prism_has_one_physical_height_and_same_loads(monkeypatch):
    with work_area.scratch() as project:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(project))
        rates = []
        for z in (0, 3, -3):
            data = load_json(DEMO / "glazed-office.json")
            for p in data["spaces"][0]["loops_m"][0]:
                p[2] += z
            for pane in data["glazing"]:
                pane["sill_center_m"][2] += z
            src = project / f"room-{z}.json"
            dump_json(src, data)
            path = project / f"run-{z}"
            args = (src, DEMO / "moosas-glazing.json", path)
            opts = dict(frame="office-local", annual=True)
            report = moosas_study.run(*args, **opts)
            assert report["schema"] == "bsa.moosas-results/2"
            assert report["metrics"]["idf"]["ground_contact_datum_m"] == z
            observed = report["energyplus"]["geometry"]
            assert observed["zone_origin_z_m"] == -z
            assert (
                observed["ceiling_height_m"],
                observed["floor_z_m"],
                observed["roof_z_m"],
                observed["centroid_z_m"],
            ) == (3, 0, 3, 1.5)
            assert report["energyplus"]["completion_verified"]
            assert report["metrics"]["hours"] == 8760
            assert not report["design_accepted"]
            rates.append(report["energyplus"]["ideal_loads_thermal_kwh"])
            if z == 3:
                assert moosas_study.verify(*args, **opts)["replayed"]
        for result in rates[1:]:
            assert result == pytest.approx(rates[0], rel=0, abs=1e-5)
