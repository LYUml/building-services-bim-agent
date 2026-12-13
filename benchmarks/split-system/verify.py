"""Cross-check each anonymous physical issue. Uses independent room-air SQL and DWG checks."""

from pathlib import Path
from pypdf import PdfReader
import math
import json
import runpy
import sys
import shapely as sh

HERE = Path(__file__).resolve().parent
base = runpy.run_path(str(HERE.parent / "roomair" / "readback.py"))
read, sha, require = (base[k] for k in ("read", "sha", "require"))


def close(a, b):
    return abs(a - b) < 0.0002


def check_projection(entry, source, emitters, b):
    """Recalculate every closest point from reopened centres and source geometry."""
    p = sh.from_wkt(source["wkt"])
    z = source["z"]
    high = z + source["h"]
    sample = entry["sample_xyz"]
    for key, unit in emitters.items():
        xyz = unit["xyz"]
        x, y, h = entry["nearest_xyz"][key]
        require(
            p.distance(sh.Point(x, y)) < 1e-6
            and z - 1e-6 <= h <= high + 1e-6
            and close(
                math.dist(xyz, [x, y, h]),
                math.hypot(
                    p.distance(sh.Point(xyz[:2])), max(0, z - xyz[2], xyz[2] - high)
                ),
            ),
            "nearest " + key,
        )
    top = max(entry["sources_dba"].values())
    require(
        any(
            close(value, top) and math.dist(entry["nearest_xyz"][k], sample) < 1e-6
            for k, value in entry["sources_dba"].items()
        ),
        "acoustic sample location",
    )
    for field, point in (
        ("sample_dba", sample),
        ("centre_dba", [*p.centroid.coords[0], (z + high) * 0.5]),
    ):
        estimate = 10 * math.log10(
            sum(
                b["split"]["directivity"]
                * 10 ** ((v["power"] - 11) / 10)
                / math.dist(v["xyz"], point) ** 2
                for v in emitters.values()
            )
        )
        require(close(entry[field], estimate), "common receiver " + field)


