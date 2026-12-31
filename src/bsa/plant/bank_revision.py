"""Trace the effects of a revised floor brief through two delivered shared-air systems."""

import json
from pathlib import Path

from bsa import workspace
from bsa.issue_files import digest
from . import bank_evidence
from .bank_snapshot import (
    details as details,
    exhaust_details as exhaust_details,
    number as number,
    path as path,
    requirements as requirements,
    xyz as xyz,
)
from .bank_changes import (
    compare as compare,
    drain_effects as drain_effects,
    installation as installation,
    operation as operation,
    summary as summary,
)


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
    from . import bank_review, review_evidence

    root, safe = bank_evidence.inside(folder)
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
    review_evidence.bind_previous(root, original, files=files)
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
    bank_evidence.check_json(path, delta)
    bank_evidence.same(summary(delta), issue["revision"], "revision result")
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
