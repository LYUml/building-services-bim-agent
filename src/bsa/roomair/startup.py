"""Check simulated coil energy in the authorised pre-occupancy period."""

import numpy as np

from .preheat_options import choices as choices
from .control_checks import startup_check as check


def observe(hour, heating, cooling, slots):
    """Hourly totals can flag a mode reversal but cannot prove concurrency."""
    if (
        not np.array_equal(hour, np.tile(np.arange(1, 25), 365))
        or not slots
        or slots[-1] >= 24
        or any(
            q.shape != hour.shape or not np.isfinite(q).all() or (q < 0).any()
            for q in (heating, cooling)
        )
    ):
        raise ValueError("Invalid preheat coil evidence")
    start = np.isin(hour, slots)
    both = (heating > 0) & (cooling > 0)
    switch = (heating[hour == slots[-1]] > 0) & (cooling[hour == slots[-1] + 1] > 0)
    return dict(
        mixed_h=int((both & start).sum()),
        year_mixed_h=int(both.sum()),
        first_occupied_cooling_days=int(switch.sum()),
        mixed_hour_ending=(np.flatnonzero(both & start) + 1).tolist(),
        heating_thermal_kwh=float(heating[start].sum() / 3.6e6),
        cooling_thermal_kwh=float(cooling[start].sum() / 3.6e6),
    )


TITLE = "Heating and cooling during startup"


def entries(study):
    base = study["attempts"][0]["cases"]
    for i, trial in enumerate(study["attempts"]):
        if not trial.get("preheat") or not trial.get("cases") or "fan_pa" in trial:
            continue
        for k, value in sorted(trial["preheat"].items()):
            for mode, tag in (("base", "P"), ("near_rating", "R")):
                if "startup" not in base[mode]:
                    continue
                prev = base[mode]["startup"][k]
                curr = trial["cases"][mode]["startup"][k]

                def delta(key):
                    return f"{prev[key]} / {curr[key]}"

                yield [
                    k,
                    tag,
                    f"{value:g}",
                    delta("mixed_h"),
                    delta("year_mixed_h"),
                    delta("first_occupied_cooling_days"),
                    f"{curr['heating_thermal_kwh']:.1f}",
                    f"{curr['cooling_thermal_kwh']:.1f}",
                    "Hold" if check({k: prev}, {k: curr}, mode) else "Clear",
                ]


def header(study):
    return f"Local {study['preheat_period']}    /    Original and trial counts    /    P primary, R rating sensitivity    /    Thermal kWh in the startup period"


def pages(study, page, row, txt, ink, rust):
    lines = list(entries(study))
    for n in range(0, len(lines), 12):
        page(TITLE, header(study))
        x = [41, 104, 154, 223, 322, 421, 538, 620, 707]
        row(
            135,
            x,
            [
                "Room",
                "Case",
                "Start C",
                "Start h",
                "Year h",
                "Next days",
                "Heat",
                "Cool",
                "Check",
            ],
            True,
        )
        for i, entry in enumerate(lines[n : n + 12]):
            row(158 + i * 21, x, entry)
        txt(
            37,
            440,
            "Start h and Year h count hours with both heating and cooling in one room. An increase in either count blocks automatic selection.",
            10,
            ink,
            True,
        )
        txt(
            37,
            464,
            "Next days count mornings with heat in the last startup hour followed by cooling in the first occupied hour. Check the change in gains.",
            10,
        )
        txt(
            37,
            488,
            "Read the time-step comparison for overlap. Confirm compressor cycling and control sequences on site.",
            10,
            rust,
            True,
        )
        txt(
            37,
            512,
            "Heat and cool columns show trial coil output. For site electricity, comfort and the final decision see the preheat comparison.",
            10,
        )

    from . import coil_steps

    coil_steps.pages(study, page, row, txt, ink, rust)


def verify(body, study):
    from . import coil_steps

    coil_steps.verify(body, study)
    lines = list(entries(study))
    if (
        body.count(TITLE) != (len(lines) + 11) // 12
        or (lines and " ".join(header(study).split()) not in body)
        or any(body.count(" ".join(row)) != 1 for row in lines)
    ):
        raise ValueError("Startup heating and cooling comparison changed")
