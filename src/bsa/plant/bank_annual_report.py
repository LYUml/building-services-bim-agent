"""Annual pages for the shared-air report with a link back to each revision."""


def pages(page, text, row, metric, checks, m, b, live, teal, warning):
    annual = live["annual"]
    record = live["comparison"]
    s = b["simulation"]
    p = b["loads"]
    a = b["shared_air"]
    page(
        "Annual HVAC estimate",
        "EnergyPlus 25.2    /    Reopened supply and outdoor duties    /    Constant volume during operation    /    Project comparison only",
    )
    metric(36, "HVAC ELECTRIC", "%.1f kWh" % annual["hvac_kwh"])
    metric(243, "PEAK HOUR", "%.2f kW" % annual["hvac_peak_hour_kw"])
    metric(433, "LIGHTS AND PLUGS", "%.1f kWh" % annual["lights_plugs_kwh"])
    metric(634, "SCOPE AREA", "%.2f m2" % annual["area_m2"])
    cols = [40, 119, 188, 282, 378, 466, 545, 629, 718]
    row(
        201,
        cols,
        ["UNIT", "OA", "COOL", "HEAT", "OF WHICH", "FANS", "LOCAL", "HVAC", "DRAIN"],
        True,
    )
    row(
        219,
        cols,
        [
            "",
            "share",
            "kWh th",
            "kWh th",
            "reheat th",
            "kWh el",
            "kWh el",
            "kWh el",
            "kg",
        ],
    )
    for i, (key, r) in enumerate(annual["systems"].items()):
        row(
            245 + 20 * i,
            cols,
            [
                key,
                "%.1f%%" % (100 * r["oa_fraction"]),
                *[
                    "%.1f" % r[k]
                    for k in [
                        "cooling_kwh_th",
                        "heating_kwh_th",
                        "central_reheat_kwh_th",
                        "fans_kwh",
                        "local_kwh",
                        "electric_kwh",
                        "drain_kg",
                    ]
                ],
            ],
        )
    if "separate_fans_kwh" in annual:
        text(
            36,
            363,
            f"Total includes {annual['separate_fans_kwh']:.2f} kWh for the separate ventilation fans outside the air handler rows. Area covers conditioned rooms.",
            9,
            True,
        )
    for i, line in enumerate(
        [
            "Central heat includes electric reheat at COP 1 after dehumidification. Local heat is additional. Drain shows condensate mass."
            if "heat_rejection" in a
            else "Central heat includes trim after dehumidification. Local resistance heat is additional. Drain shows condensate mass.",
            "Assumed cooling COP %.2f, heating COP %.2f. No part-load curves, duct leakage, start-up penalty or distribution heat gains."
            % (s["base_cooling_cop"], s["base_heating_cop"]),
            "Ideal saturated coil with controlled bypass and trim heat."
            if a.get("coil_bypass") is True
            else "Ideal saturated cooling and dehumidification with trim heat.",
            "The supply fan heats the air. The return fan contributes electricity only. Sensible recovery is limited by the dew point and frost control.",
            "%d simulated hours, %d occupied, %d running. Zone interval %g min. Adiabatic internal boundaries and ideal zone inlets."
            % (
                annual["hours"],
                annual["occupied_h"],
                annual["operating_h"],
                60 / annual["zone_steps"],
            ),
            s["station"],
            "EPW    " + s["epw_sha256"],
        ]
    ):
        text(36, 380 + 24 * i, line, 9.5)
    if "thermal_domains" in annual:
        note = (
            "%d separate air handler runs. Checked %d exposed faces for shading between systems. Peak is the largest simultaneous hourly sum."
            % (len(annual["systems"]), annual["exterior_faces_checked"])
        )
        text(36, 545, note, 9.0)
        checks.append(note)
    page(
        "Automatic design revisions",
        "Peak selection first. Each simulated alternative uses the same weather, space gains, schedule and comfort criteria.",
    )
    cols = [40, 140, 235, 308, 397, 486, 571, 671, 743]
    row(
        135,
        cols,
        [
            "TRIAL",
            "RESULT",
            "m3/h",
            "MAX h",
            "BASE",
            "CHECK",
            "HEAT W",
            "LOCAL kWh",
            "HVAC kWh",
        ],
        True,
    )
    recovery = record.get("revision_trials", {})
    first = [
        (k, v)
        for k, v in record["attempts"].items()
        if k
        not in (
            "retain",
            "limit",
            "lower",
            "joint",
            "zones",
            "season",
            "reserve",
            "band",
            "targeted",
            "minimum",
            "fraction",
            "resize",
            "prestart",
        )
    ]
    for i, (name, v) in enumerate(first):
        cells = [name, "hold" if v.get("effect", {}).get("holds") else v["status"]]
        if recovery.get("trials", {}).get(name, {}).get("regressions"):
            cells[1] = "hold"
        if v["status"] != "infeasible":
            cells.extend(
                [
                    "%.0f" % v["flow_m3h"],
                    "%.2f" % v["worst_h"],
                    "%.1f%%" % (100 * v["nominal"]),
                    "%.1f%%" % (100 * v["sensitivity_fraction"]),
                    "%.0f" % v["installed_w"],
                    "%.1f" % v["local_kwh"],
                    "%.1f" % v["electric_kwh"],
                ]
            )
        else:
            cells.append(
                "No compliant service route. See the retained rejection record."
            )
        row(161 + min(21, 148 / max(1, len(first) - 1)) * i, cols[: len(cells)], cells)
    before = record["attempts"]["original"]
    text(36, 333, "Selected trial    /    " + record["selected"], 15, True, teal)
    text(
        36,
        360,
        "Change from original     %+.1f kWh HVAC electricity     /     %+.2f h worst occupied shortfall"
        % (
            annual["hvac_kwh"] - before["electric_kwh"],
            annual["worst_unmet_h"] - before["worst_h"],
        ),
    )
    for i, line in enumerate(
        [
            "MAX h is the largest sum of occupied heating and cooling setpoint misses in one room. HEAT W is local electric capacity.",
            "BASE and CHECK are the lowest room comfort fractions at %.2f and %.2f m/s. Both speeds are assumptions."
            % (s["vr_ms"], s["sensitivity_ms"]),
            "Each room must meet %.1f%% occupied hours within PMV +/-%.2f and PPD %.1f%%. Maximum unmet time %.1f h."
            % (
                100 * s["comfort_fraction"],
                s["pmv_limit"],
                s["ppd_limit"],
                s["unmet_h_limit"],
            ),
            "The screen rejects coil capacity exceedance or invalid mixing states. A qualifying trial still requires equipment and site verification.",
            "Common peak sizing failed. Original uses prior groups with branch heat. Compare unchanged rooms on the following pages."
            if recovery.get("recovered_peak")
            else "Check unchanged rooms before comparing energy. See the following change trials."
            if recovery
            else "Choose lower simulated HVAC electricity among the qualifying trials examined. The search is bounded.",
            "Review the air speeds and losses on site. Check pressure, acoustics and air quality under actual operation.",
        ]
    ):
        text(36, 392 + 25 * i, line, 9.5, False, warning if i == 5 else "#334C59")
    numbers = {r["key"]: m["ifc_rooms"][r["id"]]["number"] for r in m["zones"]}
    if recovery:
        from .bank_response import report

        report(recovery, record, live, page, text, row, checks, numbers)
    if "pressure_study" in record:
        from .bank_relief import report as pressure_report

        pressure_report(record, page, row, text, checks)
    if "prestart_study" in record:
        from .bank_prestart import report as prestart_report

        prestart_report(record, annual, page, text, row, checks)
    if "weather_review" in live:
        from .bank_weather import report as weather_report

        weather_report(
            live["weather_review"], record.get("intake_study"), page, text, row, checks
        )
    if trial := record["attempts"].get("seasonal"):
        selected = (
            record.get("pressure_study", {}).get(
                "parent",
                record.get("prestart_study", {}).get("parent", record["selected"]),
            )
            == "seasonal"
        )
        effect = trial["effect"]
        page(
            "Seasonal branch heat review",
            "Rejected trial. Use Selected controls and M-601 for the proposed operating targets."
            if recovery and not selected
            else "Compared with the qualified fixed requests on the same networks. The room thermostat and operating hours are unchanged.",
        )
        text(
            36,
            130,
            ("Selected" if selected else "Retained for review only")
            + "    /    Annual HVAC change %+.1f kWh    /    Peak hour change %+.4f kW"
            % (effect["delta_kwh"], effect["delta_peak_kw"]),
            12,
            True,
            teal if selected else warning,
        )
        text(
            36,
            155,
            "Warm and cold counts combine two velocity checks in the parent simulation. The two hour changes are reported separately.",
        )
        cols = [40, 105, 176, 260, 351, 435, 516, 600, 685]
        row(
            182,
            cols,
            [
                "ROOM",
                "ZONE",
                "OCT-APR C",
                "MAY-SEP C",
                "WARM",
                "COLD",
                "BASE h",
                "CHECK h",
                "HEAT kWh",
            ],
            True,
        )
        for i, k in enumerate(
            sorted(
                effect["rooms"].keys() | trial["seasonal_evidence"].keys(),
                key=numbers.get,
            )
        ):
            change = effect["rooms"].get(k, dict(inside_h=[0, 0], trim_kwh=0))
            data = trial["seasonal_evidence"].get(k)
            settings = ["-"] * 4
            if data:
                from .bank_season import temperatures

                temps = temperatures(trial["changes"][k]["seasonal_trim"][1], p)
                settings = ["%.2f" % t for t in temps] + [
                    str(sum(t[metric] for t in data[season]))
                    for season, metric in (("winter", "warm"), ("summer", "cold"))
                ]
            row(
                203 + 16 * i,
                cols,
                [
                    numbers[k],
                    k,
                    *settings,
                    *["%+d" % v for v in change["inside_h"]],
                    "%.3f" % change["trim_kwh"],
                ],
            )
        text(
            36,
            504,
            "BASE and CHECK show changes in comfortable occupied hours. HEAT shows the change in simulated terminal electricity.",
        )
        text(
            36,
            524,
            "The trial uses the existing heater and the two assumed clothing periods. Confirm local schedules, controls and calibration.",
        )
        text(
            36,
            544,
            "Review holds    /    " + (", ".join(effect["holds"]) or "None"),
            9,
            True,
            warning,
        )
        checks.append("Seasonal branch heat review")
    ordered = sorted(annual["zones"], key=numbers.get)
    for start in range(0, len(ordered), 17):
        page(
            "Occupied comfort and delivery",
            "Minimum outdoor air is inferred from the common fraction and simulated inlet flow. Values require commissioning.",
        )
        cols = [40, 93, 145, 209, 284, 364, 447, 510, 576, 645, 711]
        row(
            128,
            cols,
            [
                "ROOM",
                "ZONE",
                "UNIT",
                "OA L/s",
                "C MIN",
                "C MAX",
                "HEAT h",
                "COOL h",
                "BASE",
                "CHECK",
                "LOCAL kWh",
            ],
            True,
        )
        for i, k in enumerate(ordered[start : start + 17]):
            r = annual["zones"][k]
            row(
                153 + i * 20,
                cols,
                [
                    numbers[k],
                    k,
                    r["unit"],
                    "%.2f" % r["min_on_lps"],
                    *["%.2f" % v for v in r["occupied_c"]],
                    "%.2f" % r["heat_unmet_h"],
                    "%.2f" % r["cool_unmet_h"],
                    "%.1f%%" % (100 * r["comfort"]["fraction"]),
                    "%.1f%%" % (100 * r["sensitivity"]["fraction"]),
                    "%.1f" % r["trim_kwh"],
                ],
            )
        text(
            36,
            511,
            "Air temperature limits show occupied hourly means. PMV uses air temperature, mean radiant temperature, humidity and assumed activity.",
        )
        text(
            36,
            535,
            "Activity %.2f met. Clothing %.2f clo in May to September, %.2f clo otherwise. Air speeds are independent sensitivity inputs."
            % (s["met"], s["summer_clo"], s["winter_clo"]),
        )
    page(
        "Control sequence and installation",
        "Temperature limits and connections apply to the selected design. Local trim requires a modulating controller and proof of airflow.",
    )
    text(36, 137, "Central air", 14, True, teal)
    cols = [40, 126, 207, 284, 370, 469, 567, 660, 741]
    row(
        167,
        cols,
        [
            "UNIT",
            "MODE",
            "MIN C",
            "MAX C",
            "COOL kW",
            "HEAT kW",
            "OVER h",
            "HOLD h",
            "FRACTION",
        ],
        True,
    )
    local = []
    for i, bank in enumerate(live["banks"]):
        name = "AH" + bank["tag"]
        r = annual["systems"][name]
        row(
            190 + i * 19,
            cols,
            [
                name,
                r["reset"],
                "%.2f" % bank["supply_c"],
                "%.2f" % bank["heat_supply_c"],
                "%.2f" % r["max_hourly_cooling_kw"],
                "%.2f" % r["max_hourly_heating_kw"],
                "%.2f" % r["capacity_over_h"],
                "%.2f" % r["state_hold_h"],
                (
                    "Seasonal"
                    if "winter_limit" in bank
                    else "%.0f%%"
                    % (100 if 1 in bank.get("trim_target", {}).values() else 90)
                )
                if r["reset"] == "warmest"
                else "-",
            ],
        )
        local.extend(
            [
                (numbers[k], p["heat_c"] + f * (p["cool_c"] - p["heat_c"]))
                for k, f in bank.get("trim_target", {}).items()
                if k not in bank.get("seasonal_trim", {})
            ]
        )
    text(
        36,
        310,
        "Hourly coil maxima are thermal. OVER counts step capacity exceedances. HOLD counts steps outside the modelled psychrometric range.",
    )
    text(
        36,
        331,
        "Centre minimises predicted squared deviations. Warmest limits discharge by the first room reaching the stated fraction of the band.",
    )
    text(
        36,
        352,
        "The common setpoint band is %.2f to %.2f C. Heating and cooling limits are unchanged during revisions."
        % (p["heat_c"], p["cool_c"]),
    )
    heading = "Local trim requests    /    Room and target temperature"
    if live.get("seasonal_c"):
        heading = (
            "Fixed trim requests    /    See seasonal review for the other heaters"
        )
        if recovery:
            heading = "Fixed trim requests    /    See Selected controls and M-601 for seasonal settings"
            checks.append(heading)
    text(36, 390, heading, 13, True, teal)
    if local or live.get("seasonal_c"):
        spec = a["electric_trim"]
        for i in range(0, len(local), 6):
            text(
                36,
                415 + i * 3,
                "     /     ".join(
                    "%s    %.2f C" % item for item in sorted(local)[i : i + 6]
                ),
            )
        text(36, 481, spec["source"], 9)
        text(
            36,
            502,
            "Each terminal %.0f W, %g Pa. Envelope %.0f x %.0f x %.0f mm. Allow %.1f straight diameters each side. Minimum %.2f m/s."
            % (
                spec["each_w"],
                spec["loss_pa"],
                *(v * 1000 for v in spec["size_m"]),
                spec["straight_diameters"],
                spec["min_ms"],
            ),
            9.5,
        )
    else:
        text(36, 420, "No local heaters selected.")
    text(
        36,
        530,
        "Confirm straight runs, electrical supply, overtemperature protection, isolation, access and fire strategy before specification.",
        10,
        True,
        warning,
    )
    if "wet_hold_h" in record:
        from . import bank_contact

        bank_contact.pages(record, annual, page, text, row, checks)
