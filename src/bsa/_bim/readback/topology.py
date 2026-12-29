"""Index explicit peer observations. Proximity alone never joins two ports."""

from collections import defaultdict
from math import dist

from .model import Key, Model, number
from .sections import check_end_faces, tap_gap


class Index:
    """A connection is usable only when the two owner/port identities agree."""

    def __init__(self, model: Model):
        self.elements = {e.uid: e for e in model.elements}
        self.marks = defaultdict(list)
        self.ports = {}
        for e in model.elements:
            if e.mark:
                self.marks[e.mark].append(e)
            for port in e.ports:
                self.ports[e.uid, port.id] = port

        self.neighbour = {}
        self.unresolved = {}
        self.invalid = {}
        for key, port in self.ports.items():
            if port.invalid_reference:
                self.invalid[key] = "native_reference_conflict"
            elif port.connected is not None and port.connected != bool(port.peers):
                self.invalid[key] = "connection_flag_conflict"
            elif len(port.peers) > 1:
                self.invalid[key] = "multiple_peers"
            elif port.connected is None:
                self.unresolved[key] = "unobserved_connection"
            elif port.peers:
                self._inspect(key, port.peers[0])
        # Do not let a dangling one-sided claim coexist with a confirmed break.
        for key, port in self.ports.items():
            for peer in port.peers:
                if peer in self.ports and key not in self.ports[peer].peers:
                    self.invalid.setdefault(peer, "one_sided_reference")
        for key, peer in tuple(self.neighbour.items()):
            if peer in self.invalid or key in self.invalid:
                self.invalid.setdefault(key, "conflicting_reference")
                del self.neighbour[key]

    def _inspect(self, key: Key, peer: Key):
        other = self.ports.get(peer)
        if other is None:
            self.unresolved[key] = "outside_observation"
        elif peer[0] == key[0]:
            self.invalid[key] = "same_owner_reference"
        elif other.peers != (key,) or other.invalid_reference or other.connected is False:
            self.invalid[key] = "nonreciprocal_reference"
        elif other.connected is None:
            self.unresolved[key] = "unobserved_connection"
        else:
            self.neighbour[key] = peer

    def one(self, mark):
        matches = self.marks.get(mark, ())
        return matches[0] if len(matches) == 1 else None

    def pairs(self):
        for key in sorted(self.neighbour):
            other = self.neighbour[key]
            if key < other:
                yield key, other


def joint(index: Index, left: Key, right: Key, *, joint_tolerance_m, size_tolerance_m):
    """Compare explicit model geometry. Unknown sizes or positions stay unresolved."""
    number(joint_tolerance_m)
    number(size_tolerance_m)
    if min(joint_tolerance_m, size_tolerance_m) < 0:
        raise ValueError("Nonnegative joint and size tolerances required")
    a, b = index.ports[left], index.ports[right]
    first, second = index.elements[left[0]], index.elements[right[0]]
    if second.role == "duct" and first.fitting == "tap":
        first, second, a, b = second, first, b, a
    side = (
        first.role == "duct" and second.role == "fitting" and second.fitting == "tap" and len(first.ports) > 2
    )
    failures, pending = [], []
    gap = None
    if a.origin_m is None or b.origin_m is None:
        pending.append("missing_origin")
    elif side:
        gap = tap_gap(first, a, b, joint_tolerance_m, failures, pending)
        if gap is not None and gap > joint_tolerance_m:
            failures.append("displaced_tap")
    else:
        gap = dist(a.origin_m, b.origin_m)
        if gap > joint_tolerance_m:
            failures.append("displaced_joint")
    if a.service and b.service and a.service != b.service:
        failures.append("incompatible_service")
    if a.system and b.system and a.system != b.system:
        failures.append("different_systems")
    if not side:
        check_end_faces(a, b, size_tolerance_m, failures, pending)
    if a.direction == b.direction and a.direction in ("in", "out"):
        failures.append("same_flow_direction")
    return dict(kind="side_tap" if side else "end_faces", gap_m=gap, failures=failures, pending=pending)
