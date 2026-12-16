"""Blind-to-author calculations for changes to the occupied split floor."""

from pathlib import Path

import ezdxf
import numpy as np
import pytest
import shapely as sh


@pytest.fixture
def readers(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_split_change
    import check_ventilation_setout

    return check_split_change, check_ventilation_setout


@pytest.mark.parametrize("method,rate", [("Sum", 32), ("Maximum", 15)])
def test_area_override_load_and_reserve(readers, method, rate):
    study, _ = readers
    zone = dict(
        id="A",
        key="Z009",
        kind="OFFICE",
        h=3,
        wkt=sh.box(0, 0, 4, 6).wkt,
        net_area_m2=24,
        edges=[dict(a=[0, 0], b=[4, 0], out=True, glass=2)],
        base=True,
        roof=False,
    )
    use = dict(
        m2_person=10,
        sensible_w_person=60,
        latent_w_person=40,
        outdoor=dict(
            method=method,
            lps_person=5,
            lps_m2=0.5,
            ach=0.2,
            fixed_lps=1,
            fan_pa=100,
            fan_efficiency=0.5,
        ),
    )
    brief = dict(
        room_program=dict(uses={"LAB": use}, rooms={"A": {"use": "LAB"}}),
        loads=dict(
            heat_c=20,
            cool_c=24,
            cold_c=0,
            hot_c=30,
            roof=0.4,
            base=0.5,
            glass=2,
            wall=0.6,
            ach=0.5,
            rho=1,
            cp=1000,
            solar_glass_w_m2=100,
            internal_w_m2=5,
            latent_w_m2=1,
            delta_w=0.005,
            latent_heat=2500000,
            margin=1.1,
        ),
    )
    d = study.programme(brief, zone)
    assert d["people"] == 3 and d["outdoor_lps"] == rate
    result = study.duty(
        brief, zone, d, dict(selected=0, attempts=[dict(preheat=dict(Z009=21))])
    )
    # 22 W/K envelope, 10 W/K infiltration. The reserve applies at equipment selection.
    assert result["heating_w"] == pytest.approx((32 + rate) * 21)
    assert result["sensible_w"] == pytest.approx(
        (32 + rate) * 6 + 200 + 120 + 180 + rate * 0.2
    )
    assert result["latent_w"] == pytest.approx((10 + rate) * 12.5 + 24 + 120)
    brief["room_program"]["rooms"]["A"]["people"] = 7
    assert study.programme(brief, zone)["people"] == 7
    with pytest.raises(ValueError, match="Survey area"):
        study.programme(brief, dict(zone, net_area_m2=25))


@pytest.mark.parametrize("stale", [0, 1, 2])
def test_one_missed_hour_is_visible(readers, stale):
    study, _ = readers
    signals = np.zeros((3, 8760))
    signals[0, 5::24] = 0.020
    signals[0, 6::24] = 0.020
    signals[1, 6::24] = 70 * 3600
    signals[2, 6::24] = 45 * 3600

    def replay():
        source = iter(signals)
        study.hourly(
            lambda key, name: next(source),
            dict(awake_hours=[7], operating_hours=[6, 7]),
            "Z001",
            dict(outdoor_lps=20, sensible_w=70, latent_w=45),
        )

    replay()
    signals[stale, -18] = 0
    with pytest.raises(ValueError, match="Z001"):
        replay()


def test_declared_retain_must_match_actual_circuit(readers):
    audit, _ = readers
    room = dict(
        source_room="A",
        demand=dict(people=2, outdoor_lps=14),
        circuits={"Z090": dict(diameter_mm=254)},
        recirculation_lps=150,
        cooling_w=1200,
        heating_w=1300,
    )
    original = dict(rooms={"Z090": room})
    finding = dict(
        source_room="A",
        before_keys=["Z090"],
        after_keys=["Z090"],
        before_cooling_w=1200,
        after_cooling_w=1200,
        previous=dict(target_lps=150),
        current=dict(target_lps=150),
        retained=True,
    )
    change = dict(rooms={"Z090": finding})
    assert not audit.delta(original, original, change)["Z090"]["installation_changed"]
    new = dict(rooms={"Z090": dict(room, circuits={"Z090": dict(diameter_mm=355.6)})})
    with pytest.raises(ValueError, match="False retention"):
        audit.delta(original, new, change)
    finding.update(retained=False, after_cooling_w=400)
    with pytest.raises(ValueError, match="after revision"):
        audit.delta(original, new, change)


def test_derived_wall_midplane_and_aligned_dimension(readers):
    _, v = readers
    elements = {"D": dict(kind="WALL", guid="wall", wkt=sh.box(1, -2, 1.3, 4).wkt)}
    parts = {"V": dict(origin_m=[0, 0, 2.4]), "H": dict(origin_m=[3.5, 0, 2.4])}
    cut = dict(wall="D", guid="wall", centre_m=[1.15, 0, 2.4], depth_m=0.3)
    circuit = dict(entry=dict(terminal="V", hood="H"), cut=cut)
    points = v.endpoints(elements, parts, circuit)
    doc = ezdxf.new(setup=True)
    dim = doc.modelspace().add_aligned_dim(
        (1150, 0),
        (3500, 0),
        distance=480,
        dxfattribs={"layer": "H-DIM"},
        override={"dimlfac": 1},
    )
    dim.render()
    dims = [dim.dimension]
    assert v.extract("V", dims, points) == 2350 and not dims
    with pytest.raises(ValueError, match="witnesses"):
        v.extract("V", [dim.dimension, dim.dimension], points)
    dim.dimension.dxf.text = "2350"
    with pytest.raises(ValueError, match="display"):
        v.extract("V", [dim.dimension], points)
    scaled = doc.modelspace().add_aligned_dim(
        (1150, 0),
        (3500, 0),
        distance=480,
        dxfattribs={"layer": "H-DIM"},
        override={"dimlfac": 100},
    )
    scaled.render()
    with pytest.raises(ValueError, match="display"):
        v.extract("V", [scaled.dimension], points)
    cut["centre_m"][0] -= 0.05
    with pytest.raises(ValueError, match="crossing"):
        v.endpoints(elements, parts, circuit)


def test_geometry_and_nearest_mark(readers):
    _, v = readers
    doc = ezdxf.new()
    ms = doc.modelspace()
    for text, x in [("Fan", 3), ("Hood", 43)]:
        ms.add_text(text, height=3, dxfattribs=dict(layer="H-NOTE", insert=(x, 4)))
    tags = {e.dxf.text: e for e in ms.query("TEXT")}
    anchors = {"Fan": sh.Point(0, 0), "Hood": sh.Point(40, 0)}
    v.visible_tags(ms, tags, anchors, 1)
    with pytest.raises(ValueError, match="Ambiguous"):
        v.visible_tags(ms, tags, {"Fan": sh.Point(40, 0), "Hood": sh.Point(0, 0)}, 1)
    ms.add_line((5, -10), (5, 30))
    with pytest.raises(ValueError, match="overlaps"):
        v.visible_tags(ms, tags, anchors, 1)
