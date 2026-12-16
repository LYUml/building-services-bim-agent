"""Trace one task-defined storey from raw IFC identities to room design duties.

Room label extraction and translation adapted from ifc2plan's ifc_processor.py,
get_room_name_original and get_room_type. Copyright (c) 2024 Burak Yildiz,
(c) 2026 Data Refinery Lab. MIT. See ifc2plan.LICENSE and upstream.json.
"""

from collections import Counter
import math
import unicodedata

from bsa.roomair import capacity, design
from . import ifc_connections, ifc_voids, storey_choice
from .sheet_sets import CAPACITY


def names(element, rel):
    """Preserve conflicting source values for the brief to resolve."""
    reference = rel.get_pset(element, "Pset_SpaceCommon", "Reference")
    return {
        k: str(v).strip()
        for k, v in (
            ("Pset_SpaceCommon.Reference", reference),
            ("LongName", element.LongName),
            ("ObjectType", element.ObjectType),
        )
        if v is not None and str(v).strip()
    }


def normal(value):
    if not isinstance(value, str):
        return ""
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def rules(cfg, kinds):
    if (
        not isinstance(cfg, dict)
        or set(cfg) != {"storey", "uses", "exclude", "source", "match"}
        or not (normal(cfg["storey"]) or isinstance(cfg["storey"], dict))
        or not normal(cfg["source"])
        or cfg["match"] not in ("full", "first_word")
    ):
        raise ValueError(
            "Specify a named IFC storey, source, matching method, uses and exclusions"
        )
    if (
        not isinstance(cfg["uses"], dict)
        or not cfg["uses"]
        or not isinstance(cfg["exclude"], dict)
    ):
        raise ValueError("Supply a room use map and any explicit exclusions")
    table = {}
    for disposition, field in (("selected", "uses"), ("excluded", "exclude")):
        for raw, value in cfg[field].items():
            key = normal(raw)
            if (
                not key
                or key in table
                or not normal(value)
                or cfg["match"] == "first_word"
                and " " in key
            ):
                raise ValueError(
                    "Provide distinct unambiguous IFC use labels and reasons"
                )
            if disposition == "selected" and value not in kinds:
                raise ValueError("Unrecognised room use in the brief")
            table[key] = (disposition, value)
    return table


def match(names, table, method):
    # Preserve ifc2plan's blank-cell handling and optional first-word translation.
    # Check all named fields before accepting a match.
    evidence = {}
    decisions = set()
    for field, value in names.items():
        value = normal(value)
        if not value:
            continue
        token = value.split()[0] if method == "first_word" else value
        mapped = table.get(token)
        if mapped is not None:
            evidence[field] = token
            decisions.add(mapped)
    if len(decisions) != 1:
        why = "Conflicting room uses" if decisions else "Unmapped room use"
        return dict(status="unresolved", reason=why, evidence=evidence)
    kind, v = decisions.pop()
    return dict(
        status=kind,
        evidence=evidence,
        **({"use": v} if kind == "selected" else {"reason": v}),
    )


