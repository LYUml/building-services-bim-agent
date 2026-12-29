"""Decode the pinned Radiance sky, transfer and sun matrix formats."""

import hashlib
import re
from math import isclose

import numpy as np

from ..annual_daylight.schedule import HOURS


def _header(stream):
    if stream.readline(64).strip() != b"#?RADIANCE":
        raise ValueError("Missing Radiance matrix signature")
    fields = {}
    for _ in range(32):
        raw = stream.readline(4096)
        if not raw.endswith(b"\n"):
            raise ValueError("Incomplete Radiance matrix header")
        item = raw.decode("ascii").strip()
        if not item:
            return fields
        key, sep, value = item.partition("=")
        if sep and re.fullmatch("[A-Za-z]+", key):
            if key in fields:
                raise ValueError("Repeated Radiance matrix field")
            fields[key] = value.strip()
    raise ValueError("Overlong Radiance matrix header")


def read(path, rows, columns, receipts, *, site=None):
    """Ignore volatile timestamps. Hash the payload and record its interpretation."""
    with path.open("rb") as stream:
        header = _header(stream)
        expected = dict(NCOMP="3", NROWS=str(rows), NCOLS=str(columns), FORMAT="float", BigEndian="0")
        if any(header.get(k) != v for k, v in expected.items()):
            raise ValueError(f"Unexpected Radiance matrix layout in {path.name}")
        if site is not None:
            position = header.get("LATLONG", "").split()
            if len(position) != 2 or any(
                not isclose(float(num), site[key], abs_tol=1e-7, rel_tol=0)
                for num, key in zip(position, ("latitude", "longitude"), strict=True)
            ):
                raise ValueError("Sky matrix location differs from EPW")
        raw = stream.read(rows * columns * 12 + 1)
        if len(raw) != rows * columns * 12:
            raise ValueError("Incomplete or trailing Radiance matrix payload")
        digest = hashlib.sha256(raw).hexdigest()
        data = np.frombuffer(raw, dtype="<f4")
    if data.size != rows * columns * 3 or not np.isfinite(data).all() or np.any(data < 0):
        raise ValueError(f"Missing or invalid Radiance values in {path.name}")
    receipts[path.name] = dict(
        rows=rows, columns=columns, channels=3, encoding="little-endian float32", body_sha256=digest
    )
    return data.reshape(rows, columns, 3)


def solar_axis(folder):
    """Map every exact-sun source to its WEA minute and check source geometry."""
    ids = (folder / "sunmods.txt").read_text(encoding="ascii").split()
    tokens = (folder / "suns.rad").read_text(encoding="ascii").split()
    if len(tokens) != 19 * len(ids):
        raise ValueError("Expected one light and source per solar modifier")
    indices = []
    bright = set()
    for i, name in enumerate(ids):
        if not re.fullmatch("solar[0-9]{1,6}", name):
            raise ValueError("Invalid solar modifier")
        minute = name[5:]
        h = int(minute) // 60
        if name != f"solar{h * 60 + 30}" or h >= HOURS or (indices and h <= indices[-1]):
            raise ValueError("Sun modifiers must follow unique local hourly midpoints")
        indices.append(h)
        t = tokens[19 * i : 19 * (i + 1)]
        if t[:6] != ["void", "light", name, "0", "0", "3"] or t[9:15] != [
            name,
            "source",
            "sun" + minute,
            "0",
            "0",
            "4",
        ]:
            raise ValueError("Solar source identity differs from modifier")
        rgb = list(map(float, t[6:9]))
        incoming = np.array(t[15:18], dtype=float)
        if not (
            len(set(rgb)) == 1
            and 0 <= rgb[0] < float("inf")
            and abs(float(np.linalg.norm(incoming)) - 1) < 2e-6
            and float(t[18]) == 0.533
        ):
            raise ValueError("Invalid exact solar source or direction")
        if rgb[0] > 0:
            bright.add(h)
    radiation = np.loadtxt(folder / "weather.wea", skiprows=6, comments=None, dtype=float)
    if radiation.shape != (HOURS, 5):
        raise ValueError("Expected a complete WEA time axis")
    positive = set(map(int, np.flatnonzero(radiation[:, 3] > 0)))
    if bright - positive:
        raise ValueError("Solar source with no direct normal radiation")
    return indices, dict(
        sources=len(ids),
        positive_sources=len(bright),
        positive_dni_hours=len(positive),
        positive_dni_without_bright_source=sorted(positive - bright),
    )
