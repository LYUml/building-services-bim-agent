"""Screen one ERQ-AW1 outdoor unit per field AHU. No rating extrapolation.

The coil is rated at the conditions in the kit manual, whereas the unit
limits used by the air solver are project assumptions at design conditions.
Both limits must fit the explicitly derated nominal pair. Results are held
for OEM selection, including part load and defrost.
"""

from decimal import Decimal, ROUND_HALF_UP
import math

SOURCES = {
    "product": dict(
        url="https://www.daikin.eu/en_us/products/product.table.html/ERQ-AW1.html",
        sha256="962e9e0429934ccb1695875126f239dd31eb8b3b9aebaf3e4e39cfe763cefda1",
        basis="Nominal cooling at 27/19 C DB/WB indoors and 35 C outdoors. Heating at 20 C indoors and 7/6 C DB/WB outdoors. Both at 5 m equivalent and zero lift.",
    ),
    "lines": dict(
        url="https://www.daikin.eu/content/dam/document-library/installation-manuals/ERQ-A7W1B_4PWEN51323-1B_Installation%20manuals_English.pdf",
        sha256="0c8523bb0f9c79575239afdfff3076628eb4cd66d96a327ec846292b882f253f",
        basis="4PW51323-1B printed pp. 4, 6. OD from specifications. Check accessory and site connections.",
    ),
    "coil": dict(
        url="https://www.daikin.eu/content/dam/document-library/installation-manuals/opt-and-acc/ekeacb/EKEACB.EKEXVA_Installation.Operation%20manual_4PEN724517-1C_English.pdf",
        sha256="f8e9aeee2b68c53206ddc718c93129690e807c9edf0f9ea58496a8c921c9809b",
        basis="4P724517-1C pp. 15-17, 25. R410A pair. Cooling SST 6 C, 27/19 DB/WB and 5 K superheat. Heating SST 46 C, 20 DB and 3 K subcool.",
    ),
}
# Nominal cooling and heating kW, size XYZ m, kg, sound power dBA,
# cooling airflow m3/min, gas OD mm, minimum gas wall mm, factory kg.
MODELS = {
    125: (14.0, 16.0, (0.635, 0.765, 1.68), 159, 72, 95, 15.9, 0.99, 6.2),
    200: (22.4, 25.0, (0.930, 0.765, 1.68), 187, 78, 171, 19.1, 0.80, 7.7),
    250: (28.0, 31.5, (0.930, 0.765, 1.68), 240, 78, 185, 22.2, 0.80, 8.4),
}
# Common valve subset. Both coil ratings must match a single class.
VALVES = {
    100: (10.0, 13.1, 11.2, 14.7, 1.51),
    125: (13.2, 15.4, 14.8, 17.3, 1.98),
    140: (15.5, 21, 17.4, 23.6, 2.54),
    200: (21.1, 24.6, 23.7, 27.7, 3.02),
    250: (24.7, 30.8, 27.8, 34.7, 3.97),
}
SERVICE = "One EKEACBVE and one EKEXVA inside each field AHU. Straight external runs to assumed aligned service interfaces. Confirm internal pipe length, accessory fittings, pressure, trapped oil, charge and service access."
SCOPE = "Nominal pair screen only. Confirm coil selection, all operating points, refrigerant safety, sound, airflow, platform, supports and statutory requirements. No site readings."


def positive(v):
    return type(v) in (int, float) and math.isfinite(v) and v > 0


def valve(c):
    if (
        not isinstance(c, dict)
        or set(c) != {"cooling_kw", "heating_kw", "volume_l", "design_mpa"}
        or not all(map(positive, c.values()))
        or c["design_mpa"] < 4
    ):
        raise ValueError(
            "Check DX heat exchanger ratings, volume and R410A design pressure"
        )
    for key, (a, b, u, v, limit) in VALVES.items():
        if a <= c["cooling_kw"] <= b and u <= c["heating_kw"] <= v:
            if c["volume_l"] < limit:
                raise ValueError("Insufficient coil volume for EKEXVA" + str(key))
            return key
    raise ValueError("No supported EKEXVA covers both coil ratings")


