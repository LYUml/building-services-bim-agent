"""Screen net winter duty before layout, then check each reopened installation.

The heating column in the UK selection table remains the annual model's
nominal capacity. Never put a derated design point into that column.
"""

import math

from bsa.unit_selection import verification
from bsa.unit_selection.winter import (
    INDOOR_DB as INDOOR_DB,
    OUTDOOR_WB as OUTDOOR_WB,
    NET as NET,
    PRIOR_NOMINAL as PRIOR_NOMINAL,
    conditions as conditions,
    net as net,
    point as point,
    shortfall as shortfall,
    validate as validate,
)

study = verification.study
TITLE = "Winter output at the proposed duty"
CAUTION = "Review only. Check defrost, field airflow and line corrections before approving the installation."


def _caption(study):
    outdoor = study["outdoor_db_c"]
    wb = study["outdoor_wb_c"]
    condition = (
        "Coincident wet bulb unknown. The dry bulb gives a favourable screen within the chart."
        if wb is None
        else f"Coincident wet bulb {wb:g} C ({study['basis']})."
    )
    return f"Outdoor dry bulb {outdoor:g} C. {condition} Required heat includes a {study['margin']:g} load factor."


def _fields(k, r):
    def n(field):
        return "-" if r.get(field) is None else f"{r[field]:.1f}"

    return [
        k,
        r["indoor"] + " / " + r["outdoor"],
        n("indoor_db_c"),
        n("required_w"),
        n("rated_w"),
        n("net_w"),
        n("headroom_w"),
        f"{r['liquid_m']:.2f} / {r['gas_m']:.2f} / {r['lift_m']:.2f}",
    ]


def _note(k, r):
    if "reason" in r:
        return f"{k}   " + r["reason"] + ". Obtain winter data for the proposed pair."
    label = f"{k}   {r['book']} p. {r['page']}   {r['chart']}   {r['airflow_m3_min']:g} m3/min"
    if r["rejected"]:
        label += "   Winter shortfall   " + ", ".join(
            f"{p['indoor']} {p['deficit_w']:.1f} W" for p in r["rejected"]
        )
    return label


def pages(study, page, row, txt, ink, rust):
    circuits = sorted(study["circuits"].items())
    xs = [40, 95, 246, 318, 397, 466, 537, 630]
    for i in range(0, len(circuits), 8):
        page(TITLE, _caption(study))
        row(
            123,
            xs,
            [
                "Circuit",
                "Indoor / outdoor",
                "Room C",
                "Need W",
                "Rated W",
                "Chart W",
                "Balance W",
                "Liquid / gas / lift   m",
            ],
            True,
        )
        for j, (k, r) in enumerate(circuits[i : i + 8]):
            y = 147 + 42 * j
            row(y, xs, _fields(k, r))
            txt(
                40,
                y + 15,
                _note(k, r),
                9,
                rust if r["rejected"] or "reason" in r else ink,
            )
        txt(
            37,
            486,
            "The chart uses entering indoor dry bulb, outdoor wet bulb, a 5 m line and zero lift. The balance uses the lower of rated and chart output.",
        )
        txt(
            37,
            505,
            "A dash indicates missing evidence. The annual model retains its nominal rating. Pipe lengths and lift come from the reopened model.",
        )
        txt(37, 529, CAUTION, 10, rust, True)


def verify_report(text, study):
    body = " ".join(text.split())
    rows = study["circuits"]
    if any(
        body.count(tag) != math.ceil(len(rows) / 8)
        for tag in (TITLE, _caption(study), CAUTION)
    ) or any(
        body.count(" ".join(_fields(k, r))) != 1
        or body.count(" ".join(_note(k, r).split())) != 1
        for k, r in rows.items()
    ):
        raise ValueError("Winter duty, equipment or qualification differs from report")
