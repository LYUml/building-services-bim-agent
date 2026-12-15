"""Compare parent and fixed-flow duct trials independently on the KIT study."""

import math
import re
from collections import Counter

import networkx as nx

from check_pressure import reference
from check_program import read, require, sha


def close(a, b):
    return abs(a - b) < 0.001


def check_bank(air, unit):
    """Rebuild flow paths from endpoints. Use the independent Colebrook iteration."""
    net = unit["network"]
    ducts = net["ducts"]
    graph = nx.Graph()
    area = 0.0
    losses = {}
    for key, d in ducts.items():
        length = math.dist(d["start"], d["end"])
        require(
            close(d["m"], length) and not graph.has_edge(d["a"], d["b"]),
            "route length or repeated edge " + key,
        )
        graph.add_edge(d["a"], d["b"], tag=key)
        area += math.pi * d["mm"] * 0.001 * length
        _, gradient, local = reference["loss"](air, d["q"], d["mm"])
        losses[key] = length * gradient + local
        require(close(losses[key], d["pa"]), "section loss " + key)
    require(nx.is_tree(graph), "ambiguous duct tree")
    config = next(u for u in air["units"] if u["id"] == unit["unit"])
    power = 0.0
    sides = {}
    expected = Counter()
    require(net["roles"].keys() == net["end_losses"].keys(), "terminal coverage")
    for i, (code, prefix) in enumerate((("S", "OA"), ("E", "EA"))):
        pa = {}
        served = Counter()
        for mark, loss in net["end_losses"].items():
            if mark[0] != code:
                continue
            chain = nx.shortest_path(graph, prefix + unit["tag"], mark)
            path = [graph[a][b]["tag"] for a, b in zip(chain, chain[1:])]
            zone = net["roles"][mark]
            served[zone] += 1
            terminal = unit["rooms"][zone]
            rate = terminal["terminal"]["flow_lps"] * 3.6
            require(
                rate > 0
                and close(rate * terminal["count"], terminal["flow_lps"] * 3.6),
                "terminal duty " + mark,
            )
            for k in path:
                expected[k] += rate
            require(
                path == unit["performance"]["sides"][code]["paths"][mark],
                "index route " + mark,
            )
            pa[mark] = air["unit_pa"][i] + loss + math.fsum(losses[k] for k in path)
        require(
            served == {k: r["count"] for k, r in unit["rooms"].items()},
            "room count " + code,
        )
        q = math.fsum(r["flow_lps"] for r in unit["rooms"].values()) / 1000
        if "air_balance" in net:
            balance = net["air_balance"]
            outdoor = balance["outdoor_m3h"]
            require(
                0 < outdoor <= q * 3600
                and close(outdoor, balance["relief_m3h"])
                and close(q * 3600, outdoor + balance["recirculated_m3h"]),
                "mixing balance",
            )
            expected["D" + prefix + unit["tag"]] = outdoor
        (start, top), (flow, low) = config["fan_curves"][code]
        require(start == 0 and 0 < q <= flow, "study fan curve")
        reserve = air["fan_reserve_pa"]
        limit = min(air["fan_budget_pa"], top + (low - top) * q / flow) - reserve
        clean = max(pa.values())
        inc = air["filter_loading"]["added_pa"][code]
        power += clean * q / air["fan_eff"]
        sides["AH" + unit["tag"] + "/" + code] = (
            pa,
            clean,
            inc,
            reserve,
            limit - clean - inc,
        )
    require(
        expected.keys() == ducts.keys()
        and all(close(expected[k], d["q"]) for k, d in ducts.items()),
        "independent section flows",
    )
    return area, power, sides


