"""Optional integrated electric reheat for equipment with an explicit rating.

Use the zone moisture balance to derive a coil target. Never assume a trim
heater, simultaneous compressor heating or additional downstream equipment.
"""

from bsa.roomair import room_use
from .design_fields import fields
from .wenta import number


def validate(spec):
    s = spec["simulation"]
    active = [v["dry_rh"] for v in s["targets"] if "dry_rh" in v]
    if "humidity" not in s:
        if active:
            raise ValueError("Specify integral heater ratings for humidity trials")
        return
    h = s["humidity"]
    fields(h, "basis source maximum_rh allowance_h integrated_w")
    if (
        not isinstance(h["source"], str)
        or not h["source"].strip()
        or h["basis"] not in ("assumption", "catalogue", "brief")
    ):
        raise ValueError("Identify the humidity criteria and heater ratings")
    number(h["maximum_rh"], "maximum_rh", positive=True)
    number(h["allowance_h"], "allowance_h")
    if (
        h["maximum_rh"] > 100
        or h["allowance_h"] > len(s["awake_hours"]) * 365
        or "dry_rh" in s["targets"][0]
    ):
        raise ValueError(
            "Check humidity criteria and preserve a sensible-only baseline"
        )
    for target in active:
        number(target, "dry_rh", positive=True)
        if target >= h["maximum_rh"] or round(target, 1) != target:
            raise ValueError(
                "Use a humidity target below the project limit in tenths of a percent"
            )
    ratings = h["integrated_w"]
    names = {v["selection"] for v in spec["units"]}
    if (
        not isinstance(ratings, dict)
        or not ratings.keys() <= names
        or (active and not ratings)
    ):
        raise ValueError("Reference eligible room cabinets for humidity control")
    for v in ratings.values():
        number(v, "integral electric rating", positive=True)
        if round(v, 1) != v:
            raise ValueError("Provide integral heater ratings to tenths of a watt")


def control(target, dev):
    if "dry_rh" not in target or "reheat_w" not in dev:
        return {k: target[k] for k in ("summer", "winter")}
    return dict(target)


def request(r, b):
    """Dry only if the coil can cool and the rated heater can restore the
    required outlet. Count actual heater electricity, including part load.
    """
    p = b["loads"]
    g = room_use.requirements(r, b, central=True)
    vapour = g["latent_w"] / p["latent_heat"]
    inf = p["rho"] * p["ach"] * r["h"] * r["sim_area_m2"] / 3600
    dev = r["machines"]["Local"]
    dry = r["targets"]["dry_rh"] / 100
    return [
        f"SET TrimLimit = {dev['reheat_w']:.8f}",
        "SET Wanted = Demand",
        "SET DryRun = 0",
        f"SET GoalW = @WFnTdbRhPb SetT {dry:.8f} WeatherP",
        f"SET Water = ({vapour:.12f} * PeopleOn) + ({inf:.12f} * (WeatherW - GoalW))",
        "SET Water = Water + MoistOA - (FlowOA * GoalW)",
        "SET WantedW = @Max 0.00001 (GoalW - (Water / Mass))",
        "IF Win > WantedW",
        "SET Dew = @TdpFnWPb WantedW WeatherP",
        "SET FloorT = Wanted - (TrimLimit / (Mass * Cin))",
        "SET NewT = @Max FloorT Dew",
        "IF (NewT < Tin) && (NewT < Wanted)",
        "SET Demand = NewT",
        "SET DryRun = 1",
        "ENDIF",
        "ENDIF",
    ]


def restore():
    return [
        "SET Reheat = 0",
        "IF (DryRun == 1) && (Cooling > 0)",
        "SET TrimNeed = @Max 0 (Mass * Cout * (Wanted - Tout))",
        "SET Reheat = @Min TrimLimit TrimNeed",
        "SET Tout = Tout + (Reheat / (Mass * Cout))",
        "ENDIF",
    ]


def summary(s, rh, awake):
    cfg = s["humidity"]
    # Use every occupied hourly mean including the samples outside the
    # PMV domain. Saturation does not count as a usable comfort reading.
    high = int((rh[awake] > cfg["maximum_rh"]).sum())
    return dict(
        limit=cfg["maximum_rh"],
        hours=high,
        allowance_h=cfg["allowance_h"],
        exceeded=high > cfg["allowance_h"],
    )
