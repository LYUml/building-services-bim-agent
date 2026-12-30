"""Rank unit placements for one room after sizing the selected pair."""

from bsa.air_coverage import SightGrid
from bsa.field import spaces
from bsa.unit_selection import capacity
from bsa.unit_selection.capacity import choose

from . import placement, products
from .air_path import performance
from .thermal_loads import duty


def solve(r, b, obstacles=()):
    load = duty(r, b)
    device = choose(load, b, r)
    p = spaces.polygon(r)
    profile = products.for_indoor(device[0])
    free, avoided = placement.available(p, r, obstacles)
    sight = SightGrid(p)
    plans = []
    for cost, span, coords, access in placement.trials(free, device, b["limits"], profile):
        result = performance(r, b, device, coords, sight=sight)
        score = placement.score(cost, span, result)
        plans.append(dict(score=score, coords=coords, **access, **result))
    if not plans:
        raise ValueError("No valid installation strip")
    plans.sort(key=lambda v: (not v.get("access_both_hands", True), v["score"]))
    row = dict(
        key=r["key"],
        room=r["id"],
        indoor=device[0],
        outdoor=device[1],
        q_lps=device[5],
        diameter_mm=device[8],
        **load,
        **plans[0],
        alternatives=plans[1:3],
        avoided_obstacles=avoided,
    )
    if profile:
        required = capacity.targets(load, b["loads"]["margin"])
        row["product_screen"] = profile.proposal(r, b, row, required)
    return row
