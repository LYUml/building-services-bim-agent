"""One EMS controller for each shared air unit, with explicit supply constraints.

IdealLoads actuators impose the common discharge on EnergyPlus thermal zones.
These are idealised air and coil balances, not rated equipment performance.
"""

from bsa.roomair import energy, program


def equipment(put, k):
    put(
        "ZoneControl:Thermostat",
        k + "Thermo",
        k,
        "Dual",
        "ThermostatSetpoint:DualSetpoint",
        "Range",
    )
    put(
        "ZoneHVAC:EquipmentConnections",
        k,
        k + "Equip",
        k + "Inlet",
        "",
        k + "Zone",
        k + "Return",
    )
    put(
        "ZoneHVAC:EquipmentList",
        k + "Equip",
        "SequentialLoad",
        "ZoneHVAC:IdealLoadsAirSystem",
        k + "Unit",
        1,
        1,
        "",
        "",
    )
    put(
        "ZoneHVAC:IdealLoadsAirSystem",
        k + "Unit",
        "Running",
        k + "Inlet",
        "",
        "",
        55,
        6,
        0.02,
        0.004,
        "NoLimit",
        "",
        "",
        "NoLimit",
        "",
        "",
        "",
        "",
        "ConstantSupplyHumidityRatio",
        "",
        "ConstantSupplyHumidityRatio",
    )
    for var, sensor in [
        ("H", "Zone Predicted Sensible Load to Heating Setpoint Heat Transfer Rate"),
        ("C", "Zone Predicted Sensible Load to Cooling Setpoint Heat Transfer Rate"),
        ("T", "Zone Mean Air Temperature"),
        ("W", "Zone Air Humidity Ratio"),
    ]:
        put("EnergyManagementSystem:Sensor", var + k, k, sensor)
    for var, kind in [
        ("Flow", "Air Mass Flow Rate"),
        ("Temp", "Air Temperature"),
        ("Moist", "Air Humidity Ratio"),
    ]:
        put(
            "EnergyManagementSystem:Actuator",
            var + k,
            k + "Unit",
            "Ideal Loads Air System",
            kind,
        )
    for name in ("Temperature", "Mass Flow Rate", "Humidity Ratio"):
        put("Output:Variable", k + "Inlet", "System Node " + name, "Hourly")


def upper_fraction(bank):
    return 1 if 1 in bank.get("trim_target", {}).values() else 0.9


def upper_request(bank, room, heat, cool):
    """Modulate the common request within the room band, leaving local heat independent."""
    standard = upper_fraction(bank)

    def limit(fraction):
        delta = (cool - heat) * fraction
        return f"SET Upper = @Min Upper ({heat + delta:.8f} + ((H{room} + ({delta:.8f} * Gradient)) / Capacity))"

    if "winter_limit" not in bank:
        return [limit(standard)]
    request = bank["winter_limit"]
    if (
        bank.get("reset") != "warmest"
        or type(request) not in (int, float)
        or not 0 < request < standard
    ):
        raise ValueError("Invalid winter upper request")
    return [
        "IF (Month >= 5) && (Month <= 9)",
        limit(standard),
        "ELSE",
        limit(request),
        "ENDIF",
    ]


