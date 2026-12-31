"""Recheck the preceding issue, minimise physical changes, then compare readbacks."""

from bsa.unit_selection import winter
import json
import math
from pathlib import Path
import re

from bsa import workspace
from bsa.issue_files import digest
from bsa.roomair import design, energy
from . import hood_allowance, layout, operation_change, outdoor_change, reach, terminals

TITLE = "Changes from the previous issue"


def load(root, path):
    resolved = (root / path).resolve()
    if (
        not resolved.is_relative_to(root)
        or not workspace.allowed(resolved)
        or not resolved.is_file()
    ):
        raise ValueError("Missing project evidence " + path)
    return resolved


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check_manifest(previous):
    for path, expected in previous["files"].items():
        if (
            not workspace.allowed(path)
            or not path.is_file()
            or digest(path) != expected
        ):
            raise ValueError("Changed previous issue " + path.name)


def snapshot(folder, destination):
    root = Path(folder).resolve()
    dest = Path(destination).resolve()
    if dest.is_relative_to(root):
        raise ValueError("Keep the previous issue separate from new output")
    path = load(root, "issue.json")
    manifest = digest(path)
    info = read(path)
    sha = info["sha256"]
    files = {path: manifest}
    if info["revit_exit"] != 0 or not info["sheets"] or info.get("refinement"):
        raise ValueError(
            "Use a completed split issue without a conditional glazing amendment"
        )
    for key, relative in {
        "Proposal": "plan.json",
        "Revit": "Air.rvt",
        "Annual": "energy/annual.json",
        "Readback": "reopened.json",
        "Services": "services.json",
        "BCF": "Coordination/Coordination.bcf",
        "Traverse": "field-template.json",
        "Logger map": "logger-map.json",
    }.items():
        files[load(root, relative)] = sha[key]
    if "Revision" in sha:
        files[load(root, "revision.json")] = sha["Revision"]
    files[load(root, "Performance.pdf")] = info["report_sha256"]
    for record in info["sheets"]:
        label = record["sheet"]
        if not re.fullmatch(r"M-[0-9]{3}", label) or record["reopened"] is not True:
            raise ValueError("Missing previously reopened drawing")
        files[load(root, label + "/Drawing.dwg")] = sha[label]
        files[load(root, label + "/Drawing.pdf")] = record["plot"]["pdf_sha256"]
    # Earlier exports kept the pair alongside the issued folder. Bind both
    # files by their original hashes, never by a path embedded in a document.
    source = root / "inputs" if (root / "inputs").is_dir() else root.parent
    model = load(source, "building.json")
    brief = load(source, "brief.json")
    files[model] = sha["Model"]
    files[brief] = sha["Brief"]
    prev = dict(files=files, digest=manifest, info=info, root=root)
    check_manifest(prev)
    from bsa.plant.review_evidence import bind_previous

    bind_previous(root, info, files=files)
    prev.update(
        model=read(model),
        brief=read(brief),
        plan=read(root / "plan.json"),
        native=read(root / "reopened.json"),
        service=read(root / "services.json"),
        annual=read(root / "energy/annual.json"),
    )
    if prev["plan"]["input_sha256"] != [sha["Model"], sha["Brief"]]:
        raise ValueError("Previous proposal identity")
    if "control_study" in prev["plan"]:
        bind_controls(root, prev["plan"]["control_study"], files)
    from . import winter_weather

    if winter_weather.requested(prev["brief"]):
        epw = load(root, "energy/base/climate.epw")
        files[epw] = prev["brief"]["simulation"]["epw_sha256"]
        prev["brief"] = winter_weather.prepare(prev["brief"], epw)
    check_manifest(prev)
    return prev


def bind_controls(root, decision, files):
    """Retain the original control proposal and every completed comparison."""
    files[load(root, "Control/original.json")] = decision["original_sha256"]
    for i, option in enumerate(decision["attempts"]):
        if "cases" not in option:
            continue
        folder = "Control/" + str(i) + "/"
        path = load(root, folder + "annual.json")
        files[path] = option["annual_sha256"]
        if digest(path) != files[path]:
            raise ValueError("Changed previous control study")
        data = read(path)
        for mode in ("base", "near_rating"):
            for name, expected in (
                ("model.idf", data[mode]["idf_sha256"]),
                ("eplusout.sql", data[mode]["sql_sha256"]),
                ("climate.epw", data["weather_sha256"]),
            ):
                files[load(root, folder + mode + "/" + name)] = expected