def classify(data, brief):
    src = brief["ifc"]
    if "rooms" in src:
        raise ValueError("Select by named IFC scope or by explicit GUIDs, never both")
    if "ifc_sha256" in src and src["ifc_sha256"] != data["ifc_sha256"]:
        raise ValueError("IFC digest differs from the task")
    cfg = src["scope"]
    table = rules(cfg, brief["kinds"])
    report = dict(
        schema="bsa.ifc-room-scope/1",
        ifc_sha256=data["ifc_sha256"],
        brief_sha256=data["brief_sha256"],
        building_guid=data["building_guid"],
        storey=cfg["storey"],
        source=cfg["source"],
        match=cfg["match"],
        storeys=sorted(set(r["storey"] for r in data["rooms"].values() if r["storey"])),
        inventory_rooms=len(data["rooms"]),
        geometry_pending=len(data["pending"]),
        rooms={},
        issues=[],
        construction_approved=False,
    )
    rows = report["rooms"]
    failures = report["issues"]
    if data["pending"]:
        failures.append(dict(code="geometry_pending", count=len(data["pending"])))
    choice = None
    if isinstance(cfg["storey"], dict):
        decisions = {
            guid: match(r.get("names", {"LongName": r["label"]}), table, cfg["match"])
            for guid, r in data["rooms"].items()
        }
        study = storey_choice.rank(data, cfg["storey"], decisions)
        report["selection"] = study
        failures.extend(study["issues"])
        choice = study["chosen"]
        if choice is None:
            report.update(
                storey=None, counts=dict(selected=0, excluded=0, unresolved=0)
            )
            return {}, report
        report["storey"] = study["floors"][choice]["name"] or choice
    for guid, r in sorted(data["rooms"].items()):
        if choice is not None and r["floor"] != choice:
            continue
        if choice is None and normal(r["storey"]) != normal(cfg["storey"]):
            continue
        labels = r.get("names", {"LongName": r["label"]})
        rows[guid] = dict(
            id=r["id"],
            floor=r["floor"],
            storey=r["storey"],
            number=r["number"],
            labels=labels,
            quantities=r.get("quantities", {}),
            wall_boundaries=r.get("wall_boundaries", []),
            **(
                dict(boundary_source=r["boundary_source"])
                if "boundary_source" in r
                else {}
            ),
            section_m2=r["section_m2"],
            **match(labels, table, cfg["match"]),
        )
    if len({r["floor"] for r in rows.values()}) != 1:
        failures.append(dict(code="storey_missing_or_ambiguous"))
    for guid, r in rows.items():
        if r["status"] == "unresolved":
            failures.append(dict(code="room_use", guid=guid, reason=r["reason"]))
    scope = {g: r["use"] for g, r in rows.items() if r["status"] == "selected"}
    if data.get("shading_assemblies"):
        report["shading_assemblies"] = data["shading_assemblies"]
        for guid in ifc_connections.conflicts(data, scope):
            failures.append(dict(code="shading_interference", guid=guid))
    for guid in scope:
        if "connection_review" in data["rooms"][guid]:
            rows[guid]["connection_review"] = data["rooms"][guid]["connection_review"]
    for guid, voids in ifc_voids.affected(data, scope).items():
        failures.append(dict(code="unfilled_void", guid=guid, openings=voids))
        rows[guid]["unfilled_voids"] = voids
    for guid in sorted(scope.keys() & data.get("area_review", {}).keys()):
        info = data["area_review"][guid]
        failures.append(dict(code="space_area", guid=guid, reason=info["reason"]))
        rows[guid]["area_review"] = info
    if not scope:
        failures.append(dict(code="no_selected_rooms"))
    report["counts"] = {
        k: sum(r["status"] == k for r in rows.values())
        for k in ("selected", "excluded", "unresolved")
    }
    return scope, report


def record_envelope(model, report):
    """Retain the thermal assumptions on both split and shared issues."""
    if model.get("thermal_openings"):
        report["thermal_openings"] = model["thermal_openings"]
    for source in model["ifc_rooms"].values():
        if "connection_review" in source:
            report["rooms"][source["guid"]]["connection_review"] = source["connection_review"]


def evaluate(model, brief, report):
    """Report load and outdoor flow even when the requested split route cannot fit."""
    record_envelope(model, report)
    design.validate(brief)
    from . import parallel

    multi = parallel.policy(brief)
    failures = report["issues"]
    counts = Counter()
    for z in model["zones"]:
        guid = model["ifc_rooms"][z["id"]]["guid"]
        row = report["rooms"][guid]
        mounts = model["mounts"][z["key"]]
        if "adjacent_service" in brief.get("split", {}):
            row["adjacent_axes"] = sum("transit" in s for s in mounts)
            row["direct_axes"] = len(mounts) - row["adjacent_axes"]
        if blocked := model.get("facade_conflicts", {}).get(z["key"]):
            row["facade_conflicts"] = blocked
        duty = design.duty(z, brief)
        row.update(
            key=z["key"],
            base=z["base"],
            roof=z["roof"],
            facade_m=z["facade_m"],
            glass_m2=z["glass_m2"],
            duty=duty,
            candidate_axes=len(mounts),
        )
        if not mounts:
            failures.append(dict(code="no_direct_split_axis", guid=guid, key=z["key"]))
        try:
            product = design.choose(duty, brief, z)
        except ValueError as err:
            row["capacity_gap"] = capacity.diagnose(duty, brief, z)
            if (
                multi
                and row["capacity_gap"]["minimum_pairs"] <= multi["max_units_per_room"]
            ):
                row["parallel_review"] = True
                continue
            failures.append(
                dict(code="paired_capacity", guid=guid, key=z["key"], reason=str(err))
            )
        else:
            row["capacity_screen"] = dict(
                indoor=product[0],
                outdoor=product[1],
                nominal_supply_lps=product[5],
                installation_verified=False,
            )
            counts[product[0]] += 1
    ordered = [row for row in report["rooms"].values() if row["status"] == "selected"]
    if len(ordered) != len(model["zones"]) or any("duty" not in r for r in ordered):
        raise ValueError("IFC design scope mismatch")
    sums = {
        name: math.fsum(r["duty"][name] for r in ordered)
        for name in ("sensible_w", "latent_w", "cooling_w", "heating_w")
    }
    if "room_program" in brief:
        sums["outdoor_lps"] = math.fsum(
            r["duty"]["program"]["outdoor_lps"] for r in ordered
        )
        sums["people"] = sum(r["duty"]["program"]["people"] for r in ordered)
    report.update(
        design_day_sums=sums,
        capacity_screen=dict(counts),
        basis="Duties use the measured space section before selection margin. Declared net and gross areas are separate. No diversity or annual inference. Capacity matches exclude routing, operating-point and acoustic checks.",
        rooms_with_axes=sum(bool(r["candidate_axes"]) for r in ordered),
    )
    if len(ordered) > CAPACITY:
        # A full table changes the drawing index, never the design scope.
        report["sheet_capacity"] = dict(
            code="service_sheet_capacity", rooms=len(ordered), limit=CAPACITY
        )
    if any(r["code"] == "no_direct_split_axis" for r in failures):
        report["next_review"] = (
            "Evaluate a shared system or an alternative permitted service path. Keep every selected room in scope."
        )
    elif not failures and "shared_alternative" in brief:
        from bsa.plant import system_choice

        system_choice.screen_height(model, brief, report)
    return report


