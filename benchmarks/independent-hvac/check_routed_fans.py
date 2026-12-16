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


def verify(source, elements, losses, selected, cells, fields, *, humidity=None):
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
    coils = {
        t["intake"]: t["coil"]
        for t in source.get("controls", {}).values()
        if "coil" in t
    }
    require(coils.keys() <= notes.keys(), "Unidentified annual intake")
    for unit, note in notes.items():
        if unit in coils:
            note += " | Coil " + coils[unit]
        if unit in source.get("controls", {}):
            t = source["controls"][unit]
            note += f" | Summer {t['summer']:.2f} Winter {t['winter']:.2f} C"
            if "dry_rh" in t:
                require(humidity is not None, "Undeclared cabinet reheat")
                w = humidity["integrated_w"][source["nodes"][unit]["selection"]]
                note += f" | Dry {t['dry_rh']:.1f}% RH Electric {w:.1f} W"
        require(
            elements[unit].get("comment") == note,
            "Reopened equipment control settings " + unit,
        )
    require(covered == losses.keys(), "Unverified fan circuit")
    return result


def _interp(points, q):
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 - 1e-10 <= q <= x1 + 1e-10:
            return (y1 * (q - x0) + y0 * (x1 - q)) / (x1 - x0)
    raise ValueError("Unsupported flow in operating-point check")


def _matches(values, expected):
    return set(values) == set(expected) and all(
        abs(values[k] - v) < 2e-5 for k, v in expected.items()
    )


def _tree(source, key, losses, elements, flows, evidence, hydraulic):
    cfg = source["circuits"][key]
    index = "b" if cfg["system"] in ("S", "EA") else "a"
    back = "a" if index == "b" else "b"
    paths = {}
    need = {m: 0 for m in cfg["ducts"]}
    for end in losses:
        mark = end
        path = []
        while mark != cfg["unit"]:
            (run,) = [k for k, d in cfg["ducts"].items() if d[index] == mark]
            require(run not in path, "Cyclic branch " + run)
            path.append(run)
            need[run] += flows[end]
            mark = cfg["ducts"][run][back]
        paths[end] = path
    rates = math.fsum(flows[m] for m in losses)
    design = math.fsum(source["nodes"][m]["duty_m3h"] for m in losses)
    require(
        _matches(need, evidence["duct_m3h"]) and abs(rates - evidence["q_m3h"]) < 2e-5,
        "Duct totals " + key,
    )
    drops = {}
    for mark, q in need.items():
        item = elements[mark]
        _, drops[mark] = hydraulic(
            item["connectors"][0]["diameter_mm"],
            item["length_m"],
            q,
            cfg["ducts"][mark]["k"],
            source["limits"],
        )
    expected = {}
    for mark, path in paths.items():
        n = source["nodes"][mark]
        ratio = flows[mark] / n["duty_m3h"]
        require(0 < ratio <= 1 + 1.0e-9, "Unexpected branch gain " + mark)
        loss = (
            _interp(n["loss_curve"]["points"], flows[mark])
            if "loss_curve" in n
            else n["loss_pa"] * ratio**2
        )
        trim = (max(losses.values()) - losses[mark]) * ratio**2
        expected[mark] = (
            math.fsum(drops[m] for m in path)
            + cfg["fixed_pa"] * (rates / design) ** 2
            + loss
            + trim
        )
    require(
        _matches(expected, evidence["path_pa"])
        and max(expected.values()) - min(expected.values()) < 2e-5,
        "Unequal branch pressures " + key,
    )
    return rates, max(expected.values())


