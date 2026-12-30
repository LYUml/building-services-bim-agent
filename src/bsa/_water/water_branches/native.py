"""Verify the selected tree as a steady, fixed-head EPANET 2.2 network."""

from math import isclose

from bsa import epanet, work_area
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash


def inputs(grid, tree, data, result):
    first = grid.sources[tree["source"]]["node"]
    xyz = grid.xyz
    source = dict(source="duty")
    demand = []
    for key, item in sorted(tree["nodes"].items()):
        if key == first:
            continue
        terminal = item["kind"] == "terminal"
        q = item["connection"]["flow_l_s"] if terminal else 0.0
        demand.append(dict(id=key, elevation_m=xyz[key][2], diagram_xy=list(xyz[key][:2]),
                           demand_m3_s=q / 1000, minimum_acceptable_pressure_head_m=data["terminal_head_m"]
                           if terminal else 0, minimum_delivered_fraction=1, **source))
    links = []
    for original, section in zip(tree["runs"], result["segments"], strict=True):
        links.append({
            "from": original["a"], "to": original["b"], "source": "duty",
            "maximum_velocity_m_s": data["max_velocity_m_s"],
            **{k: section[k] for k in ("id", "diameter_m", "roughness_m", "minor_k", "length_m")},
        })
    return epanet.validate(dict(
        name="Floor water at " + tree["source"], model=epanet.MODEL, pressure_basis=epanet.PRESSURE,
        coordinate_basis=epanet.COORDINATES,
        sources=dict(duty=data["source"] + " " + data["supply"][result["supply"]]["source"],
                     solver="BSA examples/epanet-elbow numerical tolerances for this verification."),
        fluid=dict(relative_viscosity=data["relative_viscosity"], specific_gravity=1, **source),
        hydraulics=dict(demand_model="DDA", minimum_pressure_head_m=0,
                        required_pressure_head_m=data["terminal_head_m"], pressure_exponent=.5, **source),
        solver=dict(source="solver", max_trials=100, accuracy=1e-6, head_tolerance_m=1e-4,
                    flow_tolerance_m3_s=1e-8, velocity_tolerance_m_s=1e-4,
                    energy_absolute_tolerance_m=1e-4, energy_relative_tolerance=1e-5,
                    mass_tolerance_m3_s=1e-7, demand_tolerance_m3_s=1e-7, max_runtime_s=120),
        reservoirs=[dict(id=first, head_m=xyz[first][2] + result["source_head_m"],
                         connection_elevation_m=xyz[first][2], diagram_xy=list(xyz[first][:2]), **source)],
        junctions=demand, pipes=links, pumps=[],
    ))


def _check(folder, spec, verify):
    saved = folder / "boundary.json"
    native = folder / "epanet"
    if not verify:
        folder.mkdir(parents=True, exist_ok=False)
        dump_json(saved, spec)
        return epanet.run(saved, native)
    if load_json(saved) != spec:
        raise ValueError("Water boundary or measurements changed")
    reference = load_json(native / "water.json")
    with work_area.scratch() as root:
        actual = epanet.run(saved, root / "epanet")
        for key in ("input_sha256", "runtime", "source_data", "pipes", "junctions", "checks",
                    "reservoir_demands_m3_s", "mass_residuals_m3_s", "calculated_checks_pass"):
            if key not in actual or actual[key] != reference[key]:
                raise ValueError(f"Water simulation replay changed {key}")
        for filename in ("raw.json", "link-flowrate.csv", "node-pressure.csv"):
            if file_hash(root / "epanet" / filename) != file_hash(native / filename):
                raise ValueError("Water engine data changed")
    if {p.name: file_hash(p) for p in native.iterdir() if p.name != "water.json"} != reference["artifacts"]:
        raise ValueError("Changed EPANET files")
    return reference


def replay(grid, tree, data, result, folder, *, verify=False):
    spec = inputs(grid, tree, data, result)
    report = _check(folder, spec, verify)
    if not report["calculated_checks_pass"]:
        raise ValueError("EPANET did not confirm this water duty: " + str(report.get("checks", report.get("engine_error"))))
    q = {k["id"]: k["flow_m3_s"] for k in report["pipes"]}
    for pipe in result["segments"]:
        if not isclose(q[pipe["id"]], pipe["flow_m3_s"], rel_tol=0, abs_tol=spec["solver"]["flow_tolerance_m3_s"]):
            raise ValueError("EPANET flow differs at " + pipe["id"])
    heads = {j["id"]: j["static_pressure_head_m"] for j in report["junctions"]}
    gaps = {}
    for room, key in tree["outlets"].items():
        observed = heads[grid.terminals[key]["node"]]
        gaps[room] = abs(observed - result["terminal_head_m"][room])
    if max(gaps.values()) > spec["solver"]["head_tolerance_m"]:
        raise ValueError("EPANET terminal head changed")
    return dict(source=tree["source"], terminal_head_difference_m=gaps, checks=report["checks"],
                runtime_version=report["runtime"]["engine_version"])
