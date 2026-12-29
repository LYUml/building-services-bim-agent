"""Exact product search with shared, byte-equivalent annual simulation requests."""

from copy import deepcopy
from hashlib import sha256
import json
from math import prod

from .. import annual_evaluator
from ..annual_evaluator import options
from ..readback.codec import dump_json, load_json
from ..source_refs import file_hash
from .parallel import evaluation
from .search import exact_trials, solve


MAX_JOBS = 10000


def validate(kind, joint):
    if kind != "coupled":
        raise ValueError("Factored search requires the fixed-intake coupled evaluator")
    if prod(len(v) for v in joint.air.variables.values()) > MAX_JOBS:
        raise ValueError("Too many independent air designs for factored search")


def thermal_key(project, geometry, band, engine, weather):
    """Compare entire requests, omitting only the IFC file identity in labelled provenance.

    The actual project keeps its original IFC hashes. All measured rooms, GUIDs, north,
    schedules, efficiencies, pressure, thermostat settings and lighting power must match.
    """
    project, geometry = deepcopy(project), dict(geometry)
    origin = geometry.pop("source_sha256")
    if (geometry.pop("ifc_sha256") != origin or not geometry["complete_space_coverage"]
            or len(origin) != 64):
        raise ValueError("Unverified IFC identity or incomplete binding")
    suffix = " SHA256 " + origin
    for room in project["building"]["spaces"]:
        if not room["source"].endswith(suffix):
            raise ValueError("Unrecognized measured room provenance")
        room["source"] = room["source"].removesuffix(suffix)
    data = dict(project=project, geometry=geometry, occupied_band_c=band,
                energyplus_sha256=engine, weather_sha256=weather)
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf8")


class _AnnualJobs:
    def __init__(self, joint):
        self.joint = joint

    def _run(self, task, folder, verify):
        path = folder.parent.parent / "air" / task["air"] / "model.ifc"
        config = self.joint.thermal_config(path, task["rise_pa"])
        annual = annual_evaluator.build(config, **self.joint.host, model=path)
        action = annual.verify if verify else annual.evaluate
        result = action(task["controls"], folder)
        source = load_json(folder / "source.json")
        key = thermal_key(source["project"], source["geometry_source"],
                          source["configuration"]["occupied_band_c"],
                          source["energyplus_sha256"], source["weather"]["asset_sha256"])
        if sha256(key).hexdigest() != task["thermal_sha256"]:
            raise ValueError("Actual annual input differs from the shared simulation request")
        return result

    def evaluate(self, task, folder):
        return self._run(task, folder, False)

    def verify(self, task, folder):
        return self._run(task, folder, True)


def _air_designs(joint, root, verify, workers):
    designs, values = {}, {}
    with evaluation(joint.air, root, verify, workers) as action:
        for uid, choices in exact_trials(joint.air):
            result = action(choices, root / uid)
            designs[tuple(sorted(choices.items()))] = uid
            values[uid] = dict(metrics=result["metrics"], failures=result["failures"])
    return designs, values


def _plan(joint, root, designs, values, sources):
    # Resolve each complete IFC binding once. Duct geometry stays within the
    # pressure calculation. Only the air command and room solids enter EnergyPlus.
    models = {}
    classes, jobs, mapping = {}, {}, {}
    for uid, choices in exact_trials(joint):
        x = tuple(sorted((k, choices[k]) for k in joint.air.variables))
        y = {k: v for k, v in choices.items() if k not in joint.air.variables}
        system = designs[x]
        rise = values[system]["metrics"]["fan_pressure_pa"]
        if system not in models:
            path = root / "air" / system / "model.ifc"
            config = joint.thermal_config(path, rise)
            project, geometry = options.prepare(config, path)
            if geometry["source_sha256"] != file_hash(path):
                raise ValueError("Air model changed during thermal binding")
            models[system] = project, geometry
        project, geometry = models[system]
        effective = options.project_for(project, joint.config["options"], y)
        key = thermal_key(effective, geometry, joint.config["occupied_band_c"],
                          sources["energyplus"], sources["epw"])
        # Equality is on full canonical bytes, never rounded pressure or the digest alone.
        if key not in classes:
            if len(jobs) >= MAX_JOBS:
                raise ValueError("Too many distinct annual simulation requests")
            job = f"C{len(jobs) + 1:05d}"
            classes[key] = job
            jobs[job] = dict(air=system, controls=y, rise_pa=rise, thermal_sha256=sha256(key).hexdigest())
        mapping[uid] = dict(air=system, annual=classes[key])
    return jobs, mapping


def execute(policy, joint, root, verify, workers, sources):
    lights = {}
    if joint.optics:
        for layout in joint.optics.scenes:
            lights[layout] = joint.optics.check(layout, root, verify)
    designs, air = _air_designs(joint, root / "air", verify, workers)
    jobs, mapping = _plan(joint, root, designs, air, sources)
    counts = dict(air_designs=len(air), air_passing=sum(not a["failures"] for a in air.values()),
                  annual_requests=len(jobs), optical_layouts=len(lights), joint_trials=len(mapping))
    receipt = dict(schema="bsa.factored/1", counts=counts, annual=jobs, assignments=mapping)
    ledger = root / "factorization.json"
    if verify:
        if load_json(ledger) != receipt:
            raise ValueError("Changed factorization or shared simulation binding")
    else:
        dump_json(ledger, receipt)

    annual = {}
    with evaluation(_AnnualJobs(joint), root / "annual", verify, workers, jobs=jobs.items()) as action:
        for name, task in jobs.items():
            result = action(task, root / "annual" / name)
            annual[name] = dict(metrics=result["metrics"], failures=result["failures"])

    def combine(uid, choices):
        use = mapping[uid]
        supply = air[use["air"]]
        year = annual[use["annual"]]
        optics = lights[choices["lighting"]] if lights else dict(metrics={}, failures=[])
        return dict(metrics=supply["metrics"] | year["metrics"] | optics["metrics"],
                    failures=supply["failures"] + year["failures"] + optics["failures"],
                    details=use)

    return solve(policy, joint, combine), receipt
