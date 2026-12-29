"""Check actual command increments on the seven-room AC026 simulation grids."""

import argparse
from decimal import Decimal
from itertools import product
import json
from pathlib import Path

if __package__:
    from .controls import best, compare, observe, read_grid, require, speed_tradeoff
else:
    from controls import best, compare, observe, read_grid, require, speed_tradeoff


REFERENCE = ((23.,) * 7, (24.5,) * 7)


def fits(commands, step):
    """A grid anchored on 0 C. A tenth of a degree does not include 24.75 C."""
    increment = Decimal(step)
    return all(Decimal(str(t)) % increment == 0 for group in commands for t in set(group))


def room_cooling_keys():
    keys = set()
    for last, pair, sensitive in product((23., 23.5), (22.5, 23.), (24., 24.5)):
        heat = (23., 23., pair, 23., 23., pair, last)
        for a, b, c, d, e in product((24.5, 25.), repeat=5):
            keys.add((heat, (a, b, c, d, sensitive, e, sensitive)))
    return keys


def screen(table, half=False, *, targeted=False, individual=False):
    if individual:
        return compare_steps(table, room_cooling_keys(), ["0.5"])
    if targeted:
        # Z007, the Z003/Z006 pair, and the four other rooms have separate setpoints.
        groups = product((22.5, 23., 23.5), repeat=3)
        heating = ((r, r, p, r, r, p, z) for z, p, r in groups)
    else:
        heating = product((22.5, 23.) if half else (22.8, 23.), repeat=7)
    cooling = (24., 24.5, 25., 25.5) if half or targeted else (24., 24.5, 24.75, 25., 25.5)
    keys = {(h, (a, a, a, a, b, a, b)) for h in heating for a, b in product(cooling, repeat=2)}
    steps = ["0.5"] if half or targeted else ["1", "0.5", "0.25", "0.1", "all"]
    return compare_steps(table, keys, steps)


def compare_steps(table, keys, steps):
    require(table.keys() == keys, "Unexpected setpoints, partition or incomplete controller grid")
    feasible = {k: observe(v) for k, v in table.items() if v[1]["feasible"]}
    require(REFERENCE in feasible, "The reference must pass both speeds")
    reference = feasible[REFERENCE]
    cap = reference["electricity_kwh"]
    tests = {}
    for step in steps:
        available = {k for k in table if step == "all" or fits(k, step)}
        valid = [v for k, v in feasible.items() if k in available]
        allowed = [v for v in valid if v["electricity_kwh"] <= cap]
        result = dict(combinations=len(available), feasible=len(valid), under_cap=len(allowed))
        if allowed:
            trade = speed_tradeoff(allowed)
            selected = best(allowed, "primary")
            robust = next(v for v in allowed if v["id"] == trade["minimax"])
            result.update(selected=selected, minimax=robust, minimax_gap=trade["worst_gaps"][robust["id"]],
                          primary_change=selected["primary"] - reference["primary"],
                          sensitivity_change=selected["sensitivity"] - reference["sensitivity"])
        tests[step] = result
    return dict(reference=reference, steps=tests)


def check(root, include_half, include_targeted=False, include_individual=False):
    include_targeted = include_targeted or include_individual
    first, inputs, digest = read_grid(root / "seasonal-zones", 3200)
    report = {"seasonal-zones": dict(ledger_sha256=digest, **screen(first))}
    if include_half or include_targeted:
        second, sources, second_digest = read_grid(root / "half-degree", 2048)
        require(sources == inputs, "Different engine, survey or weather")
        report["half-degree"] = dict(ledger_sha256=second_digest, **screen(second, True))
        report["shared"] = compare(first, second, 16)
    if include_targeted:
        third, sources, third_digest = read_grid(root / "targeted", 432)
        require(sources == inputs, "Different engine, survey or weather")
        report["targeted"] = dict(ledger_sha256=third_digest, **screen(third, targeted=True))
        report["targeted_shared"] = dict(original=compare(first, third, 16), half_degree=compare(second, third, 128))
    if include_individual:
        fourth, sources, fourth_digest = read_grid(root / "room-cooling", 256)
        require(sources == inputs, "Different engine, survey or weather")
        report["room-cooling"] = dict(ledger_sha256=fourth_digest, **screen(fourth, individual=True))
        report["room_cooling_shared"] = dict(
            original=compare(first, fourth, 4), half_degree=compare(second, fourth, 8),
            targeted=compare(third, fourth, 16))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Parent of the AC026 studies")
    parser.add_argument("--half-degree", action="store_true", help="Also check the new setpoints and all overlaps")
    parser.add_argument("--targeted", action="store_true", help="Check all three grids including shared heat controls")
    parser.add_argument("--room-cooling", action="store_true", help="Also check all five independent cooling commands")
    args = parser.parse_args()
    result = check(args.root, args.half_degree, args.targeted, args.room_cooling)
    print(json.dumps(result, allow_nan=False, indent=2))
