"""Selection sheet for room duties determined without an annual simulation."""

from . import selection
from .common import strip

NUMBER = selection.NUMBER
TITLE = "DESIGN DUTIES AND CONTROLS"


def notes(sheet, summary, brief):
    loads = brief["loads"]
    strip(
        sheet,
        290,
        "SELECTION BASIS",
        (
            f"SERVED ROOMS     {summary['rooms']}",
            f"OUTDOOR   {loads['cold_c']:g} TO {loads['hot_c']:g} deg C",
            f"SIZING FACTOR    {loads['margin']:g}",
            "NO DIVERSITY APPLIED.",
            "CONFIRM SURVEY HEIGHTS, GAINS",
            "AND OUTDOOR DESIGN CONDITIONS.",
        ),
        step=4.8,
    )
    strip(
        sheet,
        250,
        "TOTAL THERMAL DUTY",
        (
            f"COOLING REQUIRED    {summary['required_cooling_kw']:.2f} kW",
            f"COOLING RATED    {summary['installed_cooling_kw']:.2f} kW",
            f"HEATING REQUIRED    {summary['required_heating_kw']:.2f} kW",
            f"HEATING RATED    {summary['installed_heating_kw']:.2f} kW",
            "CHECK NOMINAL HEATING AT THE",
            "PROJECT WINTER TEMPERATURE.",
        ),
        step=4.8,
    )
    strip(
        sheet,
        210,
        "DESIGN CHECK ONLY",
        (
            "NO ANNUAL SIMULATION.",
            "ENERGY USE AND COMFORT OPEN.",
            "SEE M-002 FOR INSTALLATION.",
            "CONFIRM DEHUMIDIFICATION,",
            "DRAINAGE, OUTDOOR SITING AND",
            "ELECTRICAL SUPPLY.",
        ),
        step=4.8,
    )


def _kw(row, *fields):
    return tuple(f"{row[k + '_w'] / 1000:.3f}" for k in fields)


def _thermal(room):
    r = room.performance
    return (
        room.zone,
        f"{r['cool_c']:g}",
        f"{r['heat_c']:g}",
        *_kw(
            r,
            "load_cooling",
            "required_cooling",
            "rated_cooling",
            "load_heating",
            "required_heating",
            "rated_heating",
        ),
        "PASS" if r["capacity_pass"] else "FAIL",
    )


def _cooling(room):
    r = room.performance
    return (
        room.zone,
        *_kw(
            r,
            "load_sensible",
            "required_sensible",
            "rated_sensible",
            "load_latent",
            "required_latent",
            "rated_latent",
        ),
        f"{r['supply_l_s']:g}",
        f"{r['coverage_fraction'] * 100:.1f}",
        "PASS" if r["geometry_pass"] else "REVIEW",
    )


def tables(summary):
    return (
        selection.identity_table(design_only=True),
        (
            "02     /     ROOM DESIGN CONDITIONS AND TOTAL DUTIES     /     deg C AND THERMAL kW",
            _thermal,
            (19, 26, 26, 37, 37, 37, 37, 37, 37, 37),
            (
                "ZONE",
                "C SET",
                "H SET",
                "C LOAD",
                "C REQ.",
                "C RATED",
                "H LOAD",
                "H REQ.",
                "H RATED",
                "CAPACITY",
            ),
            "C and H denote cooling and heating. Required duty includes the sizing factor. Capacity compares cooling, sensible, latent and heating duties with the selected pair.",
        ),
        (
            "03     /     SENSIBLE AND LATENT COOLING     /     THERMAL kW",
            _cooling,
            (19, 35, 35, 35, 35, 35, 35, 29, 35, 37),
            (
                "ZONE",
                "S LOAD",
                "S REQ.",
                "S RATED",
                "L LOAD",
                "L REQ.",
                "L RATED",
                "Q L/s",
                "COVER %",
                "THROW",
            ),
            "Rated latent duty is the difference between total and sensible cooling. Q is design airflow. Throw uses the selected isothermal terminal table and room sight lines.",
        ),
    )
