"""Read verified floor or per-handler meter histories without starting a simulation."""

from contextlib import closing
import re
import sqlite3

from bsa.roomair import hourly_meters

POLICY = "independent_air_handlers"


def enabled(s):
    value = s.get("thermal_domains", "floor")
    if value not in ("floor", POLICY):
        raise ValueError("Unknown annual thermal domains")
    return value == POLICY


def handler_folder(folder, tag):
    """Use only the handler directory names accepted by the domain model."""
    if not isinstance(tag, str) or not re.fullmatch("AH[0-9]+[EW]", tag):
        raise ValueError("Invalid handler profile reference")
    return folder / tag


def _meters(folder):
    path = folder / "eplusout.sql"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return hourly_meters.series(db)


def series(folder, tag):
    return _meters(handler_folder(folder, tag))


def profiles(folder, s, records):
    """Read each relevant handler once, in stable handler and room order."""
    if not records:
        return
    if not enabled(s):
        raw = _meters(folder)
        for key in sorted(records):
            yield key, raw
        return
    rooms = {}
    for key in sorted(records):
        rooms.setdefault(records[key]["unit"], []).append(key)
    for tag in sorted(rooms):
        raw = series(folder, tag)
        for key in rooms[tag]:
            yield key, raw
