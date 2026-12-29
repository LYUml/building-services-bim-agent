"""Room references, paired equipment, thermal ratings and occupied-hour checks."""

from .common import strip

NUMBER = "M-001"
TITLE = "EQUIPMENT SELECTION"


def notes(sheet, summary, brief):
    m = summary["metrics"]
    s = brief["simulation"]
    n = summary["rooms"]
    passed = len(summary["primary_pass"])
    strip(
        sheet,
        290,
        "ANNUAL ELECTRICITY",
        (
            f"SERVED ROOMS   {n}   /   {summary['hours']} h",
            f"FACILITY     {m['electricity_kwh']:,.1f} kWh",
            f"OF WHICH HVAC     {m['hvac_kwh']:,.1f} kWh",
            f"FACILITY PEAK     {m['peak_electric_kw']:.2f} kW",
            "IMPOSED WEATHER. SIMULATED USE.",
            f"SOLVER WARNINGS     {len(summary['warnings'])}",
        ),
        step=4.8,
    )
    strip(
        sheet,
        250,
        "INDOOR DUTY",
        (
            f"RATED COOLING     {m['installed_cooling_kw']:.2f} kW",
            "UK COOLING DUTY. NOMINAL HEAT." if "guard" in summary else "THERMAL CAPACITY AT BRIEF DUTY.",
            "C AND H ARE COOLING AND HEATING.",
            "SET IS THE ROOM SETPOINT.",
            "VERIFY FIELD CAPACITY, OUTDOOR",
            "LOCATION AND ELECTRICAL SUPPLY.",
        ),
        step=4.8,
    )
    strip(
        sheet,
        210,
        "AWAKE COMFORT",
        (
            f"PRIMARY    {s['vr_ms']:g} m/s    PASS {passed} OF {n}",
            f"TEST    {s['sensitivity_ms']:g} m/s    REVIEW {len(summary['sensitivity_review'])}",
            f"TARGET    {100 * s['comfort_fraction']:g}% OF AWAKE HOURS",
            f"LIMITS   |PMV| {s['pmv_limit']:g}   /   PPD {s['ppd_limit']:g}%",
            f"UNMET LIMIT    {s['unmet_h_limit']:g} h PER ROOM",
            "SEE M-002 FOR INSTALLATION HOLDS.",
        ),
        step=4.8,
    )


def key(r, *, design_only=False):
    d = r.performance
    return (
        r.zone,
        r.detail,
        r.section_no,
        d["room_id"],
        r.use,
        f"{d['net_m2']:.2f}",
        f"{d['glass_m2'] if design_only else d['energyplus_m2']:.2f}",
        f"{d['height_m']:.3f}",
        r.checks["supply"]["source"],
        d["indoor"],
        d["outdoor"],
    )


def duty(r):
    d = r.performance

    def kw(k):
        return f"{d[k] / 1000:.3f}"

    return (
        r.zone,
        kw("required_cooling_w"),
        kw("rated_cooling_w"),
        kw("required_heating_w"),
        kw("rated_heating_w"),
        "PASS" if d["capacity_pass"] else "FAIL",
        # Keep the actual command (including quarter degrees) in the issued table.
        str(float(d["cool_c"])),
        str(float(d["heat_c"])),
        f"{d['cooling_thermal_kwh']:,.1f}",
        f"{d['heating_thermal_kwh']:,.1f}",
    )


def comfort(r):
    d = r.performance
    return (
        r.zone,
        f"{d['awake_h']:,}",
        f"{100 * d['comfort_fraction']:.2f}",
        d["comfort_status"].upper(),
        f"{100 * d['sensitivity_fraction']:.2f}",
        d["sensitivity_status"].upper(),
        str(d["outside_or_unavailable_h"]),
        str(d["comfort_unavailable_h"]),
        str(d["awake_rh_outside_30_70_h"]),
        f"{d['unmet_cooling_h']:.1f}",
        f"{d['unmet_heating_h']:.1f}",
    )


def identity_table(*, design_only=False):
    return (
        "01     /     ROOM INDEX AND EQUIPMENT PAIRING",
        (lambda room: key(room, design_only=True)) if design_only else key,
        (19, 30, 24, 43, 44, 25, 25, 22, 22, 38, 38),
        (
            "ZONE",
            "PLAN / DETAIL",
            "SECTION",
            "SURVEY ROOM",
            "USE",
            "NET m2",
            "GLASS m2" if design_only else "SIM m2",
            "HT m",
            "UNIT",
            "INDOOR",
            "OUTDOOR",
        ),
        "Net is the survey footprint. Glass area comes from the opening model. Confirm external exposure, dimensions and heights before using the loads."
        if design_only
        else "Plan and detail give the floor drawing and enlarged sheet. Net is the survey footprint. Sim is the EnergyPlus area. Heights may include source defaults.",
    )


def tables(summary):
    out = summary["metrics"]["awake_discomfort_h"]
    awake = summary["awake_room_hours"]
    return (
        identity_table(),
        (
            "02     /     THERMAL DUTY AND ROOM CONTROL     /     kW, deg C AND kWh",
            duty,
            (19, 32, 32, 32, 32, 29, 29, 29, 48, 48),
            (
                "ZONE",
                "C REQ. kW",
                "C RATED kW",
                "H REQ. kW",
                "H RATED kW",
                "CAPACITY",
                "C SET",
                "H SET",
                "C ANNUAL kWh",
                "H ANNUAL kWh",
            ),
            "Required duty is the room sizing result. Rated duty uses the selected pair. Annual columns show thermal delivery. See the separate electrical totals at right.",
        ),
        (
            "03     /     ANNUAL COMFORT AND UNMET SETPOINT HOURS",
            comfort,
            (19, 28, 33, 30, 27, 29, 35, 32, 34, 31, 32),
            (
                "ZONE",
                "AWAKE h",
                "PRIMARY %",
                "PRIMARY",
                "TEST %",
                "TEST",
                "OUTSIDE h",
                "NO DATA h",
                "RH OUT h",
                "C UNMET h",
                "H UNMET h",
            ),
            f"{out:,.0f} of {awake:,} awake room-hours outside the primary screen, including unavailable readings. RH out counts awake hours outside 30 to 70% RH. Unmet covers the year.",
        ),
    )
