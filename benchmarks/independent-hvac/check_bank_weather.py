"""Separate read-only checks for the KIT weather and equal-duty intake study."""

from collections import Counter
import csv
import math
import re

import ezdxf
import numpy as np
from check_program import read, require, sha

SHIFTS = [-10, -5, 0, 5, 10]


def without(obj, *keys):
    return {k: v for k, v in obj.items() if k not in keys}


def moved(before, after, delta):
    return len(before) == len(after) == len(delta) == 3 and all(
        abs(y - x - d) < 1e-7 for x, y, d in zip(before, after, delta, strict=True)
    )


def handoff(root, rec):
    """Reconcile a saved proposal before checking the preceding control selection."""
    actual = read(root / "plan.json")
    info = rec.get("intake_study", {})
    name = rec["selected"]
    if name != "intake":
        require(info.get("status") != "selected", "unissued relocation")
        return name, actual
    parent = info["parent"]
    require(
        info["status"] == "selected"
        and rec["attempts"][name]["parent"] == parent
        and re.fullmatch("[a-z][a-z-]{0,31}", parent)
        and parent != name
        and info["shifts_deg"] == SHIFTS
        and info["site_verified"] is False,
        "intake origin",
    )
    source = root / "study"
    for k in (parent, name):
        require(
            sha(source / (k + ".json")) == rec["attempts"][k]["proposal"],
            "exposure proposal",
        )
    before = read(source / (parent + ".json"))
    require(
        read(source / "intake.json") == actual
        and without(before, "separate_exhaust", "heat_rejection")
        == without(actual, "separate_exhaust", "heat_rejection")
        and read(source / parent / "balance.json")
        == read(source / name / "balance.json"),
        "changed plant or annual duty",
    )
    a, b = before["heat_rejection"], actual["heat_rejection"]
    require(
        without(a, "combined") == without(b, "combined"), "other outdoor plant moved"
    )
    values = [
        {w["id"]: w["total_dba"] for w in d["combined"]["windows"]} for d in (a, b)
    ]
    a, b = values
    require(
        a.keys() == b.keys()
        and abs(max(b[k] - a[k] for k in a) - info["max_receiver_delta_db"]) < 1e-8
        and info["max_receiver_delta_db"] <= 0.01,
        "window check",
    )
    tag = info["circuit"]
    a, b = before["separate_exhaust"], actual["separate_exhaust"]
    require(
        without(a, "circuits", "attempts") == without(b, "circuits", "attempts")
        and without(a["circuits"], tag) == without(b["circuits"], tag),
        "other exhaust duty",
    )
    a, b = a["circuits"][tag], b["circuits"][tag]
    require(
        without(a, "network", "cut") == without(b, "network", "cut")
        and without(a["cut"], "centre_m") == without(b["cut"], "centre_m")
        and a["entry"]["code"] == "S"
        and a["entry"]["hood"] == info["hood"]
        and a["cut"]["guid"] == info["wall"],
        "changed wall or fan duty",
    )
    x, y = info["from_m"], info["to_m"]
    delta = [v - u for u, v in zip(x, y, strict=True)]
    require(
        abs(math.dist(x, y) - info["travel_m"]) < 1e-8
        and info["travel_m"] > 0
        and abs(delta[a["cut"]["axis"]]) + abs(delta[2]) < 1e-8
        and moved(a["cut"]["centre_m"], b["cut"]["centre_m"], delta)
        and a["network"]["nodes"][info["hood"]]["xyz"] == x
        and b["network"]["nodes"][info["hood"]]["xyz"] == y,
        "wall translation",
    )
    for group, points in (("ducts", ("start", "end")), ("nodes", ("xyz", "label"))):
        left, right = a["network"][group], b["network"][group]
        require(left.keys() == right.keys(), "changed components")
        for key, v in left.items():
            w = right[key]
            require(
                v.keys() == w.keys()
                and without(v, *points) == without(w, *points)
                and all(moved(v[t], w[t], delta) for t in points if t in v),
                "unreported movement " + key,
            )
    return parent, before


def sector(src, receiver, bearing, shift):
    """Compute angular half-aperture instead of testing a perpendicular vector."""
    x, y, z = [a - b for a, b in zip(src[0], receiver[0], strict=True)]
    d = math.hypot(x, y)
    r = src[1] + receiver[1]
    if not bearing.size or r >= d:
        return None
    mid = math.degrees(math.atan2(x, y))
    limit = math.degrees(math.asin(r / d))
    errors = (bearing + shift - mid + 180) % 360 - 180
    return int(np.count_nonzero(np.abs(errors) <= limit + 1e-8))


