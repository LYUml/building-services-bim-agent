"""Pressure and space allowance for optional electric terminal trim heat."""

import math
from .wenta import number


def validate(spec):
    if not (
        isinstance(spec, dict)
        and spec.get("basis") in ("assumption", "brief", "catalogue")
        and isinstance(spec.get("source"), str)
        and spec["source"].strip()
        and len(spec["size_m"]) == 3
    ):
        raise ValueError("Identify electric terminal allowance and source")
    for k in ("each_w", "loss_pa", "min_ms", "straight_diameters", "max_outlet_c"):
        number(spec[k], k, positive=True)
    for x in spec["size_m"]:
        number(x, "Electric heater size", positive=True)


def install(net, spec, rows, targets, air):
    """Split the physical runout and keep B as the duct entering the diffuser."""
    from .pressure import resized

    validate(spec)
    if not targets <= set(rows):
        raise ValueError("Unknown branch for trim heat")
    dx, dy, dz = spec["size_m"]
    ducts = net["ducts"]
    for terminal, k in net["roles"].items():
        if k not in targets or not terminal.startswith("S"):
            continue
        key = "B" + terminal
        d = ducts[key]
        tag = "HT" + terminal[1:]
        spool = (d["m"] - dy) / 2
        diameter = d["mm"] / 1000
        if (
            spool < max(0.14, diameter * spec["straight_diameters"])
            or min(dx, dz) < diameter + 0.024
            or d["velocity_ms"] < spec["min_ms"]
            or d["role"] != "runout"
            or d["mm"] != rows[k]["terminal"]["mm"]
        ):
            raise ValueError("Terminal heater fit or air speed " + terminal)
        centre = [
            round((u + v) / 2, 6) for u, v in zip(d["start"], d["end"], strict=True)
        ]
        if abs(d["end"][1] - d["start"][1] - d["m"]) > 1e-6:
            raise ValueError("Unexpected branch direction " + terminal)
        before, after = centre[:], centre[:]
        before[1] = round(before[1] - dy / 2, 6)
        after[1] = round(after[1] + dy / 2, 6)
        net["nodes"][tag] = dict(
            floor=0,
            angle=0.0,
            xyz=centre,
            size=list(spec["size_m"]),
            kind="heater",
            selection="Electric %g W / %g Pa" % (spec["each_w"], spec["loss_pa"]),
            heater_w=spec["each_w"],
            room=k,
            terminal=terminal,
            loss_pa=spec["loss_pa"],
        )
        ducts["U" + terminal] = resized(
            dict(d, b=tag, end=before, m=math.dist(d["start"], before)), d["mm"], air
        )
        ducts[key] = resized(
            dict(d, a=tag, start=after, m=math.dist(after, d["end"])), d["mm"], air
        )
        net["end_losses"][terminal] += spec["loss_pa"]
    got = {key for key, n in net["nodes"].items() if n["kind"] == "heater"}
    want = {
        "HT" + k[1:] + chr(i + 65) for k in targets for i in range(rows[k]["count"])
    }
    if not got or want != got:
        raise ValueError("Incomplete terminal heater inventory")
