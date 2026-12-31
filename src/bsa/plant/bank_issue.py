"""Reissue and verify a shared-air IFC proposal from the original design inputs."""

from .bank_space import context, openings, additional_rooms
from . import system_choice, bank_drain, bank_dx, bank_dx_sheet, bank_exhaust


def physical_model(model, level, plan, brief):
    from .bank_season import registers
    from .bank_prestart import note

    targets = registers(plan["banks"], brief["loads"])
    prestart = {
        k: note(u) for u in plan["banks"] if "prestart" in u for k in u["rooms"]
    }
    contact = {
        k: "AH" + u["tag"]
        for u in plan["banks"]
        if "coil_contact" in u
        for k in u["rooms"]
    }
    winter = {
        k: (u["tag"], u["winter_limit"])
        for u in plan["banks"]
        if "winter_limit" in u
        for k in u["rooms"]
    }
    lv = context(model, level, plan)
    lv["air_openings"] = openings(plan)
    separate = plan.get("separate_exhaust", {}).get("circuits", {})
    zones = {c["entry"]["zone"]: c["entry"] for c in separate.values()}
    rows = {k: r for v in plan["banks"] for k, r in v["rooms"].items()}
    outside = {
        k: value
        for bank in plan["banks"]
        for k, value in bank["network"]
        .get("air_balance", {})
        .get("delivered_lps", {})
        .items()
    }
    for room in lv["boundaries"]:
        if room["key"] in zones:
            entry = zones[room["key"]]
            room["program"] = "Ventilation %s / %s / %.3f L/s" % (
                entry["terminal"],
                entry["fan"],
                entry["lps"],
            )
            continue
        if room["key"] in targets:
            room["control"] = "Heat trim Oct-Apr %.2f C / May-Sep %.2f C" % tuple(
                targets[room["key"]]
            )
        if room["key"] in winter:
            tag, limit = winter[room["key"]]
            room["control"] = " / ".join(
                filter(
                    None,
                    [
                        room.get("control"),
                        f"Control AH{tag} Oct-Apr upper request {limit:.1%} of band",
                    ],
                )
            )
        if tag := contact.get(room["key"]):
            room["control"] = " / ".join(
                filter(
                    None,
                    (
                        room.get("control"),
                        f"Control {tag} close bypass on dew point risk",
                    ),
                )
            )
        if rule := prestart.get(room["key"]):
            room["control"] = " / ".join(filter(None, (room.get("control"), rule)))
        row = rows[room["key"]]
        p = row["duty"]["program"]
        room["program"] = (
            "People %d / OA minimum %.3f L/s / Supply and extract %.1f L/s"
            % (p["people"], p["outdoor_lps"], row["flow_lps"])
        )
        room["kind"] = p["use"]
        if outside:
            room["program"] = (
                "People %d / OA min %.3f L/s / OA design %.3f L/s / Supply and return %.1f L/s"
                % (p["people"], p["outdoor_lps"], outside[room["key"]], row["flow_lps"])
            )
    a = dict(
        nodes={
            k: v for bank in plan["banks"] for k, v in bank["network"]["nodes"].items()
        },
        ducts={
            k: v for bank in plan["banks"] for k, v in bank["network"]["ducts"].items()
        },
        levels=[lv],
    )
    for c in separate.values():
        for group in ("nodes", "ducts"):
            if a[group].keys() & c["network"][group].keys():
                raise ValueError("Duplicate separate ventilation mark")
            a[group].update(c["network"][group])
    return bank_dx.install(bank_drain.install(a, plan, brief), plan)


