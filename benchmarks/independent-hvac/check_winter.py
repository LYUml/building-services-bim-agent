"""Read-only check of the two data books and dedicated outdoor air development issue.

Supply the two original PDFs locally. No BSA package or generated duty tables
are imported. This reader checks the narrow heating chart domain only.
"""

import json
import math
from pathlib import Path
import re
import sys

from pypdf import PdfReader

from check_program import read, require, sha
from check_split_schematic import inventory

BOOKS = {
    "EEDEN21A": "8a930ffcbf32ba05b99e9e6e215a30392646e78af1cef0cb721aa418a4ad5328",
    "EEDEN21B": "dd077c5007b35f0edc6c6ed81cd89590aad42f61bc2fa51f3322283872e87387",
}
SHEETS = {
    ("FDXM25F9", "RXM25R9"): ("EEDEN21B", 29, "4D133740"),
    ("FDXM35F9", "RXM35R9"): ("EEDEN21B", 33, "4D133725"),
    ("FDXM50F9", "RXM50R"): ("EEDEN21A", 47, "3D110080C"),
    ("FDXM60F9", "RXM60R"): ("EEDEN21A", 53, "3D110081C"),
}


def tables(paths):
    books = {sha(p): PdfReader(p) for p in paths}
    require(
        set(books) == set(BOOKS.values()), "Supply the two original published books"
    )
    result = {}
    for pair, (book, n, chart) in SHEETS.items():
        text = books[BOOKS[book]].pages[n - 1].extract_text()
        before, mark, _ = text.partition(chart)
        block = before.rsplit("TC PI TC PI", 1)[-1]
        require(
            mark and "-15 -10 -5 0 6" in block and "°C WB" in block,
            "Chart axes " + chart,
        )
        temps = (20, 22, 24, 25)
        values = []
        for line in block.splitlines():
            numbers = re.findall(r"\b\d,\d{2}\b", line)
            if len(numbers) == 12:
                values.append([int(s.replace(",", "")) * 10 for s in numbers[::2]])
        require(len(values) in (5, 6), "Unexpected chart rows " + chart)
        # These exact pages place the 15 C row immediately before 20 C.
        result[pair] = {
            t: dict(zip((-15, -10, -5, 0, 6), r[:5], strict=True))
            for t, r in zip(temps, values[1:5], strict=True)
        }
    return result


def blend(points, target):
    a = max(x for x in points if x <= target)
    b = min(x for x in points if x >= target)
    if a == b:
        return {a: 1}
    return {a: (b - target) / (b - a), b: (target - a) / (b - a)}


def capacity(grid, room, wet):
    return math.fsum(
        w * v * grid[i][j]
        for i, w in blend(grid, room).items()
        for j, v in blend(grid[i], wet).items()
    )


def heating(z, b, room, flow):
    p = b["room_program"]
    change = p["rooms"].get(z["id"], {})
    use = p["uses"][change.get("use", z["kind"])]
    oa = use["outdoor"]
    a = z["net_area_m2"]
    volume = a * z["h"]
    people = change.get("people", math.ceil(a / use["m2_person"]))
    require(oa["method"] == "Sum", "Development air method")
    target = (
        people * oa["lps_person"]
        + a * oa["lps_m2"]
        + oa["fixed_lps"]
        + volume * oa["ach"] / 3.6
    )
    require(abs(target - flow) < 1e-4, "Physical outdoor duty")
    cfg = b["loads"]
    ua = math.fsum(
        [
            a * cfg["base"] * z["base"],
            a * cfg["roof"] * z["roof"],
            z["h"] * z["facade_m"] * cfg["wall"],
            z["glass_m2"] * (cfg["glass"] - cfg["wall"]),
            cfg["rho"] * cfg["cp"] * (volume * cfg["ach"] / 3600 + target / 1000),
        ]
    )
    return ua * (room - cfg["cold_c"])


