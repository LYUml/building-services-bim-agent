"""Read-only fan check from the source curves, reopened branches and printed values."""

import math

from parity import require


def point(curve, volume, duty):
    """Solve each linear curve segment analytically after similarity scaling."""
    head = None
    speed = None
    for (q0, p0), (q1, p1) in zip(curve, curve[1:]):
        require(q1 > q0 >= 0 and p0 >= p1 >= 0, "Invalid pressure curve")
        slope = (p1 - p0) / (q1 - q0)
        intercept = p0 - slope * q0
        if q0 <= volume <= q1:
            head = intercept + slope * volume
        if intercept <= 0:
            continue
        linear = slope * volume
        ratio = (math.sqrt(linear**2 + 4 * intercept * duty) - linear) / (2 * intercept)
        if 0 < ratio <= 1 + 1e-9 and q0 - 1e-9 <= volume / ratio <= q1 + 1e-9:
            speed = ratio
    require(head is not None and speed is not None, "Fan extrapolation")
    return head, speed


def verify(source, elements, losses, selected, cells, fields):
    result = {}
    covered = set()
    require(
        set(cells) == {(k, v) for k in source["fans"] for v in ("clean", "loaded")},
        "Fan row coverage",
    )
    require(selected.keys() == source["fans"].keys(), "Selection receipt")
    notes = {}
    for name, group in sorted(source["fans"].items()):
        keys = group["circuits"]
        require(
            len(keys) in (1, 2)
            and not covered.intersection(keys)
            and group["pressure_basis"] == "path_total_pa"
            and group["control"] == "variable_speed_constant_volume"
            and group["rho"] == source["limits"]["rho"],
            "Fan linkage or basis " + name,
        )
        units = {source["circuits"][k]["unit"] for k in keys}
        require(len(units) == 1, "Different fan cabinets")
        unit = units.pop()
        if len(keys) == 2:
            require(
                set(keys)
                == {k for k, row in source["circuits"].items() if row["unit"] == unit}
                and sum(source["circuits"][k]["system"] in ("S", "EA") for k in keys)
                == 1,
                "Series fan bypass or mixing",
            )
        duties = [
            math.fsum(source["nodes"][m]["duty_m3h"] for m in losses[k]) for k in keys
        ]
        require(
            min(duties) > 0 and max(duties) - min(duties) < 1e-7, "Combined fan duty"
        )
        q = duties[0]
        covered.update(keys)
        clean = math.fsum(max(losses[k].values()) for k in keys)
        reserve = math.fsum(source["circuits"][k].get("reserve_pa", 0) for k in keys)
        option = selected[name]
        spec = group["options"][option]
        require(
            0 < spec["efficiency"] <= 1 and group["added_filter_pa"] >= 0,
            "Fan assumptions",
        )
        limits = spec["input_limit_w"] * spec["efficiency"] / (q / 3600)
        speeds = []
        points = {}
        for mode, pa in (
            ("clean", clean),
            ("loaded", clean + group["added_filter_pa"]),
        ):
            head, ratio = point(spec["curve"], q / 3600, pa)
            power = pa * (q / 3600) / spec["efficiency"]
            spare = min(head, limits) - reserve - pa
            require(
                spare >= -1e-6 and ratio >= spec["minimum_speed_ratio"] - 1e-8,
                "Fan speed or headroom " + name,
            )
            row = cells[name, mode]
            require(
                row[:5] == [name, unit, option, " + ".join(keys), mode]
                and row[9] == spec["basis"]
                and row[7].endswith("%")
                and abs(float(row[5]) - q) <= 0.051
                and abs(float(row[6]) - pa) <= 0.0051
                and abs(float(row[7][:-1]) - ratio * 100) <= 0.0501
                and abs(float(row[8]) - power) <= 0.0051,
                "Fan schedule " + name + " " + mode,
            )
            printed = row[:3] + row[4:]
            require(
                sum(
                    fields[i : i + len(printed)] == printed
                    for i, cell in enumerate(fields)
                    if cell == name
                )
                == 1,
                "Fan report " + name,
            )
            speeds.append(row[7])
            points[mode] = dict(electric_w=power, speed_ratio=ratio, pressure_pa=pa)
        margin = [head, limits, group["added_filter_pa"], reserve, spare]
        require(
            any(
                fields[i : i + 2] == [name, " + ".join(keys)]
                and all(
                    abs(float(v) - n) <= 0.0051
                    for v, n in zip(fields[i + 3 : i + 8], margin, strict=True)
                )
                for i in range(len(fields) - 7)
            ),
            "Reported fan limit " + name,
        )
        notes.setdefault(unit, source["nodes"][unit]["selection"])
        notes[unit] += (
            f" | {name} {option} {q:.1f} m3/h {'/'.join(speeds)} clean/loaded"
        )
        result[name] = dict(selected=option, volume_m3h=q, spare_pa=spare, **points)
    for unit, note in notes.items():
        require(
            elements[unit].get("comment") == note,
            "Reopened equipment control settings " + unit,
        )
    require(covered == losses.keys(), "Unverified fan circuit")
    return result