def openings(capture, data, live, air, pressure):
    from check_shared_margin import check_bank

    raw = read(capture / "services.json")["elements"]
    devices = {v["mark"]: v for v in raw if v["mark"]}
    margins = {}
    for unit in live["banks"]:
        _, _, sides = check_bank(air, unit)
        for tag, row in sides.items():
            hood = ("EA" if tag.endswith("/E") else "OA") + unit["tag"]
            margins[hood] = (row[-1], row[-2])
    for item in live["separate_exhaust"]["circuits"].values():
        duty = item["duty"]
        margins[item["entry"]["hood"]] = (
            duty["available_pa"] - duty["reserve_pa"] - duty["loaded_pa"],
            duty["reserve_pa"],
        )
    require(margins.keys() == data["openings"].keys(), "outdoor mark coverage")
    bodies = {}
    for key, (margin, reserve) in margins.items():
        node = devices[key]
        [port] = node["connectors"]
        center = node["origin_m"]
        record = data["openings"][key]
        size = 2 * math.dist(center, port["origin_m"])
        v = port["flow_m3h"] / 900 / math.pi / (port["diameter_mm"] / 1000) ** 2
        require(
            port["physically_connected"]
            and port["shape"] == "Round"
            and v > 0
            and port["direction"] == ("In" if key.startswith("EA") else "Out")
            and record["role"] == key[:2]
            and math.dist(center, record["xyz"]) < 0.0002
            and all(abs(n - size) < 0.0002 for n in record["size"])
            and abs(port["diameter_mm"] - record["duct_mm"]) < 0.001
            and abs(port["flow_m3h"] / 3.6 - record["flow_lps"]) < 0.001
            and abs(v - record["duct_ms"]) < 0.0001,
            "native weather duct " + key,
        )
        require(
            abs(margin - record["spare_pa"]) < 0.001
            and reserve == record["reserve_pa"]
            and sum(p > margin + 1e-7 for p in pressure) == record["over_spare_h"]
            and sum(p > margin + reserve + 1e-7 for p in pressure)
            == record["over_limit_h"],
            "station pressure " + key,
        )
        bodies[key] = (center, size / math.sqrt(2))
    for tag, item in live["heat_rejection"]["pairs"].items():
        key = "O" + tag
        center = devices[key]["origin_m"]
        require(math.dist(center, item["xyz"]) < 0.0002, "outdoor origin " + key)
        bodies[key] = (center, math.hypot(*item["unit"]["size"][:2]) / 2)
    return bodies


def check_velocity(notes, expected):
    """Tie each outside duty to the actual label, including repeated values."""
    found = Counter()
    for x, y, name in notes:
        if name not in expected:
            continue
        entry = expected[name]
        found[name] += 1
        for drop, label in [
            (18, f"D{entry['duct_mm']:.0f}"),
            (28, f"{entry['flow_lps']:.1f} L/s"),
            (35, f"Duct {entry['duct_ms']:.2f} m/s"),
        ]:
            require(
                [
                    t
                    for u, v, t in notes
                    if abs(u - x) < 0.01 and abs(v - y + drop) < 0.01
                ]
                == [label],
                "schematic duty " + name,
            )
    require(
        sum(found.values())
        == sum(t.startswith("Duct ") and t.endswith(" m/s") for _, _, t in notes),
        "orphan speed",
    )
    return found


def circuit_geometry(doc, devices, circuit):
    """Compare the real native end points to the moved branch on the plan."""

    def rectangle(layer, centre, a, b, name):
        expected = [
            (centre[0] * 1000 + dx * a / 2, centre[1] * 1000 + dy * b / 2)
            for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]
        require(
            sum(
                any(
                    all(
                        math.dist(p, q) < 0.2
                        for p, q in zip(expected, ring[i:] + ring[:i], strict=True)
                    )
                    for ring in [pts, pts[::-1]]
                    for i in range(4)
                )
                for pts in shapes.get(layer, [])
            )
            == 1,
            "M-301 position or section " + name,
        )

    shapes = {}
    for e in doc.query("LWPOLYLINE"):
        if e.closed and len(e) == 4 and not e.has_arc:
            shapes.setdefault(e.dxf.layer, []).append(list(e.get_points("xy")))
    network = circuit["network"]
    for group in ("nodes", "ducts"):
        for key in network[group]:
            dev = devices[key]
            ports = dev["connectors"]
            if group == "nodes":
                xyz = dev["origin_m"]
                span = 2000 * math.dist(xyz, ports[0]["origin_m"])
                require(
                    math.dist(xyz, network[group][key]["xyz"]) < 0.0002,
                    "make-up body " + key,
                )
                rectangle("H-UNIT", xyz, span, span, key)
            else:
                left, right = ports
                u, v = left["origin_m"], right["origin_m"]
                common = left["diameter_mm"]
                wide, high = [
                    abs(x - y) * 1000 for x, y in zip(u[:2], v[:2], strict=True)
                ]
                require(
                    min(wide, high) < 0.2
                    and max(wide, high) > 0.2
                    and common == right["diameter_mm"],
                    "make-up duct " + key,
                )
                rectangle(
                    "H-SUPPLY",
                    [(x + y) / 2 for x, y in zip(u, v, strict=True)],
                    wide if wide > high else common,
                    high if high > wide else common,
                    key,
                )
    return len(network["nodes"]) + len(network["ducts"])