def response(source, elements, losses, fans, plan, receipt, fields, hydraulic):
    """Test the numerical solution against the reopened geometry without a fitter."""
    registered = {}
    require(
        fans.keys() == receipt.keys() == plan.keys(),
        "Incomplete fan response inventory",
    )
    for tag, fan in fans.items():
        group = source["fans"][tag]
        option = group["options"][fan["selected"]]
        keys = group["circuits"]
        q = fan["volume_m3h"]
        trial = plan[tag]
        expected = {
            mark: source["nodes"][mark]["duty_m3h"] for k in keys for mark in losses[k]
        }
        require(
            trial["field_verified"] is False
            and receipt[tag]["field_verified"] is False
            and trial["status"] == receipt[tag]["status"],
            "Fan response scope " + tag,
        )
        require(
            trial["boundary"] == ("series" if len(keys) == 2 else "fixed_plenum"),
            "Fan boundary " + tag,
        )
        solved = trial["status"] in ("solved", "no_increment")
        modes = ["clean", "reset"]
        if solved:
            modes.append("unchanged_speed")
        else:
            require(
                trial["status"] == "pending"
                and "unchanged_speed" not in trial
                and trial["reason"] in fields
                and receipt[tag]["minimum_fraction"] is None,
                "Missing response status " + tag,
            )
        for mode in modes:
            operating = trial[mode]
            flows = operating["terminal_m3h"]
            require(
                set(flows) == set(expected) and set(keys) == set(operating["circuits"]),
                "Flow inventory " + tag,
            )
            if mode != "unchanged_speed":
                require(_matches(flows, expected), "Controlled volume " + tag)
            speeds = fan["loaded" if mode == "reset" else "clean"]["speed_ratio"]
            total = operating["q_m3h"]
            pressure = 0
            for key in keys:
                actual, head = _tree(
                    source,
                    key,
                    losses[key],
                    elements,
                    flows,
                    operating["circuits"][key],
                    hydraulic,
                )
                require(abs(total - actual) < 2.0e-5, "Common fan volume " + tag)
                pressure += head
            extra = (
                0 if mode == "clean" else group["added_filter_pa"] * (total / q) ** 2
            )
            head = _interp(option["curve"], total / 3600 / speeds) * speeds**2
            electric = head * total / 3600 / option["efficiency"]
            require(
                abs(pressure + extra - head) < 5.0e-5
                and abs(operating["speed_ratio"] - speeds) < 1.0e-7
                and abs(operating["fan_pa"] - head) < 2.0e-5
                and abs(operating["filter_pa"] - extra) < 2.0e-5
                and abs(operating["electric_w"] - electric) < 2.0e-5,
                "Fan pressure or power " + tag,
            )
        if solved:
            minimum = min(flows[m] / expected[m] for m in flows)
            if trial["status"] == "solved":
                worst = min(sorted(flows), key=lambda m: flows[m] / expected[m])
                require(
                    trial["worst"] == receipt[tag]["worst"] == worst,
                    "Lowest retained fraction " + tag,
                )
            else:
                require(
                    group["added_filter_pa"] == 0 and _matches(flows, expected),
                    "Unloaded response " + tag,
                )
            require(
                abs(minimum - receipt[tag]["minimum_fraction"]) < 1e-7
                and trial["input_over_limit"]
                == receipt[tag]["input_over_limit"]
                == (electric > option["input_limit_w"] + 1.0e-7),
                "Response limits " + tag,
            )
        if "minimum_retained_fraction" in group:
            limit = group["minimum_retained_fraction"]
            require(
                type(limit) in (int, float)
                and 0 < limit <= 1
                and solved
                and not trial["input_over_limit"]
                and minimum >= limit - 1e-9,
                "Minimum loaded terminal delivery " + tag,
            )
            lowest = min(sorted(flows), key=lambda m: flows[m] / expected[m])
            boundary = [
                tag,
                source["circuits"][keys[0]]["unit"],
                fan["selected"],
                lowest,
                f"{limit:.3%}",
                f"{minimum:.3%}",
                f"{100 * (minimum - limit):+.3f}",
            ]
            require(
                sum(
                    fields[i : i + 7] == boundary
                    for i, t in enumerate(fields)
                    if t == tag
                )
                == 1,
                "Minimum delivery report " + tag,
            )
        line = [
            tag,
            trial["boundary"].replace("_", " "),
            f"{fan['clean']['speed_ratio']:.1%}",
            f"{fan['loaded']['speed_ratio']:.1%}",
        ]
        if solved:
            label = (
                "No increment"
                if trial["status"] == "no_increment"
                else ("Input limit exceeded" if trial["input_over_limit"] else "Solved")
            )
            point = trial["unchanged_speed"]
            line.extend([f"{point['fan_pa']:.2f}", f"{point['electric_w']:.2f}", label])
        else:
            line.extend(["-", "-", trial["reason"]])
        require(
            sum(fields[i : i + 7] == line for i, t in enumerate(fields) if t == tag)
            == 1,
            "Unchanged speed report " + tag,
        )
        for m, target in expected.items():
            duty = f"{target:.1f}"
            values = ["pending", "-"]
            if solved:
                fraction = flows[m] / target
                require(abs(trial["retained"][m] - fraction) < 1e-8, "Retention " + m)
                values = [f"{flows[m]:.1f}", f"{fraction:.2%}"]
            row = [
                tag,
                m,
                source["nodes"][m].get("loss_curve", {}).get("basis", "quadratic"),
                duty,
                *values,
                duty,
            ]
            require(
                sum(fields[i : i + 7] == row for i, t in enumerate(fields) if t == tag)
                == 1,
                "Branch response report " + m,
            )
        registered[tag] = dict(
            status=trial["status"],
            ends=len(expected),
            minimum_fraction=minimum if solved else None,
        )
    return registered
