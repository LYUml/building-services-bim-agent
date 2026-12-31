"""Show simulated pressure options and retained rooms separately from heating trials."""

import math

from .case_report import RATING_CASES

TITLE = "Outdoor fan pressure and balancing"
NOTE = "Confirm fan controls, filter duty and balancing on site. The sizing calculation retains the original supply fan heat allowance."


def fields(data):
    for key, v in sorted(data["options"].items()):
        final = data["selected_pa"].get(key, v["initial_pa"])
        reason = v["reason"] or (
            "Reduced" if key in data["selected_pa"] else "Reverted"
        )
        for trial in data["trials"]:
            if key in trial["blocked"]:
                reason = trial["blocked"][key].replace("near_rating", "rating")
        yield [
            key,
            v["index"],
            f"{v['path_pa']:.2f}",
            f"{v['initial_pa']:g}",
            f"{v['proposed_pa']:g}",
            f"{final:g}",
            f"{final - v['path_pa']:.2f}",
            reason,
        ]


def labels(study):
    data = study["ventilation_pressure"]
    policy = data["policy"]
    yield f"Minimum {policy['minimum_pa']:g} Pa    /    Trim retained {policy['trim_pa']:g} Pa    /    Step {policy['step_pa']:g} Pa    /    Annual trials {len(data['trials'])}"
    for mode, name in RATING_CASES:
        a, b = [
            study["attempts"][i]["cases"][mode]
            for i in (data["baseline"], study["selected"])
        ]
        yield (
            f"{name}    Annual electricity change {b['total_kwh'] - a['total_kwh']:+.2f} kWh    /    "
            f"Peak HVAC demand {a['hvac_peak_kw']:.3f} to {b['hvac_peak_kw']:.3f} kW"
        )
    reason = next(
        (
            q["reasons"][0]
            for q in data["trials"][::-1]
            if q["reasons"] and not q["blocked"]
        ),
        None,
    )
    yield (
        "Pressure trial held for review    /    " + reason
        if reason
        else "Protected rooms keep their original controls. Check all outstanding comfort findings."
    )


def pages(study, page, row, txt, ink, rust):
    if "ventilation_pressure" not in study:
        return
    data = study["ventilation_pressure"]
    rows = list(fields(data))
    xs = [39, 102, 178, 260, 346, 442, 523, 611]
    for i in range(0, len(rows), 10):
        page(
            TITLE,
            "Clean fan targets in Pa at constant flow. The index branch includes hood travel. Exhaust branches include transfer loss where applicable.",
        )
        row(
            125,
            xs,
            [
                "Room",
                "Index",
                "Path",
                "Original",
                "Proposed",
                "Final",
                "Min trim",
                "Decision",
            ],
            True,
        )
        for j, values in enumerate(rows[i : i + 10]):
            row(149 + j * 21, xs, values)
        for n, line in enumerate(labels(study)):
            txt(37, 373 + 23 * n, line, 10, ink, n != 3)
        txt(37, 474, data["policy"]["source"], 10)
        txt(37, 503, NOTE, 10, rust, True)


def verify(body, study):
    if "ventilation_pressure" not in study:
        if TITLE in body:
            raise ValueError("Unexpected pressure study")
        return
    body = " ".join(body.split())
    data = study["ventilation_pressure"]
    count = math.ceil(len(data["options"]) / 10)
    if any(
        body.count(" ".join(line.split())) != count
        for line in [TITLE, NOTE, *labels(study)]
    ) or any(body.count(" ".join(row)) != 1 for row in fields(data)):
        raise ValueError("Pressure schedule differs from the annual decision")
