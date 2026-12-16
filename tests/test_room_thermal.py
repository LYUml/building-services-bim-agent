"""Design sensitivity only. No field, weather or manufacturer values."""

from copy import deepcopy

import pytest
import shapely as sh

from bsa.plant import room_layout, room_thermal
from bsa.split_system import ifc_exposure
from test_room_layout import inputs, PIN, compile_rooms
from test_routed_air import cell_survey


def exercise():
    _, spec = inputs()
    data = cell_survey(spec)
    section = data["enclosure_review"]["Floor"]
    section["unassigned_openings"] = ["unknown"]
    cell = section["cells"][0]
    cell["wkt"] = sh.box(0, 0, 6, 4).wkt
    cell["exposure"] = dict(
        faces=[
            dict(wall="a", role="partition", contact_m=6),
            dict(wall="b", role="exposed", contact_m=4),
            dict(wall="c", role="unresolved", contact_m=6, declared_external=False),
            dict(wall="d", role="unresolved", contact_m=4, declared_external=True),
        ],
        openings=[
            dict(guid="a1", kind="DOOR", wall="a", unbounded=False, area_m2=2),
            dict(guid="b1", kind="WINDOW", wall="b", unbounded=True, area_m2=2),
            dict(guid="c1", kind="DOOR", wall="c", unbounded=True, area_m2=3),
        ],
    )
    spec["loads"] = {
        "101": dict(
            sensible_w_m2=8,
            fixed_sensible_w=8,
            min_m3h=30,
            base_fraction=0.5,
            roof_fraction=0,
        )
    }
    spec["thermal"] = dict(
        source="Assumed for tests",
        hot_c=34,
        cool_c=24,
        heat_c=20,
        cold_c=0,
        wall=0.5,
        glass=2,
        base=1,
        roof=1,
        ach=0.5,
        delta_w=0.004,
        latent_heat=2500000,
        solar_glass_w_m2=80,
        window_fraction=0.75,
        door_fraction=0.1,
        uses={
            "Test room": dict(
                m2_person=20,
                sensible_w_person=60,
                latent_w_person=40,
                lps_person=6,
                lps_m2=0.25,
            )
        },
    )
    for u in spec["units"]:
        u.update(cooling_w=u["sensible_w"] + 300, latent_w=300, heating_w=1800)
    return data, spec


def test_independent_load_components_and_external_treatment():
    data, spec = exercise()
    _, plan, record = compile_rooms(data, spec)
    first = record["rooms"]["101"]
    result = first["thermal"]
    assert (
        result["people"] == 2
        and not result["thermal_verified"]
        and not result["ventilation_delivered"]
    )
    assert result["outdoor"] == pytest.approx(
        dict(lps=18, sensible_w=216, latent_w=216, heating_w=432)
    )
    assert result["envelope"]["unassigned_openings"] == ["unknown"]
    assert "thermal" in plan["room_layout"]["brief"]
    low, high = result["cases"].values()
    assert low["facade_m"] == 8 and low["openings"] == ["b1"] and low["glass_m2"] == 1.5
    assert (
        high["facade_m"] == 14
        and high["openings"] == ["b1", "c1"]
        and high["glass_m2"] == pytest.approx(1.8)
    )
    # Upper case UA in W/K. Opaque 21.5, glass 3.6, slab 12, infiltration 12.8.
    assert result["design"] == pytest.approx(
        dict(sensible_w=963, latent_w=208, cooling_w=1171, heating_w=998)
    )
    assert first["required_w"] == pytest.approx(1059.3)
    assert first["required_m3h"] == pytest.approx(288.9)
    assert record["issued"]["101"]["selection"] == "Test 1300"
    stale = deepcopy(record)
    stale["rooms"]["101"]["thermal"]["cases"]["declared"]["facade_m"] += 1
    with pytest.raises(ValueError, match="Thermal evidence"):
        room_layout.audit(data, stale, plan)


@pytest.mark.parametrize(
    "key,limit", [("latent_w", 228), ("heating_w", 1097), ("cooling_w", 1288)]
)
def test_simultaneous_capacity_not_just_sensible(key, limit):
    data, spec = exercise()
    spec["units"][1][key] = limit
    if key == "cooling_w":
        spec["units"][1]["sensible_w"] = 1200
    _, _, record = compile_rooms(data, spec)
    assert record["issued"]["101"]["selection"] == "Test 2200"
    spec["units"].pop()
    with pytest.raises(ValueError, match="simultaneous"):
        compile_rooms(data, spec)


