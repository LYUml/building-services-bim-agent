"""Set out a wall with a side opening. The refined survey must retain prior bays."""

import json
import runpy
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from bsa.split_system import geometry

ROOT = Path(__file__).resolve().parents[1] / "benchmarks"
module = runpy.run_path(str(ROOT / "low-speed/low_cases.py"))
check = runpy.run_path(str(ROOT / "low-speed/judge.py"))["verify_bay"]


def test_refining_a_pier_retains_coordinates_and_respects_the_window():
    old = json.loads((ROOT / "operating/brief.json").read_bytes())
    new = module["brief"]
    r = dict(edges=[dict(out=True, a=[0, 0], b=[6, 0], length=6)])
    block = sh.box(1.8, -0.25, 3.4, 0.1)
    wall = sh.box(0, -0.23, 6, 0)
    scene = dict(openings=block, wall=wall, outer=wall)
    bays = geometry.piers(r, scene, old)
    enlarged = geometry.piers(r, scene, new)
    assert bays and len(enlarged) > len(bays) > 0
    assert all(bay in enlarged for bay in bays)
    assert len({(tuple(v["anchor"]), v["angle"]) for v in enlarged}) == len(enlarged)
    assert {v["angle"] for v in enlarged} == set(range(-30, 31, 5))
    for v in enlarged:
        assert not geometry.rectangle(
            v["anchor"], v["along"], -0.05, max(v["setbacks_m"]), 0.22
        ).intersects(block)
    for length in (3.44, 4.03, 6.04, 9.13):
        assert list(geometry.stations(length, 100)) == list(
            np.arange(0.42, length - 0.41, 0.10)
        )
        for pitch in (20, 25, 50):
            original = list(geometry.stations(length, 100))
            refined = list(geometry.stations(length, pitch))
            assert all(a in refined for a in original)
            assert refined == sorted(set(refined))
            assert refined[-1] <= length - 0.41 + 1e-10


@pytest.mark.parametrize(
    "cfg",
    [
        dict(axis_step_deg=0),
        dict(axis_step_deg=True),
        dict(axis_step_deg=20),
        dict(station_pitch_mm=-1),
        dict(station_pitch_mm=22),
        dict(station_pitch_mm=50.0),
    ],
)
def test_invalid_pitch_is_not_silently_rounded(cfg):
    with pytest.raises(ValueError):
        geometry.service_grid(cfg)


def test_station_checked_against_source_not_only_the_list():
    cfg = module["brief"]["split"]
    room = dict(floor="f", edges=[dict(out=True, a=[0, 0], b=[4.5, 0])])
    model = dict(
        elements=[
            dict(
                kind="WALL",
                category="separator",
                floor="f",
                wkt=sh.box(0, -0.17, 4.5, 0).wkt,
            )
        ]
    )
    slot = dict(anchor=[0.47, 0], along=[1, 0], angle=0)
    check(model, room, slot, 1.2, cfg)
    with pytest.raises(ValueError, match="exterior grid"):
        check(model, room, dict(slot, anchor=[0.48, 0]), 1.2, cfg)
    with pytest.raises(ValueError, match="angle"):
        check(model, room, dict(slot, angle=7), 1.2, cfg)
    model["elements"].append(
        dict(
            kind="WINDOW",
            category="opening",
            floor="f",
            wkt=sh.box(0.4, -0.1, 0.6, 0).wkt,
        )
    )
    with pytest.raises(ValueError, match="strip"):
        check(model, room, slot, 1.2, cfg)


def test_prospective_studies_exclude_old_sites_and_use_an_identical_network_brief():
    old = json.loads((ROOT / "operating/evidence.json").read_bytes())["frozen"]
    assert all(c["site"] in module["past"] for c in old["cases"])
    assert len(module["past"]) == 22
    b = module["brief"]
    assert b["split"]["low_fan_network"] and b["split"]["whole_window"]
    assert b["low_fan"] == json.loads(
        (ROOT.parent / "src/bsa/split_system/low_fan.json").read_bytes()
    )
    assert b["split"]["station_pitch_mm"] == 50 and b["split"]["axis_step_deg"] == 5
    assert "COMMUNITY_ROOM" in b["kinds"]
    assert module["CLASSES"] == ("office", "community", "housing")
