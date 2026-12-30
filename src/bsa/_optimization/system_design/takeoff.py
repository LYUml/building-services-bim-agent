"""Keep schedule quantities, engineering boundaries and economic inputs explicit."""

from math import fsum

from bsa.service_routes.geometry import asset, quantities


def line(asset_id, rate, value=1, unit="item"):
    return dict(asset=asset_id, rate=rate, quantity=value, unit=unit)


def tree_bill(tree, result):
    uid = tree["source"]
    rows = [line(uid, "fan." + result["fan"]), line(uid, "control." + result["control"])]
    for node, item in sorted(tree["nodes"].items()):
        rate = "entry" if item["kind"] == "source" else item["kind"]
        rows.append(line(asset(node, item), rate))
    for run, seg in zip(tree["runs"], result["segments"], strict=True):
        rows.append(line(seg["id"], "duct." + seg["section"], seg["length_m"], "m"))
        for i, crossing in enumerate(run["crossings"], 1):
            rows.append(line(f'{seg["id"]}-{i}-{crossing["opening"]}', "opening"))
    return rows


def design(config, trees, results):
    bill = list(config["common_items"])
    for tree, result in zip(trees, results, strict=True):
        bill.extend(tree_bill(tree, result))
    q = quantities(trees)
    pressures = [r["design"] for r in results]
    metrics = dict(
        source_count=q["sources"], tee_count=q["tees"], elbow_count=q["elbows"],
        opening_count=q["penetrations"], axis_length_m=q["axis_length_m"],
        duct_length_m=q["straight_length_m"], duct_surface_m2=fsum(r["surface_m2"] for r in results),
        flow_l_s=fsum(p["flow_l_s"] for p in pressures),
        fan_pressure_pa=max(p["command_pa"] for p in pressures),
        pressure_margin_pa=min(p["pressure_margin_pa"] for p in pressures),
        peak_velocity_m_s=max(r["peak_velocity_m_s"] for r in results),
        fan_design_w=fsum(p["fan_w"] for p in pressures),
        max_balance_pa=max(max(p["terminal_surplus_pa"].values()) for p in pressures),
    )
    if config["operation"]["method"] == "bins":
        energy = fsum(b["kwh"] for r in results for b in r["bins"].values())
        demand = max(fsum(r["bins"][k]["fan_w"] for r in results)
                     for k in config["operation"]["bins"]) / 1000
        metrics.update(electricity_kwh=energy, peak_electric_kw=demand)
    return dict(metrics=metrics, failures=[err for r in results for err in r["failures"]], bill=bill)


def units(book):
    cost = book.currency
    return dict(
        source_count="count", tee_count="count", elbow_count="count", opening_count="count",
        axis_length_m="m", duct_length_m="m", duct_surface_m2="m2", flow_l_s="L/s",
        fan_pressure_pa="Pa", pressure_margin_pa="Pa", peak_velocity_m_s="m/s",
        fan_design_w="W", max_balance_pa="Pa", electricity_kwh="kWh", peak_electric_kw="kW",
        initial_cost=cost, maintenance_pv=cost, replacement_pv=cost, removal_pv=cost, residual_credit_pv=cost,
        energy_pv=cost, life_cycle_cost=cost, annualized_cost=cost + "/yr", worst_life_cycle_cost=cost,
        **{"lcc." + name: cost for name in book.scenarios},
    )


def price(book, result, *, detail=False):
    m = result["metrics"]
    scenarios = book.evaluate(result["bill"], electricity_kwh=m["electricity_kwh"],
                              peak_electric_kw=m["peak_electric_kw"], detail=detail)
    ref = scenarios[book.reference]
    pv = ref["present"]
    values = {"lcc." + name: case["life_cycle_cost"] for name, case in scenarios.items()}
    return dict(
        metrics=dict(m, initial_cost=pv["installed"], maintenance_pv=pv["maintenance"],
                     replacement_pv=pv["replacement"], removal_pv=pv["removal"],
                     residual_credit_pv=pv["residual_credit"], energy_pv=pv["electricity"] + pv["peak"],
                     life_cycle_cost=ref["life_cycle_cost"], annualized_cost=ref["equivalent_annual_cost"],
                     worst_life_cycle_cost=max(values.values()), **values),
        failures=result["failures"], details=dict(bill=result["bill"], scenarios=scenarios),
    )
