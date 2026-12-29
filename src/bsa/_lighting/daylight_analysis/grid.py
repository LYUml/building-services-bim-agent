"""Area-weighted, nested workplane sampling in metres."""

from dataclasses import dataclass
from math import ceil, floor, fsum, isclose, isfinite

from shapely import Point, box, from_wkt, get_parts

MAX_POINTS = 4096


@dataclass(frozen=True)
class Sensor:
    key: str
    xyz: tuple[float, float, float]
    area_m2: float | None = None
    footprint: str | None = None


def _plane(geometry, height):
    shape = from_wkt(geometry["boundary"])
    if (
        not shape.is_valid
        or shape.is_empty
        or not isclose(shape.area, geometry["area_m2"], abs_tol=1e-6, rel_tol=0)
        or not 0 < height < geometry["height_m"]
    ):
        raise ValueError("Expected a valid measured room and interior workplane")
    return shape, geometry["floor_m"] + height


def native(geometry, height, data):
    """Check actual sensor locations without inventing support areas."""
    shape, plane = _plane(geometry, height)
    seen = set()
    points = []
    for i, row in enumerate(data.decode("ascii").splitlines(), 1):
        x, y, z, nx, ny, nz = map(float, row.split())
        if (
            not all(map(isfinite, (x, y, z)))
            or (nx, ny, nz) != (0, 0, 1)
            or not isclose(z, plane, abs_tol=1e-6, rel_tol=0)
            or not shape.contains(Point(x, y))
            or (x, y) in seen
        ):
            raise ValueError("Invalid or repeated native workplane sensor")
        points.append(Sensor(f"N{i:04d}", (x, y, z)))
        seen.add((x, y))
    if not 1 <= len(points) <= MAX_POINTS:
        raise ValueError("Unsupported native sensor count")
    return tuple(points)


def _count(length, spacing):
    # Avoid spurious extra columns from sub-micrometre host roundoff.
    return max(1, ceil((length - 1e-6) / spacing))


def _areas(shape):
    if shape.geom_type == "Polygon":
        if shape.area > 0:
            yield shape
    elif shape.geom_type in ("MultiPolygon", "GeometryCollection"):
        for part in get_parts(shape):
            yield from _areas(part)


def _point(shape, patch, z, key):
    p = patch.centroid
    if not patch.contains(p):
        p = patch.representative_point()
    if not shape.contains(p) or not patch.contains(p):
        raise ValueError("Workplane sample must be inside its support area")
    return Sensor(key, (p.x, p.y, z), patch.area, patch.normalize().wkt)


def _checked(shape, points, limit):
    if not 1 <= len(points) <= limit or not isclose(
        fsum(p.area_m2 for p in points), shape.area, abs_tol=1e-7, rel_tol=1e-10
    ):
        raise ValueError("Invalid workplane count or incomplete area coverage")
    return tuple(points)


def world_cells(geometry, height, spacing, *, limit, prefix):
    """Clip world-axis tiles without stretching edge cells to fit the room bounds."""
    if not isfinite(spacing) or spacing <= 0:
        raise ValueError("Expected positive sensor spacing")
    shape, z = _plane(geometry, height)
    left, bottom, right, top = shape.bounds
    x0, x1 = floor(left / spacing), ceil(right / spacing)
    y0, y1 = floor(bottom / spacing), ceil(top / spacing)
    if (x1 - x0) * (y1 - y0) > limit:
        raise ValueError(f"Use wider spacing for at most {limit} annual workplane tiles")
    points = []
    for x in range(x0, x1):
        for y in range(y0, y1):
            tile = box(x * spacing, y * spacing, (x + 1) * spacing, (y + 1) * spacing)
            for patch in _areas(shape.intersection(tile)):
                if patch.area > 1e-10:
                    points.append(_point(shape, patch, z, f"{prefix}{len(points)}"))
    return _checked(shape, points, limit)


def cells(geometry, height, spacing, *, refined=False):
    """Clip each tile and sample every disconnected component inside it."""
    if not isfinite(spacing) or spacing <= 0:
        raise ValueError("Expected positive sensor spacing")
    shape, z = _plane(geometry, height)
    x, y, right, top = shape.bounds
    factor = 2 if refined else 1
    nx = _count(right - x, spacing) * factor
    ny = _count(top - y, spacing) * factor
    if nx * ny > MAX_POINTS:
        raise ValueError("Use wider spacing for at most 4096 workplane tiles")
    dx, dy = (right - x) / nx, (top - y) / ny
    code = "F" if refined else "C"
    points = []
    for row in range(ny):
        for col in range(nx):
            tile = box(x + col * dx, y + row * dy, x + (col + 1) * dx, y + (row + 1) * dy)
            for k, patch in enumerate(_areas(shape.intersection(tile)), 1):
                key = f"{code}{row + 1:03d}-{col + 1:03d}-{k}"
                points.append(_point(shape, patch, z, key))
    return _checked(shape, points, MAX_POINTS)


def rays(points):
    return "".join(f"{x!r} {y!r} {z!r} 0 0 1\n" for x, y, z in (p.xyz for p in points)).encode("ascii")
