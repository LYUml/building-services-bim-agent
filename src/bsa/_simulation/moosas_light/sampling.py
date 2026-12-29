"""Separate native, matched, area-weighted and unobstructed reference sensors."""

from shapely import from_wkt

from ..daylight_analysis import grid


def workplanes(request, native, data, settings):
    room = request["geometry"]
    height = native["workplane_above_floor_m"]
    spacing = settings["coarse_spacing_m"]
    original = grid.native(room, height, data)
    coarse = grid.cells(room, height, spacing)
    refined = grid.cells(room, height, spacing, refined=True)
    center = from_wkt(room["boundary"]).representative_point()
    z = room["floor_m"] + room["height_m"] + 1
    return dict(
        outside=(grid.Sensor("EXT", (center.x, center.y, z)),),
        native_checked=original,
        coarse=coarse,
        coarse_checked=coarse,
        refined=refined,
        refined_reverse=refined,
    )
