"""Seasonal reset schedule and performance pages from the same issue."""

from . import bank_sheet


def drawings(plan, receipt, header):
    from bsa.roomair.occupancy_schedule import periods

    t = plan["room_layout"]
    cfg = t["brief"]["simulation"]
    times = periods(cfg)
    header["units"] = (
        "Room targets in deg C    /    Airflow in m3/h    /    Local standard time"
    )
    humidity = cfg.get("humidity")
    coils = cfg.get("intake_coils")
    rows = []
    for k, r in sorted(t["issued"].items()):
        tag = r["unit"]
        if receipt["items"][tag]["selection"] != plan["nodes"][tag]["selection"]:
            raise ValueError("Unconfirmed native thermostat note " + tag)
        z = plan["controls"][tag]
        if "coil" in z:
            intake = r["ventilation"]["intake"]["unit"]
            if (
                intake != z["intake"]
                or receipt["items"][intake]["selection"]
                != plan["nodes"][intake]["selection"]
            ):
                raise ValueError("Unconfirmed native intake selection " + intake)
        rows.append(
            [
                k,
                tag,
                r["fan"]["mark"],
                f"{r['scheduled_m3h']:.1f}",
                f"{r.get('ventilation', {}).get('scheduled_m3h', 0):.1f}",
                f"{z['summer']:.2f}",
                f"{z['winter']:.2f}",
                cfg["filter"],
                *(
                    [
                        f"{z['dry_rh']:.1f}",
                        f"{humidity['integrated_w'][r['selection']]:.1f}",
                    ]
                    if "dry_rh" in z
                    else ["Off", "-"]
                    if humidity
                    else []
                ),
                *([z.get("intake", "-"), z.get("coil", "-")] if coils else []),
            ]
        )
    for start in range(0, len(rows), 24):
        name = f"M-{901 + start // 24}"
        page = bank_sheet.Page(
            header,
            name,
            "Air distribution    /    Operating targets",
            1,
            [0, 0],
            register=True,
        )
        page.text(
            15,
            512,
            "ROOM CONTROL    /    May to September and remaining months",
            4.4,
            True,
        )
        page.text(
            15,
            497,
            f"Air systems {times['air']} daily. Occupants {times['people']}. Verify plant limits and controls before use.",
            3.4,
        )
        page.table(
            14,
            468,
            808,
            [0, 61, 124, 179, 265, 345, 412, 479, 537, 607, 673, 738]
            if humidity and coils
            else [0, 76, 153, 218, 318, 407, 496, 578, 655, 731]
            if coils
            else [0, 80, 155, 215, 318, 407, 496, 578, 655, 731]
            if humidity
            else [0, 103, 187, 277, 388, 500, 607, 700],
            [
                "Room",
                "Unit",
                "Fan",
                "Recirculation",
                "Outside air",
                "May-Sep",
                "Oct-Apr",
                "Filter",
                *(["Dry RH %", "Heat W"] if humidity else []),
                *(["Intake", "Coil"] if coils else []),
            ],
            rows[start : start + 24],
            14,
        )
        page.text(
            15,
            75,
            "Dry RH is the room target. Heat W is rated integral electric reheat. Zero outside air requires ventilation design."
            if humidity
            else "Zero outside air indicates an unresolved ventilation path. Check moisture, distribution and final room settings in service.",
            3.4,
        )
        yield name, page.doc