def screen(unit, cfg):
    if not positive(unit.get("resistance_reheat_kw")):
        raise ValueError(
            "Provide the independent resistance reheat capacity for " + unit["id"]
        )
    coil = cfg["coils"][unit["id"]]
    key = valve(coil)
    rows = []
    for code, (c, h, dims, kg, power, flow, gas, wall, charge) in MODELS.items():
        if (code == 125 and key > 140) or (code == 250 and key < 125):
            continue
        cool = min(c, coil["cooling_kw"]) * cfg["cooling_fraction"]
        heat = min(h, coil["heating_kw"]) * cfg["heating_fraction"]
        if unit["cooling_kw"] > cool + 1e-8 or unit["heat_kw"] > heat + 1e-8:
            continue
        rows.append(
            dict(
                model=f"ERQ{code}A7W1B",
                valve=f"EKEXVA{key}",
                nominal_kw_th=[c, h],
                assumed_limits_kw_th=[cool, heat],
                solver_limits_kw_th=[unit["cooling_kw"], unit["heat_kw"]],
                resistance_reheat_kw=unit["resistance_reheat_kw"],
                size=list(dims),
                mass_kg=kg,
                cooling_lwa=power,
                cooling_m3s=flow / 60,
                gas_mm=gas,
                gas_wall_mm=wall,
                liquid_mm=9.52,
                liquid_wall_mm=0.8,
                factory_kg=charge,
            )
        )
    if not rows:
        raise ValueError(
            "No supported heat pump covers both assumed design limits of " + unit["id"]
        )
    return rows


def products(air):
    cfg = air["heat_rejection"]
    numbers = {
        "cooling_fraction",
        "heating_fraction",
        "window_limit_dba",
        "clearance_m",
        "near_field_m",
        "line_pitch_m",
        "first_tap_m",
        "internal_liquid_m",
        "hood_separation_m",
    }
    if (
        not isinstance(cfg, dict)
        or set(cfg) - {"outdoor_sound"}
        != numbers | {"basis", "source", "coils", "runs_m", "boundary"}
        or cfg["basis"] not in ("brief", "assumption")
        or not isinstance(cfg["source"], str)
        or not cfg["source"].strip()
        or cfg["boundary"] != "paired_erq_on_open_platform"
        or not all(positive(cfg[k]) for k in numbers)
        or max(cfg["cooling_fraction"], cfg["heating_fraction"]) > 1
        or cfg["first_tap_m"] < 0.05
        or cfg["line_pitch_m"] < 0.10
        or cfg["internal_liquid_m"] > 5
        or cfg["clearance_m"] < 1
        or not isinstance(cfg["runs_m"], list)
        or not cfg["runs_m"]
        or not all(positive(v) for v in cfg["runs_m"])
        or not isinstance(cfg["coils"], dict)
        or set(cfg["coils"]) != {u["id"] for u in air["units"]}
        or "condensate" not in air
    ):
        raise ValueError(
            "Specify DX study basis, coil for each AHU, external runs, access, condensate and acoustic constraints"
        )
    from . import bank_exterior

    bank_exterior.validate(cfg, air["units"])
    return {u["id"]: screen(u, cfg) for u in air["units"]}


def inventory(pair, run_m, internal_m):
    length = round(run_m + internal_m, 6)
    if not (5 - 1e-7 <= run_m and length <= 50 and 0 < internal_m <= 5):
        raise ValueError("ERQ pipe length including internal liquid line")
    extra = float(
        (Decimal(str(length)) * Decimal(".059")).quantize(
            Decimal(".1"), rounding=ROUND_HALF_UP
        )
    )
    return dict(
        external_m=run_m,
        liquid_total_m=length,
        additional_kg=extra,
        study_total_kg=round(pair["factory_kg"] + extra, 2),
    )
