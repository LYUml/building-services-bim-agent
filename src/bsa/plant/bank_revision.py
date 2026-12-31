"""Trace the effects of a revised floor brief through two delivered shared-air systems."""

import json
import math
from pathlib import Path

from bsa import workspace
from bsa.issue_files import digest
from . import bank_dx


def verify_basis(previous):
    for path, expected in previous["files"].items():
        if (
            not workspace.allowed(path)
            or not path.is_file()
            or digest(path) != expected
        ):
            raise ValueError("Prior shared issue changed at " + path.name)


def previous(model, folder, destination, brief):
    """Replay the former issue before opening a new output or a host."""
    from . import bank_review, issue_audit

    root, safe = bank_review.inside(folder)
    if Path(destination).resolve().is_relative_to(root):
        raise ValueError("Keep the previous shared issue separate")
    path = safe(root / "issue.json")
    manifest = digest(path)
    original = json.loads(path.read_bytes())
    sha = original["sha256"]
    saved = root / "inputs/brief.json"
    if not saved.exists() and not (root / "inputs").exists():
        # Legacy shared studies used the project brief beside the issue.
        saved = root.parent / "brief.json"
    if (
        not saved.resolve().is_relative_to(
            root if saved.parent != root.parent else root.parent
        )
        or not workspace.allowed(saved)
        or not saved.is_file()
        or digest(saved) != sha["Brief"]
    ):
        raise ValueError("Preserve the original shared issue brief")
    before = json.loads(saved.read_text(encoding="utf-8-sig"))
    if "native_review" not in original or not original.get("annual_proof"):
        raise ValueError(
            "Previous shared study needs native evidence and annual simulation"
        )
    if digest(model) != sha["Model"] or any(
        brief.get(k) != before.get(k) for k in ("simulation", "ifc")
    ):
        raise ValueError("Use the same IFC, room scope and simulation conditions")
    files = {
        path: manifest,
        saved: sha["Brief"],
        safe(root / "performance.json"): sha["Duties"],
        safe(root / "Performance.pdf"): original["report_sha256"],
    }
    issue_audit.bind_previous(root, original, files=files)
    from . import bank_drain, bank_dx_sheet

    live = json.loads((root / "performance.json").read_bytes())
    if "separate_exhaust" in live and "separate_exhaust" not in brief["shared_air"]:
        raise ValueError("Retain the prior separate ventilation scope")
    from . import bank_exhaust_sheet

    if (
        any("loaded" in bank["performance"] for bank in live.get("banks", []))
        and "filter_loading" not in brief["shared_air"]
    ):
        raise ValueError(
            "Retain the prior filter loading study when revising shared air"
        )
    if "condensate" in live and "condensate" not in brief["shared_air"]:
        raise ValueError(
            "Retain the prior gravity drain scope when revising shared air"
        )
    if "heat_rejection" in live and "heat_rejection" not in brief["shared_air"]:
        raise ValueError("Retain the prior paired DX service when revising shared air")
    if (
        "combined" in live.get("heat_rejection", {})
        and "outdoor_sound" not in brief["shared_air"]["heat_rejection"]
    ):
        raise ValueError(
            "Retain the combined outdoor sound check when revising shared air"
        )
    sheets = {
        "M-101",
        "M-501",
        "M-601",
        *bank_drain.sheets(live),
        *bank_dx_sheet.sheets(live),
        *bank_exhaust_sheet.sheets(live),
    }
    if "AirTest" in sha:
        from . import bank_schematic, bank_field

        files[safe(root / bank_field.FILE)] = sha["AirTest"]
        sheets.update(bank_schematic.sheets(live))
    if len(original["sheets"]) != len(sheets):
        raise ValueError("Incomplete prior shared sheet set")
    for row in original["sheets"]:
        label = row["sheet"]
        if label not in sheets:
            raise ValueError("Unknown prior shared sheet")
        sheets.remove(label)
        files[safe(root / label / "Drawing.dwg")] = sha[label]
        files[safe(root / label / "Drawing.pdf")] = row["plot"]["pdf_sha256"]
    basis = dict(
        files=files,
        digest=manifest,
        live=live,
    )
    verify_basis(basis)
    bank_review.run(model, saved, root, evidence=files)
    verify_basis(basis)
    return basis


