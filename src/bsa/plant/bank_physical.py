"""Project the proposed installation and audit measurements against the same geometry."""

from .bank_space import context, openings, additional_rooms
from . import system_choice, bank_drain, bank_dx, bank_exhaust


def physical_model(model, level, plan, brief, *, build_context=context):
    from .bank_season import registers
    from .bank_prestart import note

    targets = registers(plan["banks"], brief["loads"])
    prestart = {
        k: note(u) for u in plan["banks"] if "prestart" in u for k in u["rooms"]
    }
    contact = {
        k: "AH" + u["tag"]
        for u in plan["banks"]
        if "coil_contact" in u
        for k in u["rooms"]
    }
    winter = {
        k: (u["tag"], u["winter_limit"])
        for u in plan["banks"]
        if "winter_limit" in u
        for k in u["rooms"]
    }
    lv = build_context(model, level, plan)
    lv["air_openings"] = openings(plan)
    separate = plan.get("separate_exhaust", {}).get("circuits", {})
    zones = {c["entry"]["zone"]: c["entry"] for c in separate.values()}
    rows = {k: r for v in plan["banks"] for k, r in v["rooms"].items()}
    outside = {
        k: value
        for bank in plan["banks"]
        for k, value in bank["network"]
        .get("air_balance", {})
        .get("delivered_lps", {})
        .items()
    }
    for room in lv["boundaries"]:
        if room["key"] in zones:
            entry = zones[room["key"]]
            room["program"] = "Ventilation %s / %s / %.3f L/s" % (
                entry["terminal"],
                entry["fan"],
                entry["lps"],
            )
            continue
        if room["key"] in targets:
            room["control"] = "Heat trim Oct-Apr %.2f C / May-Sep %.2f C" % tuple(
                targets[room["key"]]
            )
        if room["key"] in winter:
            tag, limit = winter[room["key"]]
            room["control"] = " / ".join(
                filter(
                    None,
                    [
                        room.get("control"),
                        f"Control AH{tag} Oct-Apr upper request {limit:.1%} of band",
                    ],
                )
            )
        if tag := contact.get(room["key"]):
            room["control"] = " / ".join(
                filter(
                    None,
                    (
                        room.get("control"),
                        f"Control {tag} close bypass on dew point risk",
                    ),
                )
            )
        if rule := prestart.get(room["key"]):
            room["control"] = " / ".join(filter(None, (room.get("control"), rule)))
        row = rows[room["key"]]
        p = row["duty"]["program"]
        room["program"] = (
            "People %d / OA minimum %.3f L/s / Supply and extract %.1f L/s"
            % (p["people"], p["outdoor_lps"], row["flow_lps"])
        )
        room["kind"] = p["use"]
        if outside:
            room["program"] = (
                "People %d / OA min %.3f L/s / OA design %.3f L/s / Supply and return %.1f L/s"
                % (p["people"], p["outdoor_lps"], outside[room["key"]], row["flow_lps"])
            )
    a = dict(
        nodes={
            k: v for bank in plan["banks"] for k, v in bank["network"]["nodes"].items()
        },
        ducts={
            k: v for bank in plan["banks"] for k, v in bank["network"]["ducts"].items()
        },
        levels=[lv],
    )
    for c in separate.values():
        for group in ("nodes", "ducts"):
            if a[group].keys() & c["network"][group].keys():
                raise ValueError("Duplicate separate ventilation mark")
            a[group].update(c["network"][group])
    return bank_dx.install(bank_drain.install(a, plan, brief), plan)


