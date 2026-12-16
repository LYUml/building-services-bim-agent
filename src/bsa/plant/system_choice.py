"""Apply an authorised whole-floor alternative after a split installation failure."""

from copy import deepcopy
import math


def screen_height(model, brief, report):
    """Test the occupied-side mounting only after the route and duty screens."""
    from bsa.split_system import indoor_height

    devices = {d[0] for d in brief["devices"]}
    if not devices or not devices <= indoor_height.PRODUCTS:
        return
    blocked = []
    for room in model["zones"]:
        guid = model["ifc_rooms"][room["id"]]["guid"]
        evidence = indoor_height.limit(room["h"])
        if evidence["margin_mm"] < 0:
            blocked.append(
                dict(
                    code="indoor_mounting_height",
                    guid=guid,
                    key=room["key"],
                    products=sorted(devices),
                    **evidence,
                )
            )
    if not blocked:
        return
    report["issues"].extend(blocked)
    report["next_review"] = (
        "The indoor unit cannot meet its floor clearance on this axis. "
        "Check the authorised shared alternative for the same occupied scope."
    )


def allowed(report):
    """A drafting limit alone never justifies changing the engineering system."""
    if not report:
        return False
    reasons = {i["code"] for i in report["issues"]}
    physical = {"no_direct_split_axis", "indoor_mounting_height"}
    return bool(physical & reasons) and reasons <= physical | {"service_sheet_capacity"}


def project(b):
    """Retain one room schedule, weather file, peak inputs and occupied conditions."""
    option = b["shared_alternative"]
    if (
        "shared_air" in b
        or not b.get("split")
        or not b.get("room_program")
        or not isinstance(option, dict)
        or option.keys() != {"source", "basis", "shared_air"}
        or option["basis"] not in ("brief", "assumption")
        or not isinstance(option["source"], str)
        or not option["source"].strip()
        or not option["source"].isprintable()
        or len(option["source"]) > 124
        or not isinstance(option["shared_air"], dict)
        or not option["shared_air"]
        or not b.get("simulation", {}).get("operating_hours")
    ):
        raise ValueError(
            "Provide a sourced shared alternative, operating hours and a single common room programme"
        )
    from . import bank_annual

    config = deepcopy(b)
    del config["split"]
    config["shared_air"] = config.pop("shared_alternative")["shared_air"]
    bank_annual.validate(config)
    return config


def alternative(data, b):
    from bsa.split_system import ifc_survey

    _, report = ifc_survey.schedule(data, b)
    if not allowed(report):
        raise ValueError("No eligible facade hold or installation height conflict")
    if any(i["code"] == "indoor_mounting_height" for i in report["issues"]):
        if (
            any(
                k in b["ifc"]
                for k in ("ground_study", "partition_study", "ceiling_study")
            )
            or "sanitary_exhaust" in b["split"]
            or "control_study" in b
        ):
            raise ValueError(
                "Reconcile project studies and exhaust before changing the system"
            )
    return project(b), report


