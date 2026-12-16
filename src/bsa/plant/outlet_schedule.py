"""Print the same outlet states in the performance report and native CAD."""

from . import bank_sheet


HEAD = [
    "Outlet",
    "Type",
    "Basis",
    "State",
    "m3/h",
    "Pa",
    "NC max",
    "T50 m",
    "Near m",
    "Far m",
    "Reach",
    "Over m",
]
TITLE = "Radial supply outlets"
NOTE = "Controlled duty includes speed reset. Loaded duty holds clean speed with the added filter loss. Verify installed airflow and noise."


def limits(r):
    return f"T50 at 0.254 m/s. Minimum reach {r['min_reach_fraction']:.1%}    /    Maximum overrun {r['max_overrun_m']:.3f} m    /    Single outlet NC limit {r['max_nc']:g}"


def rows(study, receipt):
    for _, unit in sorted(study["issued"].items()):
        for mark, r in sorted(unit["outlets"].items()):
            if receipt["items"][mark]["selection"] != r["selection"]:
                raise ValueError("Reopened supply outlet differs at " + mark)
            for phase, label in (
                ("clean", "Controlled"),
                ("unchanged_speed", "Loaded"),
            ):
                state = r["states"][phase]
                yield [
                    mark,
                    r["selection"],
                    r["basis"],
                    label,
                    f"{state['m3h']:.2f}",
                    f"{state['pa']:.2f}",
                    f"{state['nc_bound']:g}",
                    f"{state['t50_m']:.3f}",
                    f"{r['near_m']:.3f}",
                    f"{r['far_m']:.3f}",
                    f"{state['reach_fraction']:.1%}",
                    f"{state['overrun_m']:.3f}",
                ]


def report(book, study, receipt):
    rule = study["brief"]["supply_outlets"]
    book.rows(
        TITLE,
        limits(rule),
        [42, 93, 226, 287, 356, 407, 452, 502, 551, 607, 656, 717],
        HEAD,
        list(rows(study, receipt)),
    )
    book.rows(
        "Reading the outlet schedule",
        NOTE,
        [42, 197],
        ["Quantity", "Interpretation"],
        [
            [
                "Near and far",
                "Minimum and maximum distance to the assigned cell edge in plan, including room corners.",
            ],
            [
                "Reach",
                "Isothermal T50 divided by the far distance. Confirm mixing and occupied zone velocities independently.",
            ],
            [
                "Overrun",
                "Distance beyond the near edge. Review walls, adjacent air jets and temperature differences.",
            ],
            [
                "NC max",
                "Upper bracket for each outlet. Check dampers, room absorption and combined sound separately.",
            ],
        ],
    )


def drawings(plan, receipt, cover, index):
    study = plan["room_layout"]
    rule = study["brief"]["supply_outlets"]
    data = list(rows(study, receipt))
    header = dict(
        cover,
        credit=NOTE,
        note="Reach compares T50 with the farthest cell edge. Overrun shows throw beyond the nearest edge. Check for walls, adjacent jets and draughts.",
        units="Air in m3/h    /    Total pressure in Pa    /    Distance in m",
    )
    for start in range(0, len(data), 24):
        if index >= 800:
            raise ValueError("Split the fan and outlet schedules by building")
        name = "M-" + str(index)
        page = bank_sheet.Page(
            header, name, "Air distribution    /    " + TITLE, 1, [0, 0], register=True
        )
        page.text(14, 512, limits(rule), 4, True)
        page.table(
            14,
            487,
            808,
            [0, 54, 184, 250, 324, 378, 428, 486, 543, 598, 655, 718],
            HEAD,
            data[start : start + 24],
            15,
        )
        page.text(
            14,
            75,
            "Isothermal radial discharge only. Confirm the supply plenum curve and single outlet sound rating at the project conditions.",
            3.5,
        )
        yield name, page.doc
        index += 1
