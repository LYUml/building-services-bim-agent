"""Known branched trees, independent path sums and adverse inputs."""

import hashlib
import json
from pathlib import Path

import pytest

from bsa.plant import pressure, wenta


def test_tree_frontier_agrees_with_exhaustive_search():
    from itertools import product
    from random import Random

    rng = Random(34)
    paths = {"a": "VX1", "b": "VX2", "c": "V3", "d": "Y4"}
    edges = sorted(set("".join(paths.values())))
    for _ in range(24):
        offers = {
            e: [(rng.randint(1, 5), rng.randint(1, 8), i) for i in (1, 2)]
            for e in edges
        }
        need = {k: rng.randint(1, 8) for k in paths}

        def feasible(plan):
            return all(
                sum(offers[e][plan[e] - 1][0] for e in path if plan.get(e, 0))
                >= need[k]
                for k, path in paths.items()
            )

        def cost(plan):
            return sum(offers[e][i - 1][1] for e, i in plan.items() if i)

        choices = (
            dict(zip(edges, row, strict=True))
            for row in product(range(3), repeat=len(edges))
        )
        optimum = min((cost(v) for v in choices if feasible(v)), default=None)
        if optimum is None:
            with pytest.raises(ValueError, match="No remaining"):
                pressure.minimum_surface(paths, need, offers)
        else:
            plan = pressure.minimum_surface(paths, need, offers)
            assert feasible(plan) and cost(plan) == optimum
    with pytest.raises(ValueError, match="Rejoined"):
        pressure.minimum_surface({"a": "VX1", "b": "YX2"}, {"a": 3, "b": 4}, offers)


def test_source_record():
    notice = Path(wenta.__file__).with_name("wenta.LICENSE")
    meta = json.loads(notice.with_suffix(".json").read_bytes())
    assert meta["sha256"]["LICENSE"] == hashlib.sha256(notice.read_bytes()).hexdigest()
    assert len(meta["sha256"]) == 4 and meta["attribution"] in notice.read_text(
        encoding="utf8"
    )


def specimen():
    links = {"3": ("tap", "b"), "1": ("ahu", "tap"), "2": ("tap", "a")}
    ducts = {
        k: dict(q=q, pa=p, velocity_ms=v)
        for k, q, p, v in [("1", 900, 13, 4), ("2", 360, 17, 2), ("3", 540, 8, 3)]
    }
    return dict(
        root="ahu",
        links=links,
        terminals={"a": 360, "b": 540},
        ducts=ducts,
        fixed_pa=60,
        terminal_pa={"a": 10, "b": 5},
        rho=1.2,
    )


def test_mass_balance_path_and_damper():
    data = specimen()
    result = wenta.solve(**data)
    assert result["paths"] == {"a": ["1", "2"], "b": ["1", "3"]}
    assert result["duct_m3h"] == {"1": 900, "2": 360, "3": 540}
    assert result["critical"] == "a" and result["required_pa"] == 100
    assert result["balance_pa"] == {"a": 0, "b": 14}
    assert result["balance_zeta"]["b"] == pytest.approx(14 / 5.4)
    assert not result["damper_settings_verified"]
    data["terminals"] = {"a": 370, "b": 530}
    with pytest.raises(ValueError, match="flow mismatch"):
        wenta.solve(**data)


@pytest.mark.parametrize(
    "extra,error",
    [
        ({"4": ("tap", "b")}, "Duplicate"),
        ({"4": ("c", "d")}, "Disconnected"),
        ({"4": ("c", "d"), "5": ("d", "c")}, "cycle"),
        ({"4": ("tap", "c")}, "inventory"),
        ({"4": ("tap", "ahu")}, "reversed"),
    ],
)
def test_ambiguous_or_unserved(extra, error):
    d = specimen()
    with pytest.raises(ValueError, match=error):
        wenta.propagate(d["root"], d["links"] | extra, d["terminals"])


def test_curve_limits_and_power():
    points = [[0.2, 120], [0.4, 80]]
    assert wenta.margin(points, 0.25, 100) == pytest.approx(10)
    assert wenta.margin(points, 0.4, 100) == -20
    assert wenta.margin(points, 0.401, 10) is None
    assert wenta.power_w(0.25, 100, 0.5) == 50
    for invalid in [0, -1, 1.01, float("nan")]:
        with pytest.raises(ValueError):
            wenta.power_w(0.25, 100, invalid)
    with pytest.raises(ValueError):
        wenta.margin(points + [[0.4, 70]], 0.2, 90)
    with pytest.raises(ValueError):
        wenta.balancing_zeta(10, 9, 0, 1.2)
