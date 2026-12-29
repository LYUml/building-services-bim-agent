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
SEASONS = ("cooling-check", "seasonal", "seasonal-zones")
CONTROLLER = "half-degree"
TARGETED = "targeted"
ROOM_COOLING = "room-cooling"
COOLING_GROUPS = {"warm_limit": ["Z005", "Z007"], "remaining": ["Z001", "Z002", "Z003", "Z004", "Z006"]}


def seasons(name):
    """Compare common cooling with separate controls for rooms sensitive to warm settings."""
    study, config = alternative("low-static")
    if name == "cooling-check":
        config["heating_groups"] = {"all": list(SEPARATE)}
        config["options"]["cooling"] = dict(base=24.5, c24=24., c2475=24.75, c25=25., relaxed=25.5)
        config["source"] = (
            "Exploratory uniform cooling sensitivity for seven rooms at 24, 24.5, 24.75, 25 and 25.5 C, "
            "with uniform 22.8 or 23 C heating. The original design targets, equipment and room screens "
            "apply. Thermostat settings remain assumptions."
        )
    elif name == "seasonal":
        config["options"]["cooling"] = dict(c24=24., base=24.5, c2475=24.75)
        config["source"] += (
            " Compare 24, 24.5 and 24.75 C cooling as study assumptions. These setpoints retained at least "
            "one choice in the uniform screening run. Other setpoints remain outside this catalogue."
        )
    else:
        config["options"]["cooling"] = dict(c24=24., base=24.5, c2475=24.75, c25=25., relaxed=25.5)
        config["cooling_groups"] = deepcopy(COOLING_GROUPS)
        config["source"] += (
            " The exploratory uniform run at 23 C heat and 25.5 C cool missed the primary comfort floor "
            "in Z005 and Z007. Give those two rooms a common cooling control and the other five a second "
            "control. Test all five exploratory cooling settings in both groups, including those that "
            "failed in the uniform run. This is one assumed partition."
        )
    heating = len(config["options"]["heating"]) ** len(config["heating_groups"])
    cooling = len(config["options"]["cooling"]) ** len(config.get("cooling_groups", ["all"]))
    study["policy"]["search"] = dict(method="exact", max_evaluations=heating * cooling)
    return study, config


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


def half_degree():
    """Use 23°C as the reference so that the whole grid lies on half-degree commands."""
    from bsa.roomair.optimization.choices import canonical_hash

    study, config = seasons("seasonal-zones")
    parent = config["brief_sha256"]
    if canonical_hash(config["brief"]) != parent or config["brief"]["loads"]["heat_c"] != 22.8:
        raise ValueError("Different parent dwelling brief")
    config["options"]["heating"] = dict(h225=22.5, warm=23.)
    del config["options"]["cooling"]["c2475"]
    config["baseline"]["heating"] = "warm"
    config["brief"]["loads"]["heat_c"] = 23.
    config["brief_sha256"] = canonical_hash(config["brief"])
    config["source"] = (
        f"Controller sensitivity for Swiss Dwellings 14870, derived from the AC026 brief {parent}. "
        "Use the same seven heating and two cooling groups as seasonal-zones. Set the reference heating "
        "command to 23 C instead of 22.8 C. Compare 22.5 and 23 C heating with 24 to 25.5 C cooling "
        "in 0.5 C increments. This hypothetical interface assumes independent zones and no rounding "
        "of simulated outcomes. Controller compatibility and site installation remain unverified."
    )
    study["policy"]["search"] = dict(method="exact", max_evaluations=2 ** 7 * 4 ** 2)
    return study, config


