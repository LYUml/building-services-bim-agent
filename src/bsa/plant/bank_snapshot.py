"""Recover comparable room duties and installed paths from a complete floor record.

Space GUIDs bind a room across issues. Lengths are metres, diameters are mm,
room duties are W, supply is L/s and branch records retain their original m3/h.
"""

import math

from .service_topology import handler_paths


def dx_detail(dx):
    return {
        k: dict(
            outdoor=v["outdoor"],
            model=v["unit"]["model"],
            valve=v["unit"]["valve"],
            position_m=[round(x, 5) for x in v["xyz"]],
            gas_od_mm=v["unit"]["gas_mm"],
            liquid_od_mm=v["unit"]["liquid_mm"],
            run_m=round(v["inventory"]["external_m"], 5),
            charge_kg=v["inventory"]["study_total_kg"],
            solver_limits_kw_th=v["unit"]["solver_limits_kw_th"],
            taps_m=[
                [round(n, 5) for n in v["lines"][side]["start"]] for side in ("G", "L")
            ],
        )
        for k, v in dx["pairs"].items()
    }


def number(value, scale=3):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Missing or nonfinite shared-air readback")
    return round(value, scale)


def xyz(points):
    return [number(v, 5) for v in points]


def path(bank, mark, side):
    return _path(bank, mark, side, handler_paths(bank["network"]))


def _path(bank, mark, side, routes):
    net = bank["network"]
    evaluation = bank["performance"]["sides"][side]
    runs = evaluation["paths"][mark]
    ducts = net["ducts"]
    if not runs or len(set(runs)) != len(runs):
        raise ValueError("Missing or cyclic shared route at " + mark)
    if routes.get(mark) != (side, list(runs)):
        raise ValueError("Shared pressure path differs from connected ducts at " + mark)
    branch = ducts[runs[-1]]
    if branch["system"] != side or branch["b" if side == "S" else "a"] != mark:
        raise ValueError("Shared terminal branch mismatch " + mark)
    return dict(
        mark=mark,
        side=side,
        position_m=xyz(net["nodes"][mark]["xyz"]),
        path_pa=number(evaluation["path_pa"][mark]),
        balance_pa=number(evaluation["balance_pa"][mark]),
        runs=[
            dict(
                mark=name,
                service=r["system"],
                start_m=xyz(r["start"]),
                end_m=xyz(r["end"]),
                diameter_mm=number(r["mm"]),
                flow_m3h=number(r["q"], 2),
                drop_pa=number(r["pa"]),
            )
            for name in runs
            for r in (ducts[name],)
        ],
    )


def requirements(duty, outdoor_lps):
    return dict(
        use=duty["program"]["use"],
        people=duty["program"]["people"],
        outdoor_lps=number(outdoor_lps),
        cooling_w=number(duty["cooling_w"]),
        heating_w=number(duty["heating_w"]),
    )


