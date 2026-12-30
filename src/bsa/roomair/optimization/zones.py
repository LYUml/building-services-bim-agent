"""Resolve independent heating and cooling partitions on verified room identities."""

import re

NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}")
SETPOINTS = {"heating": "heat_c", "cooling": "cool_c"}
GROUP_FIELDS = frozenset(name + "_groups" for name in SETPOINTS)


def partitions(config):
    for name in SETPOINTS:
        field = name + "_groups"
        if field in config:
            yield name, config[field]


def validate(config, rooms):
    if "outdoor_air" in config:
        from .. import intake

        intake.validate(config["outdoor_air"], rooms)
    for name, groups in partitions(config):
        _partition(name, groups, rooms)


def _partition(name, groups, rooms):
    if not isinstance(groups, dict) or not groups:
        raise ValueError(f"Expected named {name} groups")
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
            raise ValueError(f"Each distinct {name} group must list its zones")
        names.add(group.lower())
        for key in keys:
            if not isinstance(key, str) or key in assigned:
                raise ValueError(f"Each zone must have exactly one {name} group")
            assigned.add(key)
    if assigned != {r["key"] for r in rooms}:
        raise ValueError(f"{name.title()} groups must cover the exact served zone set")


def expand(config, values):
    result = values.copy()
    for name, groups in partitions(config):
        value = result.pop(name)
        result.update({name + "." + key: value for key in sorted(groups)})
    return result


def available(config):
    """Narrow each controller's catalogue, retaining its baseline and declared option order."""
    if "group_options" not in config:
        return expand(config, config["options"])
    allowed = config["group_options"]
    if not isinstance(allowed, dict) or not allowed:
        raise ValueError("Expected group_options for at least one thermostat group")
    groups = {}
    for name, partition in partitions(config):
        if not isinstance(partition, dict):
            raise ValueError(f"Expected named {name} groups")
        for key in partition:
            if not isinstance(key, str) or not NAME.fullmatch(key):
                raise ValueError(f"Invalid {name} group")
            groups[name + "." + key] = name
    options = expand(config, config["options"])
    for key, ids in allowed.items():
        if key not in groups:
            raise ValueError("group_options keys must refer to explicit heating or cooling groups")
        values = options[key]
        if (
            not isinstance(ids, list)
            or not ids
            or not all(isinstance(i, str) and i in values for i in ids)
            or len(set(ids)) != len(ids)
            or config["baseline"][groups[key]] not in ids
        ):
            raise ValueError(f"Choose distinct declared {key} options including the baseline")
        options[key] = {option: value for option, value in values.items() if option in ids}
    return options


def bind(config, candidate, brief):
    # Reuse the common thermostat when both settings equal their baseline.
    for name, groups in partitions(config):
        field = SETPOINTS[name]
        values = config["options"][name]
        applied = {}
        for group, keys in groups.items():
            value = values[candidate[name + "." + group]]
            if value != brief["loads"][field]:
                applied.update({k: value for k in keys})
        if applied:
            brief["_room_" + field] = applied
