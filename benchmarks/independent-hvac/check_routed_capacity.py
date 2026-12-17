"""Reconstruct the outdoor unit change from the brief, archived inputs and measured series."""

from collections import Counter
from copy import deepcopy

from parity import require

DUTIES = ("cooling_w", "heating_w")


def local_dx(source, key):
    """Distinguish recirculation from a separate supply and weather intake."""
    circuits = {}
    for entry in source["circuits"].values():
        circuits.setdefault(entry["unit"], set()).add(entry["system"])
    matches = [
        group["dx"]
        for tag, group in source["services"].items()
        if circuits.get(tag) == {"S", "E"}
        and "dx" in group
        and group["dx"]["passage"]["room"] == key
    ]
    require(len(matches) == 1, "Expected one local outdoor pair for " + key)
    return matches[0]


def match(group, name):
    if group["dx"]["selection"] == name:
        return group
    cfg = group.get("reselection", {})
    hits = [v for v in cfg.get("options", []) if v["selection"] == name]
    require(len(hits) == 1, "Unlisted outdoor selection " + name)
    dx = dict(group["dx"], basis=cfg["basis"], source=cfg["source"], selection=name)
    return dict(group, dx=dx, **{k: hits[0][k] for k in DUTIES})


def choices(spec, issued, source):
    return {
        key: source["services"][issued[key]["unit"]]["dx"]["selection"]
        for key, group in spec.get("plant", {}).items()
        if "reselection" in group
    }


def ratings(spec, selected):
    plant = dict(spec.get("plant", {}))
    for k, name in selected.items():
        plant[k] = match(plant[k], name)
    return dict(spec, plant=plant)


def validate(group, sound):
    cfg = group["reselection"]
    base = group["dx"]["selection"]
    require(
        cfg["net_at_runs"] is True
        and cfg["same_installation"] is True
        and cfg["source"].strip()
        and cfg["basis"] in ("brief", "assumption")
        and cfg["allowance_h"] >= 0
        and 1 <= len(cfg["options"]) <= 3,
        "Unverified outdoor substitution basis",
    )
    seen = {base.casefold()}
    last = group
    for opt in cfg["options"]:
        name = opt["selection"]
        require(
            name.casefold() not in seen
            and sound[name] == sound[base]
            and all(opt[k] >= last[k] for k in DUTIES)
            and any(opt[k] > last[k] for k in DUTIES),
            "Outdoor option sequence " + name,
        )
        seen.add(name.casefold())
        last = opt


def check_start(group, dx, required, locked, key):
    rated = [group["dx"]["selection"]] + [
        item["selection"] for item in group["reselection"]["options"]
    ]
    eligible = []
    for name in rated:
        offer = match(group, name)
        if all(offer[k] >= required[k] for k in DUTIES):
            eligible.append(name)
    require(
        eligible and dx["selection"] in (eligible if locked else eligible[:1]),
        "Unexplained starting product " + key,
    )
    original = match(group, dx["selection"])["dx"]
    require(
        all(dx[k] == original[k] for k in ("basis", "source")),
        "Starting outdoor rating basis " + key,
    )


def record(spec, initial, issued, source, study, fields, required):
    current = choices(spec, issued, initial)
    baseline = ratings(spec, current)
    expected = deepcopy(initial)
    trials = study.get("capacity_trials", [])
    stages = {}
    final = choices(spec, issued, source)
    for key, name in current.items():
        group = spec["plant"][key]
        validate(group, spec["exterior"]["powers_dba"]["outdoor"])
        dx = initial["services"][issued[key]["unit"]]["dx"]
        check_start(group, dx, required[key], key in study["protected"], key)
    for i, trial in enumerate(trials):
        require(trial["products"] == current, "Wrong capacity trial inventory")
        stages["capacity-" + str(i)] = ratings(spec, current)
        new = {}
        following = trials[i + 1]["cases"] if i + 1 < len(trials) else study["combined"]
        for case in ("declared", "outdoors"):
            for k, r in trial["cases"][case]["result"]["rooms"].items():
                after = following[case]["result"]["rooms"][k]
                require(
                    set(after["issues"]) <= set(r["issues"])
                    and after["unmet_h"] <= r["unmet_h"] + 1e-7
                    and after["units"]["Local"]["occupied_limited_h"]
                    <= r["units"]["Local"]["occupied_limited_h"] + 1e-7,
                    "Collateral deterioration in " + k,
                )
        for key, name in current.items():
            tag = issued[key]["unit"]
            group = spec["plant"][key]
            cfg = group["reselection"]
            units = [
                item["result"]["rooms"][key]["units"]["Local"]
                for item in trial["cases"].values()
            ]
            limits = [
                v for v in units if v["occupied_limited_h"] > cfg["allowance_h"] + 1e-7
            ]
            if not limits:
                continue
            require(key not in study["protected"], "Replaced locked equipment")
            before = match(group, name)
            (cabinet,) = [
                u for u in spec["units"] if u["selection"] == issued[key]["selection"]
            ]
            possible = [
                opt
                for opt in cfg["options"]
                if any(
                    min(cabinet[k], opt[k]) > before[k]
                    and any(abs(u["peak"][k] - before[k]) <= 0.1 for u in limits)
                    for k in DUTIES
                )
            ]
            require(possible, "No higher capacity at the simulated limit")
            new[key] = possible[0]["selection"]
            product = match(group, new[key])["dx"]
            expected["services"][tag]["dx"].update(
                {f: product[f] for f in ("basis", "source", "selection")}
            )
            require(
                max(
                    e["result"]["rooms"][key]["units"]["Local"]["occupied_limited_h"]
                    for e in following.values()
                )
                < max(u["occupied_limited_h"] for u in limits) - 1e-7,
                "Unproven improvement " + key,
            )
        require(new and trial["changes"] == new, "Unjustified capacity step")
        current.update(new)
    require(
        current == final
        and expected == {k: v for k, v in source.items() if k != "controls"},
        "Outdoor substitution escaped its authorised fields",
    )
    printed = Counter()
    for key, name in final.items():
        tag = issued[key]["plant"]["targets"]["dx"]
        limit = spec["plant"][key]["reselection"]["allowance_h"]
        for case in ("declared", "outdoors"):
            rows = [(t["products"][key], t["cases"][case]) for t in trials] + [
                (name, study["issued"][case])
            ]
            for i, (option, entry) in enumerate(rows):
                r = entry["result"]["rooms"][key]
                dev = r["units"]["Local"]
                last = i == len(rows) - 1
                if last:
                    require(
                        dev["occupied_limited_h"] <= limit + 1e-7,
                        "Unresolved supply miss " + key,
                    )
                row = [
                    key,
                    tag,
                    str(i + 1),
                    option,
                    f"{dev['cooling_w']:.0f} / {dev['heating_w']:.0f}",
                    f"{60 * dev['occupied_limited_h']:.3f}",
                    f"{60 * limit:.3f}",
                    f"{r['unmet_h']:.3f}",
                    f"{r['hvac_kwh']:.3f}",
                    "Issued" if last else "Trial",
                ]
                printed[tuple(row)] += 1
    for cells, count in printed.items():
        require(
            sum(
                tuple(fields[j : j + len(cells)]) == cells
                for j, v in enumerate(fields)
                if v == cells[0]
            )
            == count,
            "Printed paired rating decision " + cells[0],
        )
    return baseline, stages, ratings(spec, final)
