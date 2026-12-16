"""IFC face coverage, Kiva sensitivity and read-only review of ground evidence."""

from copy import deepcopy

import numpy as np
import pytest
import shapely as sh
import trimesh

from bsa.roomair import slab
from bsa.split_system import ifc_ground as survey


def example():
    p = sh.box(0, 0, 5, 3)
    points = list(p.exterior.coords)
    r = dict(
        key="Z007",
        id="a34",
        wkt=p.wkt,
        z=0.0,
        base=True,
        sim_area_m2=15.0,
        edges=[
            dict(a=a, b=b, out=(i == 1))
            for i, (a, b) in enumerate(zip(points[:-1], points[1:], strict=True))
        ],
    )
    top = dict(role="floor", z=0.0, p=p)
    bottom = dict(role="soffit", z=-0.305, p=p)
    material = [
        dict(name=name, thickness_m=d)
        for name, d in (("Core", 0.205), ("DPM", 0), ("Insulation", 0.1))
    ]
    return r, (p, -0.325), [("slab", [top, bottom], material)]


def task():
    r, site, pieces = example()
    p = {
        "basis": "assumption",
        "source": "Terrain-grade slab. Assume outer insulation, equivalent core and edge, Kiva default soil.",
        "max_gap_m": 0.02,
        "insulation_names": ["Insulation"],
        "core_w_mk": 1.4,
        "core_kg_m3": 2100,
        "core_j_kgk": 880,
        "insulation_kg_m3": 23,
        "insulation_j_kgk": 1200,
    }
    b = dict(
        ifc=dict(ground_study=p),
        loads=dict(base=0.38),
        simulation=dict(operating_hours=[9]),
        split=dict(test=True),
    )
    face = survey.match(r, site, pieces)
    screen = dict(
        ifc_sha256="seed", site="S", field_verified=False, rooms={r["id"]: face}
    )
    m = dict(ifc_sha256="seed", site="S", ground_screen=screen)
    return m, b, [r]


def test_check_projected_underside_and_terrain():
    r, site, pieces = example()
    record = survey.match(r, site, pieces)
    assert record["gap_m"] == 0.02 and record["depth_m"] == 0.305
    assert record["perimeter_m"] == 5.0
    with pytest.raises(ValueError, match="unique"):
        survey.match(r, site, pieces + pieces)
    with pytest.raises(ValueError, match="cover"):
        survey.match(r, (site[0].buffer(-0.1), site[1]), pieces)
    pieces[0][1][1]["p"] = site[0].difference(sh.box(1, 1, 2, 2))
    with pytest.raises(ValueError, match="pierced"):
        survey.match(r, site, pieces)


def test_no_flattening_sloping_terrain():
    def shape(z):
        return trimesh.Trimesh(
            vertices=np.array([(0.0, 0.0, z), (0.0, 2.0, 0.0), (3.0, 0.0, 0.0)]),
            faces=[[0, 1, 2]],
        )

    p, z = survey.terrain(shape(0), 90)
    assert p.bounds == (-2, 0, 0, 3) and z == 0
    with pytest.raises(ValueError, match="horizontal"):
        survey.terrain(shape(0.1), 0)


def test_one_foundation_per_zone_with_unchanged_nominal_conductance():
    m, b, rooms = task()
    g = slab.prepare(m, b, rooms)
    assert slab.active(g)
    item = g["rooms"]["Z007"]
    assert item["height_m"] == 0.325
    assert 1 / (0.17 + 0.205 / 1.4 + 0.1 / item["insulation_w_mk"]) == pytest.approx(
        0.38
    )
    calls = []
    slab.floor(lambda *args: calls.append(args), rooms[0], g)
    assert [v[12:] for v in calls if v[0] == "Foundation:Kiva"] == [
        ("", 0.325, 0, "EdgeZ007")
    ]
    (floor,) = [v for v in calls if v[0] == "BuildingSurface:Detailed"]
    assert floor[6:12] == ("Foundation", "SoilZ007", "NoSun", "NoWind", "", 4)
    assert (
        "SurfaceProperty:ExposedFoundationPerimeter",
        "Z007F",
        "TotalExposedPerimeter",
        5.0,
    ) in calls
    assert len([v for v in calls if v[0] == "Output:Variable"]) == 1
    with pytest.raises(ValueError, match="Missing or unexpected"):
        slab.summary(g, {})


