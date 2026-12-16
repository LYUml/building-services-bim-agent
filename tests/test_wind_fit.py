"""Physical alternatives, full assignment exclusions and report transfer."""

from copy import deepcopy
import math
from pathlib import Path

import numpy as np
import pytest
import shapely as sh
from shapely.affinity import rotate

from bsa.split_system import (
    joint,
    transit,
    wind_design,
    wind_fit as fit,
    wind_fit_report as report,
)

TOL = 0.02
BRIEF = dict(split=dict(setout_tolerance_m=TOL, window_dba=55))
PLAN = dict(balanced_ventilation={})


def bay(key, x, hours, y=0, level=39):
    area = sh.box(x - 0.08, y - 0.12, x + 0.08, y + 0.12)
    return dict(
        ok=True,
        score=81,
        energy=10 ** (np.array([level, 38.0]) / 10),
        choice=dict(key=key, mount=x),
        row=dict(key=key),
        z_band=(2.1, 2.8),
        component_hours=hours,
        wind=dict(estimate=hours),
        footprint=area,
        reservations=dict(services=area),
    )


def candidate(angle=0, depth=4.8):
    a = math.radians(angle)
    slot = dict(
        anchor=[0.0, 0.0],
        along=[math.cos(a), math.sin(a)],
        setback_m=1.5,
        depths=[[2.0, 1.0, 5.0]],
    )
    outside = rotate(sh.box(-0.9, -2.45, 0.9, -0.75), angle, origin=(0, 0))
    areas = transit.reservations(slot, dict(reservation=outside), depth, 2.0, 1.0, TOL)
    c = bay("Z008", 0, 2)
    c.update(
        reservations=areas,
        route=dict(slot=slot),
        footprint=sh.union_all(list(areas.values())),
    )
    c["row"].update(
        services=dict(refrigerant=dict(liquid_m=depth + 1.0, gas_m=depth + 1.0))
    )
    c["choice"].update(indoor="FDXM50F9", depth_m=depth, span_m=2.0)
    return c


def obstruction(x, y, angle=0):
    b = bay("Z004", x, 6, y=y)
    p = rotate(b["footprint"], angle, origin=(0, 0))
    return dict(b, footprint=p, reservations=dict(services=p))


@pytest.mark.parametrize("angle", [0, 37, 90, 179, -15])
@pytest.mark.parametrize("lateral", [0.0, 1.0])
def test_shorter_corridor_against_brute_force(angle, lateral):
    trial = candidate(angle)
    other = obstruction(lateral, 4.25, angle)
    assert joint.overlap(trial, other)
    found, stop = fit.positions(trial, [other], TOL)
    assert len(found) == fit.MAX_DEPTHS and stop is None
    exact = [
        i / 200
        for i in range(959, 403, -1)
        if not joint.overlap(candidate(angle, i / 200), other)
    ]
    assert (found[0], found[-1]) == (exact[0], exact[-1])
    assert found[0] == pytest.approx(3.605)
    tangent = candidate(angle, 3.61)
    assert joint.overlap(tangent, other)
    assert list(joint.conflicts([[tangent], [other]])) == [(0, 1)]
    assert fit.conflict(tangent, other)["contacts"][0]["area_m2"] == 0
    assert set(found) <= set(exact)


def test_height_bands_minimum_lines_and_fixed_outdoor_reservations():
    t = candidate()
    for x, y, why in [
        (0, 1.7, "Service corridor"),
        (1.0, 2.34, "Indoor access"),
        (0, -1.3, "Outdoor reservation"),
    ]:
        b = obstruction(x, y)
        if why == "Indoor access":
            t["route"]["slot"]["depths"] = [[2, 1.0, 2.75], [2, 4.81, 5.0]]
        assert fit.positions(t, [b], TOL) == ([], why)
    t = candidate(depth=2.02)
    assert fit.positions(t, [obstruction(0, 2)], TOL) == ([], "Line or bay limit")
    b = dict(obstruction(0, 2), z_band=(3, 3.7))
    assert not joint.overlap(t, b)
    assert fit.clear([[b], [bay("Z008", 8, 6), t]], {}, BRIEF, lambda a, b: None) == []


