"""An access assumption limits choices. It cannot establish the installed control side."""

from bsa.design_inputs import identifier, keys, table

UNITS = {"access_conflicts": "count", "rooms_both_sides_clear": "count", "rooms_without_access": "count"}


def validate(spec):
    keys(spec, ("source", "requirement", "zones"), "Service access")
    identifier(spec["source"], "basis for the service access requirement")
    mode = spec["requirement"]
    if mode not in ("both", "either", "specified"):
        raise ValueError("Require both sides, either side per room or a specified side per room")
    if mode == "specified":
        if any(v not in ("left", "right") for v in table(spec["zones"], "service sides").values()):
            raise ValueError("Declare left or right for every affected room")
    elif spec["zones"] != {}:
        raise ValueError("Only a specified side policy accepts zone assignments")


def check(spec, findings):
    mode = spec["requirement"]
    zones = table(findings["zones"], "indoor unit access")
    if mode == "specified":
        keys(spec["zones"], zones, "Service side assignments")
    both = none = 0
    errors = []
    for name, item in sorted(zones.items()):
        available = set(item["clear_hands"]) if item["assessed"] else set()
        if available - {"left", "right"}:
            raise ValueError("Unexpected service side")
        both += len(available) == 2
        none += not available
        if not item["assessed"]:
            errors.append(name + " has no reviewed service access profile")
        elif mode == "either" and not available:
            errors.append(name + " has no clear service side")
        elif mode != "either":
            required = {"left", "right"} if mode == "both" else {spec["zones"][name]}
            errors.extend(f"{name} {side} service access obstructed" for side in sorted(required - available))
    metrics = dict(access_conflicts=len(findings["conflicts"]), rooms_both_sides_clear=both,
                   rooms_without_access=none)
    return dict(metrics=metrics, failures=errors, assessment=findings, requirement=spec)
