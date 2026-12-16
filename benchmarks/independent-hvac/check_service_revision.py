"""Read-only checks on a paired KIT development reissue, outside the blind sample."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re

import ezdxf
import networkx as nx
from pypdf import PdfReader

from check_program import read, require, sha
from check_pressure import physical
from check_shared_air import occupants, check_services


def tables(capture, items):
    cells = {}
    for register in capture["air_tables"]:
        for r in register["rows"]:
            if r["mark"] == "Mark":
                continue
            k = r["mark"]
            require(k not in cells and r["flow"].endswith(" L/s"), "flow cell " + k)
            cells[k] = float(r["flow"].split()[0])
    expected = {
        k: r["airflow" if r["category"] == "Air Terminals" else "q"] / 3.6
        for k, r in items.items()
        if r["category"] in ("Ducts", "Air Terminals")
    }
    require(cells.keys() == expected.keys(), "duct and terminal schedules")
    for k, v in expected.items():
        require(v > 0 and abs(cells[k] - v) < 0.051, "displayed flow " + k)
    return len(cells)


def required_sheets(air, units):
    """Derive the drawing register from the requested services and unit count."""
    require(type(units) is int and units > 0, "unit count")
    labels = {"M-101", "M-501", "M-601"}
    if "separate_exhaust" in air:
        labels.add("M-301")
    if "condensate" in air:
        labels.update(f"M-{502 + i // 12}" for i in range(0, units, 12))
    if "heat_rejection" in air:
        labels.update(f"M-{701 + i // 4}" for i in range(0, units, 4))
        if "outdoor_sound" in air["heat_rejection"]:
            labels.update(f"M-{401 + i // 4}" for i in range(0, units, 4))
    return labels


def drawing(d, hashes, labels, verify=None, *, paired=False, published_sha256=None):
    if published_sha256 is not None:
        require(verify is not None, "Missing delivery host read")
    if verify is None:
        verify = d.with_name(d.name + "-verify")
    else:
        import ports
        from check_shared_condensate import issued_order

        physical_read = ports.verify(
            verify,
            d / "Air.rvt",
            issued_order(d)
            if paired or (d / "transmittal.json").exists()
            else sorted(d.glob("M-*/Drawing.dwg")),
            published_sha256=published_sha256,
        )
        require(physical_read["status"] == "pass", "independent port and drawing check")
    copy = read(verify / "reopen.json")
    geometry = copy["model"]
    require(
        geometry["sha256"] == hashes["Revit"]
        and all(
            geometry[k] == 0
            for k in (
                "warnings",
                "open_ports",
                "assigned_but_zero_terminal_ports",
                "straight_overlaps",
            )
        ),
        "fresh Revit read",
    )
    expected = {hashes[code] for code in labels}
    require(
        len(expected) == len(copy["sheets"]) == len(labels)
        and expected == {r["sha256"] for r in copy["sheets"]},
        "fresh DWG read",
    )
    exports = {}
    for sheet in copy["sheets"]:
        p = verify / sheet["export"]
        require(sha(p) == sheet["export_sha256"], "fresh DXF")
        exports[sheet["sha256"]] = p
        if sheet["sha256"] == hashes["M-601"]:
            cells = [
                (
                    round(t.dxf.insert.x, 2),
                    round(t.dxf.insert.y, 2),
                    " ".join(t.dxf.text.split()),
                )
                for t in ezdxf.readfile(p).modelspace().query("TEXT")
                if t.dxf.layer == "H-NOTE"
            ]

    def check(key, expected):
        matches = [y for x, y, t in cells if x == 68 and t == key]
        require(len(matches) == 1, "control row " + key)
        require(
            [t for x, y, t in sorted(cells) if y == matches[0]] == expected,
            "control values " + key,
        )

    return check, exports


def heat(bank, row, key, source, q, capacity):
    """Reconstruct coincident winter balance from physical branch flow and IFC load."""
    printed = []
    for mode, margin in (("design", 1.1), ("peak", 1.0)):
        values = bank["controls"][mode]["heating"]
        watts = values.get("branch_w", {}).get(key, 0)
        require(0 <= watts <= capacity + 1e-5, "installed terminal heat " + key)
        outlet = values["supply_c"] + watts / (q * 0.001 * 1.2 * 1006)
        target = outlet - margin * source["heating_w"] / (q * 0.001 * 1.2 * 1006)
        require(
            abs(outlet - values.get("outlet_c", {}).get(key, values["supply_c"]))
            < 0.0001
            and outlet <= 34.00001
            and abs(target - 23) <= 1.00001
            and abs(target - values["room_c"][key]) < 0.0001,
            "winter heat balance " + key,
        )
        printed.append(watts)
    require(
        all(
            abs(row["duty"][k] - source[k]) < 0.01
            for k in ("heating_w", "sensible_w", "latent_w")
        ),
        "room heat ledger " + key,
    )
    return printed


def domain_shells(folder, bank, bounds, sources, steps):
    """Check this development model's axis-aligned shell against the IFC directly."""
    model = (folder / "model.idf").read_text(encoding="ascii")
    require(
        "GlobalGeometryRules,UpperLeftCorner,CounterClockWise,World;" in model
        and f"Timestep,{steps};" in model
        and not any(
            word in model.lower()
            for word in (
                "zonemixing,",
                "zonecrossmixing,",
                "shading:",
                "airflownetwork:",
            )
        ),
        "domain boundary conditions",
    )
    seen = Counter()
    external = 0
    ids = {r["id"] for r in bank["rooms"].values()}
    for line in model.splitlines():
        col = line.rstrip(";").split(",")
        if col[0] != "BuildingSurface:Detailed":
            continue
        key = col[4]
        require(col[6] in {"Adiabatic", "Outdoors"} and col[11] == "4", "shared shell")
        pts = list(map(float, col[12:]))
        ref = bounds[bank["rooms"][key]["id"]]
        dims = [(min(pts[i::3]), max(pts[i::3])) for i in range(3)]
        [axis] = [i for i, (a, b) in enumerate(dims) if a == b]
        face = dims[axis][0]
        require(
            face in ref[axis] and all(dims[i] == ref[i] for i in range(3) if i != axis),
            "thermal envelope " + key,
        )
        seen[key, axis, face] += 1
        if col[6] == "Outdoors":
            require(col[8] == "SunExposed", "exterior exposure")
            external += 1
            for r in sources.values():
                if r["id"] in ids:
                    continue
                low, high = r["bounds"][axis]
                require(
                    low >= face if face == ref[axis][0] else high <= face,
                    "possible shade across domains",
                )
    require(len(seen) == 6 * len(ids) and max(seen.values()) == 1, "incomplete domain")
    return external


