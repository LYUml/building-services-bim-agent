"""Prepare control studies for Swiss Dwellings 14870, with its original zone order."""

import argparse
import json
from copy import deepcopy
from pathlib import Path

from bsa import workspace
from bsa.readback.codec import dump_json, load_json

EXAMPLES = workspace.ROOT / "examples/optimization"
USE_GROUPS = {"sensitive": ["Z001"], "other_bedrooms": ["Z002", "Z005", "Z007"],
              "shared": ["Z003", "Z004", "Z006"]}
SEPARATE = {f"Z{i:03d}": [f"Z{i:03d}"] for i in range(1, 8)}
CASES = {"grouped": (USE_GROUPS, 27), "independent": (SEPARATE, 36), "binary": (SEPARATE, 128),
         "ternary": (SEPARATE, 3 ** len(SEPARATE))}
LOW_STATIC = {"low-static": "binary", "low-static-full": "ternary"}


def alternative(name):
    """Keep the same loads, comfort tests, solver settings, zone order and control catalogue."""
    study, original = catalogue(LOW_STATIC[name])
    config = load_json(EXAMPLES / "roomair-low-static.json")
    for key in ("baseline", "heating_groups", "warning_policy"):
        if config[key] != original[key]:
            raise ValueError("Different control basis or warning screen")
    for key in ("kinds", "limits", "loads", "simulation", "scope"):
        if config["brief"][key] != original["brief"][key]:
            raise ValueError("Different building, simulation or acceptance basis")
    if name == "low-static-full":
        config["options"]["heating"] = dict(
            reference=original["options"]["heating"]["reference"], **config["options"]["heating"])
        config["source"] += " Include the original 22 C reference independently in every heating group."
    if config["options"] != original["options"]:
        raise ValueError("Different temperature options")
    return study, config


def catalogue(name):
    if name in LOW_STATIC:
        return alternative(name)
    groups, budget = CASES[name]
    config = load_json(EXAMPLES / "roomair-config.json")
    study = load_json(EXAMPLES / "roomair.json")
    bound = config["brief"]["simulation"]["comfort_fraction"]
    policy = study["policy"]
    policy["constraints"].append(dict(
        metric="min_sensitivity_fraction", op=">=", unit="1", value=bound,
        source="Additional study condition. Apply the primary comfort fraction to the alternate air speed too.",
    ))
    config["heating_groups"] = deepcopy(groups)
    for field in ("cooling", "equipment"):
        ref = config["baseline"][field]
        config["options"][field] = {ref: config["options"][field][ref]}
    choices = config["options"]["heating"]
    config["options"]["heating"] = dict(sorted(choices.items(), key=lambda item: item[1]))
    config["source"] += (
        " Follow-up on Swiss Dwellings 14870 only. Hold baseline equipment and cooling fixed."
        " Compare the original heating alternatives independently by group."
        " The first bedroom failed the initial air-speed sensitivity."
    )
    if name == "binary":
        del config["options"]["heating"]["reference"]
        config["source"] += " Two settings per room for a separate exhaustive cross-check."
    policy["search"] = dict(method="exact" if name in ("binary", "ternary") else "adaptive",
                            max_evaluations=budget)
    return study, config


def prepare(folder, *, low_static=False):
    folder = Path(folder).resolve()
    if not workspace.intake_output(folder):
        raise ValueError("Use a fresh directory in the selected project")
    folder.mkdir(parents=True, exist_ok=False)
    for name in (LOW_STATIC if low_static else CASES):
        study, config = catalogue(name)
        # Keep the physical neighbour order used by the adaptive solver.
        with (folder / (name + "-config.json")).open("x", encoding="utf8") as stream:
            json.dump(config, stream, indent=2, allow_nan=False)
        dump_json(folder / (name + ".json"), study)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--low-static", action="store_true", help="Prepare the AC026 two- and three-setting studies")
    args = parser.parse_args()
    prepare(args.folder, low_static=args.low_static)