def verify(folder, m, b, grade):
    rec = read(folder / "issue.json")
    receipt = read(folder / "reopened.json")
    svc = read(folder / "services.json")
    ids = receipt["services"]["items"]
    doc = rec["sha256"]
    detail = grade["details"]
    n = len(detail)
    require(
        sha(folder / "services.json") == doc["Services"]
        and sha(folder / "field-template.json") == doc["Traverse"]
        and sha(folder / "Coordination/Coordination.bcf") == doc["BCF"],
        "service or coordination record",
    )
    floors = sorted({z["index"] for z in m["zones"]})
    labels = [f"M-{prefix + floor:03}" for prefix in (1, 501) for floor in floors]
    require(
        floors == list(range(len(floors)))
        and [v["sheet"] for v in rec["sheets"]] == labels
        and receipt["services"]["editable"] == 5 * n
        and rec["checked"] == 10 * n
        and rec["physical_pipe_edges"] == 6 * n,
        "native inventory",
    )
    require(
        len({v["uid"] for v in [*receipt["items"].values(), *ids.values()]}) == 10 * n
        and len(ids) == 6 * n,
        "native identities",
    )
    coverage_errors = []
    required = {}
    for k, q in detail.items():
        j = k[1:]
        required[k] = dict(
            coords=q["supply"] + q["ret"],
            indoor=q["indoor"],
            outdoor=q["pair"],
            q_lps=q["lps"],
            diameter_mm=q["mm"],
        )
        p = b["products"]["devices"][q["indoor"]]
        require(
            ids["U" + j]["uid"] == receipt["items"]["U" + j]["uid"]
            and math.dist(ids["O" + j]["xyz"], q["outdoor"]) < 0.0002
            and ids["O" + j]["comment"] == q["pair"],
            "condenser " + k,
        )
        air = svc["rooms"][k]["air"]
        if b["split"].get("low_fan_network"):
            network = air["low_fan"]
            curve = b["products"]["devices"][q["indoor"]]["fan"]
            require(
                network["source"] == b["products"]["sources"][curve]["sha256"]
                and not network["field_verified"]
                and network["tap"] == "L",
                "fan source " + k,
            )
            for mode, expected in q["low_fan"].items():
                actual = network[mode]
                require(
                    all(
                        close(actual[t], expected[t])
                        for t in ("fan_pa", "lps", "t50_m")
                    )
                    and close(actual["loss_pa"], expected["fan_pa"])
                    and abs(actual["coverage"] - expected["trials"][1]) < 1e-7,
                    "L network " + k + " " + mode,
                )
        if "terminal" in q:
            outlet = receipt["items"]["S" + j]
            require(
                outlet["selection"] == q["terminal"] == air.get("terminal", "TMRA")
                and close(air["t50_m"], q["t50_m"]),
                "terminal selection " + k,
            )
            if q["terminal"] == "TMS20":
                bodies = sorted(outlet["diffuser_solids_mm"], key=lambda row: row[2])
                require(
                    len(bodies) == 4
                    and math.dist(bodies[0][:4], [501.65, 501.65, -251.75, -159.675])
                    < 0.1
                    and math.dist(bodies[1][:4], [250.825, 250.825, -159.675, -140.625])
                    < 0.1
                    and bodies[1][5] >= 2
                    and abs(bodies[1][4] / (math.pi * 125.4125**2 * 19.05) - 1) < 1e-4
                    and abs(bodies[3][2] - bodies[1][3] - 3.625) < 0.1,
                    "diffuser geometry " + k,
                )
        if "setback_m" in q:
            row = svc["rooms"][k]
            require(close(row["setback_m"], q["setback_m"]), "rack " + k)
            stress = row["stress"]
            if "low_trials" in q:
                require(
                    close(stress["low"], q["worst_low"])
                    and math.dist([t["low"] for t in stress["trials"]], q["low_trials"])
                    < 1e-6,
                    "low-speed tolerance " + k,
                )
            require(
                all(
                    close(stress[a], q[c])
                    for a, c in (
                        ("clean", "worst_clean"),
                        ("loaded", "worst_filtered"),
                        ("far_m", "worst_distance_m"),
                    )
                ),
                "installation tolerance " + k,
            )
        require(
            close(air["dirty_lps"], q["loaded_lps"])
            and close(air["trim_pa"], q["trim_pa"]),
            "delivered flow " + k,
        )
        # Retain a failed issue, then continue checking its drawings and meters.
        if not close(air["dirty_coverage"], q["filtered"]):
            coverage_errors.append(
                dict(key=k, submitted=q["filtered"], reopened=air["dirty_coverage"])
            )
        for mark, kind, od, nominal, to in (
            ("C", "Condensate", 26, 20, "T"),
            ("L", "Liquid", p["liquid_mm"], p["liquid_mm"], "O"),
            ("G", "Gas", p["gas_mm"], p["gas_mm"], "O"),
        ):
            key = mark + j
            item = ids[key]
            require(
                item["system"] == "SS " + kind
                and close(item["od_mm"], od)
                and close(item["nominal_mm"], nominal)
                and not item["penetrations"]
                and item["uid"]
                and len(item["ports"]) == 2,
                "pipe " + key,
            )
            length = math.dist(item["start"][:2], item["end"][:2])
            fall = item["start"][2] - item["end"][2]
            require(
                close(math.hypot(length, fall), item["m"])
                and close(length, q["run_m"] if mark == "C" else q["length_m"])
                and close(fall / length, 0.02 if mark == "C" else 0),
                "run " + key,
            )
            for peer, pos in [("U" + j, "start"), (to + j, "end")]:
                for first, other in ((key, peer), (peer, key)):
                    ends = [
                        port
                        for port in ids[first]["ports"]
                        if port["owners"] == [other]
                        and port["connected"]
                        and close(port["mm"], nominal)
                        and math.dist(port["xyz"], item[pos]) < 0.0002
                    ]
                    require(
                        len(ends) == 1, "physical connection " + first + " to " + other
                    )
    peak = next(iter(svc["noise"].values()))["worst_dba"]
    require(close(peak, grade["worst_dba"]), "reopened receiver level")
    whole = b["split"].get("whole_window")
    if len(floors) > 1 or whole:
        all_sources = next(iter(svc["noise"].values()))
        windows = {w["id"]: w for w in all_sources["receivers"]}
        if whole:
            opening = {e["id"]: e for e in m["elements"] if e["kind"] == "WINDOW"}
            emitters = {
                "O" + k[1:]: dict(
                    xyz=ids["O" + k[1:]]["xyz"],
                    power=b["products"]["devices"][q["indoor"]]["cooling_lwa"],
                )
                for k, q in detail.items()
            }
        require(
            (
                len(floors) == 1
                or (
                    all_sources["source_count"] == n
                    and all_sources["source_levels"]
                    == list(dict.fromkeys(z["floor"] for z in m["zones"]))
                )
            )
            and len(windows) == len(all_sources["receivers"]) == grade["windows"]
            and set(windows) == set(grade["window_levels"]),
            "combined source and receiver identities",
        )
        for name, values in grade["window_levels"].items():
            expected = windows[name]["sources_dba"]
            require(
                set(expected) == set(values)
                and all(close(v, expected[k]) for k, v in values.items())
                and close(
                    windows[name]["sum_dba"],
                    10 * math.log10(sum(10 ** (v / 10) for v in values.values())),
                ),
                "source energies " + name,
            )
            if whole:
                entry = windows[name]
                check_projection(entry, opening[name], emitters, b)
                require(
                    entry["sample_dba"] <= entry["upper_dba"] + 1e-6
                    and close(entry["upper_dba"], entry["sum_dba"])
                    and close(all_sources["centre_peak_dba"], grade["centre_peak_dba"]),
                    "window bound " + name,
                )
        if whole:
            require(
                close(
                    max(w["sample_dba"] for w in windows.values()),
                    all_sources["sample_peak_dba"],
                ),
                "common receiver peak",
            )
        require(
            sha(folder / "logger-map.json") == doc["Logger map"]
            and read(folder / "logger-map.json")["template_sha256"] == doc["Traverse"],
            "instrument binding",
        )

    def drawing(label, ms):
        floor_idx = int(label[2:]) - (501 if label.startswith("M-5") else 1)
        detail = {
            z["key"]: grade["details"][z["key"]]
            for z in m["zones"]
            if z["index"] == floor_idx
        }
        n = len(detail)
        for k, q in detail.items():
            if "terminal" in q:
                supply = "S" + k[1:] + " " + q["terminal"]
                require(
                    sum(e.dxftype() == "TEXT" and e.dxf.text == supply for e in ms)
                    == 1,
                    label + " " + supply,
                )
        segments = [
            e for e in ms if e.dxftype() == "LINE" and e.dxf.layer.startswith("P-")
        ]
        if not label.startswith("M-5"):
            require(len(segments) == 3 * n, "plan pipe inventory")
            for k, q in detail.items():
                j = k[1:]
                pt = sh.Point([1000 * x for x in q["outdoor"][:2]])
                require(
                    any(
                        sh.Polygon(e.get_points("xy")).centroid.distance(pt) < 0.1
                        for e in ms
                        if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "H-OUTDOOR"
                    ),
                    "plan condenser " + k,
                )
                for prefix, layer in [
                    ("C", "P-DRAIN"),
                    ("L", "P-LIQUID"),
                    ("G", "P-GAS"),
                ]:
                    pipe = ids[prefix + j]
                    require(
                        any(
                            e.dxf.layer == layer
                            and all(
                                math.dist(
                                    list(getattr(e.dxf, end))[:2],
                                    [1000 * x for x in pipe[end][:2]],
                                )
                                < 0.1
                                for end in ("start", "end")
                            )
                            for e in segments
                        ),
                        "plan route " + prefix + j,
                    )
            return
        t = [
            e.dxf.text for e in ms if e.dxftype() == "TEXT" and e.dxf.layer == "H-TEXT"
        ]
        require(
            any(label in v for v in t) and any(f"{peak:.1f} dBA" in v for v in t),
            "noise and sheet identity",
        )
        dims = sorted(e.get_measurement() for e in ms if e.dxftype() == "DIMENSION")
        require(
            len(dims) == 2 * n
            and math.dist(
                dims,
                sorted(
                    q[field] * 1000
                    for q in detail.values()
                    for field in ("length_m", "run_m")
                ),
            )
            < 0.1,
            "physical section and plan dimensions",
        )
        # Legend lines share the pipe layers. Verify and remove the two 24 mm swatches.
        legends = [
            e
            for e in segments
            if abs(e.dxf.start.y - e.dxf.end.y) < 0.001
            and abs(e.dxf.start.y * 24 - e.dxf.start.distance(e.dxf.end) * 66) < 0.01
        ]
        require(
            sorted(e.dxf.layer for e in legends) == ["P-DRAIN", "P-PAIR"],
            "section legend",
        )
        segments = [e for e in segments if e not in legends]
        for layer, prefix in [("P-DRAIN", "C"), ("P-PAIR", "L")]:
            lengths = sorted(
                e.dxf.start.distance(e.dxf.end)
                for e in segments
                if e.dxf.layer == layer
            )
            expected = []
            for k, q in detail.items():
                length = ids[prefix + k[1:]]["m"] * 1000
                expected.extend(
                    [length, q["run_m"] * 1000] if prefix == "C" else [length] * 3
                )
            require(
                len(lengths) == len(expected)
                and math.dist(lengths, sorted(expected)) < 0.1,
                "section geometry " + layer,
            )
        for k, q in detail.items():
            j = k[1:]
            prod = b["products"]["devices"][q["indoor"]]
            i = t.index("O" + j)
            require(
                t[i + 1 : i + 5] == [q["pair"], *[f"{v:+.3f}" for v in q["outdoor"]]]
                and t[i + 6 : i + 9]
                == [
                    f"{prod['liquid_mm']:g}",
                    f"{prod['gas_mm']:g}",
                    f"{q['length_m']:.3f}",
                ],
                "equipment schedule " + k,
            )
            if "setback_m" in q:
                require(
                    any(
                        "PLAN" in txt
                        and "U" + j in txt
                        and f"Setback {q['setback_m']:.3f} m" in txt
                        for txt in t
                    ),
                    "rack tag " + k,
                )
            h = t.index(k)
            if b["split"].get("low_fan_network"):
                require(
                    "L filt L/s" in t
                    and t[h + 8] == f"{q['low_fan']['loaded']['lps']:.1f}",
                    "low tap schedule " + k,
                )
            require(
                t[h + 1 : h + 4]
                == [f"{q['run_m']:.3f}", f"{q['run_m'] * 20:.1f}", "2.0%"]
                and t[h + 5 : h + 8]
                == [f"{q['lps']:g}", f"{q['trim_pa']:.1f}", f"{q['loaded_lps']:.1f}"],
                "fall and duty " + k,
            )

    metrics = base["verify"](
        folder, m["zones"], split=dict(submitted=required, drawing=drawing)
    )
    txt = " ".join(
        p.extract_text() for p in PdfReader(folder / "Performance.pdf").pages
    )
    if b["split"].get("low_fan_network"):
        text = " ".join(txt.split())
        require("Low fan setting on the installed circuit" in text, "L report")
        flagged = {}
        for k, q in detail.items():
            cols = [k]
            for point in q["low_fan"].values():
                fraction = point["trials"][1]
                cols.extend(
                    (
                        f"{point['lps']:.1f}",
                        f"{point['fan_pa']:.2f}",
                        f"{point['t50_m']:.2f}",
                        f"{100 * fraction:.1f}%",
                    )
                )
                if fraction < b["limits"]["minimum_coverage"]:
                    flagged[k] = "Check"
            cols.append(flagged.get(k, "Model"))
            require(" ".join(cols) in text, "L report " + k)
        require(rec["low_fan_review"] == flagged, "L reach advisories")
        check = runpy.run_path(str(HERE.parent / "operating/verify_wind.py"))[
            "exposure"
        ]
        metrics["wind"] = check(folder, m, b, read(folder / "plan.json"))
    if any(q.get("terminal") == "TMS20" for q in detail.values()):
        for k, q in detail.items():
            require(
                "S" + k[1:] + " " + q.get("terminal", "TMRA") in txt,
                "report outlet " + k,
            )
    require(
        all(
            word in txt
            for word in [
                "Outdoor equipment and routes",
                "Delivered airflow and control",
                "Cooling noise at the facade",
                f"{peak:.1f} dBA",
                *(f"{q['loaded_lps']:.2f}" for q in detail.values()),
            ]
        ),
        "services report",
    )
    if b["split"].get("setout_tolerance_m"):
        require("Installation sensitivity" in txt, "installation report")
        for k, q in detail.items():
            require(
                all(
                    value in txt
                    for value in (
                        f"{q['setback_m']:.3f}",
                        f"{100 * q['worst_clean']:.2f}%",
                        f"{100 * q['worst_filtered']:.2f}%",
                        f"{q['worst_distance_m']:.3f}",
                    )
                ),
                "reported stress " + k,
            )
    require(
        not read(folder / "field-template.json")["measured"]
        and not svc["field_verified"]
        and not svc["construction_approved"],
        "measurement boundary",
    )
    if "windows" in grade:
        n_window = grade["windows"]
        caption = "window bounds" if whole else "window centres"
        require(
            "Installation sensitivity" in txt
            and f"Top ten of {n_window} {caption}" in txt
            and len(read(folder / "field-template.json")["windows"]) == n_window,
            "stack exposure report",
        )
    bc = read(folder / "Coordination/review.json")
    require(
        bc["bcf_sha256"] == doc["BCF"]
        and bc["occurrence"] == rec["coordination"]["occurrence"],
        "coordination",
    )
    metrics.update(
        editable=10 * n,
        pipe_edges=6 * n,
        service=svc["status"],
        dwgs=[doc[k] for k in labels],
        coordination=bc["occurrence"],
        annual_warnings=read(folder / "energy/annual.json")["base"]["warnings"],
        field_verified=False,
    )
    if (
        svc["status"] != "pass"
        or rec["host_warnings"]
        or any(
            key == "envelope_intersection" or "clash" in key or "overlap" in key
            for key in bc["occurrence"]
        )
    ):
        metrics["checks_failed"].append("native service or conflict review")
    if coverage_errors:
        metrics["coverage_errors"] = coverage_errors
        metrics["checks_failed"].extend(
            "loaded reach " + v["key"] for v in coverage_errors
        )
    return metrics


