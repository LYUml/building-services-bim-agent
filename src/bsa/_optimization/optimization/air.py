"""Discrete air-side design and fan pressure control on measured supply runs."""

from math import fsum, isclose, pi

from .. import network
from ..readback.codec import dump_json, load_json
from . import air_model
from .policy import identifier, keys, number, table


def _sizes(groups, segments):
    covered = set()
    for group, spec in table(groups, "size groups").items():
        keys(spec, ("options", "baseline", "source"), group)
        identifier(spec["source"], "size assumption")
        options = table(spec["options"], group)
        baseline = identifier(spec["baseline"], "baseline size")
        if baseline not in options:
            raise ValueError("Missing reference size")
        members = table(options[baseline], "segment selections")
        if covered.intersection(members) or not members.keys() <= segments.keys():
            raise ValueError("Design groups must partition the observed ducts")
        covered.update(members)
        for choice, sizes in options.items():
            for uid, d in keys(sizes, members, choice).items():
                number(d, "bore in m", positive=True)
                if choice == baseline and not isclose(d, segments[uid]["diameter_m"], abs_tol=1e-9):
                    raise ValueError("Baseline diameter differs from source")
    keys(segments, covered, "Duct coverage")


def _validate(config, terminals, segments, coupled):
    fields = {"brief", "fluid", "segments", "terminal_pa", "fan", "sizes", "source", "operation"}
    if not coupled and "stress" in config:
        fields.add("stress")
        for name, spec in table(config["stress"], "stress scenarios").items():
            keys(spec, ("source", "minor_k_multiplier", "efficiency", "available_pa"), name)
            identifier(spec["source"], "scenario assumption")
            number(spec["minor_k_multiplier"], "fitting loss multiplier", positive=True)
            number(spec["available_pa"], "available pressure", positive=True)
            if number(spec["efficiency"], "efficiency", positive=True) > 1:
                raise ValueError("Stress efficiency exceeds unity")
    keys(config, fields, "Air input")
    identifier(config["source"], "air pressure and operation basis")
    fluid = keys(config["fluid"], ("density_kg_m3", "dynamic_viscosity_pa_s"), "Air properties")
    for name, value in fluid.items():
        number(value, name, positive=True)
    for uid, data in keys(config["segments"], segments, "Loss coverage").items():
        keys(data, ("minor_k", "roughness_m", "max_velocity_m_s"), uid)
        number(data["minor_k"], "aggregate K", minimum=0)
        number(data["roughness_m"], "roughness", minimum=0)
        number(data["max_velocity_m_s"], "velocity limit", positive=True)
    for value in keys(config["terminal_pa"], terminals, "Terminal pressures").values():
        number(value, "terminal total pressure", minimum=0)
    _sizes(config["sizes"], segments)
    fan = keys(config["fan"], ("efficiency", "available_pa", "controls", "baseline", "source"), "Fan")
    identifier(fan["source"], "pressure and efficiency source")
    number(fan["available_pa"], "pressure capacity", positive=True)
    if number(fan["efficiency"], "total fan efficiency", positive=True) > 1:
        raise ValueError("Efficiency exceeds unity")
    for name, spec in table(fan["controls"], "fan controls").items():
        keys(spec, ("mode", "reserve_pa"), name)
        if spec["mode"] not in ("fixed", "reset") or coupled and spec["mode"] != "fixed":
            raise ValueError("Use fixed or reset pressure. Annual simulation supports fixed rise only")
        number(spec["reserve_pa"], "control reserve", minimum=0)
    if identifier(fan["baseline"], "baseline control") not in fan["controls"]:
        raise ValueError("Missing reference control")
    if coupled:
        if config["operation"] != "annual_schedule":
            raise ValueError("Use annual_schedule to avoid double counting ventilation energy")
        return
    bins = table(config["operation"], "operating bins")
    for name, spec in bins.items():
        keys(spec, ("fraction", "hours"), name)
        if number(spec["fraction"], "flow fraction", positive=True) > 1:
            raise ValueError("Operating flow exceeds design")
        number(spec["hours"], "bin hours", positive=True)
    if fsum(s["hours"] for s in bins.values()) > 8760:
        raise ValueError("Operating hours exceed a non-leap year")


