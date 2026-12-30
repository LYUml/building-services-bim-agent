"""Bind room access provisions once and test each candidate supply reservation."""

from functools import lru_cache

from shapely import Polygon

from bsa.readback.air_envelopes import TOL
from bsa.readback.clearance import Scene
from bsa.readback.footprints import polygon

from ..installation.fit import obstructs
from ..installation.service import findings, maintenance
from ..projection import audit


def index(occ):
    floor = occ.floor
    rows = audit.check(floor, floor.model, occ.brief)["circuits"]
    profiles = {s.uid: polygon(s, z_tolerance_m=TOL)[0] for s in floor.model.spaces}
    base = maintenance(
        {row["zone"]: row for row in rows},
        {e.uid: e for e in floor.model.elements},
        profiles,
        Scene(floor.model, tolerance=TOL),
    )
    protected = [
        ((zone, hand, name), Polygon(row["xy_m"]), record["bottom_m"], record["top_m"])
        for zone, record in base.items()
        if record
        for hand, panels in record["scenarios"].items()
        for name, row in panels.items()
    ]

    @lru_cache(maxsize=4096)
    def hit(extent):
        return tuple(key for key, shape, low, high in protected if obstructs(extent, shape, low, high))

    def evaluate(supply):
        hits = {}
        for item in supply.elements:
            if item.uid in occ.fixed:
                raise ValueError("Repeated room and supply asset " + item.uid)
            extent = occ.shape(item)
            if abs((extent.top + extent.bottom) / 2 - occ.z) > TOL:
                raise ValueError("Supply object outside the selected routing layer " + item.uid)
            for key in hit(extent):
                hits.setdefault(key, []).append(item.uid)
        updated = {}
        for zone, record in base.items():
            if record is None:
                updated[zone] = None
                continue
            scenarios = {}
            for hand, panels in record["scenarios"].items():
                scenarios[hand] = {}
                for name, row in panels.items():
                    extra = hits.get((zone, hand, name), ())
                    scenarios[hand][name] = dict(
                        row,
                        overlaps=sorted([*row["overlaps"], *extra]),
                        clear_in_model=row["clear_in_model"] and not extra,
                    )
            updated[zone] = dict(record, scenarios=scenarios)
        return findings(updated)

    return evaluate


def service_access(occ, supply_model):
    """Evaluate both hands. The caller chooses the policy for an unconfirmed hand."""
    if supply_model.frame != occ.frame or not supply_model.elements:
        raise ValueError("Supply model requires occupied storey coordinates and components")
    return occ.access_index(supply_model)
