"""Capacity-limited room and outside air streams for EnergyPlus 25.2 EMS.

Full-contact cooling at saturation. Electric reheat requires a declared
integral coil. Modulate coil temperature and add the selected fan input to the
supply. Keep the two dry-air streams separate until the zone inlet.
"""

from bsa.roomair import energy
from . import bank_control, routed_moisture
from .routed_envelope import RATINGS


def coil(device, s, outdoor, *, drying=()):
    """Limit dry and wet operation. Solve monotone coil duty at fixed flow."""
    return [
        f"SET FanHeat = {device['fan_w']:.10f}",
        "SET Cin = 1006 + (1860 * Win)",
        "SET Demand = Demand - (FanHeat / (Mass * Cin))",
        *(
            [
                f"IF Win > {s['outdoor_w']:.10f}",
                f"SET DryTo = @TdpFnWPb {s['outdoor_w']:.10f} WeatherP",
                "SET Demand = @Min Demand DryTo",
                "ENDIF",
            ]
            if outdoor
            else []
        ),
        *drying,
        "SET Heating = 0",
        "SET Latent = 0",
        "SET Sensible = 0",
        "SET Cooling = 0",
        "SET Wout = Win",
        "SET Tout = Tin",
        "SET Limited = 0",
        "IF Demand > Tin",
        f"SET UpperT = @Min Demand {s['max_coil_c']:.8f}",
        "SET Need = @Max 0 ((UpperT - Tin) * Mass * Cin)",
        f"SET Heating = @Min Need {device['heating_w']:.8f}",
        "SET Tout = Tin + (Heating / (Mass * Cin))",
        "ELSE",
        f"SET LowerT = @Max Demand {s['min_coil_c']:.8f}",
        "SET Trial = @Min Tin LowerT",
        "SET SafeT = Tin",
        "SET Steps = 0",
        "WHILE Steps < 18",
        "SET Sat = @WFnTdbRhPb Trial 1 WeatherP",
        "SET TestW = @Min Win Sat",
        "SET Dry = Mass * Cin * (Tin - Trial)",
        "SET Wet = Mass * (Win - TestW) * (2501000 + (1860 * Trial))",
        "SET Total = Dry + Wet",
        f"IF (Dry > {device['sensible_w']:.8f}) || (Wet > {device['latent_w']:.8f}) || (Total > {device['cooling_w']:.8f})",
        "SET LowerT = Trial",
        "ELSE",
        "SET SafeT = Trial",
        "SET Tout = Trial",
        "SET Wout = TestW",
        "SET Sensible = Dry",
        "SET Latent = Wet",
        "SET Cooling = Total",
        "ENDIF",
        "SET Steps = Steps + 1",
        "IF (SafeT - LowerT) < 0.00001",
        "SET Steps = 18",
        "ENDIF",
        "SET Trial = (SafeT + LowerT) / 2",
        "ENDWHILE",
        "ENDIF",
        "IF (@Abs (Tout - Demand)) > 0.01",
        "SET Limited = 1",
        "ENDIF",
        "SET Cout = 1006 + (1860 * Wout)",
        "SET WaterMass = Mass * (Win - Wout)",
        "SET VaporCorrection = WaterMass * 1860 * Tout",
        *(routed_moisture.restore() if drying else []),
        "SET Tout = Tout + (FanHeat / (Mass * Cout))",
    ]


def program(put, r, b):
    k = r["key"]
    units = r["machines"]
    s = b["simulation"]
    p = b["loads"]
    bank_control.equipment(put, k)
    code = []
    for i, season in enumerate(("summer", "winter")):
        t = r["targets"][season]
        f = (t - p["heat_c"]) / (p["cool_c"] - p["heat_c"])
        code.extend(
            [
                "ELSE" if i else "IF (Month >= 5) && (Month <= 9)",
                f"SET SetT = {t:.8f}",
                f"SET Target = H{k} + ({f:.10f} * (C{k} - H{k}))",
            ]
        )
    code.extend(
        ["ENDIF", "SET Added = 0", "SET FlowOA = 0", "SET CapOA = 0", "SET MoistOA = 0"]
    )

    def meter(name, expr, units, peak=False):
        var = "Meter" + name
        label = k + " " + name
        code.append(f"SET {var} = ({expr}) * RunSignal")
        put(
            "EnergyManagementSystem:OutputVariable",
            label,
            var,
            "Averaged",
            "SystemTimestep",
            k + "Control",
            units,
        )
        put("Output:Variable", "*", label, "Hourly")
        if peak:
            put("Output:Variable", "*", label, "RunPeriod")

    for name in ("Outside", "Local"):
        if name not in units:
            continue
        dev = units[name]
        code.append(f"SET Mass = {dev['m3h'] * p['rho'] / 3600:.12f}")
        if name == "Outside":
            code.extend(
                ["SET Tin = WeatherT", "SET Win = WeatherW", "SET Demand = SetT"]
            )
        else:
            code.extend(
                [
                    f"SET Tin = T{k}",
                    f"SET Win = W{k}",
                    "SET Demand = SetT + ((Target - Added) / (Mass * (1006 + (1860 * Win))))",
                ]
            )
        drying = name == "Local" and "dry_rh" in r["targets"]
        code.extend(
            coil(
                dev,
                s,
                name == "Outside",
                drying=routed_moisture.request(r, b) if drying else (),
            )
        )
        if drying:
            meter("LocalReheat", "Reheat", "W", True)
        for q in RATINGS:
            meter(name + q, q, "W", True)
        meter(name + "Limited", "Limited", "")
        meter(name + "Water", "WaterMass", "kg/s", True)
        meter(name + "VaporCorrection", "VaporCorrection", "W")
        if name == "Outside":
            code.extend(
                [
                    "SET FlowOA = Mass",
                    "SET MoistOA = Mass * Wout",
                    "SET CapOA = Mass * Cout",
                    "SET Added = CapOA * (Tout - SetT)",
                ]
            )
    code.extend(
        [
            "SET FlowSum = FlowOA + Mass",
            "SET TempSum = SetT + ((Added + (Mass * Cout * (Tout - SetT))) / (CapOA + (Mass * Cout)))",
            "SET MoistSum = (MoistOA + (Mass * Wout)) / FlowSum",
            f"SET Flow{k} = FlowSum * RunSignal",
            f"SET Temp{k} = TempSum",
            f"SET Moist{k} = MoistSum",
        ]
    )
    meter("Supply", "TempSum", "C")
    meter("Humidity", "MoistSum", "kg/kg")
    put("EnergyManagementSystem:Program", k + "Control", *code)
    put(
        "EnergyManagementSystem:ProgramCallingManager",
        k + "Schedule",
        "AfterPredictorAfterHVACManagers",
        k + "Control",
    )


def model(rooms, b, site):
    def controls(put):
        bank_control.controls(put, [], b, {})
        for r in rooms:
            program(put, r, b)

    return energy.idf(rooms, rooms, b, site, b["simulation"]["shgc"], shared=controls)
