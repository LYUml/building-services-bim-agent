"""Bind issued service volumes to independently reopened equipment and solids."""

PARTS = ("intake", "extract")


def equipment(issued):
    for k, r in issued.items():
        yield k, r
        if "ventilation" in r:
            for kind in PARTS:
                yield k + "/" + kind, r["ventilation"][kind]


def verify_bays(plan, observed):
    """Check the surveyed maintenance volumes in a fresh Revit process."""
    from .soffit_edge import check_solid

    expected = dict(equipment(plan["room_layout"]["issued"]))
    by_mark = {row["mark"]: row for row in observed}
    if len(observed) != len(expected) or set(by_mark) != {
        r["access"]["mark"] for r in expected.values()
    }:
        raise ValueError("Missing or repeated maintenance zones")
    checked = {}
    for key, item in expected.items():
        bay = item["access"]
        rec = by_mark[bay["mark"]]
        check_solid(bay, rec, "maintenance space " + key)
        checked[key] = dict(
            id=rec["id"],
            unit=item["unit"],
            mark=rec["mark"],
            volume_m3=rec["volume_m3"],
        )
    return checked