def audit(root):
    study = read(root / "frozen.json")["study"]
    judge = (
        HERE.parent / study / "judge.py"
        if study in ("platform", "exposure", "operating", "low-speed")
        else HERE / "judge.py"
    )
    result = []
    for entry in read(root / "anonymous.json"):
        case, slot = entry["case"], entry["slot"]
        d = root / case
        native = read(d / (slot + "-native.json"))
        if not native["completed"]:
            result.append(dict(case=case, slot=slot, completed=False))
            continue
        folder = d / (slot + "-issue")
        orig = [d / "inputs/building.json", d / "inputs/brief.json"]
        required = [sha(p) for p in orig]
        data = read(folder / "issue.json")["sha256"]
        require(
            [data["Model"], data["Brief"]] == required
            and sha(folder / "plan.json") == entry["plan_sha256"],
            "submitted hashes",
        )
        m, b = map(read, orig)
        grade = runpy.run_path(str(judge))["review"](
            m, b, read(folder / "plan.json"), required
        )
        require(all(entry[k] == v for k, v in grade.items()), "grade changed")
        metrics = verify(folder, m, b, grade)
        result.append(dict(case=case, slot=slot, completed=True, **metrics))
        print(case, slot, "verified", metrics["editable"], metrics["pages"])
    with (root / "independent.json").open("x") as f:
        json.dump(result, f, indent=2)


if __name__ == "__main__":
    audit(Path(sys.argv[1]).resolve())