def bind(scope, report, b):
    """Trace the installation screen to the original GUIDs before resizing."""
    option = b["shared_alternative"]
    if not allowed(report):
        raise ValueError("Unresolved programme or no physical split constraint")
    fields = ("ifc_sha256", "brief_sha256", "storey", "building_guid")
    if (
        any(scope[k] != report[k] for k in fields)
        or scope.get("selection") != report.get("selection")
        or scope["rooms"].keys() != report["rooms"].keys()
    ):
        raise ValueError("Room scope changed during system selection")
    blocked = {
        i["guid"] for i in report["issues"] if i["code"] == "no_direct_split_axis"
    }
    heights = {}
    for item in report["issues"]:
        if item["code"] != "indoor_mounting_height":
            continue
        from bsa.split_system import indoor_height

        guid = item["guid"]
        devices = {d[0] for d in b["devices"]}
        evidence = indoor_height.limit(item["room_height_mm"] / 1000)
        if (
            guid in heights
            or not devices
            or not devices <= indoor_height.PRODUCTS
            or item["products"] != sorted(devices)
            or item.get("key") != report["rooms"].get(guid, {}).get("key")
            or evidence["margin_mm"] >= 0
            or any(item.get(k) != v for k, v in evidence.items())
        ):
            raise ValueError("Invalid mounting height evidence " + guid)
        heights[guid] = item
    rooms = {}
    for guid, record in sorted(report["rooms"].items()):
        dest = scope["rooms"][guid]
        if any(
            record.get(k) != dest.get(k)
            for k in ("id", "status", "use", "number", "floor", "section_m2")
        ):
            raise ValueError("Room inputs changed during system selection: " + guid)
        if record["status"] != "selected":
            continue
        axes = record["candidate_axes"]
        if type(axes) is not int or axes < 0 or (axes == 0) != (guid in blocked):
            raise ValueError("Inconsistent split installation evidence " + guid)
        rooms[guid] = dict(id=record["id"], axes=axes, split=record["duty"])
    affected = blocked | heights.keys()
    if not rooms or not affected or not affected.issubset(rooms):
        raise ValueError("Missing room for shared alternative")
    scope["system_choice"] = dict(
        source=option["source"],
        basis=option["basis"],
        primary="direct_split",
        selected="shared_air",
        blocked=sorted(affected),
        **(dict(height_failures=heights, no_axis=sorted(blocked)) if heights else {}),
        screen=report["issues"]
        + ([report["sheet_capacity"]] if "sheet_capacity" in report else []),
        rooms=rooms,
        limitation=(
            "Insufficient mounting height on the proposed indoor axis. No split annual result or measured air delivery."
            if heights
            else "Facade grid only. Room duties move to shared supply and extract. No split annual result or measured air delivery."
        ),
    )


def check(model, units):
    """Reconcile load boundaries on both the planned and the installed system."""
    choice = model.get("ifc_scope", {}).get("system_choice")
    if not choice:
        return
    expected = choice["rooms"]
    if constraints := choice.get("height_failures"):
        from bsa.split_system import indoor_height

        actual = {model["ifc_rooms"][z["id"]]["guid"]: z for z in model["zones"]}
        for guid, rule in constraints.items():
            if guid not in actual or any(
                rule.get(k) != v
                for k, v in indoor_height.limit(actual[guid]["h"]).items()
            ):
                raise ValueError("Changed mounting limit or room height " + guid)
    seen = set()
    for unit in units:
        for key, r in unit["rooms"].items():
            guid = model["ifc_rooms"][r["id"]]["guid"]
            if guid in seen or guid not in expected or expected[guid]["id"] != r["id"]:
                raise ValueError("Duplicate or unknown shared alternative room " + key)
            seen.add(guid)
            a, b = expected[guid]["split"], r["duty"]
            old, new = a["program"], b["program"]
            for field in (
                "people",
                "use",
                "outdoor_lps",
                "sensible_w",
                "latent_w",
                "components_lps",
            ):
                if old[field] != new[field]:
                    raise ValueError("Changed programme " + key + " " + field)
            for field, outdoor in (
                ("sensible_w", "outdoor_sensible_w"),
                ("latent_w", "outdoor_latent_w"),
                ("heating_w", "outdoor_heating_w"),
            ):
                if not math.isclose(
                    a[field], b[field] + old[outdoor], rel_tol=1e-10, abs_tol=1e-6
                ):
                    raise ValueError("Reconcile outdoor duty " + key + " " + field)
            for load in (a, b):
                if not math.isclose(
                    load["cooling_w"],
                    load["sensible_w"] + load["latent_w"],
                    rel_tol=1e-10,
                    abs_tol=1e-6,
                ):
                    raise ValueError("Reconcile cooling duty " + key)
            if not delivered(unit, key, r) + 0.01 >= new["outdoor_lps"]:
                raise ValueError("Insufficient shared outdoor air " + key)
    if seen != expected.keys():
        raise ValueError("Incomplete system alternative")


