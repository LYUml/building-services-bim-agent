"""Select controlled fans and resize series air paths against a common curve.

The pressure rise and power are estimates at the specified volume. Each
candidate is an interchangeable drive and wheel in the stated cabinet.
No controller response, field airflow or motor efficiency map is inferred.
"""

from bisect import bisect_right
import math

from . import air_circuit, design_fields, fan_curve, wenta


class FanSelectionError(ValueError):
    """Preserve which check excluded the last eligible drive in a layout."""

    def __init__(self, stage, tag, trials):
        self.stage = stage
        reasons = ", ".join(k + " " + v["rejected"] for k, v in trials.items())
        super().__init__(f"No supported fan {stage} at {tag} / {reasons}")


def _data(row, keys, optional=""):
    design_fields.fields(row, keys + " basis source", optional)
    if (
        row["basis"] not in ("catalogue", "brief", "assumption")
        or not isinstance(row["source"], str)
        or not row["source"].strip()
    ):
        raise ValueError("Supply the basis and source of the fan or control data")


def _option(name, spec):
    design_fields.identity(name)
    _data(spec, "curve efficiency minimum_speed_ratio input_limit_w")
    points = spec["curve"]
    if not isinstance(points, list) or any(
        not isinstance(p, list) or len(p) != 2 for p in points
    ):
        raise ValueError("Expected full-speed [m3/s, Pa] fan data")
    wenta.margin(points, 0, 0)
    if any(a[1] < b[1] for a, b in zip(points, points[1:])):
        raise ValueError("Use a falling fan curve outside the stall region")
    for key in ("minimum_speed_ratio", "efficiency"):
        if wenta.number(spec[key], name + " " + key, positive=True) > 1:
            raise ValueError("Expected a fraction for " + key)
    wenta.number(spec["input_limit_w"], name + " input limit", positive=True)


def validate(fan, density, tag):
    _data(
        fan,
        "circuits pressure_basis control rho added_filter_pa options",
        "minimum_retained_fraction",
    )
    if "minimum_retained_fraction" in fan:
        if (
            wenta.number(
                fan["minimum_retained_fraction"],
                "retained terminal fraction",
                positive=True,
            )
            > 1
        ):
            raise ValueError("Minimum retained fraction must not exceed one")
    if (
        fan["pressure_basis"] != "path_total_pa"
        or fan["control"] != "variable_speed_constant_volume"
        or wenta.number(fan["rho"], "curve density", positive=True) != density
    ):
        raise ValueError(
            "Require common density, total pressure and variable-speed control"
        )
    wenta.number(fan["added_filter_pa"], tag + " filter increment")
    options = fan["options"]
    if (
        not isinstance(options, dict)
        or not options
        or len({design_fields.identity(k) for k in options}) != len(options)
    ):
        raise ValueError("Provide distinct interchangeable fan options")
    for name, spec in options.items():
        _option(name, spec)


def _connections(source, plan, tag, fan, covered):
    design_fields.identity(tag)
    validate(fan, source["limits"]["rho"], tag)
    keys = fan["circuits"]
    if (
        not isinstance(keys, list)
        or not 1 <= len(keys) <= 2
        or any(not isinstance(k, str) or k not in plan["pressure"] for k in keys)
        or len(set(keys)) != len(keys)
        or covered.intersection(keys)
    ):
        raise ValueError("Assign each circuit to one fan only")

    unit = source["circuits"][keys[0]]["unit"]
    if len(keys) == 2:
        sides = plan["unit_m3h"][unit]
        if (
            source["circuits"][keys[1]]["unit"] != unit
            or len(sides) != 2
            or len(sides.keys() & {"S", "EA"}) != 1
            or max(sides.values()) - min(sides.values()) > 1e-7
        ):
            raise ValueError(
                "Series fan needs equal inlet and outlet flow without mixing"
            )
    covered.update(keys)
    return unit


def _allocate(frontiers, minimum, maximum):
    """Minimise added straight surface for one or two series trees.

    Each frontier has strictly decreasing cost as pressure increases.
    For a given first tree use the cheapest feasible point on the second.
    """
    second = frontiers[1] if len(frontiers) == 2 else [(0.0, 0.0, ())]
    heads = [r[0] for r in second]
    best = None
    for a, cost, _ in frontiers[0]:
        i = bisect_right(heads, maximum - a + 1e-9) - 1
        if i < 0:
            break
        b, extra, _ = second[i]
        if a + b < minimum - 1e-9:
            continue
        score = (cost + extra, a + b, a, b)
        if best is None or score < best:
            best = score
    return best


