"""Expand only the heating variable when an explicit zone partition is given."""

import re

NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}")


def validate(config, rooms):
    if "heating_groups" not in config:
        return
    groups = config["heating_groups"]
    if not isinstance(groups, dict) or not groups:
        raise ValueError("Expected named heating groups")
    assigned = set()
    names = set()
    for group, keys in groups.items():
        if (
            not isinstance(group, str)
            or not NAME.fullmatch(group)
            or group.lower() in names
            or not isinstance(keys, list)
            or not keys
        ):
            raise ValueError("Each distinct heating group must list its zones")
        names.add(group.lower())
        for key in keys:
            if not isinstance(key, str) or key in assigned:
                raise ValueError("Each zone must have exactly one heating group")
            assigned.add(key)
    if assigned != {r["key"] for r in rooms}:
        raise ValueError("Heating groups must cover the exact served zone set")


def expand(config, values):
    if "heating_groups" not in config:
        return values.copy()
    result = {k: v for k, v in values.items() if k != "heating"}
    result.update({"heating." + key: values["heating"] for key in sorted(config["heating_groups"])})
    return result


def bind(config, candidate, brief):
    # Preserve the base device control and its IDF when a group is unchanged.
    if "heating_groups" not in config:
        return
    values = config["options"]["heating"]
    applied = {}
    for group, zones in config["heating_groups"].items():
        heat = values[candidate["heating." + group]]
        if heat != brief["loads"]["heat_c"]:
            applied.update({k: heat for k in zones})
    if applied:
        brief["_room_heat_c"] = applied
