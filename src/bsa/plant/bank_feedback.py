"""Bounded revisions to the source design before authoring a shared-air system."""

import runpy

from bsa import workspace
from bsa.roomair import energy
from . import banks, bank_annual
from .issue import save, digest


def prepare(b, weather):
    if "simulation" not in b or weather is None or not workspace.allowed(weather):
        raise ValueError("Provide the shared air simulation brief and its project EPW")
    bank_annual.validate(b)
    energy.weather(weather, b)
    return runpy.run_path(str(workspace.ROOT / "scripts/setup_energy.py"))["restore"](
        room_air=True
    )[0]


def describe(p):
    return {
        k: dict(
            bank=unit["tag"],
            unit=unit["unit"],
            flow_lps=r["flow_lps"],
            count=r["count"],
            type=r["terminal"]["model"],
            supply=r["supply"],
            extract=r["extract"],
            trim_target=unit.get("trim_target", {}).get(k),
            reset=unit.get("reset", "centre"),
        )
        for unit in p["banks"]
        for k, r in unit["rooms"].items()
    }


def changes(p, q):
    old, new = describe(p), describe(q)
    if old.keys() != new.keys():
        raise ValueError("Revisions must preserve occupied scope")
    return {
        k: {n: [old[k][n], v] for n, v in row.items() if old[k][n] != v}
        for k, row in new.items()
        if old[k] != row
    }


def decision(plan, result):
    return dict(
        status=result["status"],
        failed=result["failed"],
        sensitivity=result["sensitivity_review"],
        worst_h=result["worst_unmet_h"],
        nominal=result["min_comfort"],
        sensitivity_fraction=result["min_sensitivity"],
        electric_kwh=result["hvac_kwh"],
        flow_m3h=plan["metrics"][0],
        local_kwh=sum(v["local_kwh"] for v in result["systems"].values()),
        installed_w=sum(v["trim_w"] for v in result["zones"].values()),
    )


def cold_rooms(result):
    cold = set()
    for k, r in result["zones"].items():
        if "heating" in r["issues"]:
            cold.add(k)
        for mode in ("comfort", "sensitivity"):
            pc = r[mode]
            if (
                pc["status"] == "fail"
                and pc["pmv_p05_p50_p95"]
                and pc["pmv_p05_p50_p95"][1] < 0
            ):
                cold.add(k)
    return cold


def flow_trial(p, result, step):
    # Test a larger branch in the governing season. It can require new
    # outlets, a different unit or a reroute. Never bypass the peak checks.
    rooms = describe(p)
    return {
        k: rooms[k]["flow_lps"] + step
        for k, r in result["zones"].items()
        if "heating" in r["issues"] or "cooling" in r["issues"]
    }


def compare(m, b, hashes, base, folder, weather=None, exe=None, *, review=None):
    attempts = {}
    candidates = {}
    if review is None:
        folder.mkdir(parents=True, exist_ok=False)

    def test(name, why, *, initial=None, reset="warmest", targets=None, floors=None):
        target = dict(targets or {})
        record = attempts[name] = dict(
            reason=why, reset=reset, trim_target=target, flow_floors=floors or {}
        )
        try:
            choice = (
                initial
                if initial is not None
                else banks.plan(m, b, hashes, heaters=set(target), flow_floors=floors)
            )
        except ValueError as exc:
            record.update(status="infeasible", cause=str(exc))
            return None
        if initial is None:
            for unit in choice["banks"]:
                unit["reset"] = reset
                unit["trim_target"] = {
                    k: target[k] for k in unit["rooms"] if k in target
                }
        path = folder / (name + ".json")
        if review is None:
            save(path, choice)
            result = bank_annual.run(
                folder / name, m["zones"], choice["banks"], b, weather, exe
            )
        else:
            result = review(path, choice)
        record.update(
            decision(choice, result),
            proposal=digest(path),
            changes=changes(base, choice),
        )
        if result["status"] == "pass":
            candidates[name] = choice
        return result

    start = test(
        "original",
        "Peak sizing with a common temperature reset",
        initial=base,
        reset="centre",
    )
    if not candidates:
        revised = test("reset", "Limit the common discharge by the warmest room")
        steps = flow_trial(base, start, b["shared_air"]["step_lps"])
        if steps:
            trial = test(
                "flow",
                "Increase critical branches by one flow step and reselect the system",
                floors=steps,
                reset="centre",
            )
            if (
                trial is None
                and any("heating" in start["zones"][k]["issues"] for k in steps)
                and any("cooling" in start["zones"][k]["issues"] for k in steps)
            ):
                test(
                    "heat-flow",
                    "Retry heating branches without the infeasible cooling change",
                    floors={
                        k: v
                        for k, v in steps.items()
                        if "heating" in start["zones"][k]["issues"]
                    },
                    reset="centre",
                )
        targets = sorted(cold_rooms(revised)) if revised else []
        if not candidates and targets and "electric_trim" in b["shared_air"]:
            for name, fraction in (("trim", 0.15), ("modulate", 0.7)):
                settings = dict.fromkeys(targets, fraction)
                result = test(
                    name, "Local correction only in cold rooms", targets=settings
                )
                if result is None or candidates:
                    break
            if result and not candidates:
                still_cold = cold_rooms(result)
                if still_cold:
                    settings.update(dict.fromkeys(sorted(still_cold), 1.0))
                    test(
                        "selective",
                        "Raise only residual cold requests to the cooling setpoint",
                        targets=settings,
                    )
    selected = min(
        candidates,
        key=lambda key: (
            attempts[key]["electric_kwh"],
            attempts[key]["installed_w"],
            key,
        ),
        default=None,
    )
    status = "selected" if selected else "hold"
    record = dict(
        status=status,
        selected=selected,
        attempts=attempts,
        rule="Both air speeds and every occupied room within limits. No capacity, saturation or engine hold. Prefer the lower estimated HVAC electricity among qualifying trials.",
        stop="Bounded control, airflow and permitted local heat revisions. Keep original if no trial qualifies.",
        rollback="original.json",
        epw_sha256=b["simulation"]["epw_sha256"],
    )
    if review is None:
        save(folder / "comparison.json", record)
    return candidates.get(selected), record


def hold(folder):
    return dict(
        status="hold",
        comparison=str(folder / "comparison.json"),
        construction_approved=False,
        reason="No reviewed common-air option met the brief. Original retained. No native issue.",
    )


def replay(path, rooms, plan, live, b, weather, exe, record):
    after = bank_annual.run(path, rooms, live["banks"], b, weather, exe)
    return check_replay(after, plan, record)


def check_replay(after, plan, record):
    before = record["attempts"][record["selected"]]
    now = decision(plan, after)
    if now["status"] != "pass" or any(
        abs(now[k] - before[k]) > tol
        for k, tol in [
            ("electric_kwh", 0.1),
            ("worst_h", 0.01),
            ("nominal", 0.0001),
            ("sensitivity_fraction", 0.0001),
            ("local_kwh", 0.1),
        ]
    ):
        raise ValueError("Annual result changed after native reopening")
    return after
