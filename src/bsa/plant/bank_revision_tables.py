"""Before and after schedules from an already verified shared-air revision."""


def ventilation(change, guid):
    before, after = change["previous"], change["current"]
    current = after["separate_exhaust"][guid]
    prior = before.get("separate_exhaust", {}).get(guid, {})

    def display(record, key):
        value = record.get(key)
        if value is None:
            return "-"
        return str(value) if key == "fan" else f"{value:g}"

    return [
        current["room"],
        "P" + current["service"],
        *(
            display(prior, k) + " / " + display(current, k)
            for k in (
                "lps",
                "mm",
                "free_cm2",
                "fan",
                "loaded_pa",
                "margin_pa",
            )
        ),
    ]


def condensate(change, name):
    before, after = change["previous"], change["current"]
    values = [name, change["drain_effects"][name]["installation"]]
    for field in (
        "fall_mm",
        "bound_lph",
        "peak_lph",
        "annual_kg",
        "capacity_lph",
    ):
        values.append(
            "/".join(
                f"{v['drains'][name][field]:.2f}"
                if name in v.get("drains", {})
                else "-"
                for v in (before, after)
            )
        )
    return values


def room_duties(change, key):
    before, after = change["previous"], change["current"]
    effect = change["effects"][key]
    old, new = (v["rooms"][key] for v in (before, after))

    def pair(field, digits=0, duty=False, scale=1):
        values = [
            (r["requirements"] if duty else r)[field] * scale
            for r in (old, new)
        ]
        return "/".join(f"{x:.{digits}f}" for x in values)

    return [
        new["key"],
        effect["scope"],
        pair("people", duty=True),
        pair("cooling_w", duty=True),
        pair("outdoor_lps", 1, True),
        pair("supply_lps"),
        pair("pairs"),
        pair("comfort", 1, scale=100),
        pair("unmet_h", 2),
        "Check" if effect["review"] else "-",
    ]


def pages(change, page, row, text, checks):
    before, after = change["previous"], change["current"]
    if "separate_effects" in change:
        labels = sorted(change["separate_effects"])
        for i in range(0, len(labels), 12):
            title = "Separate ventilation after the change"
            page(
                title,
                "Before and after by IFC room. PS supplies outside air. PX discharges sanitary air. Area denotes the required net transfer opening.",
            )
            checks.append(title)
            cols = [40, 113, 189, 294, 387, 487, 590, 700]
            row(
                141,
                cols,
                [
                    "Room",
                    "Service",
                    "Flow L/s",
                    "D mm",
                    "Area cm2",
                    "Fan",
                    "Loaded Pa",
                    "Spare Pa",
                ],
                True,
            )
            for j, guid in enumerate(labels[i : i + 12]):
                row(165 + 21 * j, cols, ventilation(change, guid))
            text(
                36,
                465,
                "Check the actual grille free area, donor pressure and fan setting again after any change to the air path.",
                10,
            )
            text(
                36,
                490,
                "Opening centres and routes are listed on the separate ventilation drawings. See revision.json for the changes by room.",
                10,
            )
    if "drain_effects" in change:
        labels = sorted(change["drain_effects"])
        for i in range(0, len(labels), 12):
            title = "Condensate after the change"
            page(
                title,
                "Before and after by equipment mark. Peak denotes a simulated hourly average. Check actual pan connections on site.",
            )
            checks.append(title)
            columns = [40, 125, 229, 335, 466, 593, 704]
            row(
                140,
                columns,
                [
                    "Unit",
                    "Route",
                    "Fall mm",
                    "Bound L/h",
                    "Peak L/h",
                    "Year kg",
                    "Capacity L/h",
                ],
                True,
            )
            for j, name in enumerate(labels[i : i + 12]):
                row(166 + 21 * j, columns, condensate(change, name))
            text(
                36,
                467,
                "Retained denotes the same physical branch and receiving point. Condensate mass can change with room demand.",
            )
            text(
                36,
                496,
                "See M-502 onwards for current inverts and the proposed boundary at each local air break.",
            )
    keys = sorted(change["effects"], key=lambda k: after["rooms"][k]["key"])
    for start in range(0, len(keys), 14):
        title = "Effects of the revised brief"
        page(
            title,
            "Previous and current peak room duties and annual simulation. Shared includes branches affected by other rooms.",
        )
        checks.append(title)
        cols = [40, 93, 165, 238, 316, 401, 471, 552, 629, 716]
        row(
            128,
            cols,
            [
                "Zone",
                "Effect",
                "People",
                "Cool W",
                "OA L/s",
                "Air L/s",
                "Pairs",
                "PMV %",
                "Unmet h",
                "Review",
            ],
            True,
        )
        for i, key in enumerate(keys[start : start + 14]):
            row(151 + 19 * i, cols, room_duties(change, key))
        text(
            36,
            434,
            "Values show prior / current. OA is the outdoor air requirement. PMV % is occupied PMV and PPD compliance.",
            9,
        )
        text(
            36,
            455,
            f"HVAC electricity   {before['hvac_kwh']:,.2f} / {after['hvac_kwh']:,.2f} kWh     Peak hourly mean   {before['peak_hour_kw']:.3f} / {after['peak_hour_kw']:.3f} kW",
            11,
            True,
        )
        text(
            36,
            478,
            f"Rooms requiring further review    {len(change['review'])}     /     Check all affected routes and the detailed pressure and duty changes in revision.json.",
            9,
        )
        text(
            36,
            499,
            "Keep the earlier issue available for rollback. Equipment, room air delivery and cooling duties require project verification.",
            9,
        )
        text(36, 527, "Prior issue SHA-256    " + change["previous_issue_sha256"], 9)
        checks.append(change["previous_issue_sha256"])
