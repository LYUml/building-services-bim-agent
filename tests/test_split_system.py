import json
from pathlib import Path
import math
import pytest
import numpy as np
from bsa.split_system import performance as perf, sound

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def b():
    return json.loads((ROOT / "benchmarks/split-system/brief.json").read_bytes())


def test_energetic_and_spreading():
    assert sound.dbsum([60, 60]) == pytest.approx(63.01029996)
    assert np.allclose(sound.dbsum([[50, 50], [40, 40]], axis=1), [53.0103, 43.0103])
    assert sound.dbsum([-8000, -8000]) == pytest.approx(-7996.9897)
    assert np.allclose(sound.divergence_attenuation([1, 10, 100]), [11.0, 31.0, 51.0])
    with pytest.raises(ValueError):
        sound.divergence_attenuation([0])
    with pytest.raises(ValueError):
        sound.dbsum([math.nan])


def test_balanced_curve_and_pressure(b):
    for d in b["devices"]:
        air = perf.air(d, 1.72, b)
        assert air["status"] == "pass" and not air["field_verified"]
        assert air["balanced_lps"] == pytest.approx(d[5])
        assert air["dirty_lps"] < d[5]
        assert air["t150_m"] < air["t100_m"] < air["t50_m"]
        assert abs(air["fan_pa"] - d[6]) < 1.0
        assert air["path_pa"] + air["trim_pa"] == pytest.approx(air["fan_pa"])
    # H-duty marker at 8.7 m3/min and 30 Pa, Daikin 3D081327C.
    air = perf.air(b["devices"][0], 1.72, b)
    assert air["fan_pa"] == pytest.approx(30, abs=0.1)
    assert air["unbalanced_lps"] > 145
    assert perf.air(b["devices"][2], 1.72, b)["unbalanced_lps"] is None
    b["limits"]["k"] = 100
    with pytest.raises(ValueError, match="balancing"):
        perf.air(b["devices"][0], 1.72, b)


def test_charge_and_fall(b):
    p = perf.DATA["devices"]["FDXM25F9"]
    assert perf.refrigerant(p, 10, 10, 5)["charge_kg"] == 0.76
    assert perf.refrigerant(p, 15, 15, 5)["charge_kg"] == 0.86
    for distances in [(1.0, 1.0, 0), (15, 15, 16), (21.0, 20.0, 2), (15, 21, 2)]:
        with pytest.raises(ValueError):
            perf.refrigerant(p, *distances)
    with pytest.raises(ValueError):
        perf.drainage(5, 0.049, 2450, b)
    with pytest.raises(ValueError):
        perf.drainage(5, -0.05, 2450, b)
    s = perf.drainage(5, 0.05, b["loads"]["latent_heat"] * 0.001, b)
    assert s["peak_lph"] == pytest.approx(3.6)
    assert not s["downstream_verified"] and s["capacity_lph"] > 30
    b["split"]["pump_design_lph"] = 500
    assert perf.drainage(5, 0.05, 2450, b)["status"] == "fail"


def test_noise_identifies_the_exposed_window(b):
    source = dict(xyz=[0, 0, 0], cooling_lwa=58)
    rooms = [dict(id="far", xyz=[10, 0, 0]), dict(id="close", xyz=[1, 0, 0])]
    v = sound.review(dict(a=source, b=source), rooms, b["split"])
    assert v["critical"] == "close" and v["worst_dba"] == pytest.approx(53.0206)
    assert sound.review(dict(a=source), [], b["split"])["status"] == "review"
    b["split"]["window_dba"] = 51
    assert sound.review(dict(a=source, b=source), rooms, b["split"])["status"] == "fail"