def energy_check(root, data, sources, simulation, *, paired=False, ventilation_w=None):
    from check_shared_annual import calculate

    """Recalculate each recorded hour before comparing simultaneous floor peak."""
    annual = data["annual"]
    kind = simulation.get("thermal_domains", "floor")
    require(kind == annual.get("thermal_domains", "floor"), "thermal basis")
    if kind == "floor":
        meter = {}
        stats = calculate(
            root,
            data,
            hourly=meter,
            resistance_reheat=paired,
            ventilation_w=ventilation_w,
        )
        return stats, meter["hvac_electric_kwh"]
    proof = read(root / "proof.json")
    require(
        kind == "independent_air_handlers"
        and proof["thermal_domains"] == kind
        and proof["balance"] == sha(root / "balance.json")
        and proof["status"] == annual["status"] == "pass",
        "domain proof",
    )
    zones, systems, profiles = {}, {}, []
    months = [0.0] * 12
    faces = 0
    engines = set()
    bounds = {r["id"]: r["bounds"] for r in sources.values()}
    for i, bank in enumerate(data["banks"]):
        tag = "AH" + bank["tag"]
        require(re.fullmatch(r"AH[0-9]+[EW]", tag) and tag not in systems, "unit tag")
        folder = root / tag
        record = folder / "proof.json"
        require(sha(record) == proof["systems"][tag], "unit proof")
        engines.add(read(record)["engine"])
        part = read(folder / "balance.json")
        require(
            part["systems"].keys() == {tag}
            and part["zones"].keys() == bank["rooms"].keys()
            and zones.keys().isdisjoint(part["zones"])
            and part["zone_steps"]
            == annual["zone_steps"]
            == simulation["zone_timesteps_per_hour"],
            "thermal coverage",
        )
        faces += domain_shells(folder, bank, bounds, sources, part["zone_steps"])
        meter = {}
        stats = calculate(
            folder,
            {"banks": [bank]},
            hourly=meter,
            resistance_reheat=paired,
            ventilation_w=ventilation_w if i == 0 else None,
        )
        require(
            not stats["failed"] and meter["hour"] == list(range(1, 8761)), "unit result"
        )
        profiles.append(meter["hvac_electric_kwh"])
        months = [a + b for a, b in zip(months, part["hvac_by_month_kwh"], strict=True)]
        zones.update(part["zones"])
        systems.update(part["systems"])
    summed = [math.fsum(hour) for hour in zip(*profiles, strict=True)]
    require(
        len(engines) == 1
        and proof["systems"].keys() == systems.keys()
        and systems == annual["systems"]
        and zones == annual["zones"]
        and len(zones) == len(sources)
        and faces == annual["exterior_faces_checked"]
        and all(
            abs(a - b) < 1e-5
            for a, b in zip(months, annual["hvac_by_month_kwh"], strict=True)
        )
        and abs(math.fsum(summed) - annual["hvac_kwh"]) < 1e-5
        and max(z["unmet_h"] for z in zones.values()) == annual["worst_unmet_h"]
        and min(z["comfort"]["fraction"] for z in zones.values())
        == annual["min_comfort"]
        and min(z["sensitivity"]["fraction"] for z in zones.values())
        == annual["min_sensitivity"],
        "whole floor annual ledger",
    )
    return dict(failed=[], hvac_kwh=round(math.fsum(summed), 3)), summed