def reset(bank, b, rooms):
    from . import bank_season

    bank_season.validate(bank)
    p = b["loads"]
    heat = p["heat_c"]
    cool = p["cool_c"]
    # Infer the local slope of each zone heat balance from two simultaneous
    # predictor loads. Least squares in predicted room temperature, one actuator.
    wmax = b["shared_air"]["room_w"]
    code = [
        "SET Numerator = 0",
        "SET Weights = 0",
        "SET RetW = 0",
        "SET RetH = 0",
        "SET Upper = 100",
        f"SET TargetW = {wmax:.10f}",
    ]
    mass = {}
    for k, r in bank["rooms"].items():
        g = r["flow_lps"] * 0.001 * p["rho"]
        mass[k] = g
        room = rooms[k]
        infiltration = room["h"] * room["sim_area_m2"] * p["ach"] * p["rho"] / 3600
        vapour = r["duty"]["program"]["latent_w"] / p["latent_heat"]
        # Use the same occupied limits in every trial. The alternative
        # sequence targets the upper setpoint in draft-sensitive rooms.
        fraction = bank.get("trim_target", {}).get(k, 0)
        if not 0 <= fraction <= 1:
            raise ValueError("Outside shared thermostat band")

        def request(f):
            local = (cool - heat) * f
            return f"SET Want{k} = {heat + local:.8f} + ((H{k} + ({local:.8f} * Gradient)) / Capacity)"

        seasonal = bank.get("seasonal_trim", {}).get(k)
        control = (
            [
                "IF (Month >= 5) && (Month <= 9)",
                request(seasonal["summer"]),
                "ELSE",
                request(seasonal["winter"]),
                "ENDIF",
            ]
            if seasonal
            else [request(fraction)]
        )
        code.extend(
            [
                f"SET Gradient = (C{k} - H{k}) / {cool - heat}",
                f"SET Capacity = {g:.10f} * (1006 + (1860 * W{k}))",
                "SET Slope = Capacity / (Capacity + (@Max 0 Gradient))",
                "SET Weight = Slope * Slope",
                f"SET Request = {(heat + cool) * 0.5} + ((C{k} + H{k}) / (2 * Capacity))",
                "SET Numerator = Numerator + (Weight * Request)",
                "SET Weights = Weights + Weight",
                *upper_request(bank, k, heat, cool),
                *control,
                f"SET Infil = {infiltration:.10f} * (WeatherW - {wmax:.10f})",
                f"SET TargetW = @Min TargetW ({wmax:.10f} - ((Infil + ({vapour:.12f} * PeopleOn)) / {g:.10f}))",
                f"SET RetW = RetW + ({g:.10f} * W{k})",
                f"SET RoomH = (1006 * T{k}) + (W{k} * (2501000 + (1860 * T{k})))",
                f"SET RetH = RetH + ({g:.10f} * RoomH)",
            ]
        )
    total = sum(mass.values())
    target = {"centre": "(Numerator / Weights)", "warmest": "Upper"}[
        bank.get("reset", "centre")
    ]
    code.extend(
        [
            f"SET FlowTotal = {total:.10f}",
            "SET RetW = RetW / FlowTotal",
            "SET RetH = RetH / FlowTotal",
            "SET RetT = (RetH - (2501000 * RetW)) / (1006 + (1860 * RetW))",
            f"SET Ts = @Max {bank['supply_c']:.7f} {target}",
            f"SET Ts = @Min {bank['heat_supply_c']:.7f} Ts",
        ]
    )
    return code, mass


