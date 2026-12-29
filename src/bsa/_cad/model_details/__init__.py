"""Map native model owners to duct detail sheets without changing geometry or connections."""

from .regions import assign


def index(model, schedule, first):
    """The sheet number is a foreign key from each available inlet row to its view."""
    details = assign(model, schedule, first)
    lookup = {uid: d["page"] for d in details for uid in d["ducts"]}
    for row in schedule["inlets"]:
        row["detail"] = lookup.get(row["uid"])
        if not row["detail"]:
            schedule["issues"].append(dict(reason="no_detail_axis", uid=row["uid"], ref=row["ref"]))
    schedule["details"] = details
    return len(details)
