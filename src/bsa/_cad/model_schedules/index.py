"""Cross-reference original identities, positions and duty values. Keep base observations intact."""

from .locator import location


def _sections(frame, source, assessment):
    data = assessment.get("inlet_sections")
    if not data:
        return []
    runs = {r["uid"]: r for r in source}
    result = []
    for i, item in enumerate(data["rows"], 1):
        run = runs[item["uid"]]
        ref = f"D{i:02d}"
        grid = location(frame, item["origin_m"])
        run.update(ref=ref, grid=grid)
        result.append(dict(item, ref=ref, grid=grid, system_code=run.get("service")))
    return result


def _branches(review):
    result = []
    for index, branch in enumerate(review["branches"] if review else [], 1):
        mark = branch["supply"]["mark"]
        checks = {f["check"]: f["evidence"] for f in branch["findings"]}
        supply = checks.get("supply_discharge", {})
        result.append(
            dict(
                ref=f"B{index:02d}",
                uid="supply/" + mark,
                mark=mark,
                port=branch["supply"]["port"],
                target_l_s=supply.get("design_l_s"),
                outlet_l_s=supply.get("observed_l_s"),
                sum_l_s=checks.get("terminal_sum", {}).get("observed_l_s"),
                **branch["checks"],
            )
        )
    return result


def _rooms(model, frame, schedule):
    from ..readback.room_metrics import measure

    metrics, locations = measure(model)
    schedule["terminal_locations"] = locations
    rooms = schedule["rooms"]
    rooms.sort(key=lambda row: row["uid"])
    refs = {}
    for i, room in enumerate(rooms, 1):
        uid = room["uid"]
        refs[uid] = f"S{i:02d}"
        room.update(**metrics[uid], ref=refs[uid], grid=location(frame, metrics[uid]["interior_m"]))
    return {item["uid"]: refs[item["space"]] for item in locations if item["status"] == "located"}


def prepare(model, frame, schedule, assessment):
    schedule["inlets"] = _sections(frame, schedule["runs"], assessment)
    schedule["branches"] = _branches(assessment["air"])
    records = {r["uid"]: r for r in schedule.get("floor", {}).get("terminals", [])}
    destinations = _rooms(model, frame, schedule)
    locations = {r["uid"]: r["status"] for r in schedule["terminal_locations"]}
    elements = {e.uid: e for e in model.elements}
    for row in schedule["terminals"]:
        uid = row["uid"]
        note = "-" if row["flow_l_s"] is None else "ELEMENT" if elements[uid].flow_l_s is not None else "PORT"
        row.update(
            duty_note=note,
            grid=location(frame, row["origin_m"]),
            soffit=records.get(uid, {}).get("status"),
            room=destinations.get(uid),
            location=locations.get(uid, "unassessed"),
        )
    for row in schedule["equipment"]:
        item = elements[row["uid"]]
        row.update(
            grid=location(frame, row["origin_m"]),
            ports=len(item.ports),
            flow_l_s=item.flow_l_s,
            systems=sorted({p.system for p in item.ports if p.system}),
        )
    return {
        key: len(schedule[key])
        for key in ("inlets", "equipment", "terminals", "rooms", "branches")
        if schedule[key]
    }