def compare_geometry(old, new, air, study):
    require(
        old["scope"] == new["scope"]
        and all(
            old.get(k) == new.get(k)
            for k in ("condensate", "heat_rejection", "separate_exhaust")
        ),
        "auxiliary or scope changed",
    )
    updates = {}
    for first, last in zip(old["banks"], new["banks"], strict=True):
        require(
            all(
                first.get(k) == last.get(k)
                for k in (
                    "tag",
                    "unit",
                    "rooms",
                    "supply_c",
                    "controls",
                    "seasonal_trim",
                    "reset",
                    "trim_target",
                    "heat_supply_c",
                    "heights",
                    "winter_limit",
                )
            ),
            "rooms or controls changed",
        )
        a, b = first["network"], last["network"]
        require(
            {k: v for k, v in a.items() if k != "ducts"}
            == {k: v for k, v in b.items() if k != "ducts"},
            "placement or flow controls",
        )
        require(a["ducts"].keys() == b["ducts"].keys(), "segments changed")
        cap = max(v["mm"] for v in a["ducts"].values() if v["role"] == "main")
        for key, prior in a["ducts"].items():
            now = b["ducts"][key]
            require(
                all(
                    now[k] == prior[k]
                    for k in (
                        "a",
                        "b",
                        "circuit",
                        "q",
                        "start",
                        "end",
                        "m",
                        "role",
                        "system",
                    )
                ),
                "fixed duty " + key,
            )
            if now["mm"] == prior["mm"]:
                continue
            require(
                now["role"] in ("weather", "main")
                and now["mm"] in air["duct_mm"]
                and prior["mm"] < now["mm"] <= (cap if now["role"] == "main" else 400),
                "bore " + key,
            )
            updates[key] = dict(duct=key, before_mm=prior["mm"], after_mm=now["mm"])
        for u, v in zip(first["cuts"], last["cuts"], strict=True):
            require(
                all(
                    v[k] == u[k]
                    for k in ("centre_m", "guid", "wall", "duct", "depth_m")
                )
                and close(
                    v["opening_m"],
                    b["ducts"][v["duct"]]["mm"] / 1000 + 2 * air["opening_margin_m"],
                ),
                "resized sleeve",
            )
    require(
        len(updates) == len(study["changes"]) > 0
        and updates == {v["duct"]: v for v in study["changes"]},
        "bore change inventory",
    )
    totals = []
    for i, (key, plan) in enumerate((("before", old), ("after", new))):
        results = [check_bank(air, u) for u in plan["banks"]]
        area = sum(v[0] for v in results)
        power = sum(v[1] for v in results)
        sides = {k: r for _, _, group in results for k, r in group.items()}
        require(
            sides.keys() == study[key].keys()
            and close(area, study["area_m2"][i])
            and close(power, study["fan_w"][i]),
            "area or fan input " + key,
        )
        for mark, (pa, clean, inc, reserve, spare) in sides.items():
            row = study[key][mark]
            require(
                close(clean, pa[row["critical"]])
                and close(clean, row["clean_pa"])
                and close(clean + inc, row["loaded_pa"])
                and close(reserve, row["reserve_pa"])
                and close(inc, row["extra_pa"])
                and close(spare, row["margin_pa"]),
                "pressure evidence " + mark,
            )
            require(spare + 0.001 >= (inc if i else 0), "loaded headroom " + mark)
        totals.append((area, power, min(v[-1] for v in sides.values())))
    (a, p, spare), (b, q, now) = totals
    require(b > a and q < p and now + 0.001 >= spare, "duct trade-off")
    return dict(
        resized=len(updates),
        extra_m2=round(b - a, 4),
        saved_w=round(p - q, 4),
        margin_pa=[round(x, 4) for x in (spare, now)],
    )