@pytest.mark.parametrize(
    "key,bad",
    [
        ("source", " "),
        ("core_w_mk", 0),
        ("core_kg_m3", float("inf")),
        ("basis", "measured"),
        ("max_gap_m", 0.75),
        ("insulation_names", []),
        ("insulation_j_kgk", True),
    ],
)
def test_authority(key, bad):
    _, b, _ = task()
    b["ifc"]["ground_study"][key] = bad
    with pytest.raises(ValueError, match="assumptions"):
        slab.validate(b)


def test_wrong_source_or_assembly_cannot_earn_credit():
    m, b, rooms = task()
    altered = deepcopy(m)
    altered["ground_screen"]["ifc_sha256"] = "foreign"
    with pytest.raises(ValueError, match="screen"):
        slab.prepare(altered, b, rooms)
    altered = deepcopy(rooms)
    altered[0]["edges"][0]["out"] = True
    with pytest.raises(ValueError, match="geometry"):
        slab.prepare(m, b, altered)
    for name, bad in (
        ("max_gap_m", 0),
        ("insulation_names", ["Missing"]),
        ("core_w_mk", 0.01),
    ):
        change = deepcopy(b)
        change["ifc"]["ground_study"][name] = bad
        held = slab.prepare(m, change, rooms)
        assert not slab.active(held) and "reason" in held["rooms"]["Z007"]
        with pytest.raises(ValueError, match="unexpected"):
            slab.summary(held, dict(ground={}))
    m["ground_screen"]["rooms"]["a34"]["layers"] = []
    assert not slab.active(slab.prepare(m, b, rooms))
    assert slab.prepare({}, {}, rooms) is None


def test_reopened_report_cannot_hide_a_new_comfort_failure():
    from bsa.roomair.transmittal import review_items

    m, b, rooms = task()
    g = slab.prepare(m, b, rooms)
    normal = dict(inside_hours=9, status="pass", fraction=0.9)
    z = dict(
        comfort=normal,
        sensitivity=normal,
        unmet_pass=True,
        unmet_heating_h=0,
        unmet_cooling_h=0,
    )
    base = dict(hvac_kwh=10, zones=dict(Z007=z))
    adverse = dict(z, sensitivity=dict(inside_hours=7, status="fail", fraction=0.7))
    case = dict(
        hvac_kwh=8,
        zones=dict(Z007=adverse),
        sql_sha256="abcdef",
        idf_sha256="zyxwv",
        warnings=[],
        floor_readings=dict(Z007=dict(min_occupied_floor_c=18)),
    )
    study = slab.summary(g, dict(base=base, ground=case))
    holds = review_items({"ground_review": study})
    assert holds["ground_review"]["check"] == ["Z007"]
    output = []
    slab.pages(
        study,
        lambda *v: output.extend(v),
        lambda y, x, v, *a: output.extend(v),
        lambda x, y, v, *a: output.append(v),
        None,
        None,
    )
    body = " ".join(output)
    slab.verify(body, study)
    for token in ["FAIL", "9 / 7", "Exposed 10.00", "18.0", slab.NOTE, "zyxwv"]:
        with pytest.raises(ValueError, match="Ground report"):
            slab.verify(body.replace(token, "Changed"), study)


def test_a_held_run_describes_missing_data_without_inventing_a_score():
    from bsa.roomair.transmittal import review_items

    m, b, rooms = task()
    m["ground_screen"]["rooms"] = {"a34": dict(reason="Partial support")}
    g = slab.prepare(m, b, rooms)
    answer = slab.summary(g, {"base": {}})
    assert "coupled_kwh" not in answer
    text = []
    slab.pages(
        answer,
        lambda *v: text.extend(v),
        lambda y, x, v, *a: text.extend(v),
        lambda x, y, v, *a: text.append(v),
        None,
        None,
    )
    body = " ".join(text)
    slab.verify(body, answer)
    assert "Partial support" in body
    assert review_items(dict(ground_review=answer))["ground_review"]["check"] == [
        "Z007"
    ]
