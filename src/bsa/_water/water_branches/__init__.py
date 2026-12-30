"""Prescribed withdrawals, a static head budget and an explicit external booster duty."""

from math import fsum, isclose, pi

from bsa.epanet_energy import pipe_loss
from bsa.design_inputs import identifier, keys, number
from bsa.service_routes import branches

__all__ = ["validate", "evaluate"]


def validate(data, grid):
    keys(data, ("source", "roughness_m", "relative_viscosity", "max_velocity_m_s", "entry_k",
                "elbow_k", "tee_through_k", "tee_turn_k", "terminal_head_m", "inlet_head_m",
                "hour_endings", "sections", "sizing", "supply"), "water branch study")
    if grid.duty_key != "flow_l_s":
        raise ValueError("Water service requires volumetric duties")
    identifier(data["source"], "water assumptions")
    for k in ("roughness_m", "entry_k", "elbow_k", "tee_through_k", "tee_turn_k", "inlet_head_m"):
        number(data[k], k, minimum=0)
    for k in ("max_velocity_m_s", "relative_viscosity", "terminal_head_m"):
        number(data[k], k, positive=True)
    hours = data["hour_endings"]
    if (data["relative_viscosity"] <= .001 or not isinstance(hours, list) or not hours
            or any(type(n) is not int or not 1 <= n <= 24 for n in hours) or len(hours) != len(set(hours))):
        raise ValueError("Check EPANET relative viscosity and operating hours")
    for name, item in branches.options(data["sections"], "water sections").items():
        keys(item, ("inside_m", "outer_m"), name)
        d = number(item["inside_m"], name, positive=True)
        if not data["roughness_m"] * 20 < d <= number(item["outer_m"], name) <= grid.diameter:
            raise ValueError("Check water roughness, bore and reservation")
    for bands in branches.options(data["sizing"], "water sizes").values():
        branches.schedule(bands, data["sections"], "through_l_s", fsum(grid.demand.values()))
    for name, option in branches.options(data["supply"], "water head sources").items():
        keys(option, ("boost_m", "wire_to_water", "limit_l_s", "source"), name)
        identifier(option["source"], name)
        number(option["boost_m"], "incremental static head", minimum=0)
        number(option["limit_l_s"], name, positive=True)
        if number(option["wire_to_water"], "booster efficiency", positive=True) > 1:
            raise ValueError("Booster efficiency exceeds unity")


def evaluate(grid, tree, data, sizing, supply, measured=None, *, days=365):
    if type(days) is not int or days not in (365, 366):
        raise ValueError("Expected a complete operating year")
    paths, rooms = branches.downstream(grid, tree)
    codes = branches.sections(tree, data["sizing"][sizing], "flow_l_s", "through_l_s")
    design = data["supply"][supply]
    initial = data["inlet_head_m"] + design["boost_m"]
    segments, failures = [], []
    for i, (run, code) in enumerate(zip(tree["runs"], codes, strict=True)):
        mark = f'W-{tree["source"]}-D{i + 1:03d}'
        section = data["sections"][code]
        d, length = section["inside_m"], run["length_m"]
        if measured is not None:
            d, length = measured[mark]
            if not isclose(d, section["inside_m"], abs_tol=1e-8, rel_tol=0):
                raise ValueError("Measured water pipe section changed at " + mark)
        k = branches.loss_reference(grid, tree, run)
        q = run["flow_l_s"] / 1000
        v = 4 * q / (pi * d * d)
        pipe = dict(id=mark, section=code, diameter_m=d, outer_m=section["outer_m"], length_m=length,
                    roughness_m=data["roughness_m"], minor_k=data[k], reference=k,
                    velocity_m_s=v, rooms=rooms[i], flow_m3_s=q)
        losses = pipe_loss(pipe, q, data["relative_viscosity"])
        segments.append(dict(**pipe, **losses))
        if v > data["max_velocity_m_s"]:
            failures.append(mark + " exceeds water velocity target")
    heads = {room: initial - fsum(segments[i]["model_head_loss_m"] for i in branch)
             for room, branch in paths.items()}
    for room, h in heads.items():
        if h < data["terminal_head_m"]:
            failures.append(room + " below required residual water head")
    total = fsum(grid.demand[room] for room in paths)
    if total > design["limit_l_s"] + 1e-10:
        failures.append(tree["source"] + " exceeds water connection flow")
    # Water at specific gravity 1, kg/s numerically equals L/s on this basis.
    # The booster is outside the floor pipe scope. Its specified pressure rise
    # applies only at the declared simultaneous steady flow.
    hydraulic_w = total * 9.80665 * design["boost_m"]
    input_w = hydraulic_w / design["wire_to_water"]
    return dict(
        supply=supply, segments=segments, flow_l_s=total, terminal_head_m=heads, source_head_m=initial,
        min_head_margin_m=min(heads.values()) - data["terminal_head_m"], hydraulic_w=hydraulic_w,
        booster_w=input_w, electricity_kwh=input_w * days * len(data["hour_endings"]) / 1000,
        water_m3=total * 3.6 * days * len(data["hour_endings"]), failures=failures,
    )