def printed(data):
    body = []
    report.pages(
        dict(coordination=data),
        lambda t, s: body.append(t),
        lambda y, c, v, *a: body.append(" ".join(v)),
        lambda x, y, v, *a: body.append(v),
        0,
        1,
    )
    return " ".join(" ".join(body).split())


def test_rebuild_a_blocked_span_before_the_second_floor_search():
    block = obstruction(0, 4.25)
    trial = candidate()
    old = bay("Z008", 12, 36)
    built = []

    def build(choice):
        built.append(choice)
        return candidate(depth=choice["depth_m"])

    def accept(before, after):
        assert before is old
        assert not joint.overlap(after, block)
        return "outlet" if len(built) == 1 else None

    cases = [[block], [old, trial]]
    chosen, summary = fit.coordinate(
        None, BRIEF, {}, cases, {"Z008": build}, wind_design.select, accept
    )
    data = summary["coordination"]
    assert summary["status"] == "moved" and len(built) == 2
    assert chosen[0] is block
    assert chosen[1]["choice"] == built[1] and chosen[1]["component_hours"] == 2
    assert data["blocked"][0]["rejected"] == {"outlet": 1}
    assert report.counts(data) == dict(
        blocked_options=1,
        depth_trials=2,
        recovered_options=1,
        rejected_layouts=0,
        retry_limit=False,
    )
    assert data["blocked"][0]["blocked_by"][0]["height_m"] == [2.1, 2.8]
    body = printed(data)
    report.verify(body, summary)
    with pytest.raises(ValueError):
        report.verify(body.replace("Recovered", "Kept"), summary)


def test_clearance_does_not_exempt_a_new_position_from_rechecking_air_and_services():
    block = obstruction(0.7, 4.8)
    trial = candidate()
    old = bay("Z008", 12, 36)

    def build(choice):
        if choice["depth_m"] > 3:
            raise ValueError("Invalid penetration")
        return candidate(depth=choice["depth_m"])

    chosen, summary = fit.coordinate(
        None,
        BRIEF,
        {},
        [[block], [old, trial]],
        {"Z008": build},
        wind_design.select,
        lambda a, b: "low_duty",
    )
    assert chosen[1] is old
    (step,) = summary["coordination"]["blocked"]
    assert step["accepted"] is None and set(step["rejected"]) == {
        "Invalid penetration",
        "low_duty",
    }
    assert sum(step["rejected"].values()) == step["tests"] == fit.MAX_DEPTHS


def test_retry_excludes_only_the_combination_that_failed_outdoor_air(monkeypatch):
    a = bay("Z004", 0, 20)
    ap = bay("Z004", 1, 2)
    b = bay("Z008", 2, 19)
    bp = bay("Z008", 3, 3)
    visits = []

    def check(m, c, p, v):
        visits.append([q["choice"]["mount"] for q in v])
        if v[0] is ap and v[1] is bp:
            raise ValueError("Blocked intake")

    monkeypatch.setattr(fit, "ventilation", check)
    chosen, summary = fit.coordinate(
        None, BRIEF, PLAN, [[a, ap], [b, bp]], {}, wind_design.select, None
    )
    assert visits == [[1, 3], [1, 2]] and chosen[0] is ap and chosen[1] is b
    data = summary["coordination"]
    assert data["failed"] == [
        dict(
            reason="Blocked intake",
            moves=["Z004", "Z008"],
            choices=[ap["choice"], bp["choice"]],
        )
    ]
    body = printed(data)
    report.verify(body, summary)
    stale = deepcopy(summary)
    stale["coordination"]["failed"][0]["moves"].pop()
    with pytest.raises(ValueError):
        report.verify(body, stale)


