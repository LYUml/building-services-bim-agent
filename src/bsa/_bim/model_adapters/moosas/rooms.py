"""Fixed, relocatable room bundle. Neither host paths nor commands come from metadata."""

from ...source_refs import file_hash

PROFILE = "bsa.moosas-rooms/1"
PAIR = ("recognition/recognized.xml", "recognition/recognized.geo")
LENGTH_LIMIT = 0.001
AREA_LIMIT = 0.02


def artifact(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Missing or external MOOSAS artifact: " + name)
    return path


def hashes(root, room_id, holes):
    folder = f"rooms/{room_id}/"
    names = ["surfaces.geo", *PAIR]
    if holes:
        names.append("outer-shell.geo")
    return {name: file_hash(artifact(root, folder + name)) for name in names}


def polygon(space):
    from shapely.geometry import Polygon

    if not space.loops_m or space.height_m is None:
        raise ValueError("Room boundary and recorded height required: " + space.uid)
    z = space.loops_m[0][0][2]
    if any(abs(p[2] - z) > 0.0001 for ring in space.loops_m for p in ring):
        raise ValueError("Sloping room boundary: " + space.uid)
    rings = [[(x, y) for x, y, _ in ring] for ring in space.loops_m]
    # Revit loop enumeration may start with a shaft rather than the outer boundary.
    rings.sort(key=lambda r: Polygon(r).area, reverse=True)
    shape = Polygon(rings[0], rings[1:])
    if not shape.is_valid or shape.area <= 0:
        raise ValueError("Invalid room boundary: " + space.uid)
    return shape


def source_room(index, space):
    floor = polygon(space)
    if space.area_m2 is not None and abs(space.area_m2 - floor.area) > AREA_LIMIT:
        raise ValueError("Room area differs from boundary: " + space.uid)
    return dict(
        id=index,
        uid=space.uid,
        number=space.number or space.uid,
        name=space.name,
        loops_mm=[[[value * 1000 for value in point] for point in ring] for ring in space.loops_m],
        area_m2=space.area_m2 if space.area_m2 is not None else floor.area,
        height_mm=1000 * space.height_m,
    )