def audit(model, b, a, plan, receipt):
    import copy
    import math
    from bsa.roomair.air_receipt import verify_air
    from . import bank_rooms, bank_graph, bank_columns, pressure

    all_rooms = model["zones"] + additional_rooms(model, plan)
    items, survey = verify_air(a, all_rooms, receipt, shared=True)
    context = a["levels"][0]
    if receipt["warnings"] or receipt["alerts"]:
        raise ValueError(
            "Check native air warnings "
            + str((receipt["warnings"] + receipt["alerts"])[:2])
        )
    if any(
        not abs(survey["areas"][r["key"]] - r["net_area_m2"]) < 0.01 for r in all_rooms
    ):
        raise ValueError("Reopened room area")
    if survey["program"] != {
        r["key"]: [r["kind"], r["program"]] for r in context["boundaries"]
    }:
        raise ValueError("Reopened occupancy or duty")
    if survey.get("control", {}) != {
        r["key"]: r["control"] for r in context["boundaries"] if "control" in r
    }:
        raise ValueError("Reopened seasonal control")
    cuts = context["air_openings"]
    if len(cuts) != len(survey["air_openings"]):
        raise ValueError("Reopened opening count")
    for cut in cuts:
        width = cut["opening_m"]
        readings = survey["air_openings"].get(cut["duct"])
        if (
            not readings
            or not math.dist(readings, [width, width, 0.0, cut["depth_m"]]) < 0.0002
        ):
            raise ValueError("Wall section " + cut["duct"])
    from .service_topology import terminal_branches

    labels = []
    for key, branch in terminal_branches(a).items():
        r = items[branch]
        labels.append(f"{key} D{r['mm']:g} {items[key]['airflow']:g} m3/h")
    if sorted(labels) != sorted(" ".join(s.split()) for s in receipt["labels"]):
        raise ValueError("Reopened terminal labels")
    air = bank_rooms.conditions(b)
    banks = copy.deepcopy(plan["banks"])
    for bank in banks:
        net = bank["network"]
        for key, d in net["ducts"].items():
            o = items[key]
            net["ducts"][key] = pressure.resized(
                dict(d, q=o["q"], m=o["m"]), o["mm"], air
            )
        for key, node in net["nodes"].items():
            node["xyz"] = items[key]["xyz"]
        bank_columns.confirm(model, air, bank, items, b)
        if "simulation" in b:
            for k, r in bank["rooms"].items():
                live_flow = (
                    sum(
                        items[mark]["airflow"]
                        for mark, zone in net["roles"].items()
                        if zone == k and mark.startswith("S")
                    )
                    / 3.6
                )
                if abs(live_flow - r["flow_lps"]) > 0.01:
                    raise ValueError("Reopened room airflow " + k)
                r["flow_lps"] = live_flow
        if "air_balance" in net:
            from .mixing import confirm

            confirm(net, bank["rooms"])
        original = bank.pop("performance")
        unit = next(u for u in air["units"] if u["id"] == bank["unit"])
        live = bank_graph.performance(
            net, air, unit, bank["supply_c"], bank["heat_supply_c"]
        )
        for s in "SE":
            actual = live["sides"][s]
            expected = original["sides"][s]
            if actual["paths"] != expected["paths"] or any(
                abs(actual["path_pa"][k] - v) > 0.02
                for k, v in expected["path_pa"].items()
            ):
                raise ValueError("Reopened pressure drift " + bank["tag"] + s)
        bank["revision"] = {k: original[k] for k in ("initial_pa", "changes")}
        if "loaded" in live:
            for side, state in live["loaded"]["sides"].items():
                prior = original["loaded"]["sides"][side]
                if (
                    state["terminal_lps"].keys() != prior["terminal_lps"].keys()
                    or abs(state["required_pa"] - prior["required_pa"]) > 0.02
                    or any(
                        abs(flow - items[mark]["airflow"] / 3.6) > 0.01
                        or abs(flow - prior["terminal_lps"][mark]) > 0.01
                        for mark, flow in state["terminal_lps"].items()
                    )
                ):
                    raise ValueError("Reopened filter duty drift " + bank["tag"] + side)
                bank["revision"].setdefault("initial_loaded_margin_pa", {})[side] = (
                    prior["initial_margin_pa"]
                )
        bank["performance"] = live
    from .bank_season import registers

    system_choice.check(model, banks)
    separate = bank_exhaust.review(plan, air, items)
    if separate:
        banks[0]["separate_fan_w"] = separate["clean_w"]
    settings = registers(banks, b["loads"])
    drainage = bank_drain.review(a, plan, b, receipt) if "condensate" in plan else None
    dx = {}
    if "heat_rejection" in b["shared_air"]:
        if not drainage or "heat_rejection" not in plan:
            raise ValueError("Missing paired heat rejection and drainage")
        dx = bank_dx.review(
            model, b, banks, plan, receipt["services"]["items"], separate=separate
        )
    elif "heat_rejection" in plan:
        raise ValueError("Unrequested DX connections")
    return dict(
        banks=banks,
        **(dict(separate_exhaust=separate) if separate else {}),
        **(dict(condensate=drainage) if drainage else {}),
        **(dict(heat_rejection=dx) if dx else {}),
        **(dict(seasonal_c=settings) if settings else {}),
        traced=len(labels),
        checked=len(items) + (receipt["services"]["editable"] if drainage else 0),
        openings=len(cuts),
        field_verified=False,
    )