def pages(book, plan, annual):
    from bsa.roomair.occupancy_schedule import periods

    cfg = plan["room_layout"]["brief"]["simulation"]
    times = periods(cfg)
    book.page(
        "Annual room performance",
        "EnergyPlus 25.2    /    Calendar 2025    /    8,760 hours    /    Selected cells only    /    Design assumptions",
    )
    lines = [
        "Climate    " + cfg["station"],
        "EPW SHA-256 " + cfg["epw_sha256"],
        f"Daily air {times['air']}    /    Occupancy {times['people']}    /    Station local time    /    {cfg['zone_timesteps_per_hour']} steps per hour",
        f"Cooling COP {cfg['base_cooling_cop']:g}    /    Heating COP {cfg['base_heating_cop']:g}    /    {cfg['filter'].title()} filters    /    Fixed flow and fan input",
        "Electricity covers coils at constant COP, fans and any integral electric reheat at unity. Verify actual plant and distribution losses.",
        "Coil output capped by thermal ratings. Full wet contact and fan heat after coil. Separate outside air only where routed.",
        "Zero outside air or absent rejection plant indicates incomplete service. No infiltration credit. Check humidity and condensate separately.",
        "Exposed caps face ambient air. Equivalent centred glazing per wall. Other faces adiabatic. Model Y treated as north.",
        "Declared uses indicated external faces. Outdoors also exposes all unresolved walls. Neither case verifies the actual building.",
        f"PMV within +/-{cfg['pmv_limit']:g} and PPD at most {cfg['ppd_limit']:g}% for {cfg['comfort_fraction']:.1%} of occupied hours at both assumed speeds.",
        f"Occupied unmet limit {cfg['unmet_h_limit']:g} h per room. An unavailable hour keeps the assessment open. Air speeds are sensitivities.",
        "If all annual trials fail, review the first setting that satisfies design capacity. Verify ventilation in rooms without an intake.",
        "Trace    annual.json    /    hourly balances, simulator inputs and SQL under annual    /    operation schedule M-901",
    ]
    for i, line in enumerate(lines):
        book.text(36, 132 + 21 * i, line, 10, i < 2)
    heads = [
        "Case",
        "HVAC kWh",
        "Peak kW",
        "Peak hour",
        "Thermal flags",
        "OA gaps",
        "Plant gaps",
        "Warnings",
    ]
    rows = []
    for case, v in annual["issued"].items():
        a = v["result"]
        rows.append(
            [
                case.title(),
                f"{a['hvac_kwh']:.3f}",
                f"{a['peak_kw']:.3f}",
                str(a["peak_hour_ending"]),
                str(len(a["failed"])),
                str(len(a["missing_paths"])),
                str(len(a["missing_plant"])),
                str(len(a["warnings"])),
            ]
        )
    book.grid(422, [42, 142, 242, 334, 431, 550, 630, 723], heads, rows)
    book.bottom = 498
    for case, v in annual["issued"].items():
        a = v["result"]
        thermal = []
        comfort = []
        energy = []

        def span(bounds):
            return " / ".join(f"{q:.1f}" for q in bounds)

        for k, x in a["rooms"].items():
            dev = x["units"]["Local"]["tag"]
            z = x["targets"]
            thermal.append(
                [
                    k,
                    dev,
                    f"{z['summer']:.2f}",
                    f"{z['winter']:.2f}",
                    span(x["occupied_c"]),
                    span(x["radiant_c"]),
                    span(x["occupied_rh"]),
                    f"{x['heat_unmet_h']:.2f}",
                    f"{x['cool_unmet_h']:.2f}",
                ]
            )
            u = x["comfort"]
            w = x["sensitivity"]
            ref = annual["trials"][0]["cases"][case]["result"]["rooms"][k]
            comfort.append(
                [
                    k,
                    dev,
                    str(ref["comfort"]["inside_hours"]),
                    str(u["inside_hours"]),
                    str(ref["sensitivity"]["inside_hours"]),
                    str(w["inside_hours"]),
                    str(max(u["unavailable_hours"], w["unavailable_hours"])),
                    f"{x['hvac_kwh'] - ref['hvac_kwh']:+.2f}",
                    "Review" if x["issues"] else "In range",
                ]
            )
            for name, d in x["units"].items():
                q = d.get("thermal_kwh", {})
                energy.append(
                    [
                        k,
                        d["tag"],
                        name,
                        f"{d['m3h']:.1f}",
                        f"{d['fan_kwh']:.2f}",
                        f"{q.get('Cooling', 0):.2f}",
                        f"{q.get('Latent', 0):.2f}",
                        f"{q.get('Heating', 0):.2f}",
                        f"{d.get('occupied_limited_h', 0):.2f}",
                    ]
                )
        book.rows(
            case.title() + "    /    Occupied conditions",
            "Targets and hourly air and radiant ranges in deg C. Relative humidity in percent. Unmet durations in hours.",
            [42, 110, 178, 248, 315, 428, 539, 646, 728],
            [
                "Room",
                "Unit",
                "May-Sep",
                "Oct-Apr",
                "Air",
                "Radiant",
                "RH",
                "Heat h",
                "Cool h",
            ],
            thermal,
        )
        book.rows(
            case.title() + "    /    Control trials within this issue",
            f"Issued minus first control trial. Comfort hours out of {a['occupied_h']} at {cfg['vr_ms']:g} and {cfg['sensitivity_ms']:g} m/s. Unknown hours stay in the total.",
            [42, 110, 178, 269, 342, 440, 512, 603, 704],
            [
                "Room",
                "Unit",
                "Trial A",
                "Issued A",
                "Trial B",
                "Issued B",
                "Unknown",
                "Delta kWh",
                "Thermal",
            ],
            comfort,
        )
        book.rows(
            case.title() + "    /    Component duties",
            "Fan electricity and thermal duties in kWh. Latent included in cooling. Limited hours count occupied periods at constrained coil output.",
            [42, 118, 194, 286, 372, 451, 543, 634, 728],
            [
                "Room",
                "Unit",
                "Stream",
                "m3/h",
                "Fan",
                "Cooling",
                "Latent",
                "Heating",
                "Limit h",
            ],
            energy,
        )
        if "humidity" in cfg:
            h = cfg["humidity"]
            rows = []
            for key, x in a["rooms"].items():
                prev = annual["trials"][0]["cases"][case]["result"]["rooms"][key]
                dev = x["units"]["Local"]
                z = x["targets"]
                rows.append(
                    [
                        key,
                        dev["tag"],
                        f"{z['dry_rh']:.1f}" if "dry_rh" in z else "Off",
                        str(prev["humidity"]["hours"]),
                        str(x["humidity"]["hours"]),
                        f"{x['occupied_rh'][1]:.2f}",
                        f"{dev['reheat_w']:.1f}" if "dry_rh" in z else "-",
                        f"{dev['peak'].get('reheat_w', 0):.2f}",
                        f"{dev.get('reheat_kwh', 0):.2f}",
                    ]
                )
            book.rows(
                case.title() + "    /    Moisture and integral reheat",
                f"Occupied hours above {h['maximum_rh']:g}% RH. Allowance {h['allowance_h']:g} h. Heater inputs in W. Verify controls, available power and drainage. Basis {h['basis']}.",
                [42, 102, 171, 255, 352, 441, 539, 625, 722],
                [
                    "Room",
                    "Unit",
                    "RH set %",
                    "Initial h",
                    "Final h",
                    "Peak RH %",
                    "Rated W",
                    "Peak W",
                    "kWh",
                ],
                rows,
            )
        if "intake_coils" in cfg:
            settings = cfg["intake_coils"]
            rows = []
            for key, x in a["rooms"].items():
                if "Outside" not in x["units"]:
                    continue
                prev = annual["trials"][0]["cases"][case]["result"]["rooms"][key]
                first = prev["units"]["Outside"]
                unit = x["units"]["Outside"]
                rows.append(
                    [
                        key,
                        unit["tag"],
                        first["coil"],
                        unit["coil"],
                        f"{first['occupied_limited_h']:.2f}",
                        f"{unit['occupied_limited_h']:.2f}",
                        f"{unit['peak']['sensible_w']:.1f} / {unit['sensible_w']:.1f}",
                        f"{unit['peak']['latent_w']:.1f} / {unit['latent_w']:.1f}",
                        f"{unit['peak']['cooling_w']:.1f} / {unit['cooling_w']:.1f}",
                        f"{unit['peak']['heating_w']:.1f} / {unit['heating_w']:.1f}",
                    ]
                )
            book.rows(
                case.title() + "    /    Intake coil selection",
                f"Occupied hours outside supply target. Limit {settings['allowance_h']:g} h. Peak / rating in W. Basis {settings['basis']}. Confirm fit, pressure drop and COP.",
                [42, 88, 143, 205, 266, 321, 383, 492, 593, 699],
                [
                    "Room",
                    "Intake",
                    "Initial",
                    "Coil",
                    "Initial h",
                    "Final h",
                    "Sensible",
                    "Latent",
                    "Cooling",
                    "Heating",
                ],
                rows,
            )
        pairs = []
        study = plan["room_layout"]
        for key, group in sorted(study["brief"].get("plant", {}).items()):
            if "reselection" not in group:
                continue
            match = group["reselection"]
            tag = study["issued"][key]["unit"]
            dx = plan["service_design"]["groups"][tag]["dx"]
            equipment = dx["target"]
            stages = [
                (trial["products"][key], trial["cases"][case]["result"]["rooms"][key])
                for trial in annual["capacity_trials"]
            ] + [(dx["selection"], a["rooms"][key])]
            for i, (name, room) in enumerate(stages):
                local = room["units"]["Local"]
                pairs.append(
                    [
                        key,
                        equipment,
                        str(i + 1),
                        name,
                        f"{local['cooling_w']:.0f} / {local['heating_w']:.0f}",
                        f"{60 * local['occupied_limited_h']:.3f}",
                        f"{60 * match['allowance_h']:.3f}",
                        f"{room['unmet_h']:.3f}",
                        f"{room['hvac_kwh']:.3f}",
                        "Issued" if i == len(stages) - 1 else "Trial",
                    ]
                )
        if pairs:
            book.rows(
                case.title() + "    /    Paired capacity at fixed controls",
                "Net pair limits in W. Occupied supply miss and allowance in minutes, zone unmet time in h. Same COP and sound assumed. Verify ratings.",
                [42, 91, 148, 188, 348, 435, 499, 564, 622, 703],
                [
                    "Room",
                    "Unit",
                    "Step",
                    "Outdoor selection",
                    "Cool / Heat",
                    "Miss min",
                    "Limit min",
                    "Zone h",
                    "Room kWh",
                    "Status",
                ],
                pairs,
            )
        water = []
        for key, room in a["rooms"].items():
            for unit in room["units"].values():
                if "condensate" not in unit:
                    continue
                wet = unit["condensate"]
                line = unit.get("drain")
                water.append(
                    [
                        key,
                        unit["tag"],
                        f"{wet['kg']:.3f}",
                        f"{wet['peak_kg_h']:.4f}",
                        *(
                            [
                                line["mark"],
                                line["target"],
                                f"{wet['peak_lph']:.4f}",
                                f"{line['duty_lph']:.3f}",
                                f"{line['half_full_lph']:.2f}",
                            ]
                            if line
                            else [
                                "Missing" if wet["peak_kg_h"] else "Review",
                                "-",
                                "-",
                                "-",
                                "-",
                            ]
                        ),
                    ]
                )
        if water:
            book.rows(
                case.title() + "    /    Condensate and gravity branches",
                "Simulated coil removal. Assumes immediate runoff. L/h for modelled branches. Verify trap, pan, air break and downstream drain on site.",
                [42, 112, 186, 268, 362, 434, 522, 611, 700],
                [
                    "Room",
                    "Unit",
                    "kg/year",
                    "Peak kg/h",
                    "Line",
                    "To",
                    "Peak L/h",
                    "Design L/h",
                    "Half-full L/h",
                ],
                water,
            )