def conditioner(bank, b):
    # The coil dries to its specified upper humidity only when necessary.
    # Modulate sensible recovery toward the entering temperature needed.
    t = bank["performance"]["plant"]
    f = t.get("outdoor_m3h", t["q"]) / t["q"]
    w = b["shared_air"]["supply_w"]
    # If explicitly available, mix untreated air with the dehumidified
    # stream. Bound the contact fraction by the design apparatus dew point.
    bypass = []
    mode = []
    if "coil_contact" in bank:
        from . import bank_contact

        mode = bank_contact.sequence(bank, b)
    if b["shared_air"].get("coil_bypass") is True:
        bypass = [
            *(["SET ContactRun = 0", "SET WetDrop = 0"] if mode else []),
            "IF Wmix > (Ws + 0.00000001)",
            f"SET MinW = {w:.10f}",
            "SET MinT = @TdpFnWPb MinW WeatherP",
            "SET Hwet = ((1006 + (1860 * MinW)) * MinT) + (2501000 * MinW)",
            "SET Contact = (Wmix - Ws) / (Wmix - MinW)",
            "SET Hdry = Hmix + (Contact * (Hwet - Hmix))",
            "SET Tdry = (Hdry - (2501000 * Ws)) / CpSup",
            "SET CoilTarget = @Min Tdry Tpre",
            *mode,
            "ENDIF",
        ]
    dispatch = []
    prestart = None
    if "prestart" in bank:
        from . import prestart_control

        prestart = prestart_control.validate(bank, b)
    if "startup" in bank:
        from . import bank_startup

        air = b["shared_air"]
        if (
            bank["startup"] != bank_startup.POLICY
            or air.get("coil_bypass") is not True
            or "heat_rejection" not in air
        ):
            raise ValueError("Unapproved startup response")
        unit = next(u for u in air["units"] if u["id"] == bank["unit"])
        dispatch = bank_startup.limit(
            unit, t["fan_electric_kw"][0] * 1000, prestart=prestart
        )
    return [
        f"SET FractionOA = {f:.10f}",
        "SET Wmix = (RetW * (1 - FractionOA)) + (WeatherW * FractionOA)",
        f"SET Wlimit = @Max TargetW {w:.10f}",
        "SET Ws = @Min Wmix Wlimit",
        "SET CpSup = 1006 + (1860 * Ws)",
        f"SET Tpre = Ts - ({1000 * t['fan_electric_kw'][0]:.6f} / (FlowTotal * CpSup))",
        "SET DewOut = @TdpFnWPb Ws WeatherP",
        "SET CoilTarget = Tpre",
        "IF Wmix > (Ws + 0.00000001)",
        "SET CoilTarget = @Min DewOut Tpre",
        "ENDIF",
        "SET CpOutdoor = 1006 + (1860 * WeatherW)",
        "SET CpMix = 1006 + (1860 * Wmix)",
        "SET WantedOutdoor = (CpMix * CoilTarget) - ((1 - FractionOA) * (1006 + (1860 * RetW)) * RetT)",
        "SET WantedOutdoor = WantedOutdoor / (FractionOA * CpOutdoor)",
        f"SET Full = {t['recovery']:.10f} * (RetT - WeatherT)",
        "SET Change = 0",
        "IF Full > 0",
        "SET Change = @Min Full (WantedOutdoor - WeatherT)",
        "SET RetDew = @TdpFnWPb RetW WeatherP",
        "SET Limit = @Max 2 RetDew",
        "SET Change = @Min Change (RetT - Limit)",
        "SET Change = @Max 0 Change",
        "ELSE",
        "SET Change = @Max Full (WantedOutdoor - WeatherT)",
        "SET OutDew = @TdpFnWPb WeatherW WeatherP",
        "SET Change = @Max Change (OutDew - WeatherT)",
        "SET Change = @Min 0 Change",
        "ENDIF",
        "SET OutdoorH = (CpOutdoor * (WeatherT + Change)) + (2501000 * WeatherW)",
        "SET Hmix = (RetH * (1 - FractionOA)) + (OutdoorH * FractionOA)",
        *bypass,
        "SET Hcoil = (CpSup * CoilTarget) + (2501000 * Ws)",
        "SET Cold = @Max 0 (Hmix - Hcoil)",
        "SET Hot = @Max 0 (Hcoil - Hmix)",
        "SET Trim = CpSup * (Tpre - CoilTarget)",
        *dispatch,
        "SET Hs = (CpSup * Ts) + (2501000 * Ws)",
        "SET Tmix = (Hmix - (2501000 * Wmix)) / CpMix",
        "SET DewMix = @TdpFnWPb Wmix WeatherP",
        "SET Unsafe = 0",
        "IF (DewMix > (Tmix + 0.05)) || (DewOut > (CoilTarget + 0.05))",
        "SET Unsafe = 1",
        "ENDIF",
        "SET Over = 0",
        "SET BranchHeat = 0",
    ]


# Preserve timestep coil balances before hourly averaging.
QUANTITIES = {
    "Cooling": ("Cold * FlowTotal", "W"),
    "Heating": ("Hot * FlowTotal", "W"),
    "Reheat": ("Trim * FlowTotal", "W"),
    "Drain": ("(Wmix - Ws) * FlowTotal", "kg/s"),
    "Delta": ("(Hs - Hmix) * FlowTotal", "W"),
    "StateHold": ("Unsafe", ""),
    "Supply": ("Ts", "C"),
    "Humidity": ("Ws", "kgWater/kgDryAir"),
    "Overflow": ("Over", ""),
    "Branch": ("BranchHeat", "W"),
}


