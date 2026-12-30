"""Recalculate the entire branched network at every requested operating duty."""

from math import ceil, fsum, isclose, pi

from bsa import network
from bsa.service_routes import branches


def section_ids(config, tree, sizing):
    return branches.sections(tree, config["sizing"][sizing], "flow_l_s", "through_l_s")


def segments(grid, config, tree, codes):
    loss = config["losses"]
    result = []
    for i, (run, code) in enumerate(zip(tree["runs"], codes, strict=True), 1):
        ref = branches.loss_reference(grid, tree, run)
        size = config["sections"][code]
        result.append({
            "id": f'{tree["source"]}-D{i:03d}', "from": run["a"], "to": run["b"],
            "diameter_m": size["inside_m"], "length_m": run["length_m"],
            "roughness_m": loss["roughness_m"], "max_velocity_m_s": loss["max_velocity_m_s"],
            "minor_k": loss[ref], "source": "budget", "loss_reference": ref,
            "section": code, "outer_m": size["outer_m"],
        })
    return result


def _project(grid, config, tree, data, fraction, available):
    losses = config["losses"]
    nodes = []
    for uid, item in sorted(tree["nodes"].items()):
        end = item["kind"] == "terminal"
        nodes.append(dict(
            id=uid, source="duty", elevation_m=grid.xyz[uid][2],
            demand_m3_s=item["connection"]["flow_l_s"] * fraction / 1000 if end else 0,
            required_total_pressure_pa=losses["terminal_pa"] if end else 0,
        ))
    return dict(
        name=tree["source"] + " supply", model="steady incompressible circular tree",
        sources=dict(budget=losses["source"], duty=config["source"]),
        fluid=dict(config["fluid"], source="duty"), nodes=nodes, segments=data,
        supply=dict(node=grid.sources[tree["source"]]["node"], source="budget", total_pressure_pa=available),
    )


def _case(grid, config, tree, data, fan, control, fraction, fixed=None):
    loss = config["losses"]
    available = max(0, fan["available_pa"] - loss["upstream_pa"])
    project = _project(grid, config, tree, data, fraction, available)
    result = network.calculate(project)
    expected = {s["id"]: r["flow_l_s"] for s, r in zip(data, tree["runs"], strict=True)}
    for segment in result["segments"]:
        if not isclose(segment["flow_m3_s"] * 1000, expected[segment["id"]] * fraction, abs_tol=1e-8):
            raise ValueError("Route flow and independently accumulated withdrawal disagree")
    if not result["calculated_checks"]["flow_continuity"]:
        raise ValueError("Network flow continuity mismatch")
    need = result["required_source_total_pressure_pa"] + loss["upstream_pa"]
    command = need + control["reserve_pa"] if fixed is None else fixed
    step = control.get("step_pa")
    if step and fixed is None:
        command = ceil((command - 1e-10) / step) * step
    q = result["supply_flow_m3_s"]
    power = q * command / fan["efficiency"]
    errors = []
    if not result["calculated_checks"]["velocity"]:
        errors.append("velocity limit")
    if command + 1e-8 < need:
        errors.append("insufficient pressure command")
    if command > fan["available_pa"] + 1e-8:
        errors.append("pressure limit")
    if q * 1000 > fan["flow_limit_l_s"] + 1e-8:
        errors.append("flow limit")
    if power > fan["input_limit_w"] + 1e-8:
        errors.append("electrical input limit")
    margin = command - loss["upstream_pa"] - available
    balance = {n["id"]: n["pressure_margin_pa"] + margin for n in result["nodes"] if n["demand_m3_s"] > 0}
    if not isclose(min(balance.values()), command - need, abs_tol=1e-7):
        raise ValueError("Critical duty and terminal residual disagree")
    return dict(required_pa=need, command_pa=command, fan_w=power, flow_l_s=q * 1000,
                pressure_margin_pa=fan["available_pa"] - command,
                terminal_surplus_pa=balance, errors=errors, network_at_budget=result)


def evaluate(grid, config, tree, codes, fan_id, control_id, *, measured=None):
    data = segments(grid, config, tree, codes)
    if measured is not None:
        for seg in data:
            actual = measured[seg["id"]]
            if not isclose(actual["diameter_m"], seg["diameter_m"], rel_tol=0, abs_tol=1e-8):
                raise ValueError("Saved diameter disagrees with the costed section")
            seg.update(diameter_m=actual["diameter_m"], length_m=actual["length_m"])
    control = config["controls"][control_id]
    fan = config["fans"][fan_id]
    design = _case(grid, config, tree, data, fan, control, 1)
    errors = list(design["errors"])
    bins = {}
    fixed = design["command_pa"] if control["mode"] == "fixed" else None
    for name, spec in config["operation"].get("bins", {}).items():
        fraction = spec["fraction"]
        result = design if fraction == 1 else _case(grid, config, tree, data, fan, control, fraction, fixed)
        bins[name] = dict(result, kwh=result["fan_w"] * spec["hours"] / 1000, hours=spec["hours"])
        if fraction != 1:
            errors.extend(f"{name} {item}" for item in result["errors"])
    return dict(
        segments=data, fan=fan_id, control=control_id, design=design, bins=bins,
        surface_m2=fsum(pi * s["diameter_m"] * s["length_m"] for s in data),
        peak_velocity_m_s=max(s["velocity_m_s"] for s in design["network_at_budget"]["segments"]),
        failures=[tree["source"] + " " + msg for msg in errors],
    )
