"""Independent KIT installation and cooling-coil control regression.

Supply the source IFC, task, transfer directory, fresh host capture and
the transfer digest recorded at delivery. Does not author or repair files.
"""

import argparse
import json
from pathlib import Path

import ifcopenshell
from ifcopenshell.util.element import get_decomposition
import numpy as np
from pypdf import PdfReader

from check_indoor_height import GUIDE
from check_program import read, require, sha
from check_service_revision import tables
from check_shared_air import occupants, office_level
from check_shared_annual import calculate, close, profiles
import check_shared_dx as dx


def before_after(original, contact, key):
    """Compare two identical discharge schedules before terminal controls change."""

    def diff(name):
        column = ("EMS", key + " " + name)
        return original[column] - contact[column]

    duty = diff("Cooling")
    request = contact["EMS", key + " WetMode"]
    require(
        all(
            close(diff(f), 0, 1e-7)
            for f in ("Heating", "Supply", "Humidity", "Delta", "Drain")
        )
        and close(duty, diff("Reheat"), 1e-6)
        and min(duty) >= -1e-6
        and np.all((duty > 1e-7) == (request > 0)),
        "changed discharge or unbalanced trim " + key,
    )
    return float(duty.sum() / 1000)


def trials(d, live, text):
    study = d / "study"
    record = read(study / "comparison.json")
    selected = record["selected"]
    require(
        selected not in ("original", "contact") and selected in record["attempts"],
        "selection",
    )
    runs = {}
    history = {}
    for label in ("original", "contact", selected, "annual"):
        folder = d / label if label == "annual" else study / label
        if label == "annual":
            design = live
        else:
            proposal = study / (label + ".json")
            info = record["attempts"][label]
            require(sha(proposal) == info["proposal"], "proposal " + label)
            design = read(proposal)
        # Use actual duct lengths and fan power on the final native replay.
        runs[label] = calculate(folder, design, resistance_reheat=True)
        history[label], (_, _, _, _, hours) = profiles(folder / "eplusout.sql")
        if label != "annual":
            require(
                (info["status"] == "pass") == (not runs[label]["failed"]),
                "decision " + label,
            )
    require(
        runs["original"]["failed"]
        and runs["contact"]["failed"]
        and not runs[selected]["failed"]
        and not runs["annual"]["failed"],
        "expected additional comfort correction",
    )
    a, b = history["original"], history["contact"]
    final = history["annual"]
    systems = live["annual"]["systems"]
    records = {}
    require(
        "Cooling coil bypass and saturation" in text
        and systems.keys() == record["wet_hold_h"].keys(),
        "unit register",
    )
    for key, system in systems.items():
        calls = system["coil_contact"]
        before = float(a["EMS", key + " StateHold"].sum())
        require(
            before > 0
            and close(before, record["wet_hold_h"][key])
            and key in runs["original"]["failed"],
            "rejected air state " + key,
        )
        saved = before_after(a, b, key)
        for name in ("contact", selected, "annual"):
            raw = history[name]
            mode = raw["EMS", key + " WetMode"]
            gap = raw["EMS", key + " WetGap"]
            require(
                not raw["EMS", key + " StateHold"].any()
                and 0 <= min(mode) <= max(mode) <= 1.0000001
                and np.all(gap >= 0)
                and np.all((gap > 0) == (mode > 0))
                and not mode[(hours < 6) | (hours > 18)].any(),
                "remaining hold or invalid history " + key,
            )
        request, deficit, count = (
            float(mode.sum()),
            float(gap.sum()),
            int(np.count_nonzero(mode)),
        )
        cooling, trim = (
            float(final["EMS", key + " " + v].sum() / 1000)
            for v in ("Cooling", "Reheat")
        )
        require(
            calls["hours_touched"] == count
            and close(
                [request, deficit, cooling, trim, 0],
                [
                    calls["request_h"],
                    calls["dew_deficit_kh"],
                    system["cooling_kwh_th"],
                    system["central_reheat_kwh_th"],
                    system["state_hold_h"],
                ],
            )
            and text.count(
                f"{key} {before:.3f} {request:.3f} {count} {deficit:.3f} 0.000 {cooling:.1f} {trim:.1f}"
            )
            == 1,
            "contact evidence " + key,
        )
        records[key] = dict(
            initial_hold_h=round(before, 4),
            final_hold_h=0,
            request_h=round(request, 4),
            affected_hours=count,
            equal_cooling_trim_saving_kwh_th=round(saved, 5),
        )
    return dict(runs=runs, units=records)


