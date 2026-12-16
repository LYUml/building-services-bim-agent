"""Meter each side of one water emitter and test the surface heat balance."""

import numpy as np

from . import coil_steps
from . import radiant_model as model


def distribution(val, p, radiation):
    """Sum absolute hourly errors separately at each receiver to prevent cancellation."""
    received = 0.0
    error = np.zeros_like(radiation)
    per_surface = {}
    for name, fraction in p["receivers"].items():
        series = val(name, model.SURFACE)
        residual = np.abs(series - radiation * fraction)
        received += float(series.sum())
        error += residual
        per_surface[name] = dict(
            share=fraction,
            received_kwh=float(series.sum() / 3.6e6),
            error_kwh=float(residual.sum() / 3.6e6),
        )
    # Numerical tolerance on each hour, in joules. No compensating annual errors.
    failures = error > (1e-3 + 1e-6 * np.abs(radiation))
    return dict(
        surface_kwh=received / 3.6e6,
        radiation_kwh=float(radiation.sum() / 3.6e6),
        error_kwh=float(error.sum() / 3.6e6),
        peak_error_wh=float(error.max() / 3600),
        failed_h=int(failures.sum()),
        first_failed_hour=int(np.argmax(failures)) + 1 if failures.any() else None,
        receivers=per_surface,
    )


def measure(con, p, val, pump_kwh, on, sizes, clock, equal, *, occupied=None):
    k = p["key"]
    name = k + " EMITTER"
    source = k + " WATERINPUT"
    pump = val(k + " PUMP", "Pump Electricity Energy")
    supply = val(source, model.SUPPLY)
    water = val(name, model.HOT)
    conv = val(name, model.CONVECTION)
    rad = val(name, model.RADIANT)
    response = val(name, model.RESPONSE)
    for series in (pump, supply, water, conv, rad):
        if np.any(series < -1e-5):
            raise ValueError("Negative plant input or output in " + k)
        equal(series[~on], 0, k + " hydronic activity outside scheduled hours")
    equal(pump / 3.6e6, pump_kwh, "pump meter")
    equal(supply, val(None, model.DISTRICT), "water source meter")
    equal(
        sizes[source, "User-Specified Nominal Capacity", "W"],
        p["source_w"],
        "water source size",
    )
    equal(water, rad + conv, "radiant and convective energy")
    equal(rad, water * p["radiant_fraction"], "radiant fraction")
    ids, group = clock
    cooling = k + " PTHP COOLING COIL"
    cool = coil_steps.METERS[1][1]
    water_j = coil_steps.values(con, name, model.HOT, ids)
    simultaneous = coil_steps.analyse(
        group,
        water_j,
        coil_steps.values(con, cooling, cool, ids),
        water,
        val(cooling, cool),
    )
    balance = distribution(val, p, rad)
    if "rating" in p:
        from . import emitter_steps

        balance["output"] = emitter_steps.observe(
            con, p, name, clock, water_j, water, sizes, occupied
        )
    # For an insulated ideal loop, source heat plus pump input brackets delivery
    # after allowing for any change in stored water energy over the annual period.
    store = p["loop_l"] * 0.001 * model.WATER_DENSITY * model.WATER_CP * (98 - 5)
    extra = float(water.sum() - supply.sum())
    problems = []
    if water.sum() <= 0 or pump.sum() <= 0 or supply.sum() <= 0:
        problems.append("Inactive water loop")
    if not -store <= extra <= pump.sum() + store:
        problems.append("Water loop balance")
    if balance["failed_h"]:
        problems.append("Surface radiation balance")
    if simultaneous["same_step_count"]:
        problems.append("Simultaneous heat and cooling")
    return supply / 3.6e6, dict(
        zone=k,
        **balance,
        convective_kwh=float(conv.sum() / 3.6e6),
        source_kwh=float(supply.sum() / 3.6e6),
        hot_water_kwh=float(water.sum() / 3.6e6),
        pump_kwh=float(pump.sum() / 3.6e6),
        load_response_kwh=float(response.sum() / 3.6e6),
        maximum_storage_kwh=store / 3.6e6,
        coil_overlap=simultaneous,
        problems=problems,
    )