def retain(prior, zone, slots, scene, windows, b, group):
    """Recover physical coordinates. A regenerated station index is never an identity."""
    if prior["zone"]["floor"] != zone["floor"] or prior["zone"]["key"] != zone["key"]:
        raise ValueError("Source room or level mapping changed")
    old = prior["slot"]
    if abs(prior["zone"]["z"] + prior["zone"]["h"] - zone["z"] - zone["h"]) > 0.0002:
        prior["reason"] = "Installation elevation changed"
        return
    hits = [
        i
        for i, s in enumerate(slots)
        if all(math.dist(s[k], old[k]) < 1e-7 for k in ("anchor", "along"))
    ]
    if len(hits) != 1:
        prior["reason"] = "Prior station unavailable or ambiguous"
        return
    choice = dict(prior["choice"], mount=hits[0], setback_m=old["setback_m"])
    try:
        item = layout.select(zone, b, slots[hits[0]], choice, scene, windows)
    except ValueError as e:
        prior["reason"] = str(e)
        return
    if not item["ok"]:
        prior["reason"] = "Prior selection failed room checks"
        return
    # A locally dominated candidate may be the best zero-move option.
    prior["candidate"] = choice
    group.append(dict(item, retained=True))
    if any(reach.priority(item)):
        prior["reason"] = (
            "Fixed flow review" if reach.misses(item) else "Low fan and filter review"
        )
        prior["duty_before"] = item["row"].get("low_duty")
        for model in terminals.models(b):
            if model == choice.get("terminal", "TMRA"):
                continue
            new = dict(choice, terminal=model)
            try:
                alt = layout.select(zone, b, slots[hits[0]], new, scene, windows)
            except ValueError:
                continue
            if alt["ok"] and reach.priority(alt) < reach.priority(item):
                group.append(dict(alt, terminal_only=True))


def plan(m, b, hashes, previous):
    before = previous["model"]
    brief = previous["brief"]
    if (
        not b.get("split")
        or not brief.get("split")
        or any(
            m.get(k) != before.get(k)
            for k in (
                "site",
                "building",
                "building_guid",
                "source",
                "units",
                "rotation_to_north_deg",
            )
        )
    ):
        raise ValueError("Revision requires the same split retrofit building and frame")
    if b["simulation"]["epw_sha256"] != brief["simulation"]["epw_sha256"]:
        raise ValueError("Use the same weather for an issue comparison")
    if b["simulation"].get("electricity_basis") != brief["simulation"].get(
        "electricity_basis"
    ):
        raise ValueError("Use the same electricity basis or reissue both designs")
    if previous["annual"]["base"].get(
        "zone_timesteps_per_hour", 4
    ) != energy.zone_steps(b):
        raise ValueError(
            "Use the same EnergyPlus zone timestep or reissue both designs"
        )
    design.validate(b)
    if "control_study" in previous["plan"]:
        from bsa.roomair import preheat

        study = previous["plan"]["control_study"]
        brief = dict(
            brief, _room_heat_c=study["heat_c"], _preheat=preheat.choice(study)
        )
        if "ventilation_pressure" in study:
            brief["_ventilation_pa"] = study["ventilation_pressure"]["selected_pa"]
    replay = brief
    if "winter_duty" not in previous["info"]:
        # Restore only the old selection rule for this sealed prior installation.
        replay = {**brief, winter.PRIOR_NOMINAL: True}
    choices, rows, routes, _ = layout.resolve(
        before, replay, previous["plan"]["choices"]
    )
    from bsa.roomair import survey

    zones = survey.flatten(survey.prepare(before, brief))
    previous_air = None
    if "balanced_ventilation" in b["split"] and "balanced_ventilation" in previous.get(
        "service", {}
    ):
        from . import outdoor_retention

        previous_air = outdoor_retention.reference(
            outdoor_change.snapshot(
                previous["service"], previous["annual"], previous["native"]
            )
        )
    if "parallel_service" in b["split"]:
        from . import parallel

        prior = parallel.previous(zones, choices, rows, routes, brief, b)
        result = layout.plan(m, b, hashes, prior=prior, ventilation=previous_air)
        result["revision"] = parallel.changes(prior, result, previous["digest"])
        check_manifest(previous)
        return result
    if "parallel_service" in brief["split"]:
        raise ValueError("Retain parallel service authority to revise shared rooms")
    prior = {
        z["id"]: dict(choice=q, zone=z, slot=routes[z["key"]]["slot"], row=r)
        for z, q, r in zip(zones, choices, rows, strict=True)
    }
    result = layout.plan(m, b, hashes, prior=prior, ventilation=previous_air)
    changes = {}
    for choice, row in zip(result["choices"], result["rooms"], strict=True):
        old = prior[row["room"]]
        kept = old.get("candidate") == choice
        before_choice = old.get("candidate")
        change_panel = (
            not kept
            and before_choice
            and dict(before_choice, terminal=choice.get("terminal", "TMRA"))
            == dict(choice, terminal=choice.get("terminal", "TMRA"))
        )
        if change_panel:
            old["reason"] = (
                f"{old.get('reason', 'Outlet review')}. Replace {before_choice.get('terminal', 'TMRA')} with {choice.get('terminal', 'TMRA')} at the same position"
            )
        changes[row["key"]] = dict(
            **(dict(terminal_only=True) if change_panel else {}),
            source_room=row["room"],
            retained=kept,
            **(
                dict(duty_before=old["duty_before"], duty_after=row["low_duty"])
                if old.get("duty_before")
                else {}
            ),
            reason=old.get("reason", "Prior layout remains feasible")
            if kept
            else old.get("reason", "Required by joint clearance or noise limits"),
            previous_choice=old["choice"],
            before_cooling_w=old["row"]["cooling_w"],
            after_cooling_w=row["cooling_w"],
        )
    count = sum(q["minimum_replacements"] for q in result["floors"].values())
    if sum(not r["retained"] for r in changes.values()) != count:
        raise ValueError("Unreconciled change count")
    result["revision"] = dict(
        previous_issue_sha256=previous["digest"],
        minimum_replacements=count,
        rooms=changes,
    )
    check_manifest(previous)
    return result


