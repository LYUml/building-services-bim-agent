"""Bound work before starting the embedded host. Project files cannot supply command options."""

from ..annual_daylight import schedule
from ..daylight_analysis.grid import world_cells

LEVELS = {"screen": (1, 1024, 4), "review": (2, 4096, 5), "extended": (2, 16384, 7)}
MAX_POINTS = 1024


def split(settings):
    """Select an optional second, more resolved profile with unchanged study inputs."""
    if not isinstance(settings, dict):
        raise ValueError("Expected a daylight-year settings object")
    first = {k: v for k, v in settings.items() if k != "check_profile"}
    options(first)
    if "check_profile" not in settings:
        return first, None
    second = dict(first, profile=settings["check_profile"])
    options(second)
    if LEVELS[first["profile"]] >= LEVELS[second["profile"]]:
        raise ValueError("Choose a higher check_profile for the independent annual calculation")
    return first, second


def options(settings):
    occupied = schedule.validate(settings)
    if settings["profile"] not in LEVELS:
        raise ValueError("Choose screen, review or extended annual sampling")
    sky, divisions, bounces = LEVELS[settings["profile"]]
    params = dict(
        workplane_height_m=settings["workplane_height_m"],
        north_rotation_deg=0.0,
        ambient_bounces=bounces,
        ambient_divisions=divisions,
        processes=1,
        sky_subdivision=sky,
        space_ids=["Space-1"],
        **settings["thresholds"],
    )
    passes = {
        key: dict(params, grid_spacing_m=settings["coarse_spacing_m"] / factor)
        for key, factor in (("coarse", 1), ("refined", 2))
    }
    return dict(occupied=occupied, passes=passes)


def sensors(geometry, options):
    return {
        key: world_cells(
            geometry, p["workplane_height_m"], p["grid_spacing_m"], limit=MAX_POINTS, prefix="Space-1:"
        )
        for key, p in options["passes"].items()
    }
