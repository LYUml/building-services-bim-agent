"""Optional, constant mechanical intake in addition to declared background leakage."""

from math import isfinite

from bsa.readback.model import identifier, number
from ..outdoor_loads import additions as additions, background as background, design as design


def _record(data, keys):
    if not isinstance(data, dict) or set(data) != set(keys.split()):
        raise ValueError("Expected outdoor-air fields: " + keys)


def validate(spec, rooms=None):
    _record(spec, "source background_ach zones")
    identifier(spec["source"], "outdoor-air design source")
    if number(spec["background_ach"]) < 0:
        raise ValueError("Specify nonnegative background infiltration in ACH")
    feeds = spec["zones"]
    if not isinstance(feeds, dict) or not feeds:
        raise ValueError("Identify rooms receiving mechanical intake")
    for key, row in feeds.items():
        identifier(key, "outdoor-air zone")
        _record(row, "flow_l_s pressure_pa total_efficiency")
        q, p, eta = (number(row[k], positive=True) for k in ("flow_l_s", "pressure_pa", "total_efficiency"))
        if eta > 1 or not isfinite(q * p / eta):
            raise ValueError("Expected finite fan duty and total efficiency in (0,1]")
    if rooms is not None and not feeds.keys() <= {r["key"] for r in rooms}:
        raise ValueError("Unknown mechanical outdoor-air zone")