def prior_installation(native, key):
    j = key[1:]
    nodes = native["services"]["items"]
    return [nodes[letter + j] for letter in "LGC"]


def air_consistent(before, after, key, *, allow_terminal=False):
    """Compare both ends of the air circuit, independent of generated element IDs."""
    j = key[1:]
    for prefix in ("S", "R", "U"):
        a, b = (v["items"][prefix + j] for v in (before, after))
        if math.dist(a["xyz"], b["xyz"]) > 0.0002 or (
            a["selection"] != b["selection"] and not (allow_terminal and prefix == "S")
        ):
            return False
        if prefix != "U" and abs(a["airflow"] - b["airflow"]) > 0.01:
            return False
    for prefix in ("BS", "BR"):
        a, b = (v["items"][prefix + j] for v in (before, after))
        if (
            abs(a["mm"] - b["mm"]) > 0.01
            or abs(a["m"] - b["m"]) > 0.0002
            or abs(a["q"] - b["q"]) > 0.01
        ):
            return False
    return True


def limits(annual, key):
    z = annual["base"]["zones"][key]
    return dict(
        comfort=z["comfort"]["fraction"],
        sensitivity=z["sensitivity"]["fraction"],
        unmet_cooling_h=z["unmet_cooling_h"],
        unmet_heating_h=z["unmet_heating_h"],
    )


def open_evidence(service, annual):
    """Outstanding site and product evidence is independent of layout retention."""
    from . import low_speed

    pending = []
    if "indoor_height" in annual:
        pending.append("Indoor unit installation heights, casing and overhead clearances")
    if "balanced_ventilation" in service:
        pending.append(
            "Dedicated ventilation openings, fan duties, access and field balance"
        )
    for key in annual.get("base", {}).get("solar_targets", []):
        pending.append(key + " conditional glazing performance and installation")
    wind = service.get("wind", {})
    if wind.get("status") != "pass" or wind.get("site_verified") is not True:
        pending.append("Outdoor wind and discharge")
    rating = annual.get("cooling_basis", {})
    if rating.get("status") != "pass" or rating.get("verified_rating") is not True:
        pending.append("Cooling rating basis")
    for key, item in sorted(service["rooms"].items()):
        if "filter" in annual.get("distribution", {}).get(key, {}).get("review", []):
            pending.append(key + " loaded filter coverage")
        if item.get("sleeve", {}).get("window_heads"):
            pending.append(key + " lintel and fire review")
        if item.get("partition"):
            pending.append(key + " internal opening and access review")
        low = item["air"].get("low_fan")
        if not low or low_speed.status(low) != "Model":
            pending.append(key + " low fan duty")
    return pending