def audit(model, b, a, plan, receipt):
    import copy
    import math
    from bsa.roomair.native import verify_air
    from . import bank_rooms, bank_graph, bank_columns, pressure

    all_rooms = model["zones"] + additional_rooms(model, plan)
    items, survey = verify_air(a, all_rooms, receipt, shared=True)
    context = a["levels"][0]
    if receipt["warnings"] or receipt["alerts"]:
        raise ValueError(
            "Check native air warnings "
            + str((receipt["warnings"] + receipt["alerts"])[:2])
        )
    if any(
        not abs(survey["areas"][r["key"]] - r["net_area_m2"]) < 0.01 for r in all_rooms
    ):
        raise ValueError("Reopened room area")
    if survey["program"] != {
        r["key"]: [r["kind"], r["program"]] for r in context["boundaries"]
    }:
        raise ValueError("Reopened occupancy or duty")
    if survey.get("control", {}) != {
        r["key"]: r["control"] for r in context["boundaries"] if "control" in r
    }:
        raise ValueError("Reopened seasonal control")
    cuts = context["air_openings"]
    if len(cuts) != len(survey["air_openings"]):
        raise ValueError("Reopened opening count")
    for cut in cuts:
        width = cut["opening_m"]
        readings = survey["air_openings"].get(cut["duct"])
        if (
            not readings
            or not math.dist(readings, [width, width, 0.0, cut["depth_m"]]) < 0.0002
        ):
            raise ValueError("Wall section " + cut["duct"])
    from .service_topology import terminal_branches

    labels = []
    for key, branch in terminal_branches(a).items():
        r = items[branch]
        labels.append(f"{key} D{r['mm']:g} {items[key]['airflow']:g} m3/h")
    if sorted(labels) != sorted(" ".join(s.split()) for s in receipt["labels"]):
        raise ValueError("Reopened terminal labels")
    air = bank_rooms.conditions(b)
    banks = copy.deepcopy(plan["banks"])
    for bank in banks:
        net = bank["network"]
        for key, d in net["ducts"].items():
            o = items[key]
            net["ducts"][key] = pressure.resized(
                dict(d, q=o["q"], m=o["m"]), o["mm"], air
            )
        for key, node in net["nodes"].items():
            node["xyz"] = items[key]["xyz"]
        bank_columns.confirm(model, air, bank, items, b)
        if "simulation" in b:
            for k, r in bank["rooms"].items():
                live_flow = (
                    sum(
                        items[mark]["airflow"]
                        for mark, zone in net["roles"].items()
                        if zone == k and mark.startswith("S")
                    )
                    / 3.6
                )
                if abs(live_flow - r["flow_lps"]) > 0.01:
                    raise ValueError("Reopened room airflow " + k)
                r["flow_lps"] = live_flow
        if "air_balance" in net:
            from .mixing import confirm

            confirm(net, bank["rooms"])
        original = bank.pop("performance")
        unit = next(u for u in air["units"] if u["id"] == bank["unit"])
        live = bank_graph.performance(
            net, air, unit, bank["supply_c"], bank["heat_supply_c"]
        )
        for s in "SE":
            actual = live["sides"][s]
            expected = original["sides"][s]
            if actual["paths"] != expected["paths"] or any(
                abs(actual["path_pa"][k] - v) > 0.02
                for k, v in expected["path_pa"].items()
            ):
                raise ValueError("Reopened pressure drift " + bank["tag"] + s)
        bank["revision"] = {k: original[k] for k in ("initial_pa", "changes")}
        if "loaded" in live:
            for side, state in live["loaded"]["sides"].items():
                prior = original["loaded"]["sides"][side]
                if (
                    state["terminal_lps"].keys() != prior["terminal_lps"].keys()
                    or abs(state["required_pa"] - prior["required_pa"]) > 0.02
                    or any(
                        abs(flow - items[mark]["airflow"] / 3.6) > 0.01
                        or abs(flow - prior["terminal_lps"][mark]) > 0.01
                        for mark, flow in state["terminal_lps"].items()
                    )
                ):
                    raise ValueError("Reopened filter duty drift " + bank["tag"] + side)
                bank["revision"].setdefault("initial_loaded_margin_pa", {})[side] = (
                    prior["initial_margin_pa"]
                )
        bank["performance"] = live
    from .bank_season import registers

    system_choice.check(model, banks)
    separate = bank_exhaust.review(plan, air, items)
    if separate:
        banks[0]["separate_fan_w"] = separate["clean_w"]
    settings = registers(banks, b["loads"])
    drainage = bank_drain.review(a, plan, b, receipt) if "condensate" in plan else None
    dx = {}
    if "heat_rejection" in b["shared_air"]:
        if not drainage or "heat_rejection" not in plan:
            raise ValueError("Missing paired heat rejection and drainage")
        dx = bank_dx.review(
            model, b, banks, plan, receipt["services"]["items"], separate=separate
        )
    elif "heat_rejection" in plan:
        raise ValueError("Unrequested DX connections")
    return dict(
        banks=banks,
        **(dict(separate_exhaust=separate) if separate else {}),
        **(dict(condensate=drainage) if drainage else {}),
        **(dict(heat_rejection=dx) if dx else {}),
        **(dict(seasonal_c=settings) if settings else {}),
        traced=len(labels),
        checked=len(items) + (receipt["services"]["editable"] if drainage else 0),
        openings=len(cuts),
        field_verified=False,
    )