def _calculate(model, config, control, coupled, *, fixed_pa=None):
    root, terminals, segments = air_model.tree(model, config["brief"])
    fan = config["fan"]
    nodes = sorted({root} | {s["to"] for s in segments.values()})
    project = dict(
        name="Model-bound supply", model="steady incompressible circular tree",
        sources=dict(basis=config["source"], fan=fan["source"], duty=config["brief"]["basis"]),
        fluid=dict(config["fluid"], source="basis"),
        supply=dict(node=root, total_pressure_pa=fan["available_pa"], source="fan"),
        nodes=[dict(id=k, elevation_m=0, demand_m3_s=0, source="duty",
                    required_total_pressure_pa=config["terminal_pa"].get(k, 0)) for k in nodes],
        segments=[dict(segments[k], **config["segments"][k], source="basis") for k in sorted(segments)],
    )
    failures = []

    def case(name, fraction):
        for node in project["nodes"]:
            node["demand_m3_s"] = terminals.get(node["id"], 0) * fraction / 1000
        result = network.calculate(project)
        for check, passed in result["calculated_checks"].items():
            if not passed:
                failures.append(f"{name}: {check}")
        return result

    design = case("design", 1)
    air_model.check_flows(model, design, config["brief"]["flow_tolerance_l_s"])
    required = design["required_source_total_pressure_pa"] + control["reserve_pa"]
    rise = required if fixed_pa is None else fixed_pa
    if rise < design["required_source_total_pressure_pa"]:
        failures.append("design: fixed pressure cannot serve the critical path")
    if rise > fan["available_pa"]:
        failures.append("design: pressure with reserve exceeds fan budget")
    metrics = dict(
        duct_surface_m2=fsum(pi * s["diameter_m"] * s["length_m"] for s in segments.values()),
        fan_pressure_pa=rise, pressure_margin_pa=fan["available_pa"] - rise,
        peak_velocity_m_s=max(s["velocity_m_s"] for s in design["segments"]),
        fan_design_w=rise * design["supply_flow_m3_s"] / fan["efficiency"],
    )
    operating = {}
    if not coupled:
        for name, spec in config["operation"].items():
            point = case(name, spec["fraction"])
            required = point["required_source_total_pressure_pa"]
            command = rise if control["mode"] == "fixed" else required + control["reserve_pa"]
            if command < required or command > fan["available_pa"]:
                failures.append(f"{name}: insufficient pressure or control range")
            power = command * point["supply_flow_m3_s"] / fan["efficiency"]
            operating[name] = dict(command_pa=command, fan_w=power, kwh=power * spec["hours"] / 1000,
                                   network=point)
        metrics["fan_bin_kwh"] = fsum(r["kwh"] for r in operating.values())
    return dict(metrics=metrics, failures=failures,
                details=dict(design=design, operation=operating, control=control))


def _stress(model, config, control, result):
    """The same installed design must serve all scenarios, including the nominal case."""
    records = {}
    fixed = result["metrics"]["fan_pressure_pa"] if control["mode"] == "fixed" else None
    for name, assumptions in config["stress"].items():
        fan = dict(config["fan"], efficiency=assumptions["efficiency"],
                   available_pa=assumptions["available_pa"], source=assumptions["source"])
        segments = {k: dict(s, minor_k=s["minor_k"] * assumptions["minor_k_multiplier"])
                    for k, s in config["segments"].items()}
        scenario = dict(config, segments=segments, fan=fan)
        trial = _calculate(model, scenario, control, False, fixed_pa=fixed)
        result["failures"].extend(f"{name}: {failure}" for failure in trial["failures"])
        records[name] = dict(assumptions=assumptions, **trial)
    result["details"]["stress"] = records
    cases = [result["metrics"], *(r["metrics"] for r in records.values())]
    result["metrics"].update(
        worst_fan_bin_kwh=max(r["fan_bin_kwh"] for r in cases),
        worst_pressure_margin_pa=min(r["pressure_margin_pa"] for r in cases),
        worst_fan_design_w=max(r["fan_design_w"] for r in cases),
    )


class Air:
    def __init__(self, config, source, *, services, coupled=False):
        self.services = services
        self.config, self.coupled = config, coupled
        if not isinstance(config, dict) or "brief" not in config:
            raise ValueError("Missing independent air duty brief")
        self.model = air_model.read(source, config["brief"], services=services)
        _, terminals, segments = air_model.tree(self.model, config["brief"])
        _validate(config, terminals, segments, coupled)
        self.variables = {"duct." + g: list(row["options"]) for g, row in config["sizes"].items()}
        self.baseline = {"duct." + g: row["baseline"] for g, row in config["sizes"].items()}
        self.variables["fan_control"] = list(config["fan"]["controls"])
        self.baseline["fan_control"] = config["fan"]["baseline"]
        self.units = dict(duct_surface_m2="m2", fan_pressure_pa="Pa", pressure_margin_pa="Pa",
                          peak_velocity_m_s="m/s", fan_design_w="W")
        if not coupled:
            self.units["fan_bin_kwh"] = "kWh"
            if "stress" in config:
                self.units.update(worst_fan_bin_kwh="kWh", worst_pressure_margin_pa="Pa",
                                  worst_fan_design_w="W")

    def _trial(self, candidate, folder, verify):
        keys(candidate, self.variables, "Air candidate")
        sizes = {}
        for group, row in self.config["sizes"].items():
            sizes.update(row["options"][candidate["duct." + group]])
        control = self.config["fan"]["controls"][candidate["fan_control"]]
        design = air_model.resize(self.model, sizes)
        saved, count = air_model.reopen(design, folder, verify=verify, services=self.services)
        result = _calculate(saved, self.config, control, self.coupled)
        if "stress" in self.config:
            _stress(saved, self.config, control, result)
        result["details"]["ifc_sweeps_checked"] = count
        path = folder / "pressure.json"
        if verify:
            if load_json(path) != result:
                raise ValueError("Saved network results differ from IFC recalculation")
        else:
            dump_json(path, result)
        return result

    def evaluate(self, candidate, out):
        return self._trial(candidate, out, False)

    def verify(self, candidate, run_dir):
        return self._trial(candidate, run_dir, True)