def installation_same(before, after, key, *, allow_terminal=False):
    old = prior_installation(before, key)
    new = prior_installation(after, key)
    return all(
        all(math.dist(a[k], b[k]) <= 0.0002 for k in ("start", "end"))
        and abs(a["od_mm"] - b["od_mm"]) < 0.01
        for a, b in zip(old, new, strict=True)
    ) and air_consistent(before, after, key, allow_terminal=allow_terminal)


def room_total(service, keys, parent):
    """Use measured branch sums. Report the smallest fall and retain every circuit."""
    units = {k: service["rooms"][k] for k in keys}
    if (
        not units
        or len(units) != len(keys)
        or any(q.get("zone_key", k) != parent for k, q in units.items())
    ):
        raise ValueError("Changed installed circuit membership " + parent)

    def total(section, name):
        return math.fsum(q[section][name] for q in units.values())

    return dict(
        circuits=units,
        outdoor=[q["outdoor"] for q in units.values()],
        outdoor_xyz=[q["outdoor_xyz"] for q in units.values()],
        air={k: total("air", k) for k in ("target_lps", "dirty_lps")},
        refrigerant={k: total("refrigerant", k) for k in ("liquid_m", "gas_m")},
        condensate=dict(
            plan_m=total("condensate", "plan_m"),
            fall_mm=min(q["condensate"]["fall_mm"] for q in units.values()),
        ),
    )


def compare(previous, proposal, native, service, annual, brief):
    record = proposal["revision"]
    if record["previous_issue_sha256"] != previous["digest"]:
        raise ValueError("Revision has a different previous plan")
    for source in (previous["annual"], annual):
        if source["base"]["zones"].keys() != record["rooms"].keys():
            raise ValueError("Incomplete thermal room inventory")
    rooms = {}
    findings = []
    periods = [
        a["base"].get("operation", {}).get("periods")
        for a in (previous["annual"], annual)
    ]
    schedule_change = periods[0] != periods[1]
    if schedule_change:
        findings.append(
            "Changed schedule. Recalculate both cases on the same hours before comparing performance."
        )
    circuits = record.get("circuits")
    if circuits is not None:
        for field, source in (
            ("before_keys", previous["service"]),
            ("after_keys", service),
        ):
            marks = [k for r in record["rooms"].values() for k in r[field]]
            if len(set(marks)) != len(marks) or set(marks) != set(source["rooms"]):
                raise ValueError("Incomplete revision inventory")
        if set(circuits) != set(service["rooms"]):
            raise ValueError("Untracked revised circuit")
    for key, reason in record["rooms"].items():
        if circuits is not None:
            before = room_total(previous["service"], reason["before_keys"], key)
            after = room_total(service, reason["after_keys"], key)
            if reason["retained"] != (
                reason["before_keys"] == reason["after_keys"]
                and all(circuits[c]["retained"] for c in reason["after_keys"])
            ):
                raise ValueError("Inconsistent room retention " + key)
        else:
            before = previous["service"]["rooms"][key]
            after = service["rooms"][key]
        same = reason.get("before_keys") == reason.get("after_keys")
        unchanged = abs(reason["before_cooling_w"] - reason["after_cooling_w"]) < 1
        for mark in reason.get("after_keys", [key]):
            edit = circuits[mark] if circuits is not None else reason
            if circuits is not None and edit["zone_key"] != key:
                raise ValueError("Reallocated circuit " + mark)
            if mark not in reason.get("before_keys", [key]):
                if edit["retained"] or edit.get("terminal_only"):
                    raise ValueError("New circuit shown as retained " + mark)
                continue
            if edit.get("terminal_only") and not installation_same(
                previous["native"], native, mark, allow_terminal=True
            ):
                findings.append(
                    mark + " pipe or air route moved during outlet replacement"
                )
            kept = installation_same(previous["native"], native, mark)
            same = same and kept
            if edit["retained"] and not kept:
                findings.append(mark + " installation changed")
            if edit["retained"] and unchanged:
                prior_branch = previous["service"]["rooms"][mark]
                actual = service["rooms"][mark]
                if actual["air"]["dirty_lps"] < prior_branch["air"]["dirty_lps"] - 0.01:
                    findings.append(mark + " loaded airflow")
                for field in ("clean", "loaded", "low"):
                    original = prior_branch.get("stress", {}).get(field)
                    if (
                        original is not None
                        and actual.get("stress", {}).get(field, -1) < original - 1e-6
                    ):
                        findings.append(mark + " reach " + field)
        prior = limits(previous["annual"], key)
        final = limits(annual, key)
        if reason["retained"] and unchanged and not schedule_change:
            # Same cooling demand and layout. Flag any degradation on replay.
            for field in ("comfort", "sensitivity"):
                if (
                    prior[field] is None
                    or final[field] is None
                    or final[field] < prior[field] - 1e-6
                ):
                    findings.append(key + " " + field)
            for field in ("unmet_cooling_h", "unmet_heating_h"):
                if final[field] > prior[field]:
                    findings.append(key + " " + field)

        def measured(r):
            return dict(
                outdoor=r["outdoor"],
                xyz=r["outdoor_xyz"],
                liquid_m=r["refrigerant"]["liquid_m"],
                gas_m=r["refrigerant"]["gas_m"],
                drain_m=r["condensate"]["plan_m"],
                fall_mm=r["condensate"]["fall_mm"],
                target_lps=r["air"]["target_lps"],
                loaded_lps=r["air"]["dirty_lps"],
                **(
                    dict(circuits={k: measured(q) for k, q in r["circuits"].items()})
                    if "circuits" in r
                    else {}
                ),
            )

        rooms[key] = dict(
            **reason,
            same_geometry=same,
            previous=measured(before),
            current=measured(after),
            previous_operation=prior,
            current_operation=final,
        )

    def totals(s, a):
        noise = s.get("balanced_ventilation", {}).get("noise")
        return dict(
            peak_dba=hood_allowance.governing(noise)["worst_dba"]
            if noise
            else max(x["worst_dba"] for x in s["noise"].values()),
            annual_kwh=a["base"]["total_kwh"],
        )

    from bsa.roomair import comfort_shift

    return dict(
        previous_issue_sha256=previous["digest"],
        rooms=rooms,
        **comfort_shift.revision(previous, annual, brief, rooms, findings),
        **operation_change.compare(previous, annual, brief, native),
        **outdoor_change.compare(
            previous, service, annual, native, findings, proposal=proposal
        ),
        **(dict(circuits=circuits) if circuits is not None else {}),
        review=findings,
        **(
            dict(previous_periods=periods[0], current_periods=periods[1])
            if schedule_change
            else {}
        ),
        open_evidence=open_evidence(service, annual),
        previous=totals(previous["service"], previous["annual"]),
        current=totals(service, annual),
        construction_approved=False,
    )