def run(
    model,
    brief,
    out,
    *,
    proposal,
    revit,
    runner,
    autocad,
    weather=None,
    revise_from=None,
):
    import json
    from pathlib import Path
    from bsa import drawing_document, workspace
    from . import bank_sheet, bank_report, banks, native, bank_revision, bank_response
    from bsa.issue_files import digest, save

    m, level, b, hashes, d = banks.inputs(model, brief, out)
    basis = None
    if revise_from is not None:
        if not weather or "simulation" not in b or proposal is not None:
            raise ValueError(
                "Revise directly from the shared issue with project weather and no overriding proposal"
            )
        basis = bank_revision.previous(model, revise_from, d, b)
    anchor = bank_revision.anchor(m, basis) if basis else None
    design = bank_response.initial_plan(m, b, hashes, anchor)
    simulated = "simulation" in b or weather is not None
    if simulated:
        from . import bank_feedback

        exe = bank_feedback.prepare(b, weather)
        study = d / "study"
        design, record = bank_feedback.compare(
            m,
            b,
            hashes,
            design,
            study,
            weather,
            exe,
            basis=anchor,
        )
        if design is None:
            if basis:
                bank_revision.verify_basis(basis)
            return bank_feedback.hold(study)
        if list(map(digest, (model, brief))) != hashes:
            raise ValueError("Design inputs changed before authoring")
    if proposal:
        if not workspace.allowed(proposal):
            raise ValueError("Select the original shared air proposal")
        old = json.loads(Path(proposal).read_text(encoding="utf-8-sig"))
        if old != json.loads(json.dumps(design, allow_nan=False)):
            raise ValueError("Shared air proposal or project inputs changed")
    a = physical_model(m, level, design, b)
    if basis:
        bank_revision.verify_basis(basis)
    if not simulated:
        d.mkdir(parents=True, exist_ok=False)
    (d / "inputs").mkdir()
    frozen_brief = d / "inputs/brief.json"
    with frozen_brief.open("xb") as target:
        target.write(Path(brief).read_bytes())
    if digest(frozen_brief) != hashes[1]:
        raise ValueError("Changed shared issue brief before native authoring")
    save(d / "plan.json", design)
    receipt, status = native.author(m, b, a, d, revit, runner)
    if status != 0:
        raise ValueError("Check Revit process exit")
    live = audit(m, b, a, design, receipt)
    details = {}
    if simulated:
        simulation = bank_feedback.replay(
            d / "annual", m["zones"], design, live, b, weather, exe, record
        )
        live["annual"] = simulation
        if "separate_exhaust" in live:
            bank_exhaust.reconcile(live)
        bank_drain.compare_annual(live, b)
        live["comparison"] = record
        from . import bank_weather

        live["weather_review"] = bank_weather.calculate(m, b, live, d / "annual")
        details = dict(
            weather_review=bank_weather.summary(live["weather_review"]),
            comparison=str(study / "comparison.json"),
            selected=record["selected"],
            annual_status=simulation["status"],
            hvac_kwh=simulation["hvac_kwh"],
            worst_unmet_h=simulation["worst_unmet_h"],
            min_comfort=simulation["min_comfort"],
            min_sensitivity=simulation["min_sensitivity"],
        )
    save(d / "performance.json", live)
    artifacts = dict(
        Model=hashes[0],
        Brief=hashes[1],
        Proposal=digest(d / "plan.json"),
        Revit=digest(d / "Air.rvt"),
        Readback=digest(d / "reopened.json"),
        Duties=digest(d / "performance.json"),
    )
    change = {}
    if basis:
        delta = bank_revision.compare(
            basis["digest"],
            bank_revision.details(m, basis["live"]),
            bank_revision.details(m, live),
        )
        if delta["review"]:
            raise ValueError(
                "Regression after native shared-air replay. Keep prior issue"
            )
        save(d / "revision.json", delta)
        artifacts["Revision"] = digest(d / "revision.json")
        change["revision"] = bank_revision.summary(delta)
        live["revision"] = delta
    from . import bank_field, bank_schematic

    test_plan = bank_field.measurement_plan(m, live, receipt, artifacts)
    save(d / bank_field.FILE, test_plan)
    artifacts["AirTest"] = digest(d / bank_field.FILE)
    live["measurement_plan"] = test_plan
    sheets = []
    generators = [bank_sheet.floor, bank_sheet.section]
    generators.extend(bank_drain.sheets(live).values())
    generators.extend(bank_dx_sheet.sheets(live).values())
    if simulated:
        generators.append(bank_sheet.controls)
    generators.extend(bank_schematic.sheets(live).values())
    from . import bank_exhaust_sheet

    generators.extend(bank_exhaust_sheet.sheets(live).values())
    for generate in generators:
        document = generate(m, level, live)
        name = document["sheet"]["number"]
        source = d / (name + ".json")
        save(source, document)
        result = drawing_document.run(source, d / name, autocad=Path(autocad))
        plot = result["plot"]
        if not (
            result["native_reopen_pass"]
            and plot["dwg_unchanged"]
            and plot["pdf_reference_pass"]
        ):
            raise ValueError("Check native shared air drawing " + name)
        cells = bank_sheet.verify(document, d / name / "reopened/source-export.dxf")
        artifacts[name] = result["dwg_sha256"]
        sheets.append(dict(sheet=name, reopened=True, text_count=cells, plot=plot))
    report = d / "Performance.pdf"
    pages = bank_report.publish(report, m, b, design, live, artifacts)
    if basis:
        bank_revision.verify_basis(basis)
        if digest(d / "revision.json") != artifacts["Revision"]:
            raise ValueError("Shared air change record changed during issue")
    if list(map(digest, (model, brief))) != hashes or digest(frozen_brief) != hashes[1]:
        raise ValueError("Shared air source changed during issue")
    result = dict(
        building=m["building"],
        **system_choice.summary(m),
        **change,
        native_review=native.issue_audit.certificate(d),
        sha256=artifacts,
        report_sha256=digest(report),
        pages=pages,
        revit_exit=status,
        traced=live["traced"],
        checked=live["checked"],
        openings=live["openings"],
        sheets=sheets,
        zones=len(m["zones"]),
        units=len(live["banks"]),
        **bank_dx.summary(live),
        **bank_exhaust.summary(live),
        host_warnings=[],
        visual_review="pending",
        construction_approved=False,
        measured_airflow=False,
        measurement_plan=bank_field.summary(test_plan),
        **({"weather_review": details["weather_review"]} if simulated else {}),
        **(
            dict(
                annual_proof=digest(d / "annual/proof.json"),
                comparison_sha256=digest(study / "comparison.json"),
                selected=record["selected"],
            )
            if simulated
            else {}
        ),
    )
    save(d / "issue.json", result)
    return dict(
        issue=str(d / "issue.json"),
        **system_choice.summary(m),
        **bank_exhaust.summary(live),
        **change,
        native_review=result["native_review"],
        **details,
        traced=live["traced"],
        checked=live["checked"],
        openings=live["openings"],
        dwg_reopened=len(sheets),
        measurement_plan=result["measurement_plan"],
        report_pages=pages,
        visual_review="pending",
        construction_approved=False,
    )