def targeted():
    """Test an additional heating command in a small set of explicitly shared zones."""
    study, config = half_degree()
    config["heating_groups"] = {
        "Z007": ["Z007"],
        "pair": ["Z003", "Z006"],
        "remaining": ["Z001", "Z002", "Z004", "Z005"],
    }
    config["options"]["heating"]["h235"] = 23.5
    config["source"] = (
        "Additional half-degree commands for a separate AC026 study of Swiss Dwellings 14870. "
        "The uniform reference is 23 C heating and 24.5 C cooling. The hourly check indicated a "
        "shortfall in Z007. Give Z007 a separate command. Link Z003 and Z006 as in the heating "
        "changes of seasonal-zones C00878, with the other four rooms sharing a third command. "
        "Test 22.5, 23 and 23.5 C heating, with the same two cooling groups as half-degree. "
        "These are exploratory operating assumptions. Verify the deadband and grouping on site."
    )
    study["policy"]["search"] = dict(method="exact", max_evaluations=3 ** 3 * 4 ** 2)
    return study, config


def room_cooling():
    """Split the shared command of five rooms with a restricted local cooling range."""
    study, config = targeted()
    config["cooling_groups"] = {
        "warm_limit": list(COOLING_GROUPS["warm_limit"]),
        **{k: [k] for k in COOLING_GROUPS["remaining"]},
    }
    del config["options"]["cooling"]["relaxed"]
    config["group_options"] = {
        "heating.Z007": ["warm", "h235"],
        "heating.pair": ["h225", "warm"],
        "heating.remaining": ["warm"],
        "cooling.warm_limit": ["c24", "base"],
        **{"cooling." + k: ["base", "c25"] for k in COOLING_GROUPS["remaining"]},
    }
    config["source"] = (
        "Separate cooling commands for five rooms in the AC026 study of Swiss Dwellings 14870. "
        "In targeted, C00129 and C00236 bracket the reference electricity at 24.5 and 25 C cooling "
        "for those five rooms. Test each of the two values independently in each of them. Keep "
        "Z005 and Z007 together at 24 or 24.5 C. Compare Z007 heating at 23 or 23.5 C and the "
        "Z003/Z006 pair at 22.5 or 23 C. Keep the other four rooms at 23 C heating. The uniform "
        "23/24.5 C reference remains available. Confirm controllers, deadband and sensors on site."
    )
    study["policy"]["search"] = dict(method="exact", max_evaluations=2 ** 8)
    return study, config


def catalogue(name):
    if name == ROOM_COOLING:
        return room_cooling()
    if name == TARGETED:
        return targeted()
    if name == CONTROLLER:
        return half_degree()
    if name in SEASONS:
        return seasons(name)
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


def prepare(folder, *, low_static=False, seasonal=False, controller=False, targeted=False, individual=False):
    folder = Path(folder).resolve()
    if sum((low_static, seasonal, controller, targeted, individual)) > 1:
        raise ValueError("Choose one control study series")
    if not workspace.intake_output(folder):
        raise ValueError("Use a fresh directory in the selected project")
    folder.mkdir(parents=True, exist_ok=False)
    selected = SEASONS if seasonal else LOW_STATIC if low_static else CASES
    if individual:
        selected = (ROOM_COOLING,)
    elif targeted or controller:
        selected = (TARGETED if targeted else CONTROLLER,)
    for name in selected:
        study, config = catalogue(name)
        if name == "cooling-check":
            dump_json(folder / (name + "-config.json"), config)
            dump_json(folder / (name + ".json"), study)
            continue
        # Keep the physical neighbour order used by the adaptive solver.
        with (folder / (name + "-config.json")).open("x", encoding="utf8") as stream:
            json.dump(config, stream, indent=2, allow_nan=False)
        dump_json(folder / (name + ".json"), study)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--low-static", action="store_true", help="Prepare the AC026 two- and three-setting studies")
    group.add_argument("--seasonal", action="store_true", help="Prepare studies varying both heating and cooling")
    group.add_argument("--controller", action="store_true", help="Prepare the hypothetical half-degree controller study")
    group.add_argument("--targeted", action="store_true", help="Prepare the three-group heating extension with 23.5 C")
    group.add_argument("--room-cooling", action="store_true", help="Prepare the five separate cooling controls")
    args = parser.parse_args()
    prepare(args.folder, low_static=args.low_static, seasonal=args.seasonal,
            controller=args.controller, targeted=args.targeted, individual=args.room_cooling)
