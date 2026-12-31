"""Independent controlled makeup and sanitary extract. All project flows are L/s."""

from copy import deepcopy
import math

from . import pressure, wenta
from .ventilation_inputs import exhaust as requirements, filter_loading


def schedule(study):
    result = {}
    for code, duties in (
        ("S", study["makeup_lps"]),
        ("X", {g: r["extract_lps"] for g, r in study["pairs"].items()}),
    ):
        for i, (guid, duty) in enumerate(sorted(duties.items()), 1):
            tag = f"P{code}{i:03d}"
            result[tag] = dict(
                guid=guid,
                room=study["rooms"][guid]["number"],
                code=code,
                terminal=tag,
                fan="F" + tag,
                hood=("OA" if code == "S" else "EA") + tag,
                lps=duty,
                zone="V" + tag[1:],
            )
    return result


def evaluate(entry, network, air, fan):
    """Pressure to the donor and from each compartment. Charge the transfer once."""
    spec = air["separate_exhaust"]["system"]
    ducts = network["ducts"]
    tag = entry["terminal"]
    supply = entry["code"] == "S"
    side = "S" if supply else "E"
    hood = entry["hood"]
    flow = entry["lps"]
    q = flow * 0.001
    if set(ducts) != {"D" + hood, "B" + tag} or set(network["nodes"]) != {
        tag,
        entry["fan"],
        hood,
    }:
        raise ValueError("Incomplete separate ventilation route " + tag)
    for key, duct in ducts.items():
        weather = key == "D" + hood
        expected = hood[:2] if weather else entry["code"]
        if (
            duct["system"] != expected
            or duct["circuit"] != expected + tag
            or duct["gradient"] > air["max_pa_m"] + 1e-8
            or duct["velocity_ms"] > air["velocity_ms"][duct["role"]] + 1e-8
            or abs(duct["q"] / 3.6 - flow) > 0.01
        ):
            raise ValueError("Check separate ventilation flow or sizing " + key)
    if abs(ducts["B" + tag]["mm"] - ducts["D" + hood]["mm"]) > 0.001:
        raise ValueError("Separate fan needs matching bores " + tag)
    links = {
        k: (d["a"], d["b"]) if supply else (d["b"], d["a"]) for k, d in ducts.items()
    }
    loss = spec["grille_pa"]
    if not supply:
        loss += entry["transfer_pa"] if entry.get("sanitary") else spec["transfer_pa"]
    duty = wenta.solve(
        hood,
        links,
        {tag: flow * 3.6},
        ducts,
        fixed_pa=spec["hood_pa"] + spec["filter_pa"],
        terminal_pa={tag: loss},
        rho=air["rho"],
    )
    if duty["paths"][tag] != ["D" + hood, "B" + tag]:
        raise ValueError("Wrong separate fan path " + tag)
    required = duty["required_pa"]
    increment = filter_loading(air)[side]
    loaded = required + increment
    cap = wenta.margin(fan["curve"], q, 0)
    reserve = air["fan_reserve_pa"]
    if cap is None or cap < loaded + reserve - 1e-8:
        raise ValueError("Insufficient separate fan pressure " + tag)
    return dict(
        required_pa=required,
        loaded_pa=loaded,
        available_pa=cap,
        reserve_pa=reserve,
        margin_pa=cap - loaded - reserve,
        fan=fan["id"],
        fan_lwa=fan["casing_lwa"],
        hood_lwa=fan["hood_lwa"],
        clean_w=wenta.power_w(q, required, fan["efficiency"]),
        loaded_w=wenta.power_w(q, loaded, fan["efficiency"]),
        paths=duty["paths"],
        transfer_pa=loss - spec["grille_pa"],
    )


def total(study, circuits, spec):
    expected = schedule(study)
    if circuits.keys() != expected.keys():
        raise ValueError("Missing separate fan or weather connection")
    debits = {}
    for tag, c in circuits.items():
        ref = expected[tag]
        e = c["entry"]
        if dict(e, lps=ref["lps"]) != ref or abs(e["lps"] - ref["lps"]) > 0.01:
            raise ValueError("Separate room duty differs " + tag)
        sign = 1 if e["code"] == "S" else -1
        guid = e["guid"] if sign == 1 else study["pairs"][e["guid"]]["donor"]
        debits[guid] = debits.get(guid, 0) + sign * e["lps"]
    if any(abs(x) > 0.01 for x in debits.values()):
        raise ValueError("Unbalanced door transfer")
    return dict(
        circuits=circuits,
        transfers=study["pairs"],
        duty_source=study["source"],
        duty_basis=study["basis"],
        source=spec["source"],
        basis=spec["basis"],
        extract_lps=study["extract_lps"],
        clean_w=math.fsum(r["duty"]["clean_w"] for r in circuits.values()),
        loaded_w=math.fsum(r["duty"]["loaded_w"] for r in circuits.values()),
        margin_pa=min(r["duty"]["margin_pa"] for r in circuits.values()),
        field_verified=False,
        construction_approved=False,
    )


def summary(record):
    if "separate_exhaust" not in record:
        return {}
    s = record["separate_exhaust"]
    return dict(
        separate_exhaust=dict(
            compartments=len(s["transfers"]),
            fans=len(s["circuits"]),
            outdoor_lps=s["extract_lps"],
            extract_lps=s["extract_lps"],
            design_w=s["clean_w"],
            margin_pa=s["margin_pa"],
            transfer_approval_required=True,
            makeup_tempered=False,
            field_verified=False,
        )
    )


def reconcile(live):
    annual = live["annual"]
    aux = live["separate_exhaust"]["clean_w"] * annual["operating_h"] / 1000
    primary = math.fsum(r["electric_kwh"] for r in annual["systems"].values())
    if not (
        abs(annual.get("separate_fans_kwh", -1) - aux) < 1e-6
        and abs(primary + aux - annual["hvac_kwh"]) < 1e-6
    ):
        raise ValueError("Separate ventilation electricity or calendar differs")


def review(plan, air, items):
    source = plan["scope"].get("separate_exhaust")
    if "separate_exhaust" not in air:
        if source is not None or "separate_exhaust" in plan:
            raise ValueError("Unrequested separate exhaust")
        return None
    if not source or not plan.get("separate_exhaust"):
        raise ValueError("Missing separate exhaust")
    spec = requirements(air)
    fans = {f["id"]: f for f in spec["fans"]}
    circuits = deepcopy(plan["separate_exhaust"]["circuits"])
    for tag, c in circuits.items():
        net = c["network"]
        entry = c["entry"]
        entry["lps"] = items[tag]["airflow"] / 3.6
        for k, n in net["nodes"].items():
            n["xyz"] = items[k]["xyz"]
        for k, d in net["ducts"].items():
            row = items[k]
            net["ducts"][k] = pressure.resized(
                dict(d, q=row["q"], m=row["m"]), row["mm"], air
            )
        fan = fans[items[entry["fan"]]["selection"]]
        duty = evaluate(entry, net, air, fan)
        if any(
            abs(duty[key] - c["duty"][key]) > 0.025
            for key in (
                "required_pa",
                "loaded_pa",
                "available_pa",
                "margin_pa",
                "clean_w",
                "loaded_w",
            )
        ):
            raise ValueError("Separate fan duty changed on reopening " + tag)
        c["duty"] = duty
    return total(source, circuits, spec)
