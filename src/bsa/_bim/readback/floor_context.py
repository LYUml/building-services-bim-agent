"""Optional surveyed architecture, independent of model and schedule formats."""

import re
from dataclasses import asdict, dataclass, fields
from math import hypot

from .model import identifier, number, point

SCHEMA = "bsa.floor-context/1"


def _record(data, cls):
    if not isinstance(data, dict) or set(data) != {f.name for f in fields(cls)}:
        raise ValueError("Unexpected " + cls.__name__ + " fields in floor context")
    return data


def _rows(data, cls):
    if not isinstance(data, (list, tuple)):
        raise ValueError("Expected an array of " + cls.__name__)
    result = tuple(cls.read(_record(item, cls)) for item in data)
    if len({x.uid for x in result}) != len(result):
        raise ValueError("Duplicate " + cls.__name__ + " in floor context")
    return result


def _loops(data):
    if not isinstance(data, (list, tuple)) or not data:
        raise ValueError("Expected measured floor or ceiling boundaries")
    if any(not isinstance(r, (tuple, list)) or len(r) < 3 for r in data):
        raise ValueError("Invalid floor or ceiling ring")
    return tuple(tuple(point(p) for p in ring) for ring in data)


@dataclass(frozen=True, slots=True)
class RoomReference:
    uid: str
    number: str | None
    loops_m: tuple

    @classmethod
    def read(cls, row):
        label = row["number"]
        return cls(
            identifier(row["uid"]), None if label is None else identifier(label), _loops(row["loops_m"])
        )


@dataclass(frozen=True, slots=True)
class Opening:
    uid: str
    kind: str
    origin_m: tuple
    axis: tuple
    width_m: float

    @classmethod
    def read(cls, row):
        axis = point(row["axis"])
        if row["kind"] not in ("door", "window"):
            raise ValueError("Expected a door or window insertion")
        if abs(axis[2]) > 1e-6 or abs(hypot(*axis[:2]) - 1) > 1e-6:
            raise ValueError("Opening width requires a horizontal unit direction")
        return cls(
            identifier(row["uid"]),
            row["kind"],
            point(row["origin_m"]),
            axis,
            number(row["width_m"], positive=True),
        )


@dataclass(frozen=True, slots=True)
class CeilingFace:
    uid: str
    host_uid: str
    loops_m: tuple

    @classmethod
    def read(cls, row):
        return cls(identifier(row["uid"]), identifier(row["host_uid"]), _loops(row["loops_m"]))


@dataclass(frozen=True, slots=True)
class FloorContext:
    schema: str
    frame: str
    basis: str
    source_sha256: str
    rooms: tuple[RoomReference, ...]
    openings: tuple[Opening, ...]
    soffits: tuple[CeilingFace, ...]
    terminal_hosts: dict[str, str]

    def document(self):
        return asdict(self)

    @classmethod
    def read(cls, data):
        _record(data, cls)
        if data["schema"] != SCHEMA:
            raise ValueError("Unknown floor context version")
        digest = identifier(data["source_sha256"])
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("Expected floor context source SHA-256")
        rooms = _rows(data["rooms"], RoomReference)
        openings = _rows(data["openings"], Opening)
        faces = _rows(data["soffits"], CeilingFace)
        if not rooms or not (openings or faces):
            raise ValueError("Room binding and architectural observations required")
        hosts = data["terminal_hosts"]
        if not isinstance(hosts, dict):
            raise ValueError("Expected terminal host references")
        host_ids = {face.host_uid for face in faces}
        for key, item in hosts.items():
            identifier(key)
            if identifier(item) not in host_ids:
                raise ValueError("Unknown ceiling host in floor context")
        return cls(
            SCHEMA,
            identifier(data["frame"]),
            identifier(data["basis"]),
            digest,
            rooms,
            openings,
            faces,
            dict(hosts),
        )
