"""Count pair-hours and verify that the selected intake movement survived reopening."""

import math

import numpy as np

from . import wind_exposure


def counts(mark, position, source, weather, cooling):
    angles, speed = weather
    on = np.isin(np.arange(8760) % 24 + 1, source["hours"])
    move = on & (speed > 0)
    result = {}
    for name, body in source["bodies"].items():
        mask = cooling[name[1:]] if name.startswith("OAH") else on
        rows = []
        for shift in wind_exposure.SHIFTS:
            theta = np.deg2rad(angles + shift)
            row = wind_exposure.alignment(
                body, position, move, mask, -np.sin(theta), -np.cos(theta)
            )
            if row["aligned_h"] is None:
                if row["moving_h"]:
                    raise ValueError(
                        "Overlapping outdoor footprints " + name + " / " + mark
                    )
                continue
            rows.append(row["aligned_h"])
        if rows:
            result[name] = rows
    return result


def improvement(old, new):
    if old.keys() != new.keys() or not old:
        return 0
    if any(y > x for k in old for x, y in zip(old[k], new[k], strict=True)):
        return 0
    i = wind_exposure.SHIFTS.index(0)
    return sum(old[k][i] - new[k][i] for k in old)


def source_set(plan, sim):
    bodies = {
        k: net["nodes"][k]
        for k, net, _, _ in wind_exposure.hoods(plan, 0)
        if k.startswith("EA")
    }
    bodies.update(
        {
            o["outdoor"]: dict(xyz=o["xyz"], size=o["unit"]["size"])
            for o in plan["heat_rejection"]["pairs"].values()
        }
    )
    return dict(bodies=bodies, hours=sim["operating_hours"])


def confirm(live, sim, series, cooling, study):
    mark = study["hood"]
    circuit = live["separate_exhaust"]["circuits"][study["circuit"]]
    node = circuit["network"]["nodes"][mark]
    if (
        study["shifts_deg"] != list(wind_exposure.SHIFTS)
        or math.dist(node["xyz"], study["to_m"]) > 0.0002
        or study["wall"] != circuit["cut"]["guid"]
        or counts(mark, node, source_set(live, sim), series, cooling) != study["after"]
        or improvement(study["before"], study["after"]) != study["fewer_pair_hours"]
        or study["fewer_pair_hours"] <= 0
    ):
        raise ValueError(
            "Reopened intake differs from the selected weather study " + mark
        )
