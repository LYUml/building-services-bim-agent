"""Periodic design days. Returned thermal loads are watts, never electrical input."""

import math
from .physics import Zone, GetSatVapPres, GetHumRatioFromVapPres, GetMoistAirEnthalpy


def validate(b):
    a, l, w = b["air"], b["loads"], b["water"]
    for table in [b["supply_m3h"], b["extract_m3h"], b["products"]["hrv_m3h_at_200pa"]]:
        if not table or not all(0 < x < 1e6 for x in table.values()):
            raise ValueError("Invalid design duty")
    if set(b["supply_m3h"]) & set(b["extract_m3h"]):
        raise ValueError("Ambiguous use")
    for k in ("summer_c", "winter_c", "gains_fraction"):
        q = l[k]
        if len(q) != 24 or not all(
            math.isfinite(x)
            and (0 <= x <= 1 if k == "gains_fraction" else -80 <= x <= 70)
            for x in q
        ):
            raise ValueError("Invalid hourly " + k)
    if (
        not l["indoor_heat_c"] < l["indoor_cool_c"]
        or not all(0 <= l[x + "_rh"] <= 1 for x in ["indoor", "summer", "winter"])
        or not 0 <= a["hr_sensible_fraction"] <= 1
    ):
        raise ValueError("Invalid design state")
    for d in (a, l, w):
        for k, x in d.items():
            if isinstance(x, (float, int)) and (
                not math.isfinite(x) or (x < 0 and not k.endswith("_c"))
            ):
                raise ValueError("Invalid " + k)
    for d in (a, w):
        if not d["inside_mm"] or any(not 0 < x < 1000 for x in d["inside_mm"]):
            raise ValueError("Invalid bore")
    if (
        min(
            a["rho"],
            w["rho"],
            a["cp"],
            w["cp"],
            w["heat_delta_k"],
            w["cool_delta_k"],
            a["max_branch_m3h"],
            a["edge_m"],
            a["spacing_m"],
            a["hub_clear_m"],
        )
        <= 0
        or l["coil_margin"] < 1
    ):
        raise ValueError("Invalid physical bounds")


def air_duties(rooms, b):
    sides = {}
    for role, table in [("S", b["supply_m3h"]), ("E", b["extract_m3h"])]:
        sides[role] = {
            r["id"]: max(
                table[r["kind"]],
                r["p"].area * b["air"]["area_m3h_m2"] if role == "S" else 0,
            )
            for r in rooms
            if r["kind"] in table
        }
    duty = max(sum(x.values()) for x in sides.values())
    return {
        k: (role, duty * v / sum(group.values()))
        for role, group in sides.items()
        for k, v in group.items()
    }


def latent(t, rh, params, mass):
    pressure = params["pressure_pa"]
    indoor = params["indoor_cool_c"]

    def h(x, y):
        w = GetHumRatioFromVapPres(y * GetSatVapPres(x), pressure)
        return GetMoistAirEnthalpy(indoor, w)

    return mass * max(0, h(t, rh) - h(indoor, params["indoor_rh"]))


def incident(hour, windows, l):
    angle = math.pi * (hour - 6) / 12
    if not 0 < angle < math.pi:
        return 0
    return (
        l["shgc"]
        * math.sin(angle)
        * sum(
            w["m2"]
            * (
                l["summer_diffuse_peak_w_m2"]
                + l["summer_facade_peak_w_m2"]
                * max(0, w["east"] * math.cos(angle) - w["north"] * math.sin(angle))
            )
            for w in windows
        )
    )


