"""Test one fixed-duty alternative for small remaining loaded fan margins."""

from copy import deepcopy
import math

from bsa.field import spaces
from . import bank_changes, bank_prediction
from . import bank_filter, bank_graph, bank_branches, bank_space, bank_routes, pressure

NAME = "resize"


def duties(plan):
    result = {}
    for bank in plan["banks"]:
        perf = bank["performance"]
        for side, row in perf["loaded"]["sides"].items():
            result["AH" + bank["tag"] + "/" + side] = dict(
                margin_pa=row["margin_pa"],
                critical=row["critical"],
                loaded_pa=row["required_pa"],
                clean_pa=perf["sides"][side]["required_pa"],
                extra_pa=row["added_pa"],
                reserve_pa=perf["loaded"]["reserve_pa"],
            )
    return result


def search_targets(plan, air):
    """Cap only the optional second increment at each fan's fixed-route limit.

    All allowed increases can coexist hydraulically. Re-evaluate the index
    across every terminal, including those off the original critical path.
    Space, duty and annual acceptance remain separate checks.
    """
    targets = {}
    loads = bank_filter.loading(air)
    for bank in plan["banks"]:
        perf = bank["performance"]
        ducts = bank["network"]["ducts"]
        cap = max(d["mm"] for d in ducts.values() if d["role"] == "main")
        offers = bank_graph.bore_options(ducts, air, cap)
        for side, row in perf["loaded"]["sides"].items():
            if row["margin_pa"] < -1e-7:
                raise ValueError(
                    "Insufficient project fan reserve " + bank["tag"] + "/" + side
                )
            best, _, _ = pressure.surface_frontier(
                perf["sides"][side]["paths"], row["path_pa"], offers
            )[0]
            targets["AH" + bank["tag"] + "/" + side] = min(
                loads[side], max(0.0, perf["limits_pa"][side] - best)
            )
    return targets


def size(bank, air, rooms, scene, targets=None):
    """Keep runouts, headroom, equipment, axis locations and occupied duties."""
    perf = bank["performance"]
    net = bank["network"]
    paths = {}
    deficits = {}
    goals = bank_filter.loading(air)
    if targets is not None:
        goals = {s: targets["AH" + bank["tag"] + "/" + s] for s in goals}
    for side, load in goals.items():
        if load == 0:
            continue
        paths.update(perf["sides"][side]["paths"])
        limit = perf["limits_pa"][side] - load
        for tag, pa in perf["loaded"]["sides"][side]["path_pa"].items():
            if pa > limit + 1e-7:
                deficits[tag] = pa - limit
    if not deficits:
        return []
    ducts = net["ducts"]
    cap = max(d["mm"] for d in ducts.values() if d["role"] == "main")
    changes = bank_graph.larger_bores(ducts, air, paths, deficits, main_limit=cap)
    unit = next(u for u in air["units"] if u["id"] == bank["unit"])
    updated = bank_graph.performance(
        net, air, unit, bank["supply_c"], bank["heat_supply_c"]
    )
    for side, row in updated["loaded"]["sides"].items():
        if (
            row["margin_pa"] + 1e-7 < goals[side]
            or updated["sides"][side]["paths"] != perf["sides"][side]["paths"]
            or row["terminal_lps"] != perf["loaded"]["sides"][side]["terminal_lps"]
        ):
            raise ValueError(
                "Pressure or service path changed at AH" + bank["tag"] + "/" + side
            )
        row["initial_margin_pa"] = perf["loaded"]["sides"][side]["initial_margin_pa"]
    updated["initial_pa"] = perf["initial_pa"]
    # Retain first-to-final sizes for the operating point table.
    history = {c["duct"]: dict(c) for c in perf["changes"]}
    for c in changes:
        history.setdefault(c["duct"], dict(c))["after_mm"] = c["after_mm"]
    updated["changes"] = list(history.values())
    bank["cuts"] = bank_space.penetrations(
        net, [rooms[k] for k in bank["rooms"]], scene, air
    )
    bank["performance"] = updated
    plant = updated["plant"]
    bank["metrics"].update(
        cooling=plant["cooling_coil_kw"],
        fan_w=sum(plant["fan_electric_kw"]) * 1000,
        area=updated["surface_m2"],
        length=updated["length_m"],
    )
    return changes


