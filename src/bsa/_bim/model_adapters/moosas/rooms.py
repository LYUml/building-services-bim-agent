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


def _files(holes):
    return ("surfaces.geo", *PAIR, *(("outer-shell.geo",) if holes else ()))


def companions(model):
    """Names follow the writer's deterministic order. No paths are read from the document."""
    for i, space in enumerate(sorted(model.spaces, key=lambda s: s.uid), 1):
        for name in _files(len(space.loops_m) > 1):
            yield f"rooms/{i}/{name}"


def hashes(root, room_id, holes):
    folder = f"rooms/{room_id}/"
    return {name: file_hash(artifact(root, folder + name)) for name in _files(holes)}


def polygon(space):
    from ...readback.footprints import polygon as footprint

    if not space.loops_m or space.height_m is None:
        raise ValueError("Room boundary and recorded height required: " + space.uid)
    return footprint(space, z_tolerance_m=0.0001)[0]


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
