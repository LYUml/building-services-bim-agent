"""Shared feeder and branch calculations for single-phase zone service points."""

from math import fsum, isclose

from bsa.electrical_paths import calculate_paths
from bsa.design_inputs import identifier, keys, number
from bsa.service_routes import branches


def validate(data, grid):
    keys(data, ("source", "supply_voltage_v", "power_factor", "max_vd_percent", "phase",
                "source_limit_a", "sections", "sizing"), "electrical network")
    if grid.duty_key != "electrical_kw":
        raise ValueError("Electrical routing requires connected electrical kW")
    identifier(data["source"], "electrical basis")
    if data["phase"] not in ("L1", "L2", "L3"):
        raise ValueError("Declare a single-phase supply")
    for k in ("supply_voltage_v", "max_vd_percent", "source_limit_a", "power_factor"):
        number(data[k], k, positive=True)
    if data["power_factor"] > 1 or data["max_vd_percent"] > 100:
        raise ValueError("Invalid power factor or drop target")
    properties = ("breaker_a", "tabulated_ampacity_a", "correction_factor", "vd_mv_a_m",
                  "loop_resistance_ohm_m", "outer_m")
    for name, item in branches.options(data["sections"], "cable sections").items():
        keys(item, properties, name)
        for k in properties:
            number(item[k], name + " " + k, positive=True)
        if item["correction_factor"] > 1 or item["outer_m"] > grid.diameter:
            raise ValueError("Check correction factor and cable reservation")
    for bands in branches.options(data["sizing"], "cable sizing").values():
        branches.schedule(bands, data["sections"], "through_kw", fsum(grid.demand.values()))


def _project(grid, tree, data, paths, segments):
    basis = data["source"]
    origin = grid.sources[tree["source"]]["node"]
    feeders, devices, circuits, links = [], [], [], {}
    for seg, run in zip(segments, tree["runs"], strict=True):
        if len(seg["rooms"]) > 1:
            feeders.append(dict(id=seg["id"], from_node=run["a"], to_node=run["b"],
                                route_length_m=seg["length_m"], vd_mv_a_m=seg["vd_mv_a_m"], source=basis))
    for room, path in paths.items():
        end = tree["outlets"][room]
        point = grid.terminals[end]["node"]
        dedicated = [i for i in path if len(segments[i]["rooms"]) == 1]
        if not dedicated or len({segments[i]["section"] for i in dedicated}) != 1:
            raise ValueError("Expected a uniform dedicated radial after the last distribution point")
        first = dedicated[0]
        circuit = "C-" + end
        links[circuit] = tree["runs"][first]["a"]
        rating = data["sections"][segments[first]["section"]]
        devices.append(dict(id=room, circuit=circuit, electrical_kw=grid.demand[room],
                            power_factor=data["power_factor"], x_m=grid.xyz[point][0],
                            y_m=grid.xyz[point][1], source="basis"))
        circuits.append(dict(
            id=circuit, phase=data["phase"], demand_factor=1, source="basis",
            route_length_m=fsum(segments[i]["length_m"] for i in dedicated),
            max_vd_percent=data["max_vd_percent"],
            **{k: rating[k] for k in ("breaker_a", "tabulated_ampacity_a", "correction_factor", "vd_mv_a_m")},
        ))
    project = dict(name="Zone service " + tree["source"], supply_voltage_v=data["supply_voltage_v"],
                   circuits=circuits, devices=devices, sources=dict(basis=basis))
    topology = dict(source=basis, schema_version=1, installation_origin=origin,
                    method="single_phase_scalar_radial", feeders=feeders, circuit_from_node=links)
    return project, topology


def evaluate(grid, tree, data, sizing, measured=None):
    paths, loads = branches.downstream(grid, tree)
    codes = branches.sections(tree, data["sizing"][sizing], "electrical_kw", "through_kw")
    amps_per_kw = 1000 / (data["supply_voltage_v"] * data["power_factor"])
    failures, segments = [], []
    for i, (run, code) in enumerate(zip(tree["runs"], codes, strict=True)):
        mark = f'E-{tree["source"]}-D{i + 1:03d}'
        rating = data["sections"][code]
        outer, straight = rating["outer_m"], run["length_m"]
        if measured is not None:
            outer, straight = measured[mark]
            if not isclose(outer, rating["outer_m"], abs_tol=1e-8, rel_tol=0):
                raise ValueError("Measured cable section changed at " + mark)
        # Each intermediate box extends half the reserve from its centre.
        # Count the conductor to its centre on both sides. No slack, bend
        # allowance or equipment-side terminations are assumed.
        inside = sum(grid.diameter / 2 for node in (run["a"], run["b"])
                     if "connection" not in tree["nodes"][node])
        length = straight + inside
        ib = run["electrical_kw"] * amps_per_kw
        iz = rating["tabulated_ampacity_a"] * rating["correction_factor"]
        breaker = rating["breaker_a"]
        if not ib <= breaker <= iz:
            failures.append(mark + " fails operating current and protection allowance")
        vd = length * ib * rating["vd_mv_a_m"] / 1000
        resistance = length * rating["loop_resistance_ohm_m"]
        segments.append(dict(id=mark, section=code, length_m=length, outer_m=outer, rooms=loads[i],
                             straight_m=straight, junction_allowance_m=inside,
                             connected_kw=run["electrical_kw"], design_a=ib, effective_ampacity_a=iz,
                             breaker_a=breaker, vd_mv_a_m=rating["vd_mv_a_m"], voltage_drop_v=vd,
                             loop_ohm=resistance, design_loss_w=ib ** 2 * resistance))
    project, topology = _project(grid, tree, data, paths, segments)
    study = calculate_paths(project, topology)
    if not study["branch_calculation"]["calculated_checks_pass"]:
        failures.append(tree["source"] + " failed branch calculation")
    for item in study["paths"]:
        room, = item["device_ids"]
        summed = fsum(segments[i]["voltage_drop_v"] for i in paths[room])
        if not isclose(summed, item["total_voltage_drop_v"], abs_tol=1e-9):
            raise ValueError("Physical cable runs disagree with the feeder and branch calculation")
        if item["total_voltage_drop_percent"] > data["max_vd_percent"]:
            failures.append(room + " exceeds whole-path voltage drop target")
    total_a = fsum(grid.demand[room] for room in paths) * amps_per_kw
    if total_a > data["source_limit_a"]:
        failures.append(tree["source"] + " exceeds declared current at origin")
    return dict(
        segments=segments, project=project, topology=topology, study=study, full_load_a=total_a,
        max_drop_percent=max(i["total_voltage_drop_percent"] for i in study["paths"]),
        design_loss_w=fsum(s["design_loss_w"] for s in segments), failures=failures,
    )