def number(value, scale=3):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Missing or nonfinite shared-air readback")
    return round(value, scale)


def xyz(points):
    return [number(v, 5) for v in points]


def path(bank, mark, side):
    net = bank["network"]
    evaluation = bank["performance"]["sides"][side]
    runs = evaluation["paths"][mark]
    ducts = net["ducts"]
    if not runs or len(set(runs)) != len(runs):
        raise ValueError("Missing or cyclic shared route at " + mark)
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
        paths = {}
        for side in ("S", "E"):
            for name in perf["sides"][side]["paths"]:
                if name in paths or net["roles"].get(name) not in bank["rooms"]:
                    raise ValueError("Unknown or repeated terminal " + name)
                paths[name] = path(bank, name, side)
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
                pairs=bank_dx.detail(live["heat_rejection"]),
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


def installation(item):
    """Ignore regenerated marks during comparison of physical routes."""
    return [
        (
            port["side"],
            port["position_m"],
            [
                (duct["service"], duct["diameter_mm"], duct["start_m"], duct["end_m"])
                for duct in port["runs"]
            ],
        )
        for port in item["routes"]
    ]


def operation(item):
    return [
        (p["path_pa"], p["balance_pa"], [d["flow_m3h"] for d in p["runs"]])
        for p in item["routes"]
    ]


def drain_effects(before, after):
    old = before.get("drains", {})
    new = after.get("drains", {})
    results = {}
    for name in sorted(set(old) | set(new)):
        if name not in new:
            if name in after["units"]:
                raise ValueError("Retained unit lost its drain " + name)
            status = "Removed"
        elif name not in old:
            status = "Added"
        elif any(
            old[name][k] != new[name][k]
            for k in ("pipe", "receiver", "start_m", "end_m", "bore_mm", "fall_mm")
        ):
            status = "Rerouted"
        else:
            status = "Retained"
        results[name] = dict(
            installation=status,
            changed=[
                k
                for k in ("bound_lph", "peak_lph", "annual_kg", "capacity_lph")
                if old.get(name, {}).get(k) != new.get(name, {}).get(k)
            ],
        )
    return results


def compare(prior_sha, before, after):
    old = before["rooms"]
    new = after["rooms"]
    if not old or old.keys() != new.keys():
        raise ValueError("Changed IFC room coverage")
    changes = {}
    review = []
    prior = before.get("separate_exhaust", {})
    current = after.get("separate_exhaust", {})
    if any(
        g not in current or current[g]["service"] != r["service"]
        for g, r in prior.items()
    ):
        raise ValueError("Lost separate service or changed duty direction")
    changes_aux = {
        g: sorted(k for k, v in r.items() if prior.get(g, {}).get(k) != v)
        for g, r in current.items()
    }
    for guid, b in new.items():
        a = old[guid]
        delta = [
            k
            for k in (
                "requirements",
                "unit",
                "unit_type",
                "terminal",
                "pairs",
                "supply_lps",
                "trim_w",
                "nc_bound",
            )
            if a[k] != b[k]
        ]
        if a.get("control") != b.get("control"):
            delta.append("controls")
        if installation(a) != installation(b):
            delta.append("route")
        if operation(a) != operation(b):
            delta.append("flow_or_pressure")
        affected = "requirements" in delta
        concerns = []
        if not affected:
            for name in ("comfort", "sensitivity", "reach_fraction", "available_m"):
                if b[name] < a[name]:
                    concerns.append(name)
            if b["unmet_h"] > a["unmet_h"]:
                concerns.append("unmet_h")
            if b["nc_bound"] > a["nc_bound"]:
                concerns.append("nc_bound")
            if concerns:
                review.append(dict(guid=guid, room=b["room"], worse=concerns))
        changes[guid] = dict(
            changed=delta,
            scope="demand" if affected else ("shared" if delta else "retained"),
            review=concerns,
        )
    return dict(
        previous_issue_sha256=prior_sha,
        previous=before,
        current=after,
        effects=changes,
        **({"separate_effects": changes_aux} if current else {}),
        **(
            dict(dx_effects=bank_dx.effects(before, after))
            if "pairs" in before or "pairs" in after
            else {}
        ),
        **(
            dict(drain_effects=drain_effects(before, after))
            if "drains" in before or "drains" in after
            else {}
        ),
        review=review,
        construction_approved=False,
    )


