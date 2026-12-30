"""World-coordinate inputs for review drawings and schedules."""

from dataclasses import dataclass

from bsa.readback.model import Model


@dataclass(frozen=True, slots=True)
class Scene:
    fabric: tuple
    allocations: dict


@dataclass(frozen=True, slots=True)
class Level:
    model: Model
    floor: str
    rooms: dict
    profiles: dict
    elements: dict
    geometry: Scene
    circuits: dict
    trees: dict
    deliveries: dict
    sources: dict
    outer_m: float
    clearance_m: float
    gaps: tuple
    crossings: tuple
    access: dict
    failures: tuple

    @property
    def nearest(self):
        return min(self.gaps, key=lambda r: (r["gap_m"], r["supply"], r["room_air"]))

    @property
    def runs(self):
        return tuple(
            self.elements[uid] for uid in sorted(self.supply_ids) if self.elements[uid].role == "duct"
        )

    @property
    def supply_ids(self):
        return set().union(*self.trees.values())

    @property
    def status(self):
        return "HOLD" if self.failures else "REVIEW"