def alternative(model, b, original, targets=None):
    """Rebuild all openings and recheck coordinated services on a separate proposal."""
    option = deepcopy(original)
    air = bank_branches.conditions(b)
    zones = model["zones"]
    scene = spaces.parse(model)[zones[0]["floor"]]
    rooms = {r["key"]: r for r in zones}
    changes = []
    for bank in option["banks"]:
        changes.extend(size(bank, air, rooms, scene, targets))
    if not changes:
        return None, []
    # A wider duct cannot silently trigger relocation of other services.
    check = bank_routes.coordinated_services(model, b, scene, air)
    bank_space.check_spacing(option["banks"], air)
    from .interference import planned

    planned(
        {k: d for bank in option["banks"] for k, d in bank["network"]["ducts"].items()},
        {},
    )
    if check:
        support = check(option["banks"])
        prior = {
            k: option[k]
            for k in ("heat_rejection", "condensate", "separate_exhaust")
            if k in option
        }
        if support != prior:
            raise ValueError(
                "Auxiliary ventilation, condensate or outdoor plant changed"
            )
    option["metrics"] = bank_routes.rank(option["banks"])
    return option, changes


def review(base, trial):
    """Hold any energy saving that hides new occupied discomfort or peak demand."""
    if base["zones"].keys() != trial["zones"].keys():
        raise ValueError("Room coverage changed during duct resizing")
    holds = []
    for k, r in trial["zones"].items():
        previous = base["zones"][k]
        if any(
            previous[field] != r[field]
            for field in ("unit", "people", "supply_lps", "outdoor_lps", "trim_w")
        ):
            raise ValueError("Room duty changed during duct resizing " + k)
        if r["unmet_h"] > previous["unmet_h"] + 1e-6 or any(
            r[s]["inside_hours"] < previous[s]["inside_hours"]
            for s in ("comfort", "sensitivity")
        ):
            holds.append(k)
    delta = trial["hvac_kwh"] - base["hvac_kwh"]
    peak = trial["hvac_peak_hour_kw"] - base["hvac_peak_hour_kw"]
    if trial["status"] != "pass":
        holds.append("service")
    if delta >= -0.1:
        holds.append("electricity")
    if peak > 1e-6:
        holds.append("peak")
    return dict(delta_kwh=delta, delta_peak_kw=peak, holds=holds)


def compare(m, b, parent, candidates, results, attempts, test, basis, *, bounded=True):
    """Use one more project filter increment as a search target only."""
    source = candidates[parent]
    old = duties(source)
    record = dict(parent=parent, before=old, status="retained")
    if all(r["margin_pa"] + 1e-7 >= r["extra_pa"] for r in old.values()):
        return parent, dict(record, reason="Existing margins cover the search target")
    targets = None
    if bounded:
        targets = record["search_pa"] = search_targets(source, bank_branches.conditions(b))
        if all(r["margin_pa"] + 1e-7 >= targets[k] for k, r in old.items()):
            return parent, dict(
                record, reason="Fixed routes already reach the available bore limits"
            )
    try:
        option, changes = alternative(m, b, source, targets)
    except ValueError as exc:
        return parent, dict(record, reason=str(exc), status="infeasible")
    if option is None:
        raise ValueError("No resized path at the loaded margin shortfall")
    first = attempts[parent]
    result = test(
        NAME,
        "Increase loaded fan headroom at the same air duties",
        initial=option,
        reset=first["reset"],
        targets=first["trim_target"],
        floors=first["flow_floors"],
    )
    effect = review(results[parent], result)
    if basis:
        state = bank_prediction.predicted(m, option, result, b)
        checked = bank_changes.compare(
            basis["previous_issue_sha256"], basis["previous"], state
        )
        effect["regressions"] = checked["review"]
        if checked["review"]:
            effect["holds"].append("previous_issue")
    record.update(
        changes=changes,
        after=duties(option),
        effect=effect,
        area_m2=[
            sum(u["performance"]["surface_m2"] for u in p["banks"])
            for p in (source, option)
        ],
        fan_w=[
            math.fsum(u["metrics"]["fan_w"] for u in p["banks"])
            for p in (source, option)
        ],
    )
    if not effect["holds"]:
        record["status"] = "selected"
        return NAME, record
    return parent, record


