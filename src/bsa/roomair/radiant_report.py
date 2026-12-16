"""Show provisional hydronic comparisons separately from the delivered controls."""

from collections import Counter

TITLE = "Water emitter feasibility"
HOLD = "No emitter is installed. Check product duty, heat source, routes, balancing, power, access and connections before selection."
NOTE = "Water supply uses the assumed heating COP. Pump electricity enters once. District heating represents an ideal source."
MODES = (("base", "Primary"), ("near_rating", "Rating"))


def air_trials(study):
    if "radiant" not in study:
        return study
    trials = [
        v
        for v in study["attempts"]
        if "radiant" not in v and "minute_reference" not in v
    ]
    if trials != study["attempts"][: len(trials)] or study["selected"] >= len(trials):
        raise ValueError("A water trial cannot replace the installed system")
    return dict(study, attempts=trials)


def content(study, trial):
    slot = study["attempts"][trial["index"]]
    p = slot["radiant"]
    k = trial["zone"]
    label = f"Control/{trial['index']}    /    {k}    /    {p['rated_w']:g} W    /    Radiant {p['radiant_fraction']:.1%}    /    To floor {p['floor_share']:.1%} of radiation"
    plant = (
        f"Water {p['supply_c']:g} C    /    Drop {p['drop_k']:g} K    /    {p['design_kg_s']:.4f} kg/s    /    "
        f"Source {p['source_w']:g} W    /    Pump {p['pump_pa']:g} Pa at {p['pump_w']:.2f} W"
    )
    loads = []
    balance = []
    flags = []
    for mode, tag in MODES:
        data = trial["results"][mode]
        loads.append(
            [
                tag,
                *[str(v) for v in (*data["before_h"], *data["after_h"])],
                f"{data['unmet_h']:.2f}",
                f"{data['extra_kwh']:+.2f}",
                f"{data['extra_peak_kw']:+.3f}",
                str(data["mixed_h"]),
                str(data["coincident_steps"]),
            ]
        )
        balance.append(
            [
                tag,
                *[
                    f"{data[t]:.3f}"
                    for t in (
                        "source_kwh",
                        "hot_water_kwh",
                        "pump_kwh",
                        "radiation_kwh",
                        "surface_kwh",
                        "error_kwh",
                    )
                ],
                str(data["failed_h"]),
                str(data["first_failed_hour"] or "-"),
            ]
        )
        reasons = [
            v[len(mode) + 1 :] for v in slot["reasons"] if v.startswith(mode + " ")
        ]
        represented = {f"{k} {t}" for t in data["problems"]}
        issues = list(
            dict.fromkeys(
                data["problems"] + [x for x in reasons if x not in represented]
            )
        )
        if issues:
            main = "   /   ".join(issues[:2])
            if len(issues) > 2:
                main += f"   /   {len(issues) - 2} more in plan"
        else:
            main = "Numerical screen passed. Installation evidence outstanding."
        flags.append(tag + "    " + main)
    return label, plant, loads, balance, flags


def comparisons(cfg):
    return cfg.get("trials", []) + cfg.get("refinement", {}).get("trials", [])


def caption(cfg, trial):
    retry = cfg.get("refinement")
    if retry is None:
        return None
    if "original" in trial:
        return f"Repeat of Control/{trial['original']} with Control/{retry['reference']} as reference. Both at one minute. Separate sensitivity only."
    return f"Reference Control/{cfg['baseline']}. Both at {retry['original_steps']} zone steps per hour. Comfort counts at both air speeds. Provisional changes only."


def pages(study, page, row, txt, ink, rust):
    cfg = study.get("radiant")
    if not cfg:
        return
    from . import emitter_report

    emitter_report.pages(cfg, page, row, txt, ink, rust)
    for trial in comparisons(cfg):
        label, plant, loads, balance, flags = content(study, trial)
        page(
            TITLE,
            caption(cfg, trial)
            or "Separate trial against the selected air system. Comfort counts for both occupied speeds. All energy and peak changes are provisional.",
        )
        txt(37, 109, label, 12, ink, True)
        txt(37, 130, plant, 10)
        xs = [40, 108, 183, 256, 322, 387, 462, 548, 629, 711]
        row(
            164,
            xs,
            [
                "Case",
                "Before 1",
                "Before 2",
                "Trial 1",
                "Trial 2",
                "Unmet h",
                "HVAC kWh",
                "Peak kW",
                "Mixed h",
                "Overlap",
            ],
            True,
        )
        for j, line in enumerate(loads):
            row(186 + j * 20, xs, line)
        txt(
            37,
            232,
            "Mixed hours include mode changes. Overlap counts HVAC steps with simultaneous water heating and DX cooling.",
            10,
        )
        xs = [40, 116, 196, 283, 354, 438, 539, 626, 716]
        row(
            268,
            xs,
            [
                "kWh",
                "Source",
                "Emitter",
                "Pump",
                "Radiant",
                "Received",
                "Abs. error",
                "Failed h",
                "First h",
            ],
            True,
        )
        for j, line in enumerate(balance):
            row(290 + j * 20, xs, line)
        txt(
            37,
            339,
            "Absolute error sums each hourly surface discrepancy. Reject comparisons with any failed hour. First h counts from the start of the year.",
            10,
        )
        for j, line in enumerate(flags):
            txt(37, 373 + j * 22, line, 10, ink, True)
        if "refinement" in cfg:
            txt(37, 416, outcome(trial), 10, rust, True)
        txt(37, 435, cfg["policy"]["source"], 10)
        txt(37, 464, NOTE, 10)
        txt(
            37,
            492,
            "See control records for every room, unmet hour, assumption and rejection. Installed energy and comfort exclude the water trials.",
            10,
        )
        txt(37, 521, HOLD, 10, rust, True)


def outcome(trial):
    if any(case["failed_h"] for case in trial["results"].values()):
        return "Rejected. Receiver energy did not reconcile. Discard the projected savings and comfort changes."
    if not trial["comparison_pass"]:
        return "Rejected after whole-system review. Keep the installed controls."
    return (
        "Numerical checks passed for this comparison only. Hold for engineering design."
    )


def verify(text, study):
    air_trials(study)
    cfg = study.get("radiant", {})
    trials = comparisons(cfg)
    if cfg and (cfg["installed"] is not False or cfg["baseline"] != study["selected"]):
        raise ValueError("Unexpected radiant installation")
    body = " ".join(text.split())
    from . import emitter_report

    emitter_report.verify(body, cfg)
    if body.count(TITLE) != len(trials):
        raise ValueError("Missing or extra water emitter comparison")
    if not trials:
        return
    segments = body.split(TITLE)[1:]
    for segment, trial in zip(segments, trials, strict=True):
        label, plant, loads, balance, flags = content(study, trial)
        expected = [
            label,
            plant,
            HOLD,
            NOTE,
            cfg["policy"]["source"],
            *flags,
            *[" ".join(row) for row in loads + balance],
        ]
        if "refinement" in cfg:
            expected.extend((caption(cfg, trial), outcome(trial)))
        for line, count in Counter(" ".join(line.split()) for line in expected).items():
            if segment.count(line) != count:
                raise ValueError(
                    "Water trial report differs from hourly results. " + line
                )
