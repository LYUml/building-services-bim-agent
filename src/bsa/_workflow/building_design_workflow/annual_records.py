"""Admit an archived IFC study by its physical decisions and native observations."""

from copy import deepcopy
import re
from types import SimpleNamespace

from bsa import annual_energy, annual_series, routing_site
from bsa.annual_evaluator import evidence, metrics, options
from bsa.design_inputs import keys, number, table
from bsa.optimization import optics
from bsa.optimization.receipts import _same
from bsa.radial_design.profiles import annual
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash
from bsa.system_design import thermal_input
from bsa.system_design.domain import Domain
from bsa.thermal_operation import fractions
from . import lighting_records


def _coverage(index, rows, operation, coverage):
    if (index.get("schema") != "bsa.distribution-annual/1"
            or index.get("supply_fan_in_facility_meter") is not True):
        raise ValueError("Annual facility meter must include supply fan power")
    jobs = table(index["requests"], "annual requests")
    if len(jobs) > operation["max_simulations"] or any(not re.fullmatch(r"E[0-9]+", k) for k in jobs):
        raise ValueError("Invalid annual job identity or simulation budget")
    assignments = keys(index["assignments"], {r["id"] for r in rows}, "annual assignments")
    if any(not isinstance(k, str) for k in assignments.values()) or set(assignments.values()) != jobs.keys():
        raise ValueError("Annual requests differ from assigned simulations")
    results = keys(index["results"], jobs, "annual results")
    summary = coverage["thermal"]
    issued = {r["id"]: assignments[r["id"]] for r in coverage["issued"]}
    _same([summary["method"], summary["assignment_count"], summary["count"], summary["issued"], index["issued"]],
          ["annual", len(rows), len(jobs), issued, issued], "annual assignment coverage")
    for job, result in results.items():
        keys(result, ("metrics", "failures", "source_sha256"), job)
        for k, v in keys(result["metrics"], metrics.UNITS, job + " metrics").items():
            number(v, k)
        if not isinstance(result["failures"], list) or not all(isinstance(s, str) for s in result["failures"]):
            raise ValueError("Invalid annual failure record " + job)
    for row in rows:
        item = results[assignments[row["id"]]]
        if (any(v != row["metrics"][k] for k, v in item["metrics"].items())
                or not set(item["failures"]).issubset(row["failures"])):
            raise ValueError("Annual measurements or failures differ from " + row["id"])


class Records:
    """One measured IFC binding and calendar. Rebuild each distinct admitted request once."""

    def __init__(self, root, model, saved, problem):
        self.root = root
        self.model = model
        op = self.operation = problem["distribution"]["operation"]
        self.site = load_json(root / "site.json")
        routing_site.verify(problem["site"], model=model, site=self.site)
        lit = "lighting" in op
        thermal_input.check(op, self.site, lit)
        index = self.index = load_json(root / "simulations.json")
        rows = saved["candidates"]
        coverage = load_json(root / "coverage.json")
        _coverage(index, rows, op, coverage)
        sample = next(r["id"] for r in rows if r["feasible"])
        folder = root / "annual" / index["assignments"][sample]
        self.config = config = load_json(folder / "source.json")["configuration"]
        project, self.binding = options.prepare(config, model)
        building = config["project"]["building"]
        _same(config["binding"], thermal_input.office_binding(building, self.site, op), "thermal zone binding")
        ventilation = building["operation"]["ventilation"]
        if not ventilation["source"].endswith(" " + op["source"]):
            raise ValueError("Missing routed fan source")
        self.scheduled_hours = sum(fractions(ventilation["weekly_fraction"], project["calendar_year"]))
        self.project = project
        self.engine = saved["inputs"]["energyplus"]
        self.weather = annual_energy.read_weather(folder / "weather.epw", project["weather"], project["calendar_year"])
        # The archived file is decoded. The original weather asset may be gzip compressed.
        self.weather["asset_sha256"] = saved["inputs"]["epw"]
        self.hours = self.weather["hours"]
        self.aliases = thermal_input.lighting_representatives(config["options"]["lighting"]) if lit else {}
        _same(index["identical_annual_lighting_density"], self.aliases, "annual lighting densities")
        _same(coverage["thermal"]["lighting_layouts"], len(self.aliases), "lighting layout count")
        variables = {k: saved["variables"][k] for k in config["options"]}
        for name, values in config["options"].items():
            keys(values, variables[name], "annual options " + name)
        units = metrics.UNITS | (optics.UNITS if lit else {})
        settings = SimpleNamespace(variables=variables, baseline=config["baseline"], units=units)
        domain = self.domain = Domain(problem, self.site, annual=settings)
        thermal_input.check_items(op, variables, domain.book)
        _same(domain.units, saved["units"], "distribution and annual units")
        _same(domain.variables, saved["variables"], "distribution variables")
        _same(domain.baseline, rows[0]["choices"], "distribution baseline")
        _same(domain.routes, load_json(root / "routes.json"), "regenerated route catalogue")
        self.lights = lighting_records.recover(self, saved) if lit else None

    def job(self, row, trees, cases):
        job = self.index["assignments"][row["id"]]
        duty = thermal_input.command(self.domain.config, self.domain.grid.rooms, trees, cases)
        settings = {k: row["choices"][k] for k in self.config["options"]}
        if self.aliases:
            settings["lighting"] = self.aliases[settings["lighting"]]
        _same(self.index["requests"][job], dict(choices=settings, zones=duty), "annual request " + row["id"])
        return job

    def _source(self, job):
        request = self.index["requests"][job]
        config = deepcopy(self.config)
        project = options.project_for(self.project, config["options"], request["choices"])
        fans = thermal_input.fans_by_zone(request["zones"])
        for document in (config["project"], project):
            document["building"]["operation"]["ventilation"]["fans_by_zone"] = fans
        return dict(schema="bsa.annual-inputs/1", configuration=config, choices=request["choices"],
                    project=project, geometry_source=self.binding, weather=self.weather,
                    energyplus_sha256=self.engine)

    def profile(self, job, hardware):
        source = self._source(job)
        folder = self.root / "annual" / job
        with evidence.ARTIFACTS.view(folder) as saved:
            return self._profile(job, hardware, saved, source)

    def _profile(self, job, hardware, folder, source):
        evidence.check_source(folder, source)
        proof = load_json(folder / "completion.json")
        _same(proof["engine_sha256"], self.engine, "EnergyPlus executable")
        evidence.native_checks(folder, proof)
        sql = folder / "eplusout.sql"
        result, report = metrics.calculate(annual_series.read(sql), source["project"],
                                           load_json(folder / "geometry.json"), self.config["occupied_band_c"])
        _same(result, load_json(folder / "result.json"), "annual SQL result " + job)
        _same(report, load_json(folder / "annual.json"), "annual SQL report " + job)
        _same(self.index["results"][job], dict(metrics=result["metrics"], failures=result["failures"],
                                               source_sha256=file_hash(folder / "source.json")), "annual job " + job)
        if result["failures"] or result["details"]["hours"] != self.hours:
            raise ValueError("Ineligible or incomplete annual profile " + job)
        return annual(sql, self.operation["zones"], result["metrics"], hardware)