TITLE = "Space boundaries and area basis"


def basis_rows(report):
    def area(q, name):
        values = q.get(name, [])
        if len(values) != 1:
            return "Review" if values else "-"
        return f"{values[0]['m2']:.4f}"

    for r in sorted(report["rooms"].values(), key=lambda v: v.get("key", "")):
        if r["status"] != "selected":
            continue
        q = r["quantities"]
        yield [
            r["key"],
            f"{r['section_m2']:.4f}",
            area(q, "GrossFloorArea"),
            area(q, "NetFloorArea"),
            f"{r['facade_m']:.3f}",
            f"{r['glass_m2']:.3f}",
            str(len(r["wall_boundaries"])),
        ]


def inventory_line(report):
    counts = report["counts"]
    return (
        f"Storey inventory {len(report['rooms'])}    /    Selected {counts['selected']}"
        f"    /    Excluded by brief {counts['excluded']}    /    Unresolved {counts['unresolved']}"
    )


def pages(report, page, row, txt, ink, rust):
    if "selection" in report:
        storey_choice.pages(report["selection"], page, row, txt)
    records = list(basis_rows(report))
    for start in range(0, len(records), 12):
        page(
            TITLE,
            "Area-based gains and occupancy use the measured space section. The two declared IFC quantities are shown separately.",
        )
        txt(36, 121, inventory_line(report), 12, ink, True)
        xs = [40, 116, 236, 356, 485, 607, 690]
        row(
            163,
            xs,
            [
                "Zone",
                "Section m2",
                "IFC gross m2",
                "IFC net m2",
                "Exterior wall m",
                "Glass m2",
                "Wall references",
            ],
            True,
        )
        for i, record in enumerate(records[start : start + 12]):
            row(188 + i * 20, xs, record)
        txt(36, 446, "Basis for the room loads", 13, ink, True)
        txt(
            36,
            473,
            "Check original wall links, connection strips and opening allocations. Internal virtual contacts give no air transfer."
            if report.get("thermal_openings") or any("connection_review" in r for r in report["rooms"].values())
            else "The exterior wall length follows the physical wall faces at the room perimeter. Glass is the modelled opening area.",
        )
        txt(
            36,
            493,
            "A dash indicates no supported area quantity in square metres. Review indicates more than one value. Check the original source.",
        )
        txt(
            36,
            513,
            "See ifc_scope in the saved building input for the exclusions, use references, quantities and wall identities.",
        )
        txt(
            36,
            534,
            "Confirm the area definition for occupancy and ventilation with the project team before using these rates.",
            10,
            rust,
        )


def verify_report(text, report):
    if "selection" in report:
        storey_choice.verify(text, report["selection"])
    body = " ".join(text.split())
    if (
        TITLE not in body
        or " ".join(inventory_line(report).split()) not in body
        or any(body.count(" ".join(values)) != 1 for values in basis_rows(report))
    ):
        raise ValueError(
            "IFC room coverage or area basis missing from performance report"
        )
