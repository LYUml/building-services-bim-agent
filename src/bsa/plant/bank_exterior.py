"""Combine weather terminals, AHU casing radiation and heat pump sound power.

Project ceilings for separate radiating surfaces are not sound measurements.
Apply the explicit guard band to simultaneous levels, never to individual watts.
"""

import math

import numpy as np
from bsa.split_system import sound
from .design_fields import positive

# The reused divergence convention is 20 log10(r) + 11. Restore the exact
# sphere area here so that an allocated acoustic margin is never rounded up.
EXACT_DB = 11.0 - 10.0 * math.log10(4 * math.pi)
ROLES = {"AH": "casing", "OA": "intake", "EA": "relief"}


def validate(cfg, units):
    if "outdoor_sound" not in cfg:
        return
    a = cfg["outdoor_sound"]
    if (
        not isinstance(a, dict)
        or set(a) != {"limit_dba", "reserve_db", "by_unit"}
        or not positive(a["limit_dba"])
        or type(a["reserve_db"]) not in (int, float)
        or not 0 <= a["reserve_db"] < a["limit_dba"] <= 160
        or not isinstance(a["by_unit"], dict)
        or a["by_unit"].keys() != {u["id"] for u in units}
    ):
        raise ValueError(
            "Require an outdoor sound budget and one source set per air handler type"
        )
    for key, row in a["by_unit"].items():
        if (
            not isinstance(row, dict)
            or set(row) != {"basis", "source", *ROLES.values()}
            or row["basis"] not in ("design_limit", "catalogue", "assumption")
            or not isinstance(row["source"], str)
            or not row["source"].strip()
            or any(not positive(row[k]) or row[k] > 160 for k in ROLES.values())
        ):
            raise ValueError(
                "Provide separate A-weighted casing and free terminal sound powers for "
                + key
            )


def emitters(banks, cfg, separate=None):
    result = {}
    for bank in banks:
        nodes = bank["network"]["nodes"]
        ratings = cfg["outdoor_sound"]["by_unit"][bank["unit"]]
        expected = {prefix + bank["tag"] for prefix in ROLES}
        if expected != {k for k, v in nodes.items() if v["kind"] in ("AHU", "hood")}:
            raise ValueError("Incomplete radiating surfaces at " + bank["tag"])
        for prefix, role in ROLES.items():
            mark = prefix + bank["tag"]
            item = nodes[mark]
            if (
                mark in result
                or item["kind"] != ("AHU" if prefix == "AH" else "hood")
                or item["selection"] != (bank["unit"] if prefix == "AH" else prefix)
            ):
                raise ValueError("Duplicate or mismatched sound source " + mark)
            result[mark] = dict(
                role=role,
                xyz=item["xyz"],
                lwa=ratings[role],
                basis=ratings["basis"],
                source=ratings["source"],
            )
    if separate:
        for c in separate["circuits"].values():
            for k, role in (("fan", "fan casing"), ("hood", "vent hood")):
                key = c["entry"][k]
                item = c["network"]["nodes"][key]
                if key in result or item["kind"] != ("AHU" if k == "fan" else "hood"):
                    raise ValueError("Separate exhaust emitter mismatch " + key)
                result[key] = dict(
                    role=role,
                    xyz=item["xyz"],
                    lwa=c["duty"][k + "_lwa"],
                    basis=separate["basis"],
                    source=separate["source"],
                )
    return result


def field(sources, windows, near_m):
    pts = np.array([p["xyz"] for p in windows], float)
    terms = {}
    for mark, item in sources.items():
        distances, levels = sound.contribution(item["xyz"], item["lwa"], pts, 2)
        if distances.min() < near_m:
            raise ValueError(
                "Unresolved near field from "
                + mark
                + " to "
                + windows[int(distances.argmin())]["id"]
            )
        terms[mark] = levels + EXACT_DB
    return terms


def residual(banks, windows, cfg, separate=None):
    """Available power at each window in the units used during condenser search."""
    a = cfg["outdoor_sound"]
    terms = field(emitters(banks, cfg, separate), windows, cfg["near_field_m"])
    budget = a["limit_dba"] - a["reserve_db"]
    used = sound.dbsum(list(terms.values()), axis=0)
    if np.any(used >= budget):
        raise ValueError(
            "Air handler and weather terminal sound exhaust the budget at "
            + windows[int(used.argmax())]["id"]
        )
    return (1.0 - 10.0 ** ((used - budget) / 10)) * 10 ** (
        (budget - cfg["window_limit_dba"] - EXACT_DB) / 10
    )


def evaluate(banks, pairs, windows, cfg, separate=None):
    """Rebuild all terms from the current equipment and hood coordinates."""
    a = cfg["outdoor_sound"]
    sources = emitters(banks, cfg, separate)
    if set(pairs) != {"AH" + v["tag"] for v in banks}:
        raise ValueError("Outdoor sound coverage mismatch")
    for mark, v in pairs.items():
        key = v["outdoor"]
        if key in sources or key != "O" + mark:
            raise ValueError("Unexpected outdoor source " + key)
        sources[key] = dict(
            role="heat_pump",
            xyz=v["xyz"],
            lwa=v["unit"]["cooling_lwa"],
            basis="catalogue",
            source=v["unit"]["model"],
        )
    terms = field(sources, windows, cfg["near_field_m"])
    totals = sound.dbsum(list(terms.values()), axis=0)
    peak = int(totals.argmax())
    budget = a["limit_dba"] - a["reserve_db"]
    if totals[peak] > budget + 1e-8:
        raise ValueError(
            "Combined sound exceeds reserved limit at " + windows[peak]["id"]
        )
    return dict(
        sources=sources,
        critical=windows[peak]["id"],
        peak_dba=float(totals[peak]),
        target_dba=a["limit_dba"],
        reserved_db=a["reserve_db"],
        headroom_db=float(budget - totals[peak]),
        windows=[
            dict(
                w,
                total_dba=float(totals[i]),
                contributions_dba={k: float(t[i]) for k, t in terms.items()},
            )
            for i, w in enumerate(windows)
        ],
        field_verified=False,
    )


def compare(expected, observed):
    if (
        expected["sources"].keys() != observed["sources"].keys()
        or len(expected["windows"]) != len(observed["windows"])
        or not abs(expected["peak_dba"] - observed["peak_dba"]) <= 1e-5
        or any(
            expected[k] != observed[k]
            for k in ("reserved_db", "target_dba", "field_verified")
        )
    ):
        raise ValueError("Changed outdoor sound inventory")
    for mark, row in observed["sources"].items():
        prior = expected["sources"][mark]
        if (
            not math.dist(row["xyz"], prior["xyz"]) <= 1e-6
            or dict(row, xyz=prior["xyz"]) != prior
        ):
            raise ValueError("Changed exterior noise source " + mark)
    for a, b in zip(expected["windows"], observed["windows"], strict=True):
        x, y = a["contributions_dba"], b["contributions_dba"]
        if (
            a["id"] != b["id"]
            or x.keys() != y.keys()
            or not math.dist(a["xyz"], b["xyz"]) <= 1e-6
            or not abs(a["total_dba"] - b["total_dba"]) <= 1e-5
            or any(not abs(x[k] - v) <= 1e-5 for k, v in y.items())
        ):
            raise ValueError("Outdoor sound differs after reopening " + a["id"])