def exposure_note(labels):
    selected = [e for e in labels if "Confirm grille free areas" in e.text]
    require(len(selected) == 1, "speed basis")
    note = selected[0]
    require(
        53 <= note.insert.y and note.insert.y + note.height <= 98,
        "duct speed note outside field checks",
    )


def check_opening_table(doc, circuit):
    cut = circuit["cut"]
    key = circuit["entry"]["terminal"]
    cells = [
        (v.dxf.insert.x, v.dxf.insert.y, v.dxf.text)
        for v in doc.query("TEXT")
        if v.dxf.layer == "H-NOTE"
    ]
    expected = [
        cut["wall"],
        f"{cut['opening_m'] * 1000:g}",
        *(f"{n * 1000:.1f}" for n in cut["centre_m"]),
        f"{cut['depth_m'] * 1000:g}",
    ]
    rows = [
        [t for _, v, t in sorted(cells) if abs(v - y) < 0.1]
        for _, y, t in cells
        if t == key
    ]
    require(
        sum(
            len(row) == 17
            and row[0] == key
            and row[4] == circuit["entry"]["hood"]
            and row[-6:] == expected
            for row in rows
        )
        == 1,
        "M-301 wall opening coordinates " + key,
    )


def drawings(root, capture, live):
    data = live["weather_review"]
    issue = read(root / "issue.json")
    native = read(capture / "reopen.json")
    expected = {
        prefix + bank["tag"]: data["openings"][prefix + bank["tag"]]
        for bank in live["banks"]
        for prefix in ("OA", "EA")
    }
    found = Counter()
    parts = 0
    for name, digest in issue["sha256"].items():
        if name != "M-301" and not re.fullmatch("M-2[0-9][0-9]", name):
            continue
        [record] = [r for r in native["sheets"] if r["sha256"] == digest]
        path = (capture / record["export"]).resolve()
        require(
            path.is_relative_to(capture.resolve())
            and sha(path) == record["export_sha256"],
            "schematic " + name,
        )
        doc = ezdxf.readfile(path).modelspace()
        if name == "M-301":
            key = live["comparison"]["intake_study"]["circuit"]
            devices = {
                d["mark"]: d
                for d in read(capture / "services.json")["elements"]
                if d["mark"]
            }
            circuit = live["separate_exhaust"]["circuits"][key]
            parts = circuit_geometry(doc, devices, circuit)
            check_opening_table(doc, circuit)
            continue
        labels = [e.dxf for e in doc.query("TEXT") if e.dxf.layer == "H-NOTE"]
        exposure_note(labels)
        notes = [(e.insert.x, e.insert.y, e.text) for e in labels]
        found.update(check_velocity(notes, expected))
    require(
        parts and Counter(expected.keys()) == found,
        "duct speeds or moved circuit on reopened sheets",
    )
    return dict(schematic_duties=len(found), moved_bodies_and_ducts=parts)


def report_rows(text, weather):
    for mark, duty in weather["openings"].items():
        label = (
            f"{mark} {duty['flow_lps']:.1f} {duty['duct_mm']:.1f} {duty['duct_ms']:.3f} "
            f"{duty['spare_pa']:.3f} {duty['reserve_pa']:.1f} "
            f"{duty['over_spare_h']} {duty['over_limit_h']}"
        )
        require(f" {label} " in text, "reported weather duty " + mark)
    for source, candidates in weather["pairs"].items():
        require(
            all(d["aligned_h"] is not None for d in candidates.values()),
            "incomplete exposure " + source,
        )
        high = max(d["aligned_h"] for d in candidates.values())
        _, key = min(
            (d["plan_m"], k) for k, d in candidates.items() if d["aligned_h"] == high
        )
        v = candidates[key]
        label = (
            f"{source} {key} {v['plan_m']:.2f} {v['rise_m']:+.2f} {v['half_width_m']:.3f} "
            f"{v['active_h']} {v['moving_h']} {high}"
        )
        require(f" {label} " in text, "reported exposure " + source)


