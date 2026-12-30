"""Origin-bound distribution study, native issue, and replay of the entire calculation."""

from bsa import routing_site
from bsa.optimization.parallel import validate_workers
from bsa.optimization.policy import keys
from bsa.optimization.search import solve
from bsa.optimization.receipts import _manifest, _same, _summary
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash
from . import economics, evidence, report
from .domain import Domain


def _no_routes(domain):
    return dict(space_size=0, evaluated_count=0, search_complete=True, stop="no_generated_layout",
                feasible_count=0, baseline_id=None, pareto_ids=[], selected_id=None,
                selected_minus_baseline=None, units=domain.units, variables=domain.variables,
                candidates=[], design_accepted=False)


def _settings(problem, files, workers, radiance_bin):
    keys(problem, ("schema", "evaluator", "policy", "distribution", "prices", "site", "routing"),
         "distribution study")
    if problem["schema"] != "bsa.optimization/1" or problem["evaluator"] != "distribution":
        raise ValueError("Expected a distribution optimization study")
    paths = {"model", "problem"}
    mode = problem["distribution"]["operation"]["method"]
    if mode != "bins":
        paths.update({"annual", "energyplus", "epw"})
    if radiance_bin:
        if mode != "annual":
            raise ValueError("Radiance inputs require a multizone annual study")
        paths.update({"optics", "ies"})
    keys(files, paths, "distribution inputs")
    validate_workers(problem["policy"], workers)


def _coverage(domain, result, issue):
    routes = domain.routes
    site = domain.grid.site
    return dict(
        layout_count=len(domain.layouts), source_assignments=len(routes["allocations"]),
        geometrically_valid_count=sum(x["valid"] for x in routes["allocations"]),
        connections_tested=routes["tested_forests"], source_trees=len(domain.trees),
        route_generation_complete=routes["exhaustive_on_grid"],
        candidate_search_complete=result["search_complete"],
        scope="declared_grid_and_catalogue" if routes["exhaustive_on_grid"] and result["search_complete"]
        else "generated_candidates_only",
        site_failures=site["failures"], issued=issue,
        model_sha256=site["model_sha256"], source=site["scope"], basis=domain.config["operation"],
        currency=domain.book.currency, period_years=domain.book.book["period_years"],
        price_basis=domain.book.book["source"], design_accepted=False,
    )


def _status(result, coverage, verify):
    if result["candidates"]:
        summary = _summary(result, result["evaluated_count"] if verify else len(coverage["issued"]))
    else:
        summary = dict(**{k: v for k, v in result.items() if k not in ("candidates", "variables", "policy")},
                       selection=None, pareto_count=0, recalculated_count=0, report="report.html",
                       ledger="search.json")
    return dict(summary, front_scope=coverage["scope"], distribution=coverage,
                economics="economics.json", layouts="routes.json")


def execute(problem, files, sources, root, *, workers, verify, radiance_bin):
    viewer = report.snapshot()
    _settings(problem, files, workers, radiance_bin)
    manifest = root / "manifest.json"
    if verify:
        if not root.is_dir() or not manifest.is_file() or manifest.is_symlink():
            raise ValueError("Expected completed distribution study")
        receipt = load_json(manifest)
        _same(receipt, dict(inputs=sources, artifacts=_manifest(root)), "distribution inputs or artifacts")
        op = problem["distribution"]["operation"]
        raw = "site-before-equipment.json" if op.get("coordination") == "reserve" else "site.json"
        site = routing_site.verify(problem["site"], model=files["model"], site=load_json(root / raw))
    else:
        site = routing_site.build(problem["site"], model=files["model"])
    annual = None
    if "annual" in files:
        from .thermal import Thermal

        annual = Thermal(files, problem["distribution"], site, radiance_bin)
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    if annual and annual.occupied:
        site = annual.occupied.reserve(root, verify)
    domain = Domain(problem, site, annual=annual)
    evidence.record(root / "problem.json", problem, verify)
    evidence.record(root / "site.json", site, verify)
    evidence.record(root / "routes.json", domain.routes, verify, compact=True)
    if domain.layouts:
        domain.prepare(workers)
        if annual:
            annual.prepare(domain, root, problem["policy"], verify, workers)
        result = solve(problem["policy"], domain)
    else:
        result = _no_routes(domain)
    result.update(schema="bsa.optimization-result/1", evaluator=problem["evaluator"],
                  inputs=sources, policy=problem["policy"])
    costs = economics.summarize(domain, result)
    evidence.record(root / "search.json", result, verify, compact=True)
    evidence.record(root / "economics.json", costs, verify)
    issued = [evidence.issue(domain, row, problem["policy"], root / row["id"], verify)
              for row in result["candidates"] if row["id"] in costs["issued_ids"]]
    coverage = _coverage(domain, result, issued)
    if annual and domain.layouts:
        coverage["thermal"] = annual.finish(domain, root, result, costs, verify)
        if annual.occupied:
            coverage["coordination"] = annual.occupied.finish(root, verify)
    evidence.record(root / "coverage.json", coverage, verify)
    page = report.render(domain, result, costs, coverage, viewer=viewer)
    evidence.write(root / "report.html", page, verify)
    _same({k: file_hash(v) for k, v in files.items()}, sources, "distribution input during study")
    actual = dict(inputs=sources, artifacts=_manifest(root))
    if verify:
        _same(actual, receipt, "distribution artifacts during replay")
    else:
        evidence.record(manifest, actual, False)
    return _status(result, coverage, verify)