def _match(spec, flow, frontiers, increment, reserve):
    curve = spec["curve"]
    head = wenta.margin(curve, flow, 0)
    if head is None:
        return dict(rejected="volume outside full-speed curve")
    power_head = spec["input_limit_w"] * spec["efficiency"] / flow
    usable = min(head, power_head) - reserve - increment
    lower = max(flow / curve[-1][0], spec["minimum_speed_ratio"])
    minimum = lower**2 * wenta.margin(curve, min(flow / lower, curve[-1][0]), 0)
    best = _allocate(frontiers, minimum, usable)
    if best is None:
        if sum(f[0][0] for f in frontiers) <= usable + 1e-9:
            return dict(
                rejected="clean duty below controllable range on minimum-surface options"
            )
        return dict(
            rejected="pressure or input limit at loaded duty",
            shortfall_pa=sum(f[0][0] for f in frontiers) - usable,
        )
    area, clean, *targets = best
    result = dict(
        added_m2=area,
        targets_pa=targets[: len(frontiers)],
        full_speed_pa=head,
        input_limit_pa=power_head,
        spare_pa=usable - clean,
    )
    for state, duty in (("clean", clean), ("loaded", clean + increment)):
        ratio = fan_curve.speed_ratio(curve, flow, duty)
        if ratio is None or ratio < spec["minimum_speed_ratio"] - 1e-9:
            return dict(rejected=state + " duty outside controllable speed range")
        result[state] = dict(
            pressure_pa=duty,
            speed_ratio=ratio,
            electric_w=wenta.power_w(flow, duty, spec["efficiency"]),
        )
    return result


def select(source, plan, tag, fan, unit, available):
    keys = fan["circuits"]
    studies = [plan["pressure"][k] for k in keys]
    q = studies[0]["final"]["q_m3h"]
    reserve = math.fsum(a.get("reserve_pa", 0) for a in studies)
    increment = fan["added_filter_pa"]
    frontiers = []
    for key, study in zip(keys, studies, strict=True):
        bound = study["available_pa"] - study.get("reserve_pa", 0)
        eligible = [t for t in available[key] if t[0] <= bound + 1e-9]
        if not eligible:
            raise ValueError("No permitted circuit pressure for " + key)
        frontiers.append(eligible)
    trials = {
        name: _match(data, q / 3600, frontiers, increment, reserve)
        for name, data in fan["options"].items()
    }
    feasible = [
        (r["loaded"]["electric_w"], r["clean"]["electric_w"], r["added_m2"], name)
        for name, r in trials.items()
        if "rejected" not in r
    ]
    if not feasible:
        raise FanSelectionError("on the sizing frontier", tag, trials)
    from . import routed_response

    initial = math.fsum(s["final"]["required_pa"] for s in studies)
    # Replay each proposed pair of bores in isolation. A failed drive must
    # not change the pressure records used to try the next curve.
    for *_, name in sorted(feasible):
        choice = trials[name]
        pressures, ducts = {}, {}
        for key, cap in zip(keys, choice["targets_pa"], strict=True):
            # Preserve the selected bores. Rounding a marginal path into a new
            # deficit can otherwise switch the optimum on the second solve.
            bores = next(dict(r[2]) for r in available[key] if r[0] == cap)
            runs, proof, _ = air_circuit.circuit(
                key,
                source["circuits"][key],
                plan["nodes"],
                source["limits"],
                selected=bores,
            )
            if abs(proof["final"]["required_pa"] - cap) > 1e-7:
                raise ValueError("Fan pressure replay changed at " + key)
            pressures[key] = proof
            ducts.update(runs)
        candidate = dict(
            unit=unit,
            circuits=keys,
            selected=name,
            control_basis=fan["basis"],
            curve_basis=fan["options"][name]["basis"],
            q_m3h=q,
            reserve_pa=reserve,
            initial_clean_pa=initial,
            added_filter_pa=increment,
            candidates=trials,
            field_verified=False,
            **choice,
        )
        if "minimum_retained_fraction" in fan:
            trial = dict(plan, pressure=pressures, ducts=ducts)
            try:
                result = routed_response.check(source, trial, tag, candidate)
            except ValueError as error:
                choice["rejected"] = str(error)
                continue
            choice["retained_fraction"] = min(result["retained"].values())
            candidate["minimum_retained_fraction"] = fan["minimum_retained_fraction"]
        plan["pressure"].update(pressures)
        plan["ducts"].update(ducts)
        return candidate
    raise FanSelectionError("under filter loading", tag, trials)


def apply(source, plan, frontiers):
    fans = source["fans"]
    if (
        not isinstance(fans, dict)
        or not fans
        or len({design_fields.identity(k) for k in fans}) != len(fans)
    ):
        raise ValueError("Expected distinct fan groups")
    covered = set()
    groups = {}
    for tag, fan in sorted(fans.items()):
        unit = _connections(source, plan, tag, fan, covered)
        r = select(source, plan, tag, fan, unit, frontiers)
        groups[tag] = r
        plan["nodes"][unit]["selection"] += (
            f" | {tag} {r['selected']} {r['q_m3h']:.1f} m3/h"
            f" {r['clean']['speed_ratio']:.1%}/{r['loaded']['speed_ratio']:.1%} clean/loaded"
        )
    if covered != plan["pressure"].keys():
        raise ValueError("Every circuit needs a fan group")
    plan["fans"] = groups
