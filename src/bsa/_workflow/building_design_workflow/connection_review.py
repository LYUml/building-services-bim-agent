"""Check fixed connection reservations from explicit IFC inputs without running any solver."""

from collections import Counter

from bsa import routing_site
from bsa.design_inputs import keys
from bsa.mep_design import catalogue, connection_limits, services
from bsa.optimization.receipts import _manifest, _same
from bsa.readback.codec import load_json
from bsa.service_routes.grid import Grid
from bsa.source_refs import file_hash
from bsa.system_design import evidence, thermal_input

from . import intake, sites


def _layers(model, problem, brief):
    keys(problem, ("schema", "evaluator", "policy", "distribution", "prices", "site", "routing"),
         "distribution study")
    if (problem["schema"] != "bsa.optimization/1" or problem["evaluator"] != "distribution"
            or problem["site"]["model"]["adapter"] != "ifc"
            or problem["distribution"]["operation"]["method"] != "annual"):
        raise ValueError("Use the air problem for an annual IFC supply study")
    air = routing_site.build(problem["site"], model=model)
    operation = problem["distribution"]["operation"]
    thermal_input.check(operation, air, "lighting" in operation)
    layers = {"air": {"A": Grid(air)}}
    if layers["air"]["A"].duty_key != "flow_l_s":
        raise ValueError("Supply air requires room airflow in L/s")
    for name, prefix in (("water", "W"), ("power", "E")):
        layers[name] = {}
        for i, site in enumerate(sites.compile_layers(brief[name], air, model), 1):
            services.same_building(site, air, name)
            grid = Grid(site)
            if grid.duty_key != ("electrical_kw" if name == "power" else "flow_l_s"):
                raise ValueError("Incorrect room duty unit for " + name)
            if i > 1 and grid.demand != layers[name][prefix + "1"].demand:
                raise ValueError("Demand changed between routing levels")
            layers[name][prefix + str(i)] = grid
    return layers


def _schedule(proof):
    for group in proof["planes"]:
        labels = {k: group["layers"][k] for k in connection_limits.SERVICES}
        for i, row in enumerate(group["groups"]):
            yield dict(**labels, kind=row["kind"], room=row["room"], tested=row["tested"],
                       without_overlap=row["without_overlap"], upper_m=row["upper_m"],
                       limits_plane=i in group["limiting_groups"], pair=" / ".join(row["limiting"]))


def _inputs(model, spec, air):
    return dict(model_sha256=file_hash(model), brief_sha256=file_hash(spec), air_sha256=file_hash(air))


def execute(model, digest, folder, brief, air, verify):
    from . import connection_page

    path = intake.source(brief, "services brief")
    supply = intake.source(air, "annual air problem")
    root, receipt = intake.destination(folder, model, path, None, verify, [supply])
    refs = _inputs(model, path, supply)
    _same(digest, refs["model_sha256"], "source IFC during intake")
    if verify:
        _same(receipt["inputs"], refs, "connection study inputs")
    spec, problem = load_json(path), load_json(supply)
    catalogue.check(spec)
    layers = _layers(model, problem, spec)
    gaps = [spec["clearance_m"]]
    if "clearance_checks_m" in spec.get("coordination", {}):
        gaps.extend(catalogue.clearance_checks(spec))
    proof = connection_limits.assess(layers, gaps)
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    info = {}
    for name, entries in layers.items():
        for key, grid in entries.items():
            site = grid.site
            evidence.record(root / (key + "-site.json"), site, verify, compact=True)
            info[key] = dict(service=name, z_m=site["z_m"], above_floor_m=site["brief"]["layer"]["above_floor_m"],
                             room_duties=grid.demand, duty_unit="kW" if name == "power" else "L/s",
                             duty_source=site["brief"]["service"]["source"],
                             connection_source=site["brief"]["connections"]["source"],
                             sources=len(grid.sources), terminals=len(grid.terminals), failures=site["failures"])
    scope = layers["air"]["A"].site["scope"]
    products = Counter(v["entity"] for v in scope["ifc_products"].values())
    summary = dict(schema="bsa.prepared-connections/1", inputs=refs, measured_ifc_types=dict(products), layers=info,
                   ifc_scope="Rooms and routing obstacles measured by the IFC adapter. No deduction for wall voids.",
                   site_failures={k: v["failures"] for k, v in info.items() if v["failures"]},
                   upper_m=proof["upper_m"], tolerance_m=proof["tolerance_m"], checks=proof["checks"],
                   plane_combinations=len(proof["planes"]), selected_id=None, design_accepted=False,
                   scope=proof["scope"], report="report.html", evidence="connection-limits.json",
                   table="connection-limits.csv")
    evidence.record(root / "connection-limits.json", proof, verify)
    evidence.table(root / "connection-limits.csv", _schedule(proof), verify)
    evidence.record(root / "summary.json", summary, verify)
    evidence.write(root / "report.html", connection_page.render(summary, proof), verify)
    _same(_inputs(model, path, supply), refs, "connection inputs during calculation")
    data = dict(inputs=refs, artifacts=_manifest(root))
    if verify:
        _same(data, receipt, "fixed connection inventory")
    else:
        evidence.record(root / "manifest.json", data, False)
    return summary
