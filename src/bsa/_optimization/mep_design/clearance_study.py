"""Re-optimize stricter cross-service gaps on the original physical catalogues."""

from math import isclose

from . import catalogue, spatial
from .join import Join
from .rank import rank, tie_counts


class _GapTrial(Join):
    """Only clearance changes in one sweep. No input or previous run supplies meter values."""

    def __init__(self, pools, profiles, book, brief, readings):
        self._readings = readings
        super().__init__(pools, profiles, book, brief)

    def _measure(self, job, electrical):
        key = job, electrical.uid
        if key not in self._readings:
            self._readings[key] = super()._measure(job, electrical)
        return self._readings[key]


def _services(row):
    return dict(zip(("air", "water", "power"), row.ids, strict=True))


def _distances(pools, row, gap):
    """Read all three pairs directly, independent of the packed compatibility tables."""
    groups = {pool.service: pool.layouts[pool.variants[uid].geometry].boxes
              for pool, uid in zip(pools, row.ids, strict=True)}
    checks = []
    for a, b in (("air", "water"), ("air", "power"), ("water", "power")):
        measured = spatial.detail(groups[a], groups[b], gap)
        checks.append(dict(services=[a, b], closest=measured["closest"],
                           gap_m=measured["minimum_gap_m"], checks=measured["checks"],
                           conflicts=len(measured["failures"])))
    closest = min(checks, key=lambda c: (c["gap_m"], c["services"]))
    return dict(services=_services(row), required_m=gap,
                passes=not any(c["conflicts"] for c in checks),
                minimum_gap_m=closest["gap_m"], closest_services=closest["services"],
                closest=closest["closest"], pairs=checks)


def _meters(join, row):
    """Check the new selection against simultaneous circuit currents and booster hours."""
    profile = join.profiles[row.pair.air.job]
    meter = profile.replay(row.pair.power.segments, booster_w=row.water.metrics["booster_w"],
                           booster_hours=join.hours)
    expected = dict(import_kwh=row.kwh, import_peak_kw=row.peak, cable_loss_kwh=row.pair.loss)
    for key, value in expected.items():
        if not isclose(meter[key], value, rel_tol=1e-9, abs_tol=1e-7):
            raise ValueError(f"Clearance diagnostic hourly check failed for {key}")
    return {k: meter[k] for k in (*expected, "samples")}


def _snapshot(pools, join, decision, previous):
    gap = join.clear.output["clearance_m"]
    indexed = {r.uid: r for r in join.eligible}
    choice = indexed.get(decision["selected"])
    if bool(indexed) != (choice is not None):
        raise ValueError("Missing decision for clearance check")
    result = dict(required_m=gap, counts=join.counts, geometric_support=join.clear.output,
                  previous_choice=_distances(pools, previous, gap) if previous else None,
                  selection=None, reservation_check=None, hourly_check=None,
                  best_cost=decision["best_cost"], ties=tie_counts(indexed, decision["winners"]),
                  winners={name: _services(indexed[uid]) for name, uid in decision["winners"].items()},
                  best_by_feeds={k: _services(indexed[v]) for k, v in decision["best_by_feeds"].items()})
    if choice is None:
        if result["previous_choice"] and result["previous_choice"]["passes"]:
            raise ValueError("An eligible previous choice was lost at a stricter clearance")
        result["status"] = "over_capital_budget" if join.counts["coordinated"] else "no_coordinated_choice"
        return result, previous
    details = _distances(pools, choice, gap)
    if not details["passes"]:
        raise ValueError("Clearance decision conflicts on direct check")
    # J numbers depend on the product being ranked. Only physical IDs are comparable across gaps.
    values = choice.record()
    del values["id"]
    result.update(status="candidate", selection=dict(values, feeds=list(choice.feeds)),
                  reservation_check=details, hourly_check=_meters(join, choice))
    return result, choice


def evaluate(brief, join, decision):
    """Never filter a prior ranked table. Its cheaper substitutes can lose clearance."""
    gaps = catalogue.clearance_checks(brief)
    study = dict(schema="bsa.cross-service-clearance/1", source=brief["coordination"]["source"],
                 requested_m=brief["coordination"]["clearance_checks_m"], design_m=brief["clearance_m"],
                 tolerance_m=spatial.TOL, criterion=brief["policy"]["criterion"],
                 capital_budget=brief["policy"]["capital_budget"], design_accepted=False,
                 scope="Fixed service catalogues and annual profiles. Diagnostic reservation checks only. "
                       "Each trial recomputes feasible price minima. No additional IFC or hydraulic runs.",
                 trials=[])
    if join is None:
        study["trials"] = [dict(required_m=gap, status="no_eligible_annual_design", selection=None)
                           for gap in (brief["clearance_m"], *gaps)]
        return study
    pools = join.air, join.water, join.power
    baseline, previous = _snapshot(pools, join, decision, None)
    study["trials"].append(baseline)
    config = dict(brief["coordination"])
    del config["clearance_checks_m"]
    # Keep only three scalars per distinct job and circuit. Each trial still
    # counts its own distinct keys and replays the winning hourly series.
    readings = {}
    for gap in gaps:
        settings = dict(brief, clearance_m=gap, coordination=config)
        trial = _GapTrial(pools, join.profiles, join.book, settings, readings)
        entry, previous = _snapshot(pools, trial, rank(trial), previous)
        before = study["trials"][-1]["counts"]
        if any(trial.counts[k] > before[k] for k in ("coordinated", "eligible")):
            raise ValueError("Stricter clearance increased the original product")
        study["trials"].append(entry)
        del trial
    return study