def register(source, brief, d, capture, live, text):
    import ports

    model = ifcopenshell.open(source)
    cfg = brief["ifc"]["scope"]
    level = office_level(model, cfg)
    selected = {
        space.GlobalId: space
        for space in get_decomposition(level)
        if space.is_a("IfcSpace") and space.LongName in cfg["uses"]
    }
    original = occupants(source, brief)
    choice = read(d / "plan.json")["scope"]["system_choice"]
    if (d / "revision.json").exists():
        for unit in live["banks"]:
            require(
                unit["reset"] == "warmest" and "winter_limit" not in unit,
                "fixed request study",
            )
            targets = unit["trim_target"]
            pct = 100 if 1 in targets.values() else 90
            require(
                f"AH{unit['tag']} Upper request All year {pct}.0%" in text,
                "missing common discharge control",
            )
            for k, v in targets.items():
                sid = unit["rooms"][k]["id"]
                number = model.by_id(int(sid[1:])).Name
                require(
                    f"Room {number} Heat trim All year {v:.1%}" in text,
                    "missing fixed room heat",
                )
    require(
        selected.keys() == choice["rooms"].keys() == choice["height_failures"].keys()
        and set(choice["blocked"]) == selected.keys()
        and not choice["no_axis"]
        and choice["source"] == brief["shared_alternative"]["source"]
        and choice["selected"] == "shared_air"
        and GUIDE in text
        and "Why the indoor units could not fit" in text,
        "installation scope",
    )
    rooms = {
        r["id"]: (k, "AH" + u["tag"], r)
        for u in live["banks"]
        for k, r in u["rooms"].items()
    }
    author = read(d / "reopened.json")
    survey = author["survey"]
    native = read(capture / "services.json")
    cells = tables(native, author["items"])
    require(tables(author, author["items"]) == cells, "changed schedule totals")
    spaces = {o["number"]: o for o in native["enclosures"]}
    paths = ports.examine(native)["paths"]
    terminals = {
        o["mark"]: o for o in native["elements"] if o["category"] == "Air Terminals"
    }
    rows = dx.drawing_rows(capture)
    require(
        ["Close coil bypass on dew point risk. Recheck capacity and trim heat."]
        in rows,
        "sequence on drawing",
    )
    result = {}
    for guid, space in selected.items():
        data = original[space.Name]
        source_id = data["id"]
        key, handler, room = rooms[source_id]
        (x, X), (y, Y), (low, high) = data["bounds"]
        area = (X - x) * (Y - y)
        record = choice["height_failures"][guid]
        height = (high - low) * 1000
        limit = height - 220
        axes = choice["rooms"][guid]["axes"]
        require(
            record["source_sha256"] == GUIDE
            and record["page"] == 21
            and record["key"] == key
            and not record["field_verified"]
            and axes > 0
            and limit < 2500
            and close(
                [height, limit, limit - 2500, area, low],
                [
                    record["room_height_mm"],
                    record["upper_bound_mm"],
                    record["margin_mm"],
                    spaces[key]["area_m2"],
                    spaces[key]["level_m"],
                ],
            )
            and f"{key} {source_id} {axes} {height:.1f} {limit:.1f} {limit:.1f} 2500.0 {limit - 2500:.1f}"
            in text,
            "mounting and geometry " + key,
        )
        duty = room["duty"]
        state = live["annual"]["zones"][key]
        people = data["people"]
        oa = data["outdoor_lps"]
        flow = room["flow_lps"]
        qty = room["count"]
        require(
            all(
                close(data[field], duty[field])
                for field in ("sensible_w", "latent_w", "heating_w")
            )
            and close(duty["program"]["outdoor_lps"], oa)
            and oa <= flow
            and state["people"] == duty["program"]["people"] == people
            and f"{space.Name} {key} {axes} {people} {oa:.2f} {flow:.2f} " in text
            and survey["program"][key][1]
            == f"People {people} / OA minimum {oa:.3f} L/s / Supply and extract {flow:.1f} L/s"
            and survey["control"][key]
            == f"Control {handler} close bypass on dew point risk",
            "duty or room remark " + key,
        )
        marks = []
        for side in "SE":
            for index in range(qty):
                name = side + key[1:] + chr(65 + index)
                terminal = terminals[name]
                [port] = terminal["connectors"]
                require(
                    paths[name][-1] == handler
                    and close(
                        [port["flow_m3h"], port["assigned_flow_m3h"]], flow * 3.6 / qty
                    )
                    and author["items"][name]["writable_flow"],
                    "connection, flow or editability " + name,
                )
                marks.append(name)
        [row] = [r for r in rows if len(r) == 13 and r[1] == key]
        require(
            row[:7]
            == [
                space.Name,
                key,
                handler,
                str(people),
                str(qty),
                f"{flow * 3.6:.1f}",
                f"{flow * 3.6:.1f}",
            ]
            and row[-3:]
            == [
                f"{state['unmet_h']:.2f}",
                f"{state['comfort']['fraction']:.1%}",
                f"{state['sensitivity']['fraction']:.1%}",
            ],
            "M-601 control row " + key,
        )
        result[source_id] = dict(
            zone=key,
            handler=handler,
            people=people,
            min_lps=round(oa, 3),
            flow_lps=flow,
            terminals=marks,
            sensitivity_h=state["sensitivity"]["inside_hours"],
            room_cooling_w=round(duty["cooling_w"], 3),
        )
    require(
        {k for r in result.values() for k in r["terminals"]}
        == terminals.keys()
        == paths.keys(),
        "terminal inventory",
    )
    return dict(rooms=result, displayed_cells=cells)