def summary(change):
    groups = {s: [] for s in ("demand", "shared", "retained")}
    for guid, effect in change["effects"].items():
        groups[effect["scope"]].append(change["current"]["rooms"][guid]["key"])
    return dict(
        previous_issue_sha256=change["previous_issue_sha256"],
        status="hold" if change["review"] else "awaiting_visual_review",
        **groups,
        review=change["review"],
        **(
            {"separate_effects": change["separate_effects"]}
            if "separate_effects" in change
            else {}
        ),
        **(dict(dx_effects=change["dx_effects"]) if "dx_effects" in change else {}),
        **(
            dict(drain_effects=change["drain_effects"])
            if "drain_effects" in change
            else {}
        ),
        rollback="Retain the original issue and review any regression before adoption.",
    )


def anchor(model, prior):
    return dict(
        previous_issue_sha256=prior["digest"], previous=details(model, prior["live"])
    )


def replay_basis(d, issue, model, prior, safe):
    if prior:
        return anchor(model, prior)
    if "Revision" in issue["sha256"]:
        path = safe(d / "revision.json")
        if digest(path) != issue["sha256"]["Revision"]:
            raise ValueError("Changed shared revision evidence")
        stored = json.loads(path.read_bytes())
        return {key: stored[key] for key in ("previous_issue_sha256", "previous")}


def check_previous(d, issue, m, live, prior):
    from . import bank_review

    path = d / "revision.json"
    if (
        "revision" not in issue
        and "Revision" not in issue["sha256"]
        and not path.exists()
    ):
        if prior:
            raise ValueError("Select a shared revision that identifies its baseline")
        return
    if (
        not path.resolve().is_relative_to(d.resolve())
        or not path.is_file()
        or digest(path) != issue["sha256"].get("Revision")
    ):
        raise ValueError("Changed shared revision evidence")
    recorded = json.loads(path.read_bytes())
    # Recreate the installed side in all replays. A baseline must be supplied
    # to authenticate both endpoints instead of relying on the embedded delta.
    original = details(m, prior["live"]) if prior else recorded["previous"]
    identity = prior["digest"] if prior else recorded["previous_issue_sha256"]
    delta = compare(identity, original, details(m, live))
    bank_review.check_json(path, delta)
    bank_review.same(summary(delta), issue["revision"], "revision result")
    return delta