def audit(ifc, d, *, capture_dir=None, published_sha256=None):
    issue = read(d / "issue.json")
    hashes = issue["sha256"]
    require(
        issue["revit_exit"] == 0
        and not issue["host_warnings"]
        and not issue["construction_approved"]
        and not issue["measured_airflow"],
        "issue scope",
    )
    for k, path in dict(
        Model=ifc,
        Brief=d / "inputs/brief.json",
        Proposal=d / "plan.json",
        Revit=d / "Air.rvt",
        Readback=d / "reopened.json",
        Duties=d / "performance.json",
    ).items():
        require(sha(path) == hashes[k], k)
    brief = read(d / "inputs/brief.json")
    air = brief["shared_alternative"]["shared_air"]
    labels = required_sheets(air, issue["units"])
    if "AirTest" in hashes or (d / "air-test.json").exists():
        import check_shared_balance

        require(
            capture_dir is not None,
            "Independent capture required for the shared measurement plan",
        )
        separate = set(read(d / "air-test.json").get("separate_exhaust", {}))
        labels.update(check_shared_balance.demand(capture_dir, separate))
    require(labels == {k for k in hashes if k.startswith("M-")}, "sheet scope")
    for code in labels:
        require(sha(d / code / "Drawing.dwg") == hashes[code], "native file " + code)
    require(
        sha(d / "Performance.pdf") == issue["report_sha256"]
        and sha(d / "annual/proof.json") == issue["annual_proof"],
        "report or simulation",
    )
    text = " ".join(
        " ".join(t.extract_text().split())
        for t in PdfReader(d / "Performance.pdf").pages
    )
    paired = "heat_rejection" in air
    if paired:
        require(capture_dir is not None, "separate DX readback required")
        require(
            "heat_rejection" in issue
            and issue["heat_rejection"]["refrigerant_pairs"] == issue["units"],
            "paired scope",
        )
    check, exports = drawing(
        d, hashes, labels, capture_dir, paired=paired, published_sha256=published_sha256
    )
    sources = occupants(ifc, brief, text)
    aux = dict(terminals=set(), marks=set(), watts=None)
    if "separate_exhaust" in air:
        import check_shared_exhaust

        aux = check_shared_exhaust.screen(ifc, brief, d, capture_dir, text)
    if "AirTest" in hashes:
        check_shared_balance.audit(
            d, capture_dir, exports, text, sources, separate=aux["terminals"]
        )
    data = read(d / "performance.json")
    native = read(d / "reopened.json")
    services = check_services(
        d,
        sources,
        brief["shared_alternative"],
        native,
        issue,
        text,
        exports=exports,
        separate=aux["marks"],
    )
    items = native["items"]
    capture = read(d / "NativeReview/services.json")
    count = tables(capture, items)
    require(count == tables(native, items), "separate schedule read")
    if capture_dir is not None:
        require(
            tables(read(capture_dir / "services.json"), items) == count,
            "transfer schedules",
        )
    edges = nx.Graph(
        (k, port["owners"][0]) for k, v in items.items() for port in v["ports"]
    )
    require(set(edges) == set(items), "isolated equipment")
    routes = nx.compose_all(
        [physical({k: items[k] for k in cc}) for cc in nx.connected_components(edges)]
    )
    stats, hourly = energy_check(
        d / "annual",
        data,
        sources,
        brief["simulation"],
        paired=paired,
        ventilation_w=aux["watts"],
    )
    annual = data["annual"]
    require(
        annual == read(d / "annual/balance.json")
        and not stats["failed"]
        and abs(max(hourly) - annual["hvac_peak_hour_kw"]) < 0.0001,
        "annual delivery",
    )
    identity = {}
    covered = set(aux["terminals"])
    branches = Counter({"B" + k: items[k]["airflow"] for k in covered})
    heaters = set()
    for bank in data["banks"]:
        tag = "AH" + bank["tag"]
        sizing = [0.0, 0.0]
        for k, row in bank["rooms"].items():
            [number] = [n for n, r in sources.items() if r["id"] == row["id"]]
            require(number not in identity, "duplicate room")
            src = sources[number]
            a = annual["zones"][k]
            q = 0.0
            tags = []
            for i in range(row["count"]):
                tail = k[1:] + chr(65 + i)
                s, e = "S" + tail, "E" + tail
                flow = items[s]["airflow"]
                require(
                    flow > 0
                    and abs(flow - items[e]["airflow"]) < 0.01
                    and s not in covered,
                    "pair " + tail,
                )
                covered.update([s, e])
                for begin, end in ((tag, s), (e, tag)):
                    for mark in nx.shortest_path(routes, begin, end):
                        if items[mark]["category"] == "Ducts":
                            branches[mark] += flow
                        if items[mark]["category"] == "Duct Accessories":
                            require(
                                mark == "HT" + tail
                                and end == s
                                and items[mark]["selection"] == "Electric 500 W / 8 Pa",
                                "inline heater " + mark,
                            )
                            tags.append(mark)
                            heaters.add(mark)
                q += flow / 3.6
            require(
                len(tags) in (0, row["count"]) and a["trim_w"] == 500 * len(tags),
                "branch heat " + k,
            )
            require(
                a["people"] == src["people"]
                and abs(a["outdoor_lps"] - src["outdoor_lps"]) < 0.001
                and a["min_on_lps"] >= src["outdoor_lps"] - 1e-5
                and abs(q - a["supply_lps"]) < 0.001,
                "service " + k,
            )
            values = heat(bank, row, k, src, q, 500 * len(tags))
            for i, t in enumerate(values):
                sizing[i] += t
            check(
                k,
                [
                    number,
                    k,
                    tag,
                    str(src["people"]),
                    str(row["count"]),
                    f"{3.6 * q:.1f}",
                    f"{3.6 * a['min_on_lps']:.1f}",
                    " ".join(sorted(tags)) or "-",
                    str(500 * len(tags)),
                    f"{a['trim_kwh']:.1f}",
                    f"{a['unmet_h']:.2f}",
                    f"{100 * a['comfort']['fraction']:.1f}%",
                    f"{100 * a['sensitivity']['fraction']:.1f}%",
                ],
            )
            identity[number] = dict(
                people=a["people"],
                lps=round(q, 2),
                pairs=row["count"],
                heater_w=500 * len(tags),
                hours=[a[n]["inside_hours"] for n in ("comfort", "sensitivity")],
                unmet=a["unmet_h"],
                clearance=row["free_m"],
                coverage=row["coverage"],
                nc=row["terminal"]["nc_bound"],
            )
        if any(sizing):
            require(
                "%.1f W local heat with margin and %.1f W at peak" % tuple(sizing)
                in text,
                "report heat duty",
            )
    require(
        identity.keys() == sources.keys()
        and covered == {k for k, r in items.items() if r["category"] == "Air Terminals"}
        and heaters
        == {k for k, r in items.items() if r["category"] == "Duct Accessories"},
        "inventory",
    )
    require(
        branches.keys()
        == {k for k, r in items.items() if r["category"] == "Ducts" and k[0] != "D"}
        and all(abs(items[k]["q"] - q) < 0.05 for k, q in branches.items()),
        "combined flow",
    )
    from check_shared_margin import audit as margin_study

    margin = margin_study(d, data, sources, brief, aux["watts"], text, energy_check)
    return dict(
        **({"pressure_study": margin} if margin else {}),
        steps=annual["zone_steps"],
        hvac_kwh=stats["hvac_kwh"],
        peak_kw=round(annual["hvac_peak_hour_kw"], 4),
        rooms=identity,
        register_cells=count,
        terms=len(covered),
        **({"separate": aux["details"]} if covered and "details" in aux else {}),
        heaters=len(heaters),
        **(
            {"loaded_margin_pa": services["loaded_margin_pa"]}
            if "loaded_margin_pa" in services
            else {}
        ),
        openings=services["openings"] + len(aux["terminals"]),
        **{
            k: services[k]
            for k in (
                "fan_kw",
                "coil_kw",
                "reserve_pa",
                "outdoor_m3h",
                "supply_m3h",
            )
        },
    )