def unaffected(handler, before, after, a, b, prior, current):
    """Require identical native service inputs. Account for annual response separately."""
    require(before == after, "changed installed bank " + handler)
    delta = dict(
        trim_kwh=b["trim_kwh"] - a["trim_kwh"],
        bank_kwh=current["electric_kwh"] - prior["electric_kwh"],
    )
    require(
        max(delta.values()) <= 1e-8 and a["trim_w"] == b["trim_w"],
        "unrequested heat or electricity increase " + handler,
    )
    return delta


def revision(d, previous, token, rooms):
    """Bind the change to the earlier sealed issue and its actual room duties."""
    from copy import deepcopy

    require(sha(previous / "transmittal.json") == token, "previous transfer")
    manifest = read(previous / "transmittal.json")
    for name in (
        "issue.json",
        "annual/balance.json",
        "plan.json",
        "inputs/brief.json",
        "performance.json",
    ):
        require(
            sha(previous / name) == manifest["sha256"][name], "changed baseline " + name
        )
    history = read(d / "revision.json")
    require(
        history["previous_issue_sha256"]
        == read(d / "transmittal.json")["previous_issue_sha256"]
        == sha(previous / "issue.json"),
        "revision identity",
    )
    task = read(previous / "inputs/brief.json")
    second = read(d / "inputs/brief.json")
    original = read(previous / "annual/balance.json")
    after = read(d / "annual/balance.json")
    change = second["room_program"]["rooms"]
    [edited] = change
    expected = deepcopy(task)
    expected["room_program"]["rooms"] = change
    require(
        expected == second and not task["room_program"]["rooms"],
        "unrelated task change",
    )
    selection = read(previous / "plan.json")["scope"]["system_choice"]["rooms"]
    require(
        {r["id"] for r in selection.values()} == rooms.keys() and edited in rooms,
        "same room group",
    )
    saved, latest = (
        {"AH" + u["tag"]: u for u in read(p / "performance.json")["banks"]}
        for p in (previous, d)
    )
    deltas = {}
    for guid, old in selection.items():
        current = rooms[old["id"]]
        zone = current["zone"]
        a, b = original["zones"][zone], after["zones"][zone]
        effect = history["effects"][guid]
        if old["id"] == edited:
            require(
                b["people"] - a["people"] == 2
                and close(b["outdoor_lps"] - a["outdoor_lps"], 10)
                and b["supply_lps"] > a["supply_lps"]
                and effect["scope"] == "demand",
                "extra occupants, outdoor air and supply",
            )
        else:
            name = current["handler"]
            deltas[zone] = unaffected(
                name,
                saved[name],
                latest[name],
                a,
                b,
                original["systems"][name],
                after["systems"][name],
            )
            require(
                effect["scope"] == "retained"
                and not effect["changed"]
                and all(
                    close(a[k], b[k])
                    for k in (
                        "people",
                        "outdoor_lps",
                        "supply_lps",
                        "unmet_h",
                    )
                )
                and all(
                    a[k]["inside_hours"] == b[k]["inside_hours"]
                    for k in ("comfort", "sensitivity")
                ),
                "unchanged room " + zone,
            )
    return dict(
        source=edited,
        previous_sha256=token,
        retained=len(rooms) - 1,
        retained_energy_delta=deltas,
        delta_kwh=round(after["hvac_kwh"] - original["hvac_kwh"], 4),
        delta_peak_kw=round(
            after["hvac_peak_hour_kw"] - original["hvac_peak_hour_kw"], 5
        ),
    )


def audit(source, brief, d, capture, token, previous=None, previous_sha256=None):
    systems = dx.audit(source, brief, d, capture, token, published=True)
    text = " ".join(
        " ".join(p.extract_text().split())
        for p in PdfReader(d / "Performance.pdf").pages
    )
    live = read(d / "performance.json")
    result = register(source, read(brief), d, capture, live, text)
    if (d / "revision.json").exists():
        require(
            previous and previous_sha256, "supply the prior transfer and its digest"
        )
        result["revision"] = revision(d, previous, previous_sha256, result["rooms"])
    else:
        require(previous is None and previous_sha256 is None, "no revision")
    study = trials(d, live, text)
    require(sha(d / "transmittal.json") == token, "changed transfer")
    return dict(
        manifest_sha256=token,
        **result,
        services=systems,
        study=study,
        measured_airflow=False,
        construction_approved=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ("ifc", "brief", "transfer", "capture"):
        parser.add_argument(label, type=Path)
    parser.add_argument("digest")
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--previous-sha256")
    print(
        json.dumps(
            audit(*vars(parser.parse_args()).values()), indent=2, allow_nan=False
        )
    )