def summary(model):
    choice = model.get("ifc_scope", {}).get("system_choice")
    if not choice:
        return {}
    return dict(
        system_choice=dict(
            selected=choice["selected"],
            scope=len(choice["rooms"]),
            no_direct_axis=len(choice.get("no_axis", choice["blocked"])),
            **(
                dict(height_failures=len(choice["height_failures"]))
                if "height_failures" in choice
                else {}
            ),
            basis=choice["basis"],
            source=choice["source"],
            review_tool="bsa_review_plant",
        )
    )


def delivered(unit, key, r):
    balance = unit["network"].get("air_balance")
    value = balance["delivered_lps"][key] if balance else r["flow_lps"]
    if not math.isfinite(value) or value < 0 or value > r["flow_lps"] + 0.01:
        raise ValueError("Invalid shared outdoor air " + key)
    return value


def pages(model, live, page, text, row, checks):
    choice = model["ifc_scope"]["system_choice"]
    entries = []
    for unit in live["banks"]:
        for k, r in unit["rooms"].items():
            src = model["ifc_rooms"][r["id"]]
            old = choice["rooms"][src["guid"]]
            q = old["split"]["program"]
            entries.append(
                [
                    src["number"],
                    k,
                    str(old["axes"]),
                    str(q["people"]),
                    "%.2f" % q["outdoor_lps"],
                    "%.2f" % delivered(unit, k, r),
                    "%.1f" % old["split"]["cooling_w"],
                    "%.1f" % (q["outdoor_sensible_w"] + q["outdoor_latent_w"]),
                    "%.1f" % r["duty"]["cooling_w"],
                    "AH" + unit["tag"],
                ]
            )
    entries.sort(key=lambda x: (x[0], x[1]))
    cols = [40, 124, 185, 240, 293, 377, 460, 568, 655, 735]
    title = "System selection and room duties"
    checks.append(title)
    heights = choice.get("height_failures", {})
    for start in range(0, len(entries), 13):
        page(
            title,
            f"Direct split installation screen    /    {len(heights)} rooms below mounting limit    /    Shared air serves the full selected scope."
            if heights
            else "Direct split installation screen    /    %d of %d rooms without a candidate axis    /    Shared air serves the full selected scope."
            % (len(choice["blocked"]), len(entries)),
        )
        text(36, 125, choice["basis"].upper() + "    /    " + choice["source"], 9.5)
        row(
            155,
            cols,
            [
                "ROOM",
                "ZONE",
                "AXES",
                "PAX",
                "OA MIN",
                "OA SET",
                "SPLIT W",
                "OA W",
                "ROOM W",
                "UNIT",
            ],
            True,
        )
        for i, entry in enumerate(entries[start : start + 13]):
            row(177 + 18 * i, cols, entry)
        for j, note in enumerate(
            (
                "Axes are geometric candidates on the specified facade grid. A zero rules out this direct route. Other routing methods remain untested.",
                "OA MIN and OA SET are required and proposed outdoor flows in L/s. Commission the distribution and verify return air eligibility.",
                "SPLIT W includes outdoor cooling duty and ventilation supply fan heat. OA W removes those terms to obtain the shared room peak.",
                "The AHU calculation includes its own fans and outdoor air treatment. ROOM W excludes these terms. All three loads are thermal watts.",
                "The mounting check ruled out the direct split before simulation. Verify shared equipment, supports, openings and access."
                if heights
                else "No annual split case was feasible on this grid. The shared system requires separate approval for platforms, access and penetrations.",
            )
        ):
            text(36, 442 + 21 * j, note, 9.5)
    if heights:
        from bsa.split_system import indoor_height

        indoor_height.explain(heights, choice["rooms"], page, text, row, checks)
