"""Issue selected designs and reprice independently observed IFC duct lengths."""

import csv
from io import StringIO
import json
from math import isclose

from bsa import distribution_model
from bsa.supply_tree import check_flows
from bsa.optimization.policy import assess
from . import pressure


def no_routes(units, variables):
    """The only distribution ledger that legitimately has no observations."""
    if variables.get("layout") != []:
        raise ValueError("Expected an empty layout catalogue")
    return dict(space_size=0, evaluated_count=0, search_complete=True, stop="no_generated_layout",
                feasible_count=0, baseline_id=None, pareto_ids=[], selected_id=None,
                selected_minus_baseline=None, units=units, variables=variables,
                candidates=[], design_accepted=False)


def write(path, raw, verify):
    if verify:
        if not path.is_file() or path.read_bytes() != raw:
            raise ValueError(f"Changed distribution evidence: {path.name}")
    else:
        with path.open("xb") as stream:
            stream.write(raw)


_BATCH = 512


def _ledger_chunks(value):
    """Keep the compact JSON byte contract while bounding candidate serialization."""
    def encode(obj):
        return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                          separators=(",", ":")).encode("utf8")

    yield b"{"
    for index, key in enumerate(sorted(value)):
        if index:
            yield b","
        yield encode(key) + b":"
        if key != "candidates":
            yield encode(value[key])
            continue
        rows = value[key]
        yield b"["
        for offset in range(0, len(rows), _BATCH):
            if offset:
                yield b","
            yield encode(rows[offset:offset + _BATCH])[1:-1]
        yield b"]"
    yield b"}\n"


def _ledger(path, value, verify):
    if verify:
        if path.is_file():
            with path.open("rb") as stream:
                if all(stream.read(len(part)) == part for part in _ledger_chunks(value)) and not stream.read(1):
                    return
        raise ValueError(f"Changed distribution evidence: {path.name}")

    from shutil import copyfileobj
    from tempfile import TemporaryFile

    # A late invalid metric must never leave a partially serialized ledger.
    with TemporaryFile(dir=path.parent) as pending:
        for part in _ledger_chunks(value):
            pending.write(part)
        pending.seek(0)
        with path.open("xb") as destination:
            copyfileobj(pending, destination)


def record(path, value, verify, *, compact=False):
    if (compact and isinstance(value, dict) and isinstance(value.get("candidates"), list)
            and len(value["candidates"]) > _BATCH and all(isinstance(k, str) for k in value)):
        return _ledger(path, value, verify)
    text = json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False,
                      indent=None if compact else 2, separators=(",", ":") if compact else None)
    write(path, (text + "\n").encode("utf8"), verify)


def _field(value):
    # Formula-like identifiers in user bills are data, even when opened in a spreadsheet.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def table(path, rows, verify):
    output = StringIO()
    keys = None
    for row in rows:
        if keys is None:
            keys = list(row)
            writer = csv.DictWriter(output, fieldnames=keys, lineterminator="\n")
            writer.writeheader()
        if row.keys() != set(keys):
            raise ValueError("Inconsistent schedule columns")
        writer.writerow({k: _field(v) for k, v in row.items()})
    write(path, output.getvalue().encode("utf-8-sig"), verify)


def _same_costs(calculated, row, policy, units):
    if assess(policy, units, calculated) != row["failures"]:
        raise ValueError("Native verification changed design eligibility")
    for k, v in calculated["metrics"].items():
        if not isclose(v, row["metrics"][k], rel_tol=1e-10, abs_tol=1e-7):
            raise ValueError(f"Native design replay changed metric {k}")


def _bill_lines(book, rows):
    case = book.scenarios[book.reference]
    for row in rows:
        name = row["rate"]
        rate = book.rates[name]
        installed = rate["installed"] * case.factors[name]
        yield dict(**row, currency=book.currency, installed_per_unit=installed,
                   installed_total=installed * row["quantity"], life_years=rate["life_years"])


def _schedule(trees, cases):
    for tree, result in zip(trees, cases, strict=True):
        flows = {s["id"]: s for s in result["design"]["network_at_budget"]["segments"]}
        for run, seg in zip(tree["runs"], result["segments"], strict=True):
            flow = flows[seg["id"]]
            yield dict(
                system=tree["source"], mark=seg["id"], upstream=seg["from"], downstream=seg["to"],
                nominal=seg["section"], inside_m=seg["diameter_m"], envelope_m=seg["outer_m"],
                length_m=seg["length_m"], design_l_s=flow["flow_m3_s"] * 1000,
                velocity_m_s=flow["velocity_m_s"], friction_pa=flow["friction_pa"],
                local_loss_pa=flow["minor_pa"], k=seg["minor_k"], reference=seg["loss_reference"],
                proposed_sleeves=" ".join(str(r["opening"]) for r in run["crossings"]),
            )


def issue(domain, row, policy, folder, verify):
    choices = row["choices"]
    trees, cases = domain.assemble(choices, detail=True)
    measured, info = distribution_model.reopen(domain.grid, trees, cases, folder, verify=verify)
    observed, checks, lengths = [], [], []
    for (model, tree, dimensions), old in zip(measured, cases, strict=True):
        observed.append(tree)
        sections = [s["section"] for s in old["segments"]]
        result = pressure.evaluate(domain.grid, domain.config, tree, sections, choices["fan"],
                                   choices["control"], measured=dimensions)
        check_flows(model, result["design"]["network_at_budget"], 1e-6)
        checks.append(result)
        lengths.append(dimensions)
    replay = domain.combine(choices, observed, checks, detail=True)
    _same_costs(replay, row, policy, domain.units)
    if domain.annual and domain.annual.occupied:
        thermal = domain.annual
        uid = thermal._bind(choices, trees, cases)
        thermal.occupied.issue(thermal, uid, choices["layout"], trees, cases, folder, verify)
    bill, costs = replay["details"]["bill"], replay["details"]["scenarios"]
    record(folder / "readback.json", dict(info, measured=lengths), verify)
    record(folder / "network.json", dict(choices=choices, checks=checks, metrics=replay["metrics"],
                                         failures=row["failures"], design_accepted=False), verify)
    record(folder / "costs.json", dict(bill=bill, scenarios=costs), verify)
    table(folder / "cashflows.csv", (dict(scenario=name, currency=domain.book.currency, **flow)
                                     for name, res in sorted(costs.items()) for flow in res["cash_flows"]), verify)
    table(folder / "quantities.csv", _bill_lines(domain.book, bill), verify)
    table(folder / "ducts.csv", _schedule(observed, checks), verify)
    return dict(id=row["id"], saved_ducts=sum(map(len, lengths)), systems=len(checks),
                reopened_air=info["air"]["status"], design_accepted=False)
