"""Finite host-owned precision settings, independent of project data."""

from ..readback.model import identifier, number

LEVELS = {
    "screen": ((512, 3, "0.0005"), (4096, 4, "0.0001")),
    "review": ((4096, 4, "0.0001"), (16384, 6, "0.00005")),
    "extended": ((16384, 6, "0.00005"), (32768, 8, "0.000025")),
}


def validate(settings):
    keys = {
        "schema",
        "basis",
        "profile",
        "coarse_spacing_m",
        "max_mean_relative_change",
        "max_point_relative_change",
    }
    if (
        not isinstance(settings, dict)
        or settings.keys() != keys
        or settings["schema"] != "bsa.daylight-review/1"
    ):
        raise ValueError("Expected a separate bsa.daylight-review/1 settings document")
    identifier(settings["basis"], "basis of the numerical tolerances")
    if identifier(settings["profile"]) not in LEVELS:
        raise ValueError("Choose screen, review or extended daylight sampling")
    if not 0.1 <= number(settings["coarse_spacing_m"]) <= 2:
        raise ValueError("Choose a coarse spacing between 0.1 and 2 metres")
    for field in ("max_mean_relative_change", "max_point_relative_change"):
        if not 0 < number(settings[field]) < 1:
            raise ValueError("Specify a fractional numerical tolerance between zero and one")


def arguments(profile, *, checked):
    divisions, bounces, weight = LEVELS[profile][int(checked)]
    return (
        "-h- -I+ -u- -aa 0 -ab "
        + str(bounces)
        + " -ad "
        + str(divisions)
        + " -ar 128 -as 0 -st 0 -lw "
        + weight
        + " -dt 0 -dc 1 -dj 0"
    ).split()
