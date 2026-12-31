"""Check the declared thermostat, solar, ventilation and water alternatives."""

import math

from bsa.split_system.ventilation_duty import validate_pressure
from . import preheat_options, radiant_proposal


def validate_solar(b):
    cfg = b["control_study"]
    if "solar_control" not in cfg:
        return
    authority = cfg["solar_control"]
    s = b["simulation"]
    if (
        not isinstance(authority, dict)
        or set(authority) != {"source", "basis"}
        or authority["basis"] not in ("assumption", "project")
        or not isinstance(authority["source"], str)
        or not authority["source"].isascii()
        or not authority["source"].isprintable()
        or not authority["source"].strip()
        or len(authority["source"]) > 130
        or any(type(s.get(k)) not in (int, float) for k in ("shgc", "variant_shgc"))
        or not 0 < s["variant_shgc"] < s["shgc"] < 1
    ):
        raise ValueError(
            "Provide solar control authority, basis and a lower conditional SHGC"
        )


def validate(b):
    cfg = b["control_study"]
    if (
        not b.get("split")
        or not isinstance(cfg, dict)
        or set(cfg) - {"solar_control", "preheat", "ventilation_pressure", "radiant"}
        != {"source", "heating_c", "max_extra_kwh"}
    ):
        raise ValueError(
            "Specify split control alternatives, annual electricity allowance and source"
        )
    validate_solar(b)
    if "ventilation_pressure" in cfg:
        validate_pressure(b)
    if "preheat" in cfg:
        preheat_options.validate(b)
    if "radiant" in cfg:
        radiant_proposal.validate(b)
    values = cfg["heating_c"]
    source = cfg["source"]
    if (
        not isinstance(source, str)
        or not source.isascii()
        or not source.isprintable()
        or not source.strip()
        or len(source) > 110
    ):
        raise ValueError("Provide a printable authority for the control choices")
    if (
        not isinstance(values, list)
        or not (0 if "radiant" in cfg else 1)
        <= len(values) + len(cfg.get("preheat", {}).get("heating_c", []))
        <= 6
        or any(
            type(t) not in (int, float) or not math.isfinite(t)
            for t in values + [cfg["max_extra_kwh"]]
        )
    ):
        raise ValueError(
            "One to six finite heating choices and a finite energy allowance required"
        )
    if (
        cfg["max_extra_kwh"] < 0
        or len(set(values)) != len(values)
        or any(
            not b["loads"]["cold_c"] < t < b["loads"]["cool_c"]
            or t == b["loads"]["heat_c"]
            or round(t, 2) != t
            for t in values
        )
    ):
        raise ValueError(
            "Check heating alternatives, precision, deadband and annual limit"
        )