def report(record, page, row, text, checks):
    import textwrap

    study = record["pressure_study"]
    title = "Fan margin and duct material"
    checks.append(title)
    before = study["before"]
    after = study.get("after", {})
    head = (
        "Fan",
        "Index",
        "Loaded Pa",
        "Spare Pa",
        "Target Pa",
        "Index",
        "Loaded Pa",
        "Spare Pa",
    )
    columns = [40, 143, 218, 316, 395, 487, 565, 660]
    keys = sorted(before)
    for offset in range(0, len(keys), 10):
        page(
            title,
            "At fixed delivery rates    /    Parent on the left and proposed bores on the right    /    Margins after the specified fan reserve",
        )
        row(119, columns, list(head), True)
        for i, k in enumerate(keys[offset : offset + 10]):
            old = before[k]

            def show(item):
                return [
                    item["critical"],
                    "%.2f" % item["loaded_pa"],
                    "%.3f" % item["margin_pa"],
                ]

            row(
                141 + 18 * i,
                columns,
                [
                    k,
                    *show(old),
                    "%.2f" % old["extra_pa"],
                    *(show(after[k]) if after else ["-"] * 3),
                ],
            )
        text(
            36,
            338,
            "Control study    /    "
            + study["parent"]
            + "    /    Duct alternative    /    "
            + study["status"],
            13,
            True,
        )
        if after:
            effect = study["effect"]
            text(
                36,
                365,
                "Ducts revised    %d    /    Straight duct area    %.2f to %.2f m2    /    Clean main fans    %.2f to %.2f W"
                % (len(study["changes"]), *study["area_m2"], *study["fan_w"]),
            )
            text(
                36,
                386,
                "Annual electricity change    %+.2f kWh    /    Coincident hourly peak change    %+.4f kW"
                % (effect["delta_kwh"], effect["delta_peak_kw"]),
            )
            outcome = (
                "Holds    /    " + ", ".join(effect["holds"])
                if effect["holds"]
                else "Both comfort checks, occupied shortfall and service checks retained."
            )
            text(36, 407, textwrap.shorten(outcome, width=117, placeholder=" ..."))
            gaps = [before[k]["extra_pa"] - r["margin_pa"] for k, r in after.items()]
            if max(gaps) > 1e-7:
                text(
                    36,
                    427,
                    "At the available bore limit    /    %d fans below the optional target    /    Largest gap    %.3f Pa"
                    % (sum(v > 1e-7 for v in gaps), max(gaps)),
                )
        else:
            for i, line in enumerate(textwrap.wrap(study["reason"], width=112)[:3]):
                text(36, 365 + 18 * i, line)
        text(
            36,
            450,
            "The optional spare pressure target equals one further filter increment. The project reserve and filter test stay fixed.",
        )
        text(
            36,
            470,
            "The search holds room flows, terminal positions and maximum main diameter. The original proposal remains available if the trial fails.",
        )
        text(
            36,
            490,
            "Area covers the primary duct barrels. Check fabrication, insulation, transitions and access. No material price or payback is assumed.",
        )
        text(
            36,
            510,
            "Confirm fan curves, noise, control response and installed resistances on site. The annual estimate uses clean filters.",
        )