def disposition(change, failed, uncertain, alerts, service, coordination):
    problems = list(change["review"])
    problems.extend(change.get("open_evidence", []))
    if alerts:
        problems.append("Host warnings")
    if service["status"] != "pass":
        problems.append("Service checks")
    if coordination["topics"]:
        problems.append("Coordination topics")
    problems.extend(sorted(set(failed) | set(uncertain)))
    return dict(
        previous_issue_sha256=change["previous_issue_sha256"],
        status="hold" if problems else "awaiting_visual_review",
        findings=problems,
        modified=[k for k, v in change["rooms"].items() if not v["retained"]],
        retained=[k for k, v in change["rooms"].items() if v["retained"]],
        **operation_change.labels(change),
        **outdoor_change.labels(change),
        rollback="Retain the preceding issue intact. Reconcile current conditions before reuse.",
    )


def verify_current(change, info, plan, annual, brief, native, text):
    """Check the current issue independently of access to its predecessor."""
    from bsa.roomair import comfort_shift

    comfort_shift.verify_current(change, annual, brief.get("simulation", {}))
    if change["previous_issue_sha256"] != plan["revision"]["previous_issue_sha256"]:
        raise ValueError("Revision refers to a different proposal")
    if "ventilation" in change:
        from . import outdoor_retention

        outdoor_retention.verify(change["ventilation"], plan)
    if "operation" in change:
        state = operation_change.snapshot(annual, brief, native)
        if state != change["operation"]["current"]:
            raise ValueError("Current operation differs from the issued simulation")
    summary = disposition(
        change,
        info["checks_failed"],
        info["comfort_review"],
        info["host_warnings"],
        dict(status=info["services_review"]),
        info["coordination"],
    )
    if summary != info["revision"]:
        raise ValueError("Revision disposition does not match change evidence")
    verify_report(text, change)