def pages(change, page, row, text, checks):
    before, after = change["previous"], change["current"]
    if "separate_effects" in change:
        labels = sorted(change["separate_effects"])
        for i in range(0, len(labels), 12):
            title = "Separate ventilation after the change"
            page(
                title,
                "Before and after by IFC room. PS supplies outside air. PX discharges sanitary air. Area denotes the required net transfer opening.",
            )
            checks.append(title)
            cols = [40, 113, 189, 294, 387, 487, 590, 700]
            row(
                141,
                cols,
                [
                    "Room",
                    "Service",
                    "Flow L/s",
                    "D mm",
                    "Area cm2",
                    "Fan",
                    "Loaded Pa",
                    "Spare Pa",
                ],
                True,
            )
            for j, guid in enumerate(labels[i : i + 12]):
                current = after["separate_exhaust"][guid]
                prior = before.get("separate_exhaust", {}).get(guid, {})

                def display(record, key):
                    value = record.get(key)
                    if value is None:
                        return "-"
                    return str(value) if key == "fan" else f"{value:g}"

                row(
                    165 + 21 * j,
                    cols,
                    [
                        current["room"],
                        "P" + current["service"],
                        *(
                            display(prior, k) + " / " + display(current, k)
                            for k in (
                                "lps",
                                "mm",
                                "free_cm2",
                                "fan",
                                "loaded_pa",
                                "margin_pa",
                            )
                        ),
                    ],
                )
            text(
                36,
                465,
                "Check the actual grille free area, donor pressure and fan setting again after any change to the air path.",
                10,
            )
            text(
                36,
                490,
                "Opening centres and routes are listed on the separate ventilation drawings. See revision.json for the changes by room.",
                10,
            )
    if "drain_effects" in change:
        labels = sorted(change["drain_effects"])
        for i in range(0, len(labels), 12):
            title = "Condensate after the change"
            page(
                title,
                "Before and after by equipment mark. Peak denotes a simulated hourly average. Check actual pan connections on site.",
            )
            checks.append(title)
            columns = [40, 125, 229, 335, 466, 593, 704]
            row(
                140,
                columns,
                [
                    "Unit",
                    "Route",
                    "Fall mm",
                    "Bound L/h",
                    "Peak L/h",
                    "Year kg",
                    "Capacity L/h",
                ],
                True,
            )
            for j, name in enumerate(labels[i : i + 12]):
                values = [name, change["drain_effects"][name]["installation"]]
                for field in (
                    "fall_mm",
                    "bound_lph",
                    "peak_lph",
                    "annual_kg",
                    "capacity_lph",
                ):
                    values.append(
                        "/".join(
                            f"{v['drains'][name][field]:.2f}"
                            if name in v.get("drains", {})
                            else "-"
                            for v in (before, after)
                        )
                    )
                row(166 + 21 * j, columns, values)
            text(
                36,
                467,
                "Retained denotes the same physical branch and receiving point. Condensate mass can change with room demand.",
            )
            text(
                36,
                496,
                "See M-502 onwards for current inverts and the proposed boundary at each local air break.",
            )
    keys = sorted(change["effects"], key=lambda k: after["rooms"][k]["key"])
    for start in range(0, len(keys), 14):
        title = "Effects of the revised brief"
        page(
            title,
            "Previous and current peak room duties and annual simulation. Shared includes branches affected by other rooms.",
        )
        checks.append(title)
        cols = [40, 93, 165, 238, 316, 401, 471, 552, 629, 716]
        row(
            128,
            cols,
            [
                "Zone",
                "Effect",
                "People",
                "Cool W",
                "OA L/s",
                "Air L/s",
                "Pairs",
                "PMV %",
                "Unmet h",
                "Review",
            ],
            True,
        )
        for i, key in enumerate(keys[start : start + 14]):
            effect = change["effects"][key]
            old, new = (v["rooms"][key] for v in (before, after))

            def pair(field, digits=0, duty=False, scale=1):
                values = [
                    (r["requirements"] if duty else r)[field] * scale
                    for r in (old, new)
                ]
                return "/".join(f"{x:.{digits}f}" for x in values)

            row(
                151 + 19 * i,
                cols,
                [
                    new["key"],
                    effect["scope"],
                    pair("people", duty=True),
                    pair("cooling_w", duty=True),
                    pair("outdoor_lps", 1, True),
                    pair("supply_lps"),
                    pair("pairs"),
                    pair("comfort", 1, scale=100),
                    pair("unmet_h", 2),
                    "Check" if effect["review"] else "-",
                ],
            )
        text(
            36,
            434,
            "Values show prior / current. OA is the outdoor air requirement. PMV % is occupied PMV and PPD compliance.",
            9,
        )
        text(
            36,
            455,
            f"HVAC electricity   {before['hvac_kwh']:,.2f} / {after['hvac_kwh']:,.2f} kWh     Peak hourly mean   {before['peak_hour_kw']:.3f} / {after['peak_hour_kw']:.3f} kW",
            11,
            True,
        )
        text(
            36,
            478,
            f"Rooms requiring further review    {len(change['review'])}     /     Check all affected routes and the detailed pressure and duty changes in revision.json.",
            9,
        )
        text(
            36,
            499,
            "Keep the earlier issue available for rollback. Equipment, room air delivery and cooling duties require project verification.",
            9,
        )
        text(36, 527, "Prior issue SHA-256    " + change["previous_issue_sha256"], 9)
        checks.append(change["previous_issue_sha256"])
