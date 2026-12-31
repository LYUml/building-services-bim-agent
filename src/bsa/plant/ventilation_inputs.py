"""Validate the declared exhaust system, fan data and added dirty-filter resistance."""

import re

from . import wenta


def filter_loading(air):
    if "filter_loading" not in air:
        return dict(S=0, E=0)
    test = air["filter_loading"]
    if (
        not isinstance(test, dict)
        or set(test) != {"basis", "source", "control", "added_pa"}
        or test["basis"] not in ("brief", "assumption", "catalogue")
        or not isinstance(test["source"], str)
        or not test["source"].strip()
        or test["control"] != "constant_volume"
        or not isinstance(test["added_pa"], dict)
        or set(test["added_pa"]) != {"S", "E"}
    ):
        raise ValueError(
            "Identify the constant-volume control basis and filter increments on both fans"
        )
    values = {
        k: wenta.number(test["added_pa"][k], "filter pressure " + k) for k in "SE"
    }
    if not any(values.values()):
        raise ValueError("Specify a positive filter pressure increase")
    return values


def exhaust(air, *, balanced=False):
    spec = air["separate_exhaust"].get("system")
    positive = {
        "hood_offset_m",
        "room_offset_m",
        "centre_m",
        "access_m",
        "terminal_size_m",
        "grille_pa",
        "hood_pa",
        "transfer_pa",
        "filter_pa",
    }
    if (
        not isinstance(spec, dict)
        or spec.keys()
        != positive
        | {
            "source",
            "basis",
            "control",
            "operation",
            "makeup_condition",
            "fans",
            "duct_mm",
            "fan_offsets_m",
        }
        or spec["basis"] not in ("brief", "assumption")
        or not isinstance(spec["source"], str)
        or not spec["source"].strip()
        or not spec["source"].isprintable()
        or spec["control"] != "constant_volume"
        or spec["operation"] != "shared_schedule"
        or spec["makeup_condition"] != "unconditioned"
    ):
        raise ValueError(
            "Specify the separate constant-volume fan system, schedule and makeup condition"
        )
    if balanced:
        if wenta.number(spec["transfer_pa"], "direct room transfer pressure"):
            raise ValueError("A dedicated room pair has no door transfer")
        positive.remove("transfer_pa")
    for field in positive:
        wenta.number(spec[field], field, positive=True)
    for field in ("fan_offsets_m", "duct_mm"):
        values = spec[field]
        if (
            not isinstance(values, list)
            or not values
            or not all(wenta.number(v, field, positive=True) for v in values)
            or len(values) != len(set(values))
        ):
            raise ValueError("Specify distinct " + field)
    seen = set()
    if not isinstance(spec["fans"], list) or not spec["fans"]:
        raise ValueError("Supply separate fan options")
    for f in spec["fans"]:
        if (
            not isinstance(f, dict)
            or f.keys()
            != {"id", "curve", "efficiency", "size_m", "casing_lwa", "hood_lwa"}
            or not isinstance(f["id"], str)
            or not re.fullmatch(r"[A-Za-z0-9._-]{1,20}", f["id"])
            or f["id"] in seen
            or not isinstance(f["curve"], list)
            or not all(isinstance(p, list) and len(p) == 2 for p in f["curve"])
        ):
            raise ValueError("Identify fan, envelope, curve points and sound power")
        seen.add(f["id"])
        wenta.margin(f["curve"], 0, 0)
        wenta.power_w(0, 0, f["efficiency"])
        wenta.number(f["size_m"], "fan size", positive=True)
        for key in ("casing_lwa", "hood_lwa"):
            if wenta.number(f[key], key, positive=True) > 160:
                raise ValueError("Check separate fan sound power")
    return spec
