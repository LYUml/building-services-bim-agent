"""Bounded trials after a changed load degrades an otherwise qualified floor."""

from copy import deepcopy
from . import banks, gravity_branch, bank_season, bank_revision, bank_exhaust, bank_space


def predicted(model, plan, result, b):
    """Compare all planned services before committing to a native issue."""
    state = dict(
        banks=plan["banks"],
        annual=result,
        openings=len(bank_space.openings(plan)),
    )
    if "separate_exhaust" in plan:
        state["separate_exhaust"] = plan["separate_exhaust"]
        bank_exhaust.reconcile(state)
    if "condensate" in plan:
        state["condensate"] = deepcopy(plan["condensate"])
        for unit, branch in state["condensate"]["lines"].items():
            branch.update(pipe="C" + unit, receiver="T" + unit)
        gravity_branch.compare_annual(state, b)
    if "heat_rejection" in plan:
        state["heat_rejection"] = plan["heat_rejection"]
    return bank_revision.details(model, state)


def initial_plan(model, b, hashes, basis):
    """Retry a failed common reset from identified prior branches, without raising fan limits."""
    from bsa.roomair import thermal_loads
    from . import bank_zoning

    try:
        return banks.plan(model, b, hashes)
    except banks.NoServiceRoute as failure:
        if not basis or "electric_trim" not in b["shared_air"]:
            raise
        previous = basis["previous"]
        rooms = {}
        for room in model["zones"]:
            guid = model["ifc_rooms"][room["id"]]["guid"]
            if not guid or guid in rooms:
                raise ValueError("Missing or duplicate prior room identity")
            duty = thermal_loads.duty(room, b, central_outdoor=True)
            rooms[guid] = dict(
                key=room["key"],
                requirements=bank_revision.requirements(
                    duty, duty["program"]["outdoor_lps"]
                ),
            )
        zoning = bank_zoning.assignment(previous, dict(rooms=rooms))
        if not zoning:
            raise
        try:
            plan = restore(model, b, hashes, previous, zoning=zoning)
        except ValueError as err:
            raise banks.NoServiceRoute(
                f"{failure}. Prior groups with branch heat also failed / {err}"
            ) from err
        plan["route_recovery"] = dict(
            rejected=str(failure),
            zoning=zoning,
            previous_issue_sha256=basis["previous_issue_sha256"],
        )
        return plan


def restore(model, b, hashes, baseline, *, zoning=None, increase=None):
    """Use the prior supply as a lower bound. Size all equipment and branches again."""
    old = baseline["rooms"]
    keys = {model["ifc_rooms"][r["id"]]["guid"]: r["key"] for r in model["zones"]}
    if keys.keys() != old.keys():
        raise ValueError("Different space identities in prior shared layout")
    flows = {keys[g]: r["supply_lps"] for g, r in old.items()}
    for k, target in (increase or {}).items():
        flows[k] = max(flows[k], target)
    settings = {keys[g]: r["control"] for g, r in old.items()}
    heaters = {k for k, v in settings.items() if v["trim"] is not None}
    if zoning:
        heaters.update(zoning["assist"])
    if heaters and "electric_trim" not in b["shared_air"]:
        raise ValueError("Previous local heat no longer permitted")
    plan = banks.plan(
        model, b, hashes, heaters=heaters, flow_floors=flows, zoning=zoning
    )
    for unit in plan["banks"]:
        served = unit["rooms"]
        modes = {(settings[k]["reset"], settings[k]["winter_limit"]) for k in served}
        if len(modes) != 1:
            raise ValueError("Reconfigured bank combines differing prior sequences")
        ((reset, upper),) = modes
        unit["reset"] = reset
        if upper is not None:
            unit["winter_limit"] = upper
        unit["trim_target"] = {k: settings[k]["trim"] for k in served if k in heaters}
        if zoning:
            for k in zoning["assist"]:
                if k in served:
                    unit["trim_target"][k] = 0.7
        seasonal = {
            k: deepcopy(settings[k]["seasonal"])
            for k in served
            if settings[k]["seasonal"]
        }
        if seasonal:
            unit["seasonal_trim"] = seasonal
        bank_season.validate(unit)
    return plan


def winter_loads(folder, s, prior, state, affected):
    """Use occupied hourly temperatures, humidity and both air speeds to locate warm branches."""
    if s["summer_clo"] >= s["winter_clo"]:
        return {}
    result = {}
    included = {}
    for row in affected:
        guid = row["guid"]
        zone = state["rooms"][guid]
        if (
            set(row["worse"]).intersection(("comfort", "sensitivity"))
            and zone["control"]["reset"] == "warmest"
            and prior["rooms"][guid]["requirements"] == zone["requirements"]
        ):
            included[zone["key"]] = zone
    for key, raw in bank_season.profiles(folder, s, included):
        periods = bank_season.discomfort(*raw, key, s)
        if bank_season.reversal(periods):
            result[key] = periods
    return result


