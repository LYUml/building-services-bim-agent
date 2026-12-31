"""Place supply/return pairs relative to an anchor or a trial movement."""

import math

import shapely as sh

from . import room_trees


def moves(spec):
    """Sample in both directions with the smallest permitted spool as a scale."""
    step = spec["min_run_m"]
    for ratio in (0.75, 0.5, 1, 0.25):
        for sign in (1, -1):
            yield round(sign * ratio * step, 6)


def placements(shape, count, unit, spec, plant, move, transit):
    for pos in room_trees.placements(shape, count, unit, spec, end_feed=plant):
        if move is None:
            yield pos
            continue
        if count != 1:
            continue

        x, y = pos["centre"]
        a = pos["angle"]
        dx, dy = -math.sin(a), math.cos(a)
        move_m, advance = (move, 0.0) if transit else move[:2]
        centre = x + move_m * dx + advance * dy, y + move_m * dy - advance * dx
        if not shape.contains(sh.Point(centre)):
            continue
        for flip in (1, -1):
            t = pos["offset"] * flip
            supply = (centre[0] + t * dx, centre[1] + t * dy)
            other = (centre[0] - t * dx, centre[1] - t * dy)
            if not all(shape.contains(sh.Point(pt)) for pt in (supply, other)):
                continue
            radius = room_trees.reach(shape, [supply])
            if radius <= spec["max_plan_distance_m"] + 1e-8:
                yield dict(
                    pos,
                    centre=centre,
                    radius=radius,
                    angle=a + (math.pi if flip < 0 else 0),
                    translate_m=[advance, move_m],
                )


def displaced(shape, count, unit, spec, plant, move, transit):
    if isinstance(move, dict):
        yield from room_trees.retained_pairs(shape, count, unit, spec, move)
        return
    variants = [move] if not transit or move is not None else [None, *moves(spec)]
    if count != 1 and transit:
        variants = [None]
    for offset in variants:
        yield from placements(shape, count, unit, spec, plant, offset, transit)