def solve(r, faces, flow, base, roof, b):
    l = b["loads"]
    a = b["air"]
    area = r["p"].area
    gl = sum(w["m2"] for w in faces["windows"])
    facade = faces["facade_m"] * r["h"]
    opaque = l["u_wall"] * max(0, facade - gl) + area * (
        base * l["u_base"] + roof * l["u_roof"]
    )
    infiltration = area * r["h"] * l["infiltration_ach"]
    air = (
        a["rho"]
        * a["cp"]
        * (infiltration + (1 - a["hr_sensible_fraction"]) * flow)
        / 3600
    )
    mass = a["rho"] * (infiltration + flow) / 3600
    z = Zone(
        area,
        2 * area + r["p"].length * r["h"],
        l["mass_j_m2k"] * area,
        opaque,
        l["u_window"] * gl,
        air,
    )
    hours = []
    for season in ("summer", "winter"):
        conditions = []
        for hour, t in enumerate(l[season + "_c"]):
            people = area * l["gains_fraction"][hour]
            sun = incident(hour, faces["windows"], l) if season == "summer" else 0
            wet = people * l["internal_latent_w_m2"] + latent(
                t, l[season + "_rh"], l, mass
            )
            conditions.append((t, people * l["internal_sensible_w_m2"], sun, wet))
        prev = l["indoor_cool_c"] if season == "summer" else l["indoor_heat_c"]
        for day in range(60):
            start = prev
            rows = []
            for t, g, s, wet in conditions:
                args = (prev, t, g, s)
                free = z.step(*args, 0)
                target = max(l["indoor_heat_c"], min(l["indoor_cool_c"], free))
                demand = 0.0
                if free != target:
                    test = z.step(*args, 10 * area)
                    z.calc_energy_demand_unrestricted(10 * area, target, free, test)
                    demand = z.energy_demand_unrestricted
                    z.step(*args, demand)
                rows.append(
                    [
                        round(x, 4)
                        for x in (
                            max(-demand, 0),
                            wet if season == "summer" else 0,
                            max(demand, 0),
                        )
                    ]
                )
                prev = z.t_m_next
            if abs(prev - start) < 0.0001:
                break
        else:
            raise ValueError("Design day did not converge " + r["id"])
        hours += rows
    peaks = [max(q) for q in zip(*hours)]
    cool = max(x + y for x, y, h in hours)
    water = b["water"]
    available = b["products"]["fcu_sensible_latent_heat_kw"]
    valid = [
        name
        for name, cap in available.items()
        if len(cap) == 3
        and all(1000 * x >= y * l["coil_margin"] for x, y in zip(cap, peaks))
    ]
    selected = min(valid, key=lambda k: sum(available[k]), default=None)
    water_l_s = (
        1000
        * l["coil_margin"]
        * max(cool / water["cool_delta_k"], peaks[2] / water["heat_delta_k"])
        / (water["rho"] * water["cp"])
    )
    return dict(
        exposure=faces,
        area_m2=round(area, 4),
        glass_m2=round(gl, 4),
        base=base,
        roof=roof,
        peaks_w=peaks,
        cooling_w=round(cool, 3),
        fcu=selected,
        water_ls=round(water_l_s, 7),
        all_air_m3h=round(
            max(peaks[0], peaks[2])
            * 3600
            / (a["cp"] * a["rho"] * l["air_only_delta_k"]),
            3,
        ),
        hourly_w=hours,
        review=["Glazing larger than inferred facade"] if gl > facade + 0.1 else [],
    )


def aggregate(loads):
    if not loads:
        return {}
    total = [
        [round(sum(v), 3) for v in zip(*hour)]
        for hour in zip(*(r["hourly_w"] for r in loads))
    ]
    cool = [s + l for s, l, h in total]
    heat = [h for s, l, h in total]
    return dict(
        peak_cooling_w=max(cool),
        peak_heat_w=max(heat),
        noncoincident_cooling_w=sum(r["cooling_w"] for r in loads),
        summer_cooling_kwh_th=sum(cool[:24]) / 1000,
        winter_heat_kwh_th=sum(heat[24:]) / 1000,
        sensible_changeover_conflicts=[
            i for i, (s, l, h) in enumerate(total) if s and h
        ],
        hourly_w=total,
    )
