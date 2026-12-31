"""Keep survey coordinates in Revit shared space without straightening oblique walls."""

from copy import deepcopy
import math

from .room_boundaries import (
    separators as separators,
    enclosures as enclosures,
)


def headings(levels):
    for lv in levels:
        for room in lv["boundaries"]:
            ring = room["ring"]
            for (x, y), (u, v) in zip(ring, ring[1:]):
                yield math.degrees(math.atan2(v - y, u - x))


def rotation(levels, connections):
    """Rotate the internal project about the survey origin only for near-axis separators."""
    walls = set(headings(levels))
    if not any(1e-10 < abs(math.remainder(a, 45)) <= 0.2 for a in walls):
        return 0.0
    axes = set(walls)
    for line in connections:
        x, y, _ = line["start"]
        u, v, _ = line["end"]
        if (u, v) != (x, y):
            axes.add(math.degrees(math.atan2(v - y, u - x)))
    # Keep the new frame clear of the 0.2 degree warning band, including
    # runs which were exactly on an axis. Use a modest additional margin.
    for step in range(1, 226):
        for sign in (1, -1):
            offset = sign * step / 10
            if all(abs(math.remainder(a + offset, 45)) >= 0.25 for a in axes):
                return math.radians(offset)
    raise ValueError(
        "Survey has no clear project axis. Review the original separation lines."
    )


def turn(p, angle):
    x, y, *tail = p
    c, s = math.cos(angle), math.sin(angle)
    return [x * c - y * s, x * s + y * c, *tail]


def internal(job):
    """Only transform project geometry. Connector and RFA dimensions are family-local."""
    if "levels" not in job:
        return job
    angle = rotation(
        job["levels"], (line for k in ("ducts", "pipes") for line in job[k].values())
    )
    splits = {}
    for i, level in enumerate(job["levels"]):
        segments, changed = separators(level)
        if changed:
            splits[i] = segments
    if not angle and not splits:
        return job
    out = deepcopy(job)
    out["project_angle"] = angle
    for i, segments in splits.items():
        out["levels"][i]["separators"] = [
            [turn(a, angle), turn(b, angle)] for a, b in segments
        ]
    if not angle:
        return out
    for item in out["nodes"].values():
        item["xyz"] = turn(item["xyz"], angle)
        if "label" in item:
            item["label"] = turn(item["label"], angle)
        item["angle"] += angle
    for key in ("ducts", "pipes"):
        for line in out[key].values():
            for point in ("start", "end"):
                line[point] = turn(line[point], angle)
    for level in out["levels"]:
        for room in level["boundaries"]:
            room["ring"] = [turn(p, angle) for p in room["ring"]]
            room["seed"] = turn(room["seed"], angle)
        for pieces in level["objects"].values():
            for piece in pieces:
                piece["rings"] = [
                    [turn(p, angle) for p in ring] for ring in piece["rings"]
                ]
    return out


def verify(levels, angle, frame):
    """Check the saved project basis and every model line in both coordinate systems."""
    expected = ([0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1])
    for p, actual in zip(expected, frame["basis_m"], strict=True):
        if not math.dist(turn(p, -angle), actual) < 1e-8:
            raise ValueError("Reopened project basis differs from the survey")
    remaining = []
    for level in levels:
        z = level["z"]
        spans, _ = separators(level)
        remaining.extend(([x, y, z], [u, v, z]) for (x, y), (u, v) in spans)
    ids = set()
    worst = 0.0
    for edge in frame["edges"]:
        if edge["uid"] in ids or not edge["uid"]:
            raise ValueError("Duplicate room separation line")
        ids.add(edge["uid"])
        a, b = edge["shared_m"]
        for local, shared in zip(edge["internal_m"], (a, b), strict=True):
            if not math.dist(turn(local, -angle), shared) < 1e-7:
                raise ValueError(
                    "Reopened shared coordinates do not match the project basis"
                )
        for i, (p, q) in enumerate(remaining):
            err = min(
                max(math.dist(a, p), math.dist(b, q)),
                max(math.dist(a, q), math.dist(b, p)),
            )
            if err < 1e-5:
                remaining.pop(i)
                worst = max(worst, err)
                break
        else:
            raise ValueError("Unexpected or displaced room separation line")
    if remaining:
        raise ValueError("Missing room separation line")
    return dict(
        project_rotation_deg=math.degrees(angle), edges=len(ids), max_error_m=worst
    )


def note(summary):
    angle = summary["project_rotation_deg"]
    sense = "clockwise" if angle < 0 else "counterclockwise"
    return (
        f"Shared XY follows the survey. Survey to Revit internal XY rotates {abs(angle):.1f} deg "
        f"{sense} about the origin. Checked {summary['edges']} room edges."
    )


def check_note(path, summary):
    import ezdxf

    notes = [e.dxf.text for e in ezdxf.readfile(path).modelspace().query("TEXT")]
    if notes.count(note(summary)) != 1:
        raise ValueError("Reopened survey orientation note")
