"""Bounded revisions to the source design before authoring a shared-air system."""

import json
import runpy

from bsa import workspace
from bsa.roomair import energy
from . import banks, bank_annual, bank_season
from bsa.issue_files import save, digest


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
            **(
                {"seasonal_trim": unit["seasonal_trim"][k]}
                if k in unit.get("seasonal_trim", {})
                else {}
            ),
            reset=unit.get("reset", "centre"),
            **(dict(prestart=unit["prestart"]) if "prestart" in unit else {}),
            **(
                dict(coil_contact=unit["coil_contact"])
                if "coil_contact" in unit
                else {}
            ),
        )
        for unit in p["banks"]
        for k, r in unit["rooms"].items()
    }


def changes(p, q):
    old, new = describe(p), describe(q)
    if old.keys() != new.keys():
        raise ValueError("Revisions must preserve occupied scope")
    return {
        k: {
            n: [old[k].get(n), row.get(n)]
            for n in sorted(set(old[k]) | set(row))
            if old[k].get(n) != row.get(n)
        }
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


def check_trial(path, choice, expected):
    if digest(path) != expected or json.loads(path.read_bytes()) != json.loads(
        json.dumps(choice, allow_nan=False)
    ):
        raise ValueError("Trial inputs changed during the search at " + path.stem)


def compare(
    m,
    b,
    hashes,
    base,
    folder,
    weather=None,
    exe=None,
    *,
    review=None,
    legacy=False,
    basis=None,
    protect_routes=True,
    refine=True,
    review_margins=True,
    bounded_margins=True,
    review_contact=True,
    review_register=True,
    review_prestart=True,
    review_intake=True,
):
    attempts = {}
    candidates = {}
    accepted = {}
    snapshots = {}
    startup = {}
    contact = {}
    if legacy and review is None:
        raise ValueError("Historic search replay only")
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
        elif basis and refine:
            record["trim_target"] = {
                k: v
                for unit in choice["banks"]
                for k, v in unit.get("trim_target", {}).items()
            }
        if startup:
            from copy import deepcopy
            from . import bank_startup

            choice = deepcopy(choice)
            for unit in choice["banks"]:
                unit["startup"] = bank_startup.POLICY
            record["startup"] = bank_startup.POLICY
        if contact:
            from . import bank_contact

            choice = bank_contact.activate(choice)
            record["coil_contact"] = bank_contact.POLICY
        path = folder / (name + ".json")
        if review is None:
            save(path, choice)
            snapshots[path] = (choice, digest(path))
            result = bank_annual.run(
                folder / name, m["zones"], choice["banks"], b, weather, exe
            )
            check_trial(path, *snapshots[path])
        else:
            result = review(path, choice)
        record.update(
            decision(choice, result),
            proposal=digest(path),
            changes=changes(base, choice),
        )
        if result["status"] == "pass":
            candidates[name] = choice
            accepted[name] = result
        return result

    regrouped = "route_recovery" in base
    if regrouped and not (basis and protect_routes):
        raise ValueError("Branch recovery requires a verified prior issue")
    start = test(
        "original",
        "Prior groups with branch heat after the common reset failed peak sizing"
        if regrouped
        else "Peak sizing with a common temperature reset",
        initial=base,
        reset="prior" if regrouped else "centre",
    )
    first = "original"
    first_result = start
    if "heat_rejection" in b["shared_air"]:
        from . import bank_startup

        startup = bank_startup.trigger(b, start)
        if startup:
            attempts["original"]["overload"] = startup
            first = "startup"
            first_result = test(
                "startup",
                "Limit preconditioning to the installed coils and recompute delivered air",
                initial=base,
                reset="prior" if regrouped else "centre",
            )
    if review_contact and not legacy:
        from . import bank_contact

        contact = bank_contact.trigger(b, first_result)
        if contact:
            attempts[first]["wet_hold_h"] = contact
            first = "contact"
            first_result = test(
                first,
                "Test full coil contact where bypass mixing would fall below dew point",
                initial=base,
                reset="prior" if regrouped else "centre",
            )
    recovery = None
    protected = None
    if basis and protect_routes:
        from . import bank_response

        if regrouped or bank_response.disrupted(m, basis, base, start, b):
            # Correct a change of equipment boundary before spending annual
            # trials on a layout with a known physical regression.
            protected, recovery = bank_response.evaluate(
                m,
                b,
                hashes,
                folder,
                basis,
                first,
                {first: base},
                {first: first_result},
                test,
                attempts,
                refine=refine,
            )
            recovery["route_first"] = True
            if protected is None:
                # Preserve the attempts for review. A pass on the annual limits
                # alone must not block the ordinary search or enter its ranking.
                candidates.clear()
                accepted.clear()
    if not candidates and protected is None and not regrouped:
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
    if not legacy and candidates and protected is None:
        previous = min(
            candidates,
            key=lambda k: (attempts[k]["electric_kwh"], attempts[k]["installed_w"], k),
        )
        qualified = candidates[previous]
        update = bank_season.propose(
            qualified, accepted[previous], folder / previous, b["simulation"]
        )
        if update:
            variant, profile = update
            old = attempts[previous]
            result = test(
                "seasonal",
                "Check seasonal heat requests after opposite comfort failures",
                initial=variant,
                targets=old["trim_target"],
                reset=old["reset"],
                floors=old["flow_floors"],
            )
            effect = bank_season.compare(accepted[previous], result, variant["banks"])
            attempts["seasonal"].update(
                parent=previous, seasonal_evidence=profile, effect=effect
            )
            if effect["holds"]:
                candidates.pop("seasonal", None)
    selected = min(
        candidates,
        key=lambda key: (
            attempts[key]["electric_kwh"],
            attempts[key]["installed_w"],
            key,
        ),
        default=None,
    )
    response = {}
    if protected:
        selected = protected
    elif basis and (selected is not None or (protect_routes and recovery is None)):
        from . import bank_response

        selected, recovery = bank_response.evaluate(
            m,
            b,
            hashes,
            folder,
            basis,
            selected or "original",
            candidates or {"original": base},
            accepted or {"original": start},
            test,
            attempts,
            prior_trials=recovery,
            refine=refine,
        )
    if recovery:
        if protect_routes:
            recovery["policy"] = "shared-revision/3" if refine else "shared-revision/2"
        if review_register and not legacy and selected:
            recovery["control_register"] = "discharge-and-trim/1"
        response["revision_trials"] = recovery
    if selected and review_margins and "filter_loading" in b["shared_air"]:
        from . import bank_relief

        selected, response["pressure_study"] = bank_relief.compare(
            m,
            b,
            selected,
            candidates,
            accepted,
            attempts,
            test,
            basis,
            bounded=bounded_margins,
        )
    if selected and startup and review_prestart and not legacy:
        from . import bank_prestart

        selected, study = bank_prestart.compare(
            m, b, selected, candidates, accepted, attempts, test, basis, folder
        )
        if study:
            response["prestart_study"] = study
    if selected and review_intake and not legacy:
        from . import bank_intake

        selected, study = bank_intake.compare(
            m, b, selected, candidates, accepted, attempts, test, folder
        )
        if study:
            response["intake_study"] = study
    status = "selected" if selected else "hold"
    record = dict(
        **response,
        **(dict(wet_hold_h=contact) if contact else {}),
        **({} if legacy else dict(search_policy=bank_season.POLICY)),
        status=status,
        selected=selected,
        attempts=attempts,
        rule="Both air speeds and every occupied room within limits. No capacity, saturation or engine hold. Prefer the lower estimated HVAC electricity among qualifying trials.",
        stop="Bounded control, airflow and permitted local heat revisions. Keep original if no trial qualifies.",
        rollback="original.json",
        epw_sha256=b["simulation"]["epw_sha256"],
    )
    if recovery:
        record["rule"] = (
            "Meet both comfort checks and the service limits. Reject deterioration in unchanged rooms before comparing simulated HVAC electricity."
        )
        record["stop"] = (
            "Check prior airflow floors, then up to three control alternatives on banks with winter discomfort. Hold if none qualifies."
        )
        record["rollback"] = dict(previous_issue_sha256=basis["previous_issue_sha256"])
        if "zoning" in recovery:
            record["stop"] += (
                " Before holding, allow one regrouping with branch heat and up to four seasonal settings."
            )
        if "refinement" in recovery:
            record["stop"] += (
                " Compare up to two further trials for local heat and mixed-air electricity."
            )
    if "pressure_study" in response:
        record["stop"] += (
            " Test one fixed-duty bore alternative for a small loaded margin."
            " Keep the qualified parent on any room, clearance, service, peak or energy hold."
        )
    if "prestart_study" in response:
        record["stop"] += (
            " Test one first-hour bypass control on a coincident cooling and trim peak."
            " Retain the parent unless the peak falls by at least 1% and 0.1 kW"
            " without more annual electricity or worse occupied service."
        )
    if "intake_study" in response:
        record["stop"] += (
            " Check one equal-duty make-up relocation. Preserve the parent on a"
            " worse source alignment, receiver hold or changed service."
        )
    if review is None:
        for path, pair in snapshots.items():
            check_trial(path, *pair)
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
    check_replay(after, plan, record)
    selected = path.parent / "study" / record["selected"] / "balance.json"
    check_rooms(json.loads(selected.read_text(encoding="utf8")), after)
    return after


def check_rooms(selected, actual):
    """A lost hour in a non-controlling zone can leave every minimum unchanged."""
    from . import bank_contact, bank_prestart

    bank_contact.check(selected, actual)
    bank_prestart.check(selected, actual)
    old, new = selected["zones"], actual["zones"]
    if old.keys() != new.keys():
        raise ValueError("Room scope changed after native reopening")
    if abs(selected["hvac_peak_hour_kw"] - actual["hvac_peak_hour_kw"]) > 0.001:
        raise ValueError("Peak demand changed after native reopening")
    for key, r in old.items():
        t = new[key]
        if (
            any(r[name] != t[name] for name in ("unit", "people", "trim_w"))
            or any(
                r[name]["inside_hours"] != t[name]["inside_hours"]
                for name in ("comfort", "sensitivity")
            )
            or any(
                abs(r[name] - t[name]) > tol
                for name, tol in [
                    ("outdoor_lps", 0.001),
                    ("supply_lps", 0.001),
                    ("min_on_lps", 0.001),
                    ("trim_kwh", 0.01),
                    ("heat_unmet_h", 1e-6),
                    ("cool_unmet_h", 1e-6),
                ]
            )
        ):
            raise ValueError("Room " + key + " changed after native reopening")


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