def controls(put, banks, b, rooms):
    p = b["loads"]
    for name, val in [("Dual", 4), ("Cool", p["cool_c"]), ("Heat", p["heat_c"])]:
        put("Schedule:Constant", name, "Any", val)
    put("ScheduleTypeLimits", "Any")
    put("ThermostatSetpoint:DualSetpoint", "Range", "Heat", "Cool")
    program.schedule(put, b["simulation"], operating=True)
    put("EnergyManagementSystem:Sensor", "RunSignal", "Running", "Schedule Value")
    put("EnergyManagementSystem:Sensor", "PeopleOn", "Occupied", "Schedule Value")
    for var, sensor in [
        ("WeatherT", "Drybulb Temperature"),
        ("WeatherW", "Humidity Ratio"),
        ("WeatherP", "Barometric Pressure"),
    ]:
        put(
            "EnergyManagementSystem:Sensor",
            var,
            "Environment",
            "Site Outdoor Air " + sensor,
        )
    for bank in banks:
        key = "AH" + bank["tag"]
        code, mass = reset(bank, b, rooms)
        code.extend(conditioner(bank, b))
        unit = next(u for u in b["shared_air"]["units"] if u["id"] == bank["unit"])
        limit = f"(((Hot + Trim) * FlowTotal) > {unit['heat_kw'] * 1000:.5f})"
        if "heat_rejection" in b["shared_air"]:
            # A single reversible circuit has no simultaneous reheat output.
            limit = (
                f"((Hot * FlowTotal) > {unit['heat_kw'] * 1000:.5f}) || "
                f"((Trim * FlowTotal) > {unit['resistance_reheat_kw'] * 1000:.5f})"
            )
        code.extend(
            [
                f"IF ((Cold * FlowTotal) > {unit['cooling_kw'] * 1000:.5f}) || {limit}",
                "SET Over = 1",
                "ENDIF",
            ]
        )
        quantities = dict(QUANTITIES)
        if "coil_contact" in bank:
            quantities["WetMode"] = ("ContactRun", "")
            quantities["WetGap"] = ("WetDrop", "K")
        if "startup" in bank:
            quantities["Limited"] = ("Reduced", "")
        if "prestart" in bank:
            quantities["Prestart"] = ("PeakClip", "")
            quantities["PrestartFault"] = ("PeakFault", "")
        for k, g in mass.items():
            equipment(put, k)
            code.extend(
                [
                    f"SET Flow{k} = {g:.10f} * RunSignal",
                    f"SET Temp{k} = Ts",
                    f"SET Moist{k} = Ws",
                ]
            )
            heaters = [
                n
                for n in bank["network"]["nodes"].values()
                if n["kind"] == "heater" and n["room"] == k
            ]
            if heaters:
                if len(heaters) != bank["rooms"][k]["count"]:
                    raise ValueError("Missing electric trim " + k)
                watts = sum(n["heater_w"] for n in heaters)
                cap = b["shared_air"]["electric_trim"]["max_outlet_c"]
                code.extend(
                    [
                        f"SET Temp{k} = @Min Want{k} (Ts + ({watts:.5f} / (CpSup * {g:.10f})))",
                        f"SET Temp{k} = @Min {cap:.5f} Temp{k}",
                        f"SET Temp{k} = @Max Ts Temp{k}",
                        f"SET Local{k} = {g:.10f} * CpSup * (Temp{k} - Ts)",
                        f"SET BranchHeat = BranchHeat + Local{k}",
                    ]
                )
                quantities[k] = ("Local" + k, "W")
        for name, (expr, units) in quantities.items():
            var = "Unit" + name
            code.append(f"SET {var} = ({expr}) * RunSignal")
            put(
                "EnergyManagementSystem:OutputVariable",
                key + " " + name,
                var,
                "Averaged",
                "SystemTimestep",
                key + "Control",
                units,
            )
            put("Output:Variable", "*", key + " " + name, "Hourly")
            if "heat_rejection" in b["shared_air"] and name in {
                "Cooling",
                "Heating",
                "Reheat",
            }:
                put("Output:Variable", "*", key + " " + name, "RunPeriod")
        put("EnergyManagementSystem:Program", key + "Control", *code)
        put(
            "EnergyManagementSystem:ProgramCallingManager",
            key + "Schedule",
            "AfterPredictorAfterHVACManagers",
            key + "Control",
        )


def model(rooms, banks, b, site):
    rows = {k: r for bank in banks for k, r in bank["rooms"].items()}
    if len(rows) != sum(len(t["rooms"]) for t in banks) or set(rows) != {
        r["key"] for r in rooms
    }:
        raise ValueError("Missing or repeated room in shared control")
    return energy.idf(
        rooms,
        [rows[r["key"]] for r in rooms],
        b,
        site,
        b["simulation"]["shgc"],
        shared=lambda put: controls(put, banks, b, {r["key"]: r for r in rooms}),
    )
