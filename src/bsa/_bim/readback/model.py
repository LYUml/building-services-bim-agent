"""Immutable observations shared by model readers and engineering checks.

Only measured or explicitly recorded fields belong here. A design brief is a
separate input. The caller names the actual coordinate frame, in metres.
"""

from dataclasses import dataclass
from math import isfinite
from typing import TypeAlias

Point: TypeAlias = tuple[float, float, float]
Key: TypeAlias = tuple[str, str]
ROLES = ("equipment", "terminal", "duct", "flex_duct", "fitting", "accessory", "pipe", "cable", "other")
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
        if self.service == "electrical" and (self.flow_l_s is not None or self.assigned_l_s is not None):
            raise ValueError("Electrical ports cannot carry volumetric flow")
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
class CoordinationBox:
    """Declared upright space allocation centred on its owner's origin, in metres."""

    kind: str
    size_m: Point
    x_axis: Point
    reference: str | None = None

    def __post_init__(self):
        if self.kind not in ("equipment", "split_indoor", "terminal", "light_fixture", "junction"):
            raise ValueError("Unknown coordination box kind")
        _check_point(self.size_m)
        for n in self.size_m:
            number(n, positive=True)
        _check_point(self.x_axis)
        if abs(self.x_axis[2]) > 1e-8 or abs(sum(v * v for v in self.x_axis) - 1) > 1e-7:
            raise ValueError("A coordination box requires a horizontal unit X direction")
        if self.reference is not None:
            identifier(self.reference, "coordination box reference")

    def record(self):
        return dict(kind=self.kind, size_m=self.size_m, x_axis=self.x_axis, reference=self.reference)

    @classmethod
    def read(cls, data, *, rotate=None):
        if data is None:
            return None
        if not isinstance(data, dict) or set(data) - {"kind", "size_m", "x_axis", "reference"}:
            raise ValueError("Invalid coordination box record")
        axis = point(data.get("x_axis"))
        if abs(sum(v * v for v in axis) - 1) > 1e-7:
            raise ValueError("A coordination box requires a unit X direction")
        return cls(
            kind=data.get("kind"),
            size_m=point(data.get("size_m")),
            x_axis=rotate(axis) if rotate else axis,
            reference=data.get("reference"),
        )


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
    box: CoordinationBox | None = None
    outer_diameter_m: float | None = None

    def __post_init__(self):
        identifier(self.uid, "element uid")
        if self.role not in ROLES:
            raise ValueError("Unknown element role")
        for text in (self.mark, self.fitting):
            if text is not None:
                identifier(text)
        if self.origin_m is not None:
            _check_point(self.origin_m)
        if self.box is not None:
            if not isinstance(self.box, CoordinationBox) or self.origin_m is None or self.axis_m:
                raise ValueError("A coordination box requires a point-based owner")
            roles = {"terminal": "terminal", "junction": "fitting"}
            if self.role != roles.get(self.box.kind, "equipment"):
                raise ValueError("Coordination box and element role disagree")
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
        if self.outer_diameter_m is not None:
            d = number(self.outer_diameter_m, positive=True)
            if (self.role not in ("duct", "pipe") or len(self.axis_m) != 2 or len(self.ports) != 2
                    or any(p.shape != "round" or not p.size_m or p.size_m[0] > d for p in self.ports)
                    or self.ports[0].size_m != self.ports[1].size_m):
                raise ValueError("Outside diameter requires a matching round duct or pipe bore")
        if self.role == "cable" and (self.flow_l_s is not None or any(
            p.flow_l_s is not None or p.assigned_l_s is not None for p in self.ports
        )):
            raise ValueError("Cable observations cannot carry volumetric flow")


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


ARCHITECTURE = ("wall", "column", "railing", "window_opening", "door_opening", "stair_zone", "obstacle")


@dataclass(frozen=True, slots=True, kw_only=True)
class ArchitecturalPart:
    """Upright reference prism with its own identity and a traceable survey object."""

    uid: str
    source_uid: str
    kind: str
    loops_m: tuple[tuple[Point, ...], ...]
    height_m: float

    def __post_init__(self):
        identifier(self.source_uid, "survey object")
        if self.kind not in ARCHITECTURE or not self.loops_m:
            raise ValueError("Expected a supported architectural part with a profile")
        number(self.height_m, positive=True)
        profile = self.profile()
        z = profile.loops_m[0][0][2]
        if any(abs(p[2] - z) > 1e-6 for r in profile.loops_m for p in r):
            raise ValueError("Expected horizontal architectural loops")

    @property
    def is_reference(self):
        return self.kind in ("window_opening", "door_opening", "stair_zone")

    def profile(self):
        """Reuse the geometric readers. A reference never enters the room schedule."""
        return Space(uid=self.uid, number=None, loops_m=self.loops_m, height_m=self.height_m)

    @classmethod
    def from_profile(cls, profile, *, kind, source_uid):
        if any(v is not None for v in (profile.name, profile.number, profile.area_m2)):
            raise ValueError("An architectural profile cannot carry room attributes")
        return cls(
            uid=profile.uid,
            kind=kind,
            source_uid=source_uid,
            loops_m=profile.loops_m,
            height_m=profile.height_m,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Glazing:
    """One vertical rectangular net glass face on a measured space boundary."""

    uid: str
    space_uid: str
    sill_center_m: Point
    width_m: float
    height_m: float

    def __post_init__(self):
        identifier(self.uid, "glazing uid")
        identifier(self.space_uid, "glazing host room")
        _check_point(self.sill_center_m)
        number(self.width_m, positive=True)
        number(self.height_m, positive=True)

    @classmethod
    def measured(cls, uid, vertices, spaces, *, space_uid=None):
        from .glazing import measure

        points = tuple(point(p) for p in vertices)
        if space_uid is not None:
            identifier(space_uid, "glazing host room")
        return cls(uid=uid, **measure(points, spaces, space_uid=space_uid))

    @property
    def area_m2(self):
        return self.width_m * self.height_m


@dataclass(frozen=True, slots=True, kw_only=True)
class Model:
    frame: str
    elements: tuple[Element, ...]
    spaces: tuple[Space, ...] = ()
    architecture: tuple[ArchitecturalPart, ...] = ()
    glazing: tuple[Glazing, ...] = ()

    def __post_init__(self):
        identifier(self.frame, "coordinate frame")
        _sequence(self.elements, Element)
        _sequence(self.spaces, Space)
        _sequence(self.architecture, ArchitecturalPart)
        _sequence(self.glazing, Glazing)
        if not (self.elements or self.spaces):
            raise ValueError("No supported elements or spaces in the model")
        _unique(
            (e.uid for e in (*self.elements, *self.spaces, *self.architecture, *self.glazing)), "object uid"
        )
        if self.glazing:
            from .glazing import locate

            locate(self)
