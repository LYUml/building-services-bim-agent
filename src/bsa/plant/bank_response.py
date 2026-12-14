"""Bounded trials after a changed load degrades an otherwise qualified floor."""

from copy import deepcopy
import sqlite3
from contextlib import closing

from bsa.roomair import annual
from . import banks, bank_season, bank_revision


def predicted(model, plan, result):
    return bank_revision.details(
        model,
        dict(
            banks=plan["banks"],
            annual=result,
            openings=sum(len(u["cuts"]) for u in plan["banks"]),
        ),
    )


def restore(model, b, hashes, baseline):
    """Use the prior supply as a lower bound. Size all equipment and branches again."""
    old = baseline["rooms"]
    keys = {model["ifc_rooms"][r["id"]]["guid"]: r["key"] for r in model["zones"]}
    if keys.keys() != old.keys():
        raise ValueError("Different space identities in prior shared layout")
    flows = {keys[g]: r["supply_lps"] for g, r in old.items()}
    settings = {keys[g]: r["control"] for g, r in old.items()}
    heaters = {k for k, v in settings.items() if v["trim"] is not None}
    if heaters and "electric_trim" not in b["shared_air"]:
        raise ValueError("Previous local heat no longer permitted")
    plan = banks.plan(model, b, hashes, heaters=heaters, flow_floors=flows)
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
    with closing(
        sqlite3.connect(
            (folder / "eplusout.sql").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        raw = annual.series(db)
        for row in affected:
            guid = row["guid"]
            zone = state["rooms"][guid]
            if (
                not set(row["worse"]).intersection(("comfort", "sensitivity"))
                or zone["control"]["reset"] != "warmest"
                or prior["rooms"][guid]["requirements"] != zone["requirements"]
            ):
                continue
            periods = bank_season.discomfort(*raw, zone["key"], s)
            if bank_season.reversal(periods):
                result[zone["key"]] = periods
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


def evaluate(
    model, b, hashes, folder, basis, preferred, candidates, accepted, test, attempts
):
    before = basis["previous"]
    sha = basis["previous_issue_sha256"]
    record = dict(
        previous_issue_sha256=sha,
        initial=preferred,
        trials={},
        policy="shared-revision/1",
    )
    eligible = []

    def screen(name, choice, result):
        state = predicted(model, choice, result)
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
        return state

    for name in sorted(candidates):
        screen(name, candidates[name], accepted[name])
    if not eligible:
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
    selected = min(
        eligible,
        key=lambda n: (attempts[n]["electric_kwh"], attempts[n]["installed_w"], n),
        default=None,
    )
    record["eligible"] = eligible
    record["selected"] = selected
    return selected, record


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
        "Retain preserves prior minimum flows. Limit and lower reduce the winter request. Joint also adjusts local heat within that band.",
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
        if "winter_limit" in unit:
            summer = 1 if 1 in unit.get("trim_target", {}).values() else 0.9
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
                "Continued seasonal register. Confirm that each controller supports the specified resolution.",
            )
        text(36, 417 + i * 18 if i < 7 else 138 + (i - 7) % 20 * 18, setting, 10)
        checks.append(setting)
