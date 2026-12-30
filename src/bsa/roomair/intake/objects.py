"""EnergyPlus simple ventilation, including the pre-existing balanced room schedules."""

FLOW = "Zone Ventilation Standard Density Volume Flow Rate"
POWER = "Zone Ventilation Fan Electricity Energy"
DEFROST = "Heating Coil Defrost Electricity Energy"
CRANKCASE = "Heating Coil Crankcase Heater Electricity Energy"
INFILTRATION = "Zone Infiltration Outdoor Density Air Change Rate"


def ventilation(put, k, schedule, kind, q_l_s, pressure, efficiency):
    put(
        "ZoneVentilation:DesignFlowRate",
        k + "Outdoor",
        k,
        schedule,
        "Flow/Zone",
        q_l_s / 1000,
        "",
        "",
        "",
        kind,
        pressure,
        efficiency,
        1,
        0,
        0,
        0,
        -100,
        "",
        100,
        "",
        -100,
        "",
        -100,
        "",
        100,
        "",
        40,
        "Standard",
    )


def append(put, spec, rooms):
    from . import validate

    validate(spec, rooms)
    for k, row in sorted(spec["zones"].items()):
        ventilation(
            put, k, "Constant", "Intake", row["flow_l_s"], row["pressure_pa"], row["total_efficiency"]
        )
    for code in (FLOW, POWER, INFILTRATION, DEFROST, CRANKCASE):
        put("Output:Variable", "*", code, "Hourly")