@pytest.mark.parametrize(
    "field,value",
    [
        ("door_fraction", 1.1),
        ("window_fraction", True),
        ("cold_c", 24),
        ("heat_c", float("inf")),
        ("source", ""),
        ("uses", {}),
        ("delta_w", -1),
        ("glass", 0),
    ],
)
def test_explicit_conditions(field, value):
    _, spec = exercise()
    spec["thermal"][field] = value
    with pytest.raises(ValueError):
        room_layout.validate(spec, PIN)


@pytest.mark.parametrize("count", [0, 1.5, True])
def test_manual_occupancy_is_an_integer(count):
    _, spec = exercise()
    spec["loads"]["101"]["people"] = count
    with pytest.raises(ValueError):
        room_layout.validate(spec, PIN)


def test_unknown_perimeter_blocks_layout():
    data, spec = exercise()
    data["enclosure_review"]["Floor"]["cells"][0].pop("exposure")
    with pytest.raises(ValueError, match="perimeter"):
        room_layout.profiles(data, spec)


def test_occupancy_revision_changes_local_and_outdoor_duty():
    data, spec = exercise()
    room = room_layout.profiles(data, spec)[0]["101"]
    before = room_thermal.evaluate(spec, room)
    spec["loads"]["101"]["people"] = 5
    after = room_thermal.evaluate(spec, room)
    assert after["outdoor"]["lps"] - before["outdoor"]["lps"] == 18
    assert after["design"]["sensible_w"] - before["design"][
        "sensible_w"
    ] == pytest.approx(180)
    assert after["design"]["latent_w"] - before["design"]["latent_w"] == pytest.approx(
        120
    )
    assert after["design"]["heating_w"] == before["design"]["heating_w"]


@pytest.mark.parametrize(
    "fault", ["height", "missing", "duplicated", "profile", "none"]
)
def test_wall_contacts_and_contrary_properties(fault):
    walls = dict(
        n=sh.box(0, 4, 6, 4.2),
        s=sh.box(0, -0.2, 6, 0),
        w=sh.box(-0.2, 0, 0, 4),
        e=sh.box(6, 0, 6.2, 4),
    )
    area = sh.box(0, 0, 6, 4)
    outside = sh.box(-1, -1, 7, 5) - sh.union_all([area, *walls.values()])
    if fault == "missing":
        walls.pop("s")
    if fault == "duplicated":
        walls["s2"] = walls["s"]
    rows = {k: dict(id=k, z=0, h=3) for k in walls}
    constant = set(walls)
    if fault == "height":
        rows["n"]["h"] = 2.99
    if fault == "profile":
        constant.remove("n")
    args = (area, [], walls, outside, rows, {"e": False}, constant, 0, 3)
    if fault == "none":
        result = ifc_exposure.perimeter(*args)
        assert len(result) == 4 and result[0]["wall"] == "e"
        assert result[0]["role"] == "unresolved" and result[0]["opposite"] == "EXTERNAL"
        assert all(f["role"] == "exposed" for f in result[1:])
    else:
        with pytest.raises(ValueError):
            ifc_exposure.perimeter(*args)


@pytest.mark.parametrize("fault", ["clip", "height", "guid", "none"])
def test_void_width_and_contact(fault):
    op = dict(
        guid="G", void="V", host="W", kind="WINDOW", adjacent=["cell", "unbounded"]
    )
    row = dict(id="win", section="void", geometry_guid="V", z=1, h=1.2)
    aperture = sh.box(1, 0, 3, 0.2)
    area = sh.box(0, 0.2, 2 if fault == "clip" else 4, 5)
    if fault == "height":
        row["z"] = 2
    if fault == "guid":
        op["void"] = "V2"
    args = (op, aperture, sh.box(0, 0, 4, 0.2), area, row, 0, 3)
    if fault == "none":
        assert ifc_exposure.opening_area(*args)["area_m2"] == pytest.approx(2.4)
    else:
        with pytest.raises(ValueError):
            ifc_exposure.opening_area(*args)