def proposed_power(plan, air, captured):
    """Use design centrelines for the trial and check against separate host metering."""
    if captured is None:
        require("separate_exhaust" not in plan, "missing auxiliary fan observation")
        return None
    cfg = air["separate_exhaust"]["system"]
    q = air["separate_exhaust"]["policy"]["per_compartment_lps"]
    service = plan["separate_exhaust"]
    result = 0.0
    for tag, circuit in service["circuits"].items():
        entry = circuit["entry"]
        extract = entry["code"] == "X"
        duty = circuit["duty"]
        [product] = [r for r in cfg["fans"] if r["id"] == duty["fan"]]
        pa = (
            cfg["hood_pa"]
            + cfg["filter_pa"]
            + cfg["grille_pa"]
            + (cfg["transfer_pa"] if extract else 0)
        )
        ducts = circuit["network"]["ducts"]
        require(
            entry["lps"] == q
            and len(ducts) == 2
            and {d["role"] for d in ducts.values()} == {"runout", "weather"},
            "ventilation proposal " + tag,
        )
        for d in ducts.values():
            length = math.dist(d["start"], d["end"])
            v, g, k = reference["loss"](air, d["q"], d["mm"])
            require(
                close(d["m"], length)
                and close(d["q"], q * 3.6)
                and d["mm"] in cfg["duct_mm"]
                and close(length * g + k, d["pa"])
                and g <= air["max_pa_m"]
                and v <= air["velocity_ms"][d["role"]],
                "auxiliary geometry " + tag,
            )
            pa += length * g + k
        w = q / 1000 * pa / product["efficiency"]
        require(close(w, duty["clean_w"]), "auxiliary duty " + tag)
        result += w
    require(
        close(result, captured) and close(result, service["clean_w"]),
        "ventilation fan readback",
    )
    return result


def audit(root, data, sources, brief, watts, text, energy_check):
    rec = read(root / "study/comparison.json")
    require(rec == data["comparison"], "review copy")
    study = rec.get("pressure_study")
    require(
        ("resize" in rec["attempts"]) == bool(study and "after" in study)
        and (rec["selected"] != "resize" or "resize" in rec["attempts"]),
        "missing or unexpected duct trial",
    )
    if not study or "after" not in study:
        return {}
    parent = study["parent"]
    require(
        re.fullmatch("[a-z][a-z-]{0,31}", parent) and parent != "resize",
        "invalid parent",
    )
    air = dict(brief["shared_alternative"]["shared_air"], rho=brief["loads"]["rho"])
    plans = []
    annual = []
    for name in (parent, "resize"):
        file = root / "study" / (name + ".json")
        require(
            sha(file) == rec["attempts"][name]["proposal"], "pressure proposal " + name
        )
        plan = read(file)
        plans.append(plan)
        folder = root / "study" / name
        result = read(folder / "balance.json")
        annual.append(result)
        # Hold negative trials for manual review if the annual domain check fails.
        _, meter = energy_check(
            folder,
            dict(plan, annual=result),
            sources,
            brief["simulation"],
            paired="heat_rejection" in air,
            ventilation_w=proposed_power(plan, air, watts),
        )
        require(
            close(sum(meter), result["hvac_kwh"])
            and close(max(meter), result["hvac_peak_hour_kw"]),
            "pressure trial ledger",
        )
    stats = compare_geometry(*plans, air, study)
    a, b = annual
    delta = b["hvac_kwh"] - a["hvac_kwh"]
    peak = b["hvac_peak_hour_kw"] - a["hvac_peak_hour_kw"]
    safe = (
        delta < -0.1
        and peak <= 1e-6
        and b["status"] == "pass"
        and a["zones"].keys() == b["zones"].keys()
    )
    for k, r in a["zones"].items():
        updated = b["zones"][k]
        safe = (
            safe
            and updated["unmet_h"] <= r["unmet_h"] + 1e-6
            and all(
                updated[t]["inside_hours"] >= r[t]["inside_hours"]
                for t in ("comfort", "sensitivity")
            )
        )
    require(
        study["status"] == ("selected" if safe else "retained")
        and rec["selected"] == ("resize" if safe else parent)
        and read(root / "plan.json") == plans[int(safe)],
        "fixed duty decision",
    )
    require(
        close(delta, study["effect"]["delta_kwh"])
        and close(peak, study["effect"]["delta_peak_kw"])
        and "Fan margin and duct material" in text
        and f"{delta:+.2f} kWh" in text
        and f"{peak:+.4f} kW" in text,
        "pressure report",
    )
    return dict(stats, delta_kwh=round(delta, 4), delta_peak_kw=round(peak, 4))