def variants(plan, warm):
    """Search fractions of the existing band. Thermostat limits stay fixed."""
    if not warm:
        return
    for name, shift, trim in (
        ("limit", 0.05, 0),
        ("lower", 0.10, 0),
        ("joint", 0.05, 0.10),
    ):
        option = deepcopy(plan)
        changed = False
        trimmed = False
        for unit in option["banks"]:
            if not set(unit["rooms"]).intersection(warm):
                continue
            default = 1.0 if 1 in unit.get("trim_target", {}).values() else 0.90
            limit = round(unit.get("winter_limit", default) - shift, 6)
            if limit <= 0:
                continue
            unit["winter_limit"] = limit
            changed = True
            if trim:
                for target in unit.get("seasonal_trim", {}).values():
                    if target["winter"] > 0:
                        target["winter"] = max(0, round(target["winter"] - trim, 6))
                        trimmed = True
            bank_season.validate(unit)
        if changed and (not trim or trimmed):
            yield name, option


def disrupted(model, basis, plan, result, b):
    """Detect an adverse physical change before retrying the same layout with new controls."""
    before = basis["previous"]
    after = predicted(model, plan, result, b)
    change = bank_revision.compare(basis["previous_issue_sha256"], before, after)
    moved = any("unit" in v["changed"] for v in change["effects"].values())
    return moved and any(
        set(item["worse"]).intersection({"available_m", "reach_fraction", "nc_bound"})
        for item in change["review"]
    )


def evaluate(
    model,
    b,
    hashes,
    folder,
    basis,
    preferred,
    candidates,
    accepted,
    test,
    attempts,
    *,
    prior_trials=None,
    refine=True,
):
    before = basis["previous"]
    sha = basis["previous_issue_sha256"]
    record = prior_trials or dict(
        previous_issue_sha256=sha,
        initial=preferred,
        trials={},
        policy="shared-revision/1",
    )
    eligible = []
    qualified_plans = {}
    qualified_results = {}

    def screen(name, choice, result):
        state = predicted(model, choice, result, b)
        comparison = bank_revision.compare(sha, before, state)
        item = record["trials"][name] = dict(
            regressions=comparison["review"],
            status=result["status"],
            winter={
                u["tag"]: u["winter_limit"]
                for u in choice["banks"]
                if "winter_limit" in u
            },
            trim={
                k: v
                for u in choice["banks"]
                for k, v in u.get("seasonal_trim", {}).items()
            },
        )
        if not item["regressions"] and result["status"] == "pass":
            eligible.append(name)
            qualified_plans[name] = choice
            qualified_results[name] = result
        return state

    initial = {}
    for name in sorted(candidates):
        initial[name] = screen(name, candidates[name], accepted[name])
    seeded = candidates[preferred].get("route_recovery")
    if seeded:
        record["recovered_peak"] = True
        record["infeasible"] = seeded["rejected"]
        record["zoning"] = deepcopy(seeded["zoning"])
    if not eligible and not prior_trials and not seeded:
        try:
            seed = restore(model, b, hashes, before)
        except ValueError as err:
            record["infeasible"] = str(err)
        else:
            restored = test(
                "retain",
                "Recalculate using prior branch floors and control settings",
                initial=seed,
                reset="prior",
            )
            state = screen("retain", seed, restored)
            if not eligible and restored["status"] == "pass":
                warm = winter_loads(
                    folder / "retain",
                    b["simulation"],
                    before,
                    state,
                    record["trials"]["retain"]["regressions"],
                )
                record["warm"] = warm
                for name, option in variants(seed, warm):
                    result = test(
                        name,
                        "Reduce the winter common request on warm banks",
                        initial=option,
                        reset="seasonal",
                    )
                    screen(name, option, result)
    if not eligible and not prior_trials and "electric_trim" in b.get("shared_air", {}):
        from . import bank_zoning

        zoning = (
            record["zoning"]
            if seeded
            else bank_zoning.assignment(before, initial[preferred])
        )
        if zoning:
            record["zoning"] = zoning
            try:
                option = (
                    candidates[preferred]
                    if seeded
                    else restore(model, b, hashes, before, zoning=zoning)
                )
            except ValueError as exc:
                zoning["infeasible"] = str(exc)
            else:
                reason = "Rebuild prior service groups and check branch heat at both winter peaks"
                if seeded:
                    result = accepted[preferred]
                else:
                    result = test("zones", reason, initial=option, reset="prior")
                    screen("zones", option, result)
                if not eligible:
                    for name, variant, proof in bank_zoning.seasonal(
                        option,
                        result,
                        folder / (preferred if seeded else "zones"),
                        b["simulation"],
                        zoning["assist"],
                    ):
                        zoning["reversals"] = proof
                        checked = test(
                            name,
                            "Reset new heaters within the existing thermostat band",
                            initial=variant,
                            reset="seasonal",
                        )
                        state = screen(name, variant, checked)
                        if (
                            name == "season"
                            and not eligible
                            and checked["status"] == "pass"
                        ):
                            adjusted = bank_zoning.targeted(
                                variant,
                                state,
                                record["trials"][name]["regressions"],
                                proof,
                            )
                            if adjusted:
                                revised = test(
                                    "targeted",
                                    "Raise only the remaining cold branch requests in summer",
                                    initial=adjusted,
                                    reset="seasonal",
                                )
                                screen("targeted", adjusted, revised)
                        if eligible:
                            break
                if refine and eligible and "reversals" in zoning:
                    from . import bank_energy

                    changed = {
                        r["key"]
                        for guid, r in initial[preferred]["rooms"].items()
                        if before["rooms"][guid]["requirements"] != r["requirements"]
                    }
                    record["refinement"] = bank_energy.refine(
                        model,
                        b,
                        hashes,
                        before,
                        changed,
                        zoning,
                        qualified_plans,
                        qualified_results,
                        test,
                        screen,
                        eligible,
                        attempts,
                    )
    selected = min(
        eligible,
        key=lambda n: (attempts[n]["electric_kwh"], attempts[n]["installed_w"], n),
        default=None,
    )
    record["eligible"] = eligible
    record["selected"] = selected
    return selected, record