def audit(root, capture, brief, live, coils, text):
    weather = live["weather_review"]
    record = live["comparison"]
    study = record["intake_study"]
    _, previous = handoff(root, record)
    require(
        study["status"] == "selected" and record["selected"] == "intake",
        "expected KIT intake move",
    )
    require(
        not weather["site_verified"]
        and not weather["reentry_verified"]
        and weather["cooling_zero_w"] == 0.000001
        and "above 0.000001 W" in text,
        "unverified wind",
    )
    sim = brief["simulation"]
    path = root / "annual/climate.epw"
    require(
        sha(path) == weather["weather_sha256"] == sim["epw_sha256"], "weather digest"
    )
    with path.open(encoding="latin1") as f:
        rows = list(csv.reader(f))[8:]
    require(
        len(rows) == 8760 and all(int(r[3]) == i % 24 + 1 for i, r in enumerate(rows)),
        "wind year",
    )
    bearing, speed = np.array([(float(r[20]), float(r[21])) for r in rows]).T
    on = np.array([int(r[3]) in sim["operating_hours"] for r in rows])
    require(
        np.all(
            (speed[on] >= 0)
            & (speed[on] <= 40)
            & (bearing[on] >= 0)
            & (bearing[on] <= 360)
        )
        and weather["missing_h"] == 0
        and int(on.sum()) == weather["operating_h"]
        and int((on & (speed == 0)).sum()) == weather["calm_h"],
        "complete weather intervals",
    )
    rho = brief["loads"]["rho"]
    pressure = [rho * v * v / 2 for v in speed[on]]
    require(
        weather["rho"] == rho and abs(max(pressure) - weather["maximum_pa"]) < 1e-6,
        "pressure basis",
    )
    bodies = openings(
        capture,
        weather,
        live,
        dict(brief["shared_alternative"]["shared_air"], rho=rho),
        pressure,
    )
    ins = {k for k in weather["openings"] if k.startswith("OA")}
    sources = set(bodies) - ins
    require(
        weather["pairs"].keys() == sources
        and all(weather["pairs"][s].keys() == ins for s in sources),
        "exposure coverage",
    )
    name = study["hood"]
    prior = previous["separate_exhaust"]["circuits"][study["circuit"]]["network"][
        "nodes"
    ][name]
    require(math.dist(study["to_m"], bodies[name][0]) < 0.0002, "unmoved hood")
    old = (prior["xyz"], math.hypot(*prior["size"][:2]) / 2)
    diff = 0
    for s in sources:
        active = coils[s[1:] + " Cooling"] > 0.000001 if s.startswith("OAH") else on
        angles = bearing[active & (speed > 0)]
        for k in ins:
            item = weather["pairs"][s][k]
            require(
                item["aligned_h"] == sector(bodies[s], bodies[k], angles, 0)
                and item["active_h"] == int(active.sum())
                and item["moving_h"] == len(angles)
                and abs(item["plan_m"] - math.dist(bodies[s][0][:2], bodies[k][0][:2]))
                < 0.0002
                and abs(item["rise_m"] - (bodies[k][0][2] - bodies[s][0][2])) < 0.0002
                and abs(item["half_width_m"] - bodies[s][1] - bodies[k][1]) < 0.0002,
                "wind alignment " + s + " to " + k,
            )
        before, after = (
            [sector(bodies[s], target, angles, z) for z in SHIFTS]
            for target in (old, bodies[name])
        )
        require(
            before == study["before"][s]
            and after == study["after"][s]
            and all(a <= b for a, b in zip(after, before, strict=True)),
            "direction sensitivity " + s,
        )
        diff += before[2] - after[2]
    require(
        diff == study["fewer_pair_hours"] > 0
        and "Station weather and fan margin" in text
        and "Intakes downwind of exhaust and outdoor plant" in text
        and f"{name} / Shift {study['travel_m'] * 1000:.0f} mm / {diff} fewer aligned source-hours / Largest window change {study['max_receiver_delta_db']:+.5f} dB"
        in text,
        "exposure decision or report",
    )
    report_rows(text, weather)
    plots = drawings(root, capture, live)
    return dict(
        **plots,
        hood=name,
        shift_m=study["travel_m"],
        fewer_pair_hours=diff,
        opening_count=len(ins) * 2,
        pairs=len(sources) * len(ins),
        operating_h=weather["operating_h"],
        calm_h=weather["calm_h"],
        peak_pa=max(pressure),
        max_receiver_delta_db=study["max_receiver_delta_db"],
    )