def verify_pair(previous, current, change):
    """Handoff has both sealed issues. Recompute all before and after values."""
    annual = dict(current["annual"], distribution=current["info"]["distribution"])
    # The indoor height comes from the RVT. It lives outside the thermal result.
    # The independent issue review verifies its values against the reopened units.
    if "indoor_height" in current["info"]:
        annual["indoor_height"] = current["info"]["indoor_height"]
    elif "indoor_height" in current["plan"]:
        raise ValueError("Missing indoor height in revised issue")
    expected = compare(
        previous,
        current["plan"],
        current["native"],
        current["service"],
        annual,
        current["brief"],
    )
    if json.loads(json.dumps(expected, allow_nan=False)) != change:
        raise ValueError("Replayed split revision differs from issued comparison")


def fields(k, v):
    old, new = v["previous"], v["current"]
    return [
        k,
        "Keep" if v["retained"] else "Change",
        f"{v['before_cooling_w']:.0f}",
        f"{v['after_cooling_w']:.0f}",
        f"{old['target_lps']:g}",
        f"{new['target_lps']:g}",
        f"{old['liquid_m']:.3f}",
        f"{new['liquid_m']:.3f}",
        f"{old['fall_mm']:.1f}",
        f"{new['fall_mm']:.1f}",
    ]


def totals_line(data):
    a, b = data["previous"], data["current"]
    label = "Window sound bound" if "ventilation" in data else "Cooling sound bound"
    return (
        f"{label} {a['peak_dba']:.2f} to {b['peak_dba']:.2f} dBA"
        f"    /    Annual model {a['annual_kwh']:.2f} to {b['annual_kwh']:.2f} kWh"
        + ("    /    Hours differ" if "current_periods" in data else "")
    )


def pages(data, page, row, txt, ink, rust):
    keys = sorted(data["rooms"])
    for i in range(0, len(keys), 8):
        page(
            TITLE,
            "Room totals for cooling, airflow and liquid line length. Fall is the minimum across the room's drains. Keep requires all circuits to match."
            if "circuits" in data
            else "Previous and revised duties, design airflow, liquid line length and condensate fall. Keep denotes the same installation layout.",
        )
        cols = [40, 92, 174, 254, 326, 413, 490, 572, 646, 728]
        row(
            125,
            cols,
            [
                "Zone",
                "Layout",
                "Prior W",
                "Cool W",
                "Prior L/s",
                "New L/s",
                "Prior m",
                "Line m",
                "Prior mm",
                "Fall mm",
            ],
            True,
        )
        for j, k in enumerate(keys[i : i + 8]):
            v = data["rooms"][k]
            row(149 + j * 18, cols, fields(k, v))
            txt(
                40,
                329 + j * 18,
                k + "    " + v["reason"][:104],
                10,
                ink if v["retained"] else rust,
            )
        txt(37, 302, "Why the installation changed", 13, ink, True)
        txt(37, 491, totals_line(data), 11, ink, True)
        txt(
            37,
            512,
            f"Changes to review    {len(data['review'])}     /     Evidence pending    {len(data.get('open_evidence', []))}     /     See revision.json and verify the plots before acceptance.",
            10,
            rust,
        )
        txt(
            37, 534, "Previous issue SHA256    " + data["previous_issue_sha256"], 9, ink
        )
    if "operation" in data:
        operation_change.pages(data["operation"], page, row, txt, ink, rust)
    if "ventilation" in data:
        outdoor_change.pages(data["ventilation"], page, row, txt, ink, rust)
    if "comfort_changes" in data:
        from bsa.roomair import shift_report

        shift_report.pages(data, page, row, txt, ink, rust)


def verify_report(text, change):
    body = " ".join(text.split())
    if any(
        " ".join(s.split()) not in body
        for s in (TITLE, totals_line(change), change["previous_issue_sha256"])
    ):
        raise ValueError("Missing previous issue comparison")
    for k, v in change["rooms"].items():
        if body.count(" ".join(fields(k, v))) != 1:
            raise ValueError("Revision report row " + k)
    if "operation" in change:
        operation_change.verify_report(body, change["operation"])
    if "ventilation" in change:
        outdoor_change.verify_report(body, change["ventilation"])
    if "comfort_changes" in change:
        from bsa.roomair import shift_report

        shift_report.verify(body, change)
