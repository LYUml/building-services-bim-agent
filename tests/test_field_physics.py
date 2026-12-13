"""Independent numeric anchors and data split invariants for the field study."""

import csv
import hashlib
import json
from pathlib import Path
import pytest
from shapely.geometry import box, Polygon
from bsa.field import physics, loads, spaces

ROOT = Path(__file__).resolve().parents[1]
BRIEF = ROOT / "benchmarks/field/brief.json"


def test_pinned_core():
    z = physics.Zone(20, 85, 3300000, 18, 6, 12)
    assert z.step(22, 32, 115, 420, -300) == pytest.approx(22.16630497527834)
    assert z.t_m_next == pytest.approx(22.632792950905984)
    assert z.step(16, -5, 20, 0, 1500) == pytest.approx(22.664141382814307)
    assert physics.GetSatVapPres(-7) == pytest.approx(338.1943442933809)
    w = physics.GetHumRatioFromVapPres(0.55 * physics.GetSatVapPres(33), 101325)
    assert physics.GetMoistAirEnthalpy(33, w) == pytest.approx(77971.12050543966)
    with pytest.raises(ValueError):
        physics.GetHumRatioFromVapPres(90000, 90000)


def test_periodic_and_capacity():
    b = json.loads(BRIEF.read_bytes())
    loads.validate(b)
    r = dict(id="a", kind="ROOM", p=box(0, 0, 8, 4), h=2.65)
    e = dict(id="b", kind="KITCHEN", p=box(0, 5, 4, 7))
    d = loads.air_duties([r, e], b)
    assert d["a"][1] == d["b"][1] == 57.6
    faces = dict(facade_m=12, windows=[dict(east=1, north=0, m2=3)])
    t = loads.solve(r, faces, d["a"][1], False, True, b)
    assert t["fcu"] and all(x > 0 for x in t["peaks_w"])
    h = loads.aggregate([t, t])
    assert len(h["hourly_w"]) == 48 and h["peak_cooling_w"] == pytest.approx(
        2 * t["cooling_w"], abs=0.002
    )
    b["loads"]["internal_latent_w_m2"] = 100
    assert loads.solve(r, faces, d["a"][1], False, True, b)["fcu"] is None
    b["loads"]["summer_c"][0] = float("nan")
    with pytest.raises(ValueError):
        loads.validate(b)


def test_development_only():
    folder = Path(physics.__file__).parent
    meta = json.loads((folder / "rooms.json").read_bytes())
    rooms = folder / "rooms.csv"
    assert hashlib.sha256(rooms.read_bytes()).hexdigest() == meta["rooms_sha256"]
    with rooms.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == meta["room_shapes"] >= 5000
    assert len({r["site"] for r in rows}) == meta["sites"] >= 50
    assert sum(bool(r["x"]) for r in rows) == meta["checked_seeds"] >= 500
    for r in rows:
        assert (
            int(hashlib.sha256(("bsa-site-v1/" + r["site"]).encode()).hexdigest(), 16)
            % 10
            < 6
        )
        if r["x"]:
            assert float(r["edge_m"]) >= 0.45


def test_hole_and_spacing():
    p = Polygon(box(0, 0, 6, 4).exterior, [box(1, 1, 5, 3).exterior])
    points, _ = spaces.locate(dict(kind="ROOM", p=p), "x", 3, 0.35, 0.9)
    assert len(points) == 3
    assert all(p.contains(q) and q.distance(p.boundary) >= 0.35 for q in points)
    assert min(a.distance(b) for a in points for b in points if a != b) >= 0.9
