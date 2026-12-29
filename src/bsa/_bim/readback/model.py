"""Immutable observations shared by model readers and engineering checks.

Only measured or explicitly recorded fields belong here. A design brief is a
separate input. The caller names the actual coordinate frame, in metres.
"""

from dataclasses import dataclass
from math import isfinite
from typing import TypeAlias

Point: TypeAlias = tuple[float, float, float]
Key: TypeAlias = tuple[str, str]
ROLES = ("equipment", "terminal", "duct", "flex_duct", "fitting", "accessory", "pipe", "other")
DIRECTIONS = ("in", "out", "both")
SHAPES = {"round": 1, "rectangular": 2, "oval": 2}


def identifier(value, label="identifier"):
    if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
        raise ValueError(f"Nonempty text required for {label}")
    return value


def number(value, *, positive=False):
    if type(value) not in (int, float) or not isfinite(value) or (positive and value <= 0):
        raise ValueError("Expected a finite positive number" if positive else "Expected a finite number")
    return value


def point(value):
    if not isinstance(value, (tuple, list)) or len(value) != 3:
        raise ValueError("A position or direction needs three coordinates")
    return tuple(number(c) for c in value)


def optional_point(value):
    return None if value is None else point(value)


def _vector(value):
    axis = point(value)
    if not 0.9999 <= sum(x * x for x in axis) <= 1.0001:
        raise ValueError("A port axis must be a unit vector")


def _check_point(value):
    if not isinstance(value, tuple):
        raise ValueError("Expected an immutable coordinate triple")
    point(value)


def _unique(items, label):
    seen = set()
    for key in items:
        if key in seen:
            raise ValueError(f"Duplicate {label}: {key}")
        seen.add(key)


def _sequence(items, expected):
    if not isinstance(items, tuple) or not all(isinstance(item, expected) for item in items):
        raise ValueError(f"Expected a tuple of {expected.__name__} values")


@dataclass(frozen=True, slots=True, kw_only=True)
class Port:
    id: str
    origin_m: Point | None = None
    normal: Point | None = None
    width_axis: Point | None = None
    shape: str | None = None
    size_m: tuple[float, ...] = ()
    service: str | None = None
    system: str | None = None
    direction: str | None = None
    flow_l_s: float | None = None
    assigned_l_s: float | None = None
    connected: bool | None = None
    peers: tuple[Key, ...] = ()
    invalid_reference: bool = False

    def __post_init__(self):
        identifier(self.id, "port id")
        for text in (self.service, self.system):
            if text is not None:
                identifier(text)
        if self.direction is not None and self.direction not in DIRECTIONS:
            raise ValueError("Unknown flow direction")
        if self.origin_m is not None:
            _check_point(self.origin_m)
        for axis in (self.normal, self.width_axis):
            if axis is not None:
                _check_point(axis)
                _vector(axis)
        if (
            self.normal
            and self.width_axis
            and abs(sum(x * y for x, y in zip(self.normal, self.width_axis))) > 1e-5
        ):
            raise ValueError("Port normal and width direction must be orthogonal")
        if self.shape is not None and self.shape not in tuple(SHAPES):
            raise ValueError("Unknown port shape")
        if not isinstance(self.size_m, tuple) or (self.size_m and len(self.size_m) != SHAPES.get(self.shape)):
            raise ValueError("Port size must match its shape")
        for size in self.size_m:
            number(size, positive=True)
        for value in (self.flow_l_s, self.assigned_l_s):
            if value is not None:
                number(value)
        if (self.connected is not None and type(self.connected) is not bool) or type(
            self.invalid_reference
        ) is not bool:
            raise ValueError("Port connection flags must be boolean")
        _sequence(self.peers, tuple)
        for key in self.peers:
            if len(key) != 2:
                raise ValueError("A peer requires an owner and port id")
            identifier(key[0], "peer uid")
            identifier(key[1], "peer port")
        _unique(self.peers, "peer")


@dataclass(frozen=True, slots=True, kw_only=True)
class Element:
    uid: str
    role: str
    ports: tuple[Port, ...]
    mark: str | None = None
    origin_m: Point | None = None
    axis_m: tuple[Point, ...] = ()
    length_m: float | None = None
    flow_l_s: float | None = None
    fitting: str | None = None

    def __post_init__(self):
        identifier(self.uid, "element uid")
        if self.role not in ROLES:
            raise ValueError("Unknown element role")
        for text in (self.mark, self.fitting):
            if text is not None:
                identifier(text)
        if self.origin_m is not None:
            _check_point(self.origin_m)
        _sequence(self.axis_m, tuple)
        if len(self.axis_m) == 1:
            raise ValueError("A centreline requires at least two points")
        for p in self.axis_m:
            _check_point(p)
        if self.length_m is not None:
            number(self.length_m, positive=True)
        if self.flow_l_s is not None:
            number(self.flow_l_s)
        _sequence(self.ports, Port)
        _unique((p.id for p in self.ports), "port id on " + self.uid)


@dataclass(frozen=True, slots=True, kw_only=True)
class Space:
    uid: str
    number: str | None
    loops_m: tuple[tuple[Point, ...], ...]
    height_m: float | None
    name: str | None = None
    area_m2: float | None = None

    def __post_init__(self):
        identifier(self.uid, "space uid")
        if self.number is not None:
            identifier(self.number, "space number")
        if self.name is not None:
            identifier(self.name, "space name")
        if self.area_m2 is not None:
            number(self.area_m2, positive=True)
        if self.height_m is not None:
            number(self.height_m, positive=True)
        _sequence(self.loops_m, tuple)
        for ring in self.loops_m:
            if len(ring) < 3:
                raise ValueError("A room boundary needs at least three vertices")
            for p in ring:
                _check_point(p)


@dataclass(frozen=True, slots=True, kw_only=True)
class Model:
    frame: str
    elements: tuple[Element, ...]
    spaces: tuple[Space, ...] = ()

    def __post_init__(self):
        identifier(self.frame, "coordinate frame")
        _sequence(self.elements, Element)
        _sequence(self.spaces, Space)
        if not (self.elements or self.spaces):
            raise ValueError("No supported elements or spaces in the model")
        _unique((e.uid for e in (*self.elements, *self.spaces)), "object uid")