def verify(root, books):
    grids = tables(books)
    info = read(root / "issue.json")
    plan = read(root / "plan.json")
    brief = read(root / "inputs/brief.json")
    model = read(root / "inputs/building.json")
    for label, name in (
        ("Model", "inputs/building.json"),
        ("Brief", "inputs/brief.json"),
        ("Proposal", "plan.json"),
        ("Revit", "Air.rvt"),
    ):
        require(info["sha256"][label] == sha(root / name), label + " hash")
    pdf = root / "Performance.pdf"
    require(sha(pdf) == info["report_sha256"], "Report hash")
    content = " ".join(" ".join(p.extract_text() for p in PdfReader(pdf).pages).split())
    data = info["winter_duty"]
    spec = brief["split"].get("winter_duty", {})
    weather = info.get("winter_weather")
    if weather:
        from check_winter_weather import observations, operating

        active = observations(root, brief, weather)
        if weather["selection_uses_epw"]:
            spec = dict(spec, wet_bulb_c=weather["minimum_at_design"]["wet_c"])
    require(weather or "method" not in spec, "Missing weather evidence")
    cfg = brief["loads"]
    wet = spec.get("wet_bulb_c", cfg["cold_c"])
    margin = cfg["margin"]
    require(
        data["basis"] == spec.get("basis", "saturation_bound")
        and data["outdoor_wb_c"] == spec.get("wet_bulb_c")
        and data["outdoor_db_c"] == cfg["cold_c"]
        and wet <= cfg["cold_c"]
        and data["status"] == "review"
        and data["installation_verified"] is False
        and (spec or "Coincident wet bulb unknown" in content),
        "Unsupported winter certification",
    )
    parts, air, pipes = inventory(root)
    circuits = data["circuits"]
    require(
        {"U" + c[1:] for c in circuits}
        == {k for k in parts if re.fullmatch(r"U\d+", k)},
        "Inventory",
    )
    controls = plan.get("control_study", {})
    trial = controls.get("attempts", [{}])[controls.get("selected", 0)]
    selected = {}
    swaps = {}
    for z in model["zones"]:
        k = z["key"]
        room = max(
            controls.get("heat_c", {}).get(k, cfg["heat_c"]),
            trial.get("preheat", {}).get(k, -273),
        )
        feed = "VS" + k[1:]
        (edge,) = air.in_edges(feed, data=True)
        total = heating(z, brief, room, edge[2]["lps"])
        group = [r for r in plan["rooms"] if r["room"] == z["id"]]
        require(group, "Missing conditioned room")
        need = total * margin / len(group)
        for r in group:
            c = r["key"]
            j = c[1:]
            rec = circuits[c]
            u = parts["U" + j]
            o = parts["O" + j]
            pair = tuple(u["comment"].split(" / "))
            require(
                o["comment"] == pair[1]
                and pair
                == (r["indoor"], r["outdoor"])
                == (rec["indoor"], rec["outdoor"]),
                "Model product " + c,
            )
            require(
                c not in selected and rec["zone"] == k and rec["status"] == "review", c
            )
            (loop,) = air.out_edges("U" + j, data=True)
            (rating,) = [d for d in brief["devices"] if tuple(d[:2]) == pair]
            # Revit connector unit conversions drift by up to 0.000024 L/s here.
            require(
                r["q_lps"] == rating[5] and abs(loop[2]["lps"] - rating[5]) < 1e-4,
                "Native airflow",
            )
            for tag in ("L", "G"):
                require(set(pipes[tag + j]) == {"U" + j, "O" + j}, tag + j)
            total_net = capacity(grids[pair], room, wet)
            book, page, chart = SHEETS[pair]
            require(
                (rec["book"], rec["page"], rec["chart"]) == (book, page, chart)
                and data["sources"][book]["sha256"] == BOOKS[book],
                "Pair citation",
            )
            rated = grids[pair][20][6]
            if weather:
                operating(
                    active,
                    weather,
                    c,
                    total / len(group),
                    brief,
                    room,
                    k,
                    controls,
                    trial,
                    capacity,
                    grids[pair],
                    content,
                )
            spare = min(total_net, rated) - need
            require(
                spare >= 0 and abs(r["heating_w"] * margin - need) < 1e-5,
                "Undersized " + c,
            )
            targets = dict(
                indoor_db_c=room,
                required_w=need,
                rated_w=rated,
                net_w=total_net,
                headroom_w=spare,
                liquid_m=parts["L" + j]["length_m"],
                gas_m=parts["G" + j]["length_m"],
                lift_m=o["origin_m"][2] - u["origin_m"][2],
            )
            require(
                all(abs(rec[f] - v) < 1e-5 for f, v in targets.items()),
                "Winter or piping value " + c,
            )
            line = f"{c} {u['comment']} {room:.1f} {need:.1f} {rated:.1f} {total_net:.1f} {spare:.1f} {targets['liquid_m']:.2f} / {targets['gas_m']:.2f} / {targets['lift_m']:.2f}"
            require(
                content.count(line) == 1 and f"{c} {book} p. {page} {chart}" in content,
                "Reported winter row " + c,
            )
            selected[c] = pair[0]
            missed = {}
            for indoor, outdoor, cooling, sensible, nominal, *_ in sorted(
                brief["devices"], key=lambda d: d[2]
            ):
                if (indoor, outdoor) == pair:
                    break
                if (
                    cooling >= margin * r["cooling_w"]
                    and sensible >= margin * r["sensible_w"]
                    and cooling - sensible >= margin * r["latent_w"]
                    and nominal >= need
                ):
                    gap = need - capacity(grids[indoor, outdoor], room, wet)
                    require(
                        gap > 0 and f"{indoor} {gap:.1f} W" in content,
                        "Avoidable oversizing " + c,
                    )
                    missed[indoor] = gap
            require(
                len(missed) == len(rec["rejected"])
                and all(
                    abs(missed[q["indoor"]] - q["deficit_w"]) < 1e-5
                    for q in rec["rejected"]
                ),
                "Rejection evidence",
            )
            if missed:
                swaps[c] = missed
    require(selected.keys() == circuits.keys(), "Unassigned circuit")
    return dict(
        selected=selected,
        chart_shortfall_w=swaps,
        cold_operating_hours=len(active) if weather else None,
        outdoor_wb_c=spec.get("wet_bulb_c"),
        installation_verified=False,
    )


if __name__ == "__main__":
    print(
        json.dumps(verify(Path(sys.argv[1]), [Path(p) for p in sys.argv[2:]]), indent=2)
    )