def fixed_controls(unit, numbers):
    """List year-round requests from the same settings used by the EMS."""
    from .bank_control import upper_fraction

    name = "AH" + unit["tag"]
    if "winter_limit" not in unit:
        mode = {
            "centre": "Weighted room midpoint requests",
            "warmest": f"Upper request    All year {upper_fraction(unit):.1%}",
        }[unit.get("reset", "centre")]
        yield f"{name}    {mode}"
    for key, value in sorted(unit.get("trim_target", {}).items()):
        if key not in unit.get("seasonal_trim", {}):
            yield f"Room {numbers[key]}    Heat trim    All year {value:.1%}"


def report(recovery, record, live, page, text, row, checks, numbers):
    title = "Protection of unchanged rooms"
    page(
        title,
        "The comparison uses the preceding native issue and the same IFC floor, schedule, weather and comfort tests.",
    )
    checks.append(title)
    cols = [40, 135, 211, 308, 399, 486, 588, 680]
    rows = list(recovery["trials"].items())
    for i, (name, t) in enumerate(rows):
        if i % 10 == 0:
            if i:
                page(
                    title,
                    "Continued simulation results for the changed room programme.",
                )
            row(
                128,
                cols,
                [
                    "Trial",
                    "Result",
                    "Air m3/h",
                    "Max h",
                    "Base",
                    "Check",
                    "Worse rooms",
                    "HVAC kWh",
                ],
                True,
            )
        data = record["attempts"][name]
        state = (
            "Selected"
            if name == record["selected"]
            else "Basis"
            if name == record.get("prestart_study", {}).get("parent")
            else "Eligible"
            if name in recovery["eligible"]
            else "Hold"
        )
        row(
            150 + 19 * (i % 10),
            cols,
            [
                name,
                state,
                "%.0f" % data["flow_m3h"],
                "%.2f" % data["worst_h"],
                "%.2f%%" % (100 * data["nominal"]),
                "%.2f%%" % (100 * data["sensitivity_fraction"]),
                str(len(t["regressions"])),
                "%.2f" % data["electric_kwh"],
            ],
        )
    text(
        36,
        348,
        "Base and Check give the minimum occupied comfort fractions. Max h is the greatest occupied temperature shortfall duration.",
        9,
    )
    text(
        36,
        367,
        "Minimum reduces winter branch heat. Fraction tests extra supply to reduce excess outside air. Both retain all room checks."
        if "refinement" in recovery
        else "Zones restores prior groups with branch heat. Seasonal trials adjust the new heaters. Targeted raises only residual cold requests."
        if "zoning" in recovery
        else "Retain preserves prior minimum flows. Limit and lower reduce the winter request. Joint also adjusts local heat within that band.",
        9,
    )
    text(
        36,
        394,
        "Selected controls    /    Percentages refer to the room thermostat band",
        12,
        True,
    )
    selected = []
    for unit in live["banks"]:
        if "control_register" in recovery:
            selected.extend(fixed_controls(unit, numbers))
        if "winter_limit" in unit:
            from .bank_control import upper_fraction

            summer = upper_fraction(unit)
            selected.append(
                f"AH{unit['tag']}    Upper request    Oct-Apr {unit['winter_limit']:.1%}    May-Sep {summer:.1%}"
            )
    for key, temps in sorted(live.get("seasonal_c", {}).items()):
        selected.append(
            "Room %s    Heat trim    Oct-Apr %.2f C    May-Sep %.2f C"
            % (numbers[key], *temps)
        )
    for i, setting in enumerate(selected):
        if i == 7 or i > 7 and (i - 7) % 20 == 0:
            page(
                "Selected controls",
                "Continued control register. Confirm that each controller supports the specified resolution."
                if "control_register" in recovery
                else "Continued seasonal register. Confirm that each controller supports the specified resolution.",
            )
        text(36, 417 + i * 18 if i < 7 else 138 + (i - 7) % 20 * 18, setting, 10)
        checks.append(setting)