@pytest.mark.parametrize("count", [1, 10])
def test_retains_the_original_and_distinguishes_the_retry_limit(count, monkeypatch):
    def veto(m, b, p, v):
        raise ValueError("Higher combined ventilation and condenser noise")

    monkeypatch.setattr(fit, "ventilation", veto)
    base = bay("Z010", 0, 46)
    group = [base] + [bay("Z010", j + 1, j) for j in range(count)]
    chosen, summary = fit.coordinate(
        None, BRIEF, PLAN, [group], {}, wind_design.select, None
    )
    assert chosen[0] is base and summary["status"] == "ventilation"
    data = summary["coordination"]
    assert data["retry_limit"] is (count >= fit.MAX_TRIES)
    assert len(data["failed"]) == min(count, fit.MAX_TRIES)
    report.verify(printed(data), summary)


@pytest.mark.parametrize("bad", [(), (1, 2), (-1,), (1,), (True,)])
def test_malformed_assignment_exclusion(bad):
    with pytest.raises(ValueError, match="rejected"):
        joint.choose([[bay("Z010", 0, 25)]], 55, minimize_wind=True, excluded=[bad])


def test_independent_reader_checks_contact_and_attempted_recovery(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_wind_fit as checker

    # A synthetic parallel circuit with a prescribed reserved strip across it.
    trial = candidate()
    route = trial["route"]["slot"]
    proposal = dict(trial["choice"], outdoor="O", setback_m=1.5, zone_key="Z008")
    cfg = dict(
        setout_tolerance_m=0.02,
        access_side_m=0.35,
        condenser_drop_m=0.4,
        back_from_inner_face_m=0.95,
        discharge_m=0.65,
    )
    b = dict(
        split=cfg,
        devices=[["FDXM50F9", "O", 0, 0, 0, 0, 0, 850]],
        products=dict(
            devices=dict(
                FDXM50F9=dict(
                    outdoor="O", size_mm=[1100, 300, 500], min_m=3.0, max_m=20.0
                )
            )
        ),
        limits=dict(free_m=2.1),
    )
    model = dict(
        zones=[dict(key="Z008", z=0.0, h=2.8)],
        mounts=dict(Z008=[dict(route, setbacks_m=[1.5])]),
    )

    def exposure(*args):
        return dict(component_hours=2)

    def verify(blocker, depth, why):
        contact = fit.conflict(trial, blocker)
        h = dict(Z004=dict(parts=blocker["reservations"], z=blocker["z_band"]))
        record = dict(
            key="Z008",
            proposal=proposal,
            component_hours=2,
            blocked_by=[contact],
            stop=why,
            tests=int(depth is not None),
            accepted=None if depth is None else dict(proposal, depth_m=depth),
        )
        checker.inspect_failure(model, b, record, h, exposure)
        record["blocked_by"][0]["contacts"][0]["area_m2"] += 1.0
        with pytest.raises(ValueError, match="Conflict extents"):
            checker.inspect_failure(model, b, record, h, exposure)

    verify(obstruction(0, 1.6), None, "Service corridor")
    verify(obstruction(0, 4.25), 3.605, "Recovered")
    with pytest.raises(ValueError, match="still blocked"):
        verify(obstruction(0, 4.25), 3.61, "Recovered")


def test_combined_noise_checks_the_travel_limit_even_after_a_nominal_pass(monkeypatch):
    from bsa.split_system import hood_allowance, outdoor_fit

    plan = dict(
        balanced_ventilation=dict(noise=dict(worst_dba=51, stress=dict(worst_dba=52)))
    )
    monkeypatch.setattr(hood_allowance, "governing", lambda n: n["stress"])
    monkeypatch.setattr(
        outdoor_fit,
        "check",
        lambda *a, **k: dict(noise=dict(worst_dba=50.0, stress=dict(worst_dba=52.2))),
    )
    with pytest.raises(ValueError, match="combined"):
        fit.ventilation(None, {}, plan, None)
