"""Cache individual envelope checks across flow, price and bore alternatives."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import shapely as sh

from bsa.readback.air_envelopes import TOL


@dataclass(frozen=True)
class Contact:
    fixed: str
    gap: float
    overlap: bool


def index(fixed, clearance):
    names = tuple(sorted(fixed))
    if not names:
        raise ValueError("Empty room-air occupancy")
    items = [fixed[k] for k in names]
    footprints = np.array([p.footprint for p in items])
    lows = np.array([p.bottom for p in items])
    highs = np.array([p.top for p in items])

    @lru_cache(maxsize=4096)
    def query(moving):
        planar = sh.distance(footprints, moving.footprint)
        vertical = np.maximum(moving.bottom - highs, lows - moving.top)
        gaps = np.hypot(planar, np.maximum(0.0, vertical))
        if not np.all(np.isfinite(gaps)):
            raise ValueError("Nonfinite separation")
        rows = []
        for i in np.flatnonzero(gaps < clearance + TOL):
            touch = bool(vertical[i] <= TOL and planar[i] <= TOL)
            if touch or gaps[i] < clearance - TOL:
                overlap = bool(
                    vertical[i] < -TOL and footprints[i].intersection(moving.footprint).area > 1e-12
                )
                rows.append(Contact(names[i], float(gaps[i]), overlap))
        j = int(np.argmin(gaps))
        return (float(gaps[j]), names[j]), tuple(rows)

    return query


def interferences(occupancy, supply_model):
    """Return deterministic geometric failures only. Other constraints are checked separately."""
    if supply_model.frame != occupancy.frame or not supply_model.elements:
        raise ValueError("Supply model requires occupied storey coordinates and components")
    failed = []
    closest = None
    for item in sorted(supply_model.elements, key=lambda e: e.uid):
        p = occupancy.shape(item)
        if abs((p.top + p.bottom) / 2 - occupancy.z) > TOL:
            raise ValueError("Supply object outside the selected routing layer " + item.uid)
        (gap, name), rows = occupancy.query(p)
        candidate = (gap, item.uid, name)
        if closest is None or candidate < closest:
            closest = candidate
        for row in rows:
            failed.append(
                dict(
                    supply=item.uid,
                    room_air=row.fixed,
                    gap_m=row.gap,
                    reason="overlap" if row.overlap else "clearance",
                )
            )
    failures = [f"{p['supply']} / {p['room_air']} {p['reason']}" for p in failed]
    return dict(
        failures=failures,
        pairs=failed,
        checks=len(occupancy.fixed) * len(supply_model.elements),
        clearance_m=occupancy.clearance,
        minimum_gap_m=closest[0],
        nearest=dict(supply=closest[1], room_air=closest[2]),
        max_outer_diameter_m=occupancy.outer,
        design_accepted=False,
    )
