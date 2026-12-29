"""Pool matched dwelling catalogues, retaining each system's original physical exclusions."""

from hashlib import sha256
import json
from types import SimpleNamespace

from ..readback.codec import load_json
from .mounting import screen
from .search import solve


def _basis(root, saved):
    from ..roomair.optimization import choices, zones
    from ..roomair.products import slim
    from ..split_system.indoor_height import PRODUCTS

    if saved["evaluator"] != "roomair" or not saved["search_complete"]:
        raise ValueError("Two complete roomair studies are required for equipment comparison")
    origin = load_json(root / saved["baseline_id"] / "source.json")
    config = origin["configuration"]
    choices.validate(config)
    brief = config["brief"]
    if slim.referenced(brief):
        family = "AC026"
    elif all(d[0] in PRODUCTS for d in brief["devices"]):
        family = "FDXM"
    else:
        raise ValueError("No equipment comparison screen for this family")
    for field, name in (("model", "model"), ("epw", "epw"), ("engine", "energyplus")):
        if origin["inputs"][field] != saved["inputs"][name]:
            raise ValueError("Roomair study and native inputs disagree")
    options = zones.expand(config, config["options"])
    if ({k: set(v) for k, v in options.items()} != {k: set(v) for k, v in saved["variables"].items()}
            or zones.expand(config, config["baseline"]) != saved["candidates"][0]["choices"]):
        raise ValueError("Roomair ledger and declared control options disagree")
    if "system" in saved["variables"]:
        raise ValueError("The comparison reserves the system variable")
    # A change of device may carry its own published speeds, references and terminal table.
    # Retain the loads, acceptance criteria, schedules, geometry and thermal settings.
    common = dict(
        inputs=origin["inputs"], variables=saved["variables"], units=saved["units"],
        baseline=saved["candidates"][0]["choices"], zone_ids=origin.get("zone_ids"),
        policy={k: v for k, v in saved["policy"].items() if k != "search"},
        controls={k: v for k, v in config.items() if k not in ("source", "brief", "brief_sha256")},
        terminal_source=brief["references"].get("supply_sha256"),
        assumptions={k: v for k, v in brief.items() if k not in (
            "devices", "cooling_speeds_lps", "origin", "equipment_columns", "references", "tmra")},
    )
    return family, common


def _key(choices):
    return tuple(sorted(choices.items()))


def combine(studies, model):
    """The first family supplies the baseline. All combined IDs refer to this new product space."""
    primary, secondary = studies
    first, second = (_basis(root, saved) for root, saved, _ in studies)
    if first[0] == second[0] or primary[0] == secondary[0]:
        raise ValueError("Compare two different supported roomair equipment families")
    if first[1] != second[1]:
        raise ValueError("Equipment comparison requires the same survey, weather, engine, controls and policy")
    families = [first[0], second[0]]
    common = first[1]
    domain = SimpleNamespace(
        variables=dict(common["variables"], system=families), units=common["units"],
        baseline=dict(common["baseline"], system=families[0]),
    )
    size = sum(saved["space_size"] for _, saved, _ in studies)
    policy = dict(common["policy"], search=dict(method="exact", max_evaluations=size))
    sources, records, gates = {}, {}, {}
    for (folder, saved, digest), family in zip(studies, families, strict=True):
        check, gates[family] = screen(folder, saved, model)
        records[family] = {_key(r["choices"]): r for r in saved["candidates"]}
        sources[family] = dict(
            study="primary" if family == families[0] else "alternative",
            ledger_sha256=digest, annual_sha256=saved["inputs"]["annual"], mounting=check,
        )
    origins, exclusions = {}, {}

    def observe(uid, choices):
        family = choices.pop("system")
        row = records[family][_key(choices)]
        origins[uid] = dict(system=family, candidate_id=row["id"])
        if row["id"] in gates[family]:
            exclusions[uid] = gates[family][row["id"]]
        return dict(metrics=row["metrics"], failures=row["failures"], details={})

    # Both histories have already been reconstructed with the common original constraints.
    # Their stored failure lists already include every violation once.
    result = solve(dict(policy, constraints=[]), domain, observe)
    result.update(policy=policy, evaluator="roomair")
    binding = dict(schema="bsa.roomair-comparison/1", systems=families, sources=sources, exclusions=exclusions)
    digest = sha256(json.dumps(binding, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    return result, domain, digest, sources, origins, exclusions


def explain(result, sources, origins):
    """Translate a combined trial back to the actual project folder and evidence ID."""
    def locate(uid):
        if uid is None:
            return None
        source = origins[uid]
        return dict(**source, study=sources[source["system"]]["study"])

    info = dict(
        schema="bsa.roomair-comparison/1", sources=sources, baseline=locate(result["baseline_id"]),
        before_mounting=locate(result["original_selected_id"]), selection=locate(result["selected_id"]),
        front={uid: locate(uid) for uid in result["pareto_ids"]},
        bounds={k: locate(goal["witness_id"]) for k, goal in result["attainment"]["objectives"].items()},
        installation_verified=False, field_verified=False, construction_approved=False,
    )
    if "room_comfort" in result:
        info["comfort_reference"] = locate(result["room_comfort"]["reference_id"])
    return info