def details(model, live):
    """Work from restored model dimensions and simulated duties, keyed by IFC space."""
    annual = live["annual"]
    zones = annual["zones"]
    units = {}
    rooms = {}
    covered = set()
    for bank in live["banks"]:
        net = bank["network"]
        perf = bank["performance"]
        plant = perf["plant"]
        [mark] = [k for k, v in net["nodes"].items() if v["kind"] == "AHU"]
        if mark in units:
            raise ValueError("Repeated shared unit " + mark)
        units[mark] = dict(
            type=bank["unit"],
            position_m=xyz(net["nodes"][mark]["xyz"]),
            flow_m3h=number(plant["q"], 2),
            cooling_kw=number(plant["cooling_coil_kw"]),
            pressure_pa={s: number(v["required_pa"]) for s, v in perf["sides"].items()},
            critical={s: v["critical"] for s, v in perf["sides"].items()},
        )
        routes = handler_paths(net)
        if routes.keys() != net["roles"].keys():
            raise ValueError("Shared terminal assignments differ from connected ducts")
        paths = {}
        for side in ("S", "E"):
            for name in perf["sides"][side]["paths"]:
                if name in paths or net["roles"].get(name) not in bank["rooms"]:
                    raise ValueError("Unknown or repeated terminal " + name)
                paths[name] = _path(bank, name, side, routes)
        if paths.keys() != net["roles"].keys():
            raise ValueError("Incomplete shared terminal coverage")
        for key, r in bank["rooms"].items():
            room = model["ifc_rooms"][r["id"]]
            guid = room["guid"]
            if not guid or guid in rooms or key in covered or key not in zones:
                raise ValueError("Missing or repeated source room " + r["id"])
            covered.add(key)
            a = zones[key]
            d = r["duty"]
            programme = d["program"]
            if (
                a["unit"] != mark
                or a["people"] != programme["people"]
                or abs(a["outdoor_lps"] - programme["outdoor_lps"]) > 0.01
                or abs(a["supply_lps"] - r["flow_lps"]) > 0.01
            ):
                raise ValueError("Annual duties differ from reopened design " + key)
            trace = [
                paths[name] for name, owner in net["roles"].items() if owner == key
            ]
            for side in ("S", "E"):
                flows = [t["runs"][-1]["flow_m3h"] for t in trace if t["side"] == side]
                if (
                    len(flows) != r["count"]
                    or not flows
                    or min(flows) <= 0
                    or abs(sum(flows) - 3.6 * r["flow_lps"]) > 0.01 * len(flows) + 0.01
                ):
                    raise ValueError("Terminal readback differs from room duty " + key)
            rooms[guid] = dict(
                room=room["number"],
                key=key,
                requirements=requirements(d, a["outdoor_lps"]),
                unit=mark,
                unit_type=bank["unit"],
                control=dict(
                    **(dict(startup=bank["startup"]) if "startup" in bank else {}),
                    **(dict(prestart=bank["prestart"]) if "prestart" in bank else {}),
                    **(
                        dict(coil_contact=bank["coil_contact"])
                        if "coil_contact" in bank
                        else {}
                    ),
                    reset=bank.get("reset", "centre"),
                    winter_limit=bank.get("winter_limit"),
                    trim=bank.get("trim_target", {}).get(key),
                    seasonal=bank.get("seasonal_trim", {}).get(key),
                ),
                pairs=r["count"],
                terminal=r["terminal"]["model"],
                trim_w=number(a["trim_w"]),
                supply_lps=number(a["supply_lps"], 2),
                reach_fraction=number(r["coverage"], 5),
                available_m=number(r["free_m"], 4),
                nc_bound=r["terminal"]["nc_bound"],
                routes=sorted(trace, key=lambda x: (x["side"], x["position_m"])),
                comfort=number(a["comfort"]["fraction"], 6),
                sensitivity=number(a["sensitivity"]["fraction"], 6),
                unmet_h=number(a["unmet_h"], 4),
            )
    if covered != zones.keys() or not rooms or annual["systems"].keys() != units.keys():
        raise ValueError("Incomplete annual room or unit coverage")
    return dict(
        rooms=rooms,
        units=units,
        **(
            {"separate_exhaust": exhaust_details(live["separate_exhaust"])}
            if "separate_exhaust" in live
            else {}
        ),
        **(
            dict(
                combined_peak_dba=number(
                    live["heat_rejection"]["combined"]["peak_dba"], 5
                )
            )
            if "combined" in live.get("heat_rejection", {})
            else {}
        ),
        **(
            dict(
                pairs=dx_detail(live["heat_rejection"]),
                peak_dba=number(live["heat_rejection"]["acoustics"]["peak_dba"], 5),
            )
            if "heat_rejection" in live
            else {}
        ),
        **(
            dict(
                drains={
                    tag: dict(
                        pipe=v["pipe"],
                        receiver=v["receiver"],
                        start_m=xyz(v["start"]),
                        end_m=xyz(v["end"]),
                        fall_mm=number(v["fall_mm"]),
                        bore_mm=number(v["bore_mm"]),
                        bound_lph=number(v["duty_lph"]),
                        capacity_lph=number(v["half_full_lph"]),
                        peak_lph=number(v["peak_lph"]),
                        annual_kg=number(v["annual_kg"]),
                    )
                    for tag, v in live["condensate"]["lines"].items()
                }
            )
            if "condensate" in live
            else {}
        ),
        hvac_kwh=number(annual["hvac_kwh"], 2),
        peak_hour_kw=number(annual["hvac_peak_hour_kw"], 3),
        openings=live["openings"],
    )


def exhaust_details(system):
    details = {}
    for tag, c in system["circuits"].items():
        e = c["entry"]
        guid = e["guid"]
        p = system["transfers"].get(guid, {})
        details[guid] = dict(
            room=e["room"],
            service=e["code"],
            lps=number(e["lps"]),
            donor=p.get("donor"),
            door=p.get("transfer", {}).get("door"),
            free_cm2=p.get("transfer", {}).get("required_free_cm2"),
            fan=c["duty"]["fan"],
            duty_pa=number(c["duty"]["required_pa"]),
            loaded_pa=number(c["duty"]["loaded_pa"]),
            margin_pa=number(c["duty"]["margin_pa"]),
            mm=number(c["network"]["ducts"]["B" + tag]["mm"]),
            nodes={k: xyz(n["xyz"]) for k, n in c["network"]["nodes"].items()},
            opening=c["cut"],
        )
    return details
