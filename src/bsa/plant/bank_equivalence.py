"""Reconcile split and shared-air room identities, mounting and heat balances."""

import math

from bsa.split_system import mounting


def check(model, units):
    """Reconcile load boundaries on both the planned and the installed system."""
    choice = model.get("ifc_scope", {}).get("system_choice")
    if not choice:
        return
    expected = choice["rooms"]
    if constraints := choice.get("height_failures"):
        actual = {model["ifc_rooms"][z["id"]]["guid"]: z for z in model["zones"]}
        for guid, rule in constraints.items():
            if guid not in actual or any(
                rule.get(k) != v
                for k, v in mounting.limit(actual[guid]["h"]).items()
            ):
                raise ValueError("Changed mounting limit or room height " + guid)
    seen = set()
    for unit in units:
        for key, r in unit["rooms"].items():
            guid = model["ifc_rooms"][r["id"]]["guid"]
            if guid in seen or guid not in expected or expected[guid]["id"] != r["id"]:
                raise ValueError("Duplicate or unknown shared alternative room " + key)
            seen.add(guid)
            a, b = expected[guid]["split"], r["duty"]
            old, new = a["program"], b["program"]
            for field in (
                "people",
                "use",
                "outdoor_lps",
                "sensible_w",
                "latent_w",
                "components_lps",
            ):
                if old[field] != new[field]:
                    raise ValueError("Changed programme " + key + " " + field)
            for field, outdoor in (
                ("sensible_w", "outdoor_sensible_w"),
                ("latent_w", "outdoor_latent_w"),
                ("heating_w", "outdoor_heating_w"),
            ):
                if not math.isclose(
                    a[field], b[field] + old[outdoor], rel_tol=1e-10, abs_tol=1e-6
                ):
                    raise ValueError("Reconcile outdoor duty " + key + " " + field)
            for load in (a, b):
                if not math.isclose(
                    load["cooling_w"],
                    load["sensible_w"] + load["latent_w"],
                    rel_tol=1e-10,
                    abs_tol=1e-6,
                ):
                    raise ValueError("Reconcile cooling duty " + key)
            if not delivered(unit, key, r) + 0.01 >= new["outdoor_lps"]:
                raise ValueError("Insufficient shared outdoor air " + key)
    if seen != expected.keys():
        raise ValueError("Incomplete system alternative")


def delivered(unit, key, r):
    balance = unit["network"].get("air_balance")
    value = balance["delivered_lps"][key] if balance else r["flow_lps"]
    if not math.isfinite(value) or value < 0 or value > r["flow_lps"] + 0.01:
        raise ValueError("Invalid shared outdoor air " + key)
    return value