def compare(ifc, first, second, *, captures=None, change_exhaust=False, published=None):
    if published is not None:
        require(
            captures is not None
            and len(published) == 2
            and all(
                sha(d / "transmittal.json") == token
                for d, token in zip((first, second), published, strict=True)
            ),
            "paired delivery identities",
        )
    briefs = [read(p / "inputs/brief.json") for p in (first, second)]
    if change_exhaust:
        for task, q in zip(briefs, (10, 20), strict=True):
            policy = task["shared_alternative"]["shared_air"]["separate_exhaust"][
                "policy"
            ]
            require(
                policy.pop("per_fixture_lps") == policy.pop("per_compartment_lps") == q
                and bool(policy.pop("source").strip()),
                "planned auxiliary change",
            )
    changes = [b["room_program"].pop("rooms") for b in briefs]
    require(
        briefs[0] == briefs[1]
        and len(
            {k for v in changes for k in v if changes[0].get(k) != changes[1].get(k)}
        )
        == 1,
        "paired brief",
    )
    a, b = [
        audit(ifc, d, capture_dir=capture, published_sha256=token)
        for d, capture, token in zip(
            (first, second),
            captures or (None, None),
            published or (None, None),
            strict=True,
        )
    ]
    require(
        read(second / "issue.json")["revision"]["previous_issue_sha256"]
        == sha(first / "issue.json"),
        "prior issue",
    )
    require(
        a["steps"] == b["steps"] and a["rooms"].keys() == b["rooms"].keys(),
        "paired settings",
    )
    differences = {}
    for room, old in a["rooms"].items():
        new = b["rooms"][room]
        if old["people"] != new["people"]:
            differences[room] = [old, new]
        else:
            require(
                all(x >= y for x, y in zip(new["hours"], old["hours"], strict=True))
                and new["unmet"] <= old["unmet"] + 1e-8
                and new["nc"] <= old["nc"]
                and all(new[k] + 1e-7 >= old[k] for k in ("coverage", "clearance")),
                "unchanged room " + room,
            )
    require(len(differences) == 1, "change coverage")
    if change_exhaust:
        prev, now = a["separate"], b["separate"]
        delta = read(second / "revision.json")["separate_effects"]
        require(
            prev["rooms"].keys() == now["rooms"].keys() == delta.keys()
            and now["watts"] > prev["watts"],
            "changed ventilation coverage",
        )
        for g, prior in prev["rooms"].items():
            current = now["rooms"][g]
            require(
                current["lps"] == prior["lps"] * 2
                and current["mm"] > prior["mm"]
                and {"mm", "lps", "opening"} <= set(delta[g]),
                "changed duct duty and aperture",
            )
            if "free_cm2" in prior:
                require(
                    current["free_cm2"] > prior["free_cm2"] and "free_cm2" in delta[g],
                    "changed door transfer",
                )
    return dict(
        issues=[{k: v for k, v in row.items() if k != "rooms"} for row in (a, b)],
        change=differences,
        protected=len(a["rooms"]) - 1,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--change-exhaust", action="store_true")
    parser.add_argument(
        "--published", nargs=2, metavar=("FIRST_SHA256", "SECOND_SHA256")
    )
    for name in ("ifc", "first", "second"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--captures", type=Path, nargs=2, metavar=("FIRST_CHECK", "SECOND_CHECK")
    )
    args = parser.parse_args()
    result = compare(
        args.ifc,
        args.first,
        args.second,
        captures=args.captures,
        change_exhaust=args.change_exhaust,
        published=args.published,
    )
    print(json.dumps(result, indent=2, allow_nan=False))
