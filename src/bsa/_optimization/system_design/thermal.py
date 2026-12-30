"""Share annual simulations only when every annual decision and intake duty agrees."""

from math import isclose
from pathlib import Path

from bsa.lifecycle.inputs import quantities
from bsa.optimization.parallel import evaluation
from bsa.optimization.policy import keys
from bsa.optimization.search import exact_trials
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash
from . import evidence, thermal_input


def _metric(k):
    return "recirculation_duct_length_m" if k == "duct_length_m" else k


class _Jobs:
    """Only ordinary inputs cross the process boundary. Hosts stay outside documents."""

    def __init__(self, files, template, operation):
        self.files, self.template, self.operation = files, template, operation

    def run(self, task, folder, verify):
        config = thermal_input.bind(self.template, self.operation, task["zones"])
        solver = thermal_input.build(config, self.operation["method"], self.files)
        action = solver.verify if verify else solver.evaluate
        result = action(task["choices"], folder)
        measurements = {_metric(k): v for k, v in result["metrics"].items()}
        if "ventilation_fan_kwh" not in measurements:
            raise ValueError("Annual solver did not verify supply fan consumption")
        return dict(metrics=measurements, failures=result["failures"],
                    source_sha256=file_hash(folder / "source.json"))

    def evaluate(self, task, folder):
        return self.run(task, folder, False)

    def verify(self, task, folder):
        return self.run(task, folder, True)


class Thermal:
    def __init__(self, files, config, site, radiance_bin):
        operation = self.operation = config["operation"]
        thermal_input.check(operation, site, radiance_bin)
        template = load_json(files["annual"])
        self.lights = None
        if operation["method"] == "annual":
            if radiance_bin:
                from .lighting import Lighting

                self.lights = Lighting(files, template, Path(radiance_bin).resolve(), operation)
                template = self.lights.config
            thermal_input.office(template, site, operation)
        else:
            thermal_input.housing(template, site, operation, files["model"])
        solver = thermal_input.build(template, operation["method"], files)
        self.variables, self.baseline = solver.variables, solver.baseline
        self.units = {_metric(k): v for k, v in solver.units.items()}
        self.occupied = None
        if operation["method"] == "roomair":
            from .occupied import OccupiedFloor

            self.occupied = OccupiedFloor(template, files, site, self.baseline, operation)
            self.units.update(self.occupied.units, ventilation_fan_kwh="kWh")
        if self.lights:
            self.units.update(self.lights.units)
        self.jobs = _Jobs(files, template, operation)
        self.equivalent_lighting = {}
        if self.lights:
            # Equal building watts can mean different heat gains in individual rooms.
            # Geometry, illuminance and fixture costs stay on the requested option.
            representatives = {}
            for key, value in sorted(template["options"]["lighting"].items()):
                loads = tuple(sorted(value.items())) if isinstance(value, dict) else value
                self.equivalent_lighting[key] = representatives.setdefault(loads, key)
        self.results = {}
        self.assigned = {}
        self.requests = {}

    def _bind(self, choices, trees, cases):
        duty = thermal_input.command(self.domain.config, self.domain.grid.rooms, trees, cases)
        controls = {k: choices[k] for k in self.variables}
        if self.equivalent_lighting:
            controls["lighting"] = self.equivalent_lighting[controls["lighting"]]
        key = (tuple(sorted(controls.items())),
               tuple((z, v["flow_l_s"], v["pressure_pa"], v["total_efficiency"]) for z, v in duty.items()))
        if key not in self.assigned:
            uid = f"E{len(self.assigned) + 1:05d}"
            self.requests[uid] = dict(choices=controls, zones=duty)
            self.assigned[key] = uid
        return self.assigned[key]

    def _limit(self):
        count = len(self.requests)
        if count > self.operation["max_simulations"]:
            raise ValueError(f"{count} distinct annual inputs exceed the declared simulation budget")

    def prepare(self, domain, root, policy, verify, workers):
        self.domain = domain
        self.root = root / "annual"
        self.verify = verify
        self.adaptive = policy["search"]["method"] == "adaptive"
        for name, options in self.operation["option_items"].items():
            if name not in self.variables or self.lights and name == "lighting":
                raise ValueError(f"Unknown annual option or duplicate luminaire bill: {name}")
            for rows in keys(options, self.variables[name], "annual option prices").values():
                if not isinstance(rows, list):
                    raise ValueError("Expected a list of option bill items")
                if rows:
                    quantities(rows, domain.book.rates)
        if self.lights:
            self.lights.prepare(domain, root, verify)
        if self.adaptive:
            return
        for _, choices in exact_trials(domain):
            self._bind(choices, *domain.assemble(choices))
        self._limit()
        with evaluation(self.jobs, self.root, verify, workers, jobs=self.requests.items()) as run:
            for uid, task in self.requests.items():
                self.results[uid] = run(task, self.root / uid)

    def apply(self, choices, trees, cases, result):
        uid = self._bind(choices, trees, cases)
        if uid not in self.results:
            if not self.adaptive:
                raise ValueError("New thermal request during a fixed-catalogue replay")
            self._limit()
            self.results[uid] = self.jobs.run(self.requests[uid], self.root / uid, self.verify)
        item = self.results[uid]
        result["metrics"].update(item["metrics"])
        result["failures"].extend(item["failures"])
        for name, options in self.operation["option_items"].items():
            result["bill"].extend(options[choices[name]])
        if self.lights:
            self.lights.apply(choices, result)
        if self.occupied:
            self.occupied.evaluate(self, uid, choices["layout"], trees, cases, result)
        # Independently reconcile the air-side electric input with the native fan meter.
        if self.operation["method"] == "roomair":
            hours = 8760
        else:
            from bsa.thermal_operation import fractions

            project = self.jobs.template["project"]
            weekly = project["building"]["operation"]["ventilation"]["weekly_fraction"]
            if not hasattr(self, "_scheduled_hours"):
                self._scheduled_hours = sum(fractions(weekly, project["calendar_year"]))
            hours = self._scheduled_hours
        expected = result["metrics"]["fan_design_w"] * hours / 1000
        if not isclose(expected, item["metrics"]["ventilation_fan_kwh"], abs_tol=1e-5, rel_tol=1e-7):
            raise ValueError("Annual fan meter differs from the routed flow and command")

    def finish(self, domain, root, ledger, costs, verify):
        assignments = {}
        for row in ledger["candidates"]:
            choices = row["choices"]
            assignments[row["id"]] = self._bind(choices, *domain.assemble(choices))
        issued = {k: assignments[k] for k in costs["issued_ids"]}
        if set(assignments.values()) != set(self.results):
            raise ValueError("Annual coverage differs from evaluated designs")
        if not verify:
            for uid in sorted(set(issued.values())):
                if self.jobs.verify(self.requests[uid], self.root / uid) != self.results[uid]:
                    raise ValueError("Annual replay differs for " + uid)
        data = dict(schema="bsa.distribution-annual/1", assignments=assignments, requests=self.requests,
                    results=self.results, issued=issued, supply_fan_in_facility_meter=True,
                    identical_annual_lighting_density=self.equivalent_lighting)
        evidence.record(root / "simulations.json", data, verify)
        return dict(
            count=len(self.results), assignment_count=len(assignments), issued=issued,
            method=self.operation["method"], lighting_layouts=len(self.lights.layouts) if self.lights else 0,
            scope="One facility electricity total per annual request, including supply fans exactly once.",
        )
