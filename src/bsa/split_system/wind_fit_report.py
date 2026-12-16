"""Explain why candidate services could not occupy a shared ceiling or facade."""

from collections import defaultdict

TITLE = "Service conflicts in alternative positions"
RETRY = "Ventilation checks on wind alternatives"


def counts(data):
    blocked = data["blocked"]
    return dict(
        blocked_options=len(blocked),
        depth_trials=sum(q["tests"] for q in blocked),
        recovered_options=sum(bool(q["accepted"]) for q in blocked),
        rejected_layouts=len(data["failed"]),
        retry_limit=data["retry_limit"],
    )


def rows(data):
    grouped = defaultdict(list)
    for record in data["blocked"]:
        for other in record["blocked_by"]:
            for contact in other["contacts"]:
                key = (
                    record["key"],
                    contact["part"],
                    other["key"],
                    contact["against"],
                    record["stop"],
                )
                grouped[key].append(contact["area_m2"])
    for (key, part, other, against, why), areas in sorted(grouped.items()):
        yield [key, part, other, against, str(len(areas)), f"{max(areas):.3f}", why]


def totals(data):
    s = counts(data)
    return (
        f"Blocked options    {s['blocked_options']}      /      Shorter positions tested    {s['depth_trials']}"
        f"      /      Eligible after retest    {s['recovered_options']}      /      Ventilation rejections    {s['rejected_layouts']}"
    )


def retry(data):
    for i, q in enumerate(data["failed"], 1):
        changes = q["moves"]
        cause = (
            "Combined window level"
            if q["reason"] == "Higher combined ventilation and condenser noise"
            else "Ventilation layout"
        )
        yield [
            str(i),
            str(len(changes)),
            ", ".join(changes[:4]) + (" ..." if len(changes) > 4 else ""),
            cause,
        ]


def finish(data):
    if data["retry_limit"]:
        return "Stopped at the retry limit. Retained the original positions. Other combinations may remain."
    return "Only the rejected combinations are excluded. See the siting decision for the selected positions."


def pages(proof, page, row, txt, ink, rust):
    data = proof.get("coordination")
    if not data:
        return
    entries = list(rows(data))
    for j in range(0, len(entries), 12):
        page(
            TITLE,
            "Proposed alternatives only. These conflicts do not describe the installed positions.",
        )
        txt(37, 104, totals(data), 10, ink, True)
        cols = [40, 121, 217, 298, 399, 478, 569]
        row(
            134,
            cols,
            ["Circuit", "Part", "Blocked by", "Part", "Options", "Max m2", "Outcome"],
            True,
        )
        for i, entry in enumerate(entries[j : j + 12]):
            row(157 + 20 * i, cols, entry)
        for i, line in enumerate(
            [
                "Each row names two circuits with overlapping height ranges. A candidate can appear in several rows. Areas are plan projections.",
                "Services reserve both refrigerant lines and drainage. Indoor includes terminal access. Outdoor includes discharge and access.",
                "A shorter run must meet the line limits and preserve terminal coverage and fan duty. Eligible options still need a joint check.",
                "See the coordination records in plan.json for positions, intersection bounds and reasons. Confirm actual routes and supports on site.",
            ]
        ):
            txt(37, 430 + 23 * i, line, 10, rust if i == 3 else ink)
    if data["failed"]:
        page(
            RETRY,
            "Rejected combinations. Each retry preserves the original exposure, service and acoustic limits.",
        )
        txt(37, 104, totals(data), 10, ink, True)
        cols = [41, 135, 260, 526]
        row(134, cols, ["Attempt", "Moves", "First four circuits", "Reason"], True)
        for i, entry in enumerate(retry(data)):
            row(160 + 23 * i, cols, entry)
        txt(37, 423, finish(data), 10, rust, True)
        txt(
            37,
            450,
            "Check plan.json for complete proposed positions and individual reasons. Neither a failed trial nor a retry is a site measurement.",
            10,
            ink,
        )


def verify(body, proof):
    data = proof.get("coordination")
    if not data:
        return
    contacts = list(rows(data))
    failed = list(retry(data))
    n = (len(contacts) + 11) // 12
    if (
        body.count(TITLE) != n
        or body.count(RETRY) != int(bool(failed))
        or body.count(" ".join(totals(data).split())) != n + bool(failed)
        or (failed and body.count(finish(data)) != 1)
    ):
        raise ValueError("Incomplete service conflict report")
    for line in contacts + failed:
        if body.count(" ".join(line)) != 1:
            raise ValueError("Stale siting coordination row")
