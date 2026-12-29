"""Checks on the selected design point, independent of weather and simulation."""


def failures(key, row, *, additional=()):
    """Retain the same ordering for both fresh and previously issued annual reports."""
    checks = (
        ("catalogue capacity", row["capacity_pass"]),
        ("plan throw or coverage", row["geometry_screen"]),
        ("fan static pressure", row["spare_pa"] >= 0),
        *additional,
    )
    failed = [name for name, ok in checks if not ok]
    failed.extend(row.get("product_screen", {}).get("holds", []))
    return [key + " failed " + name for name in failed]


def other_speeds(row):
    return [p["q_lps"] for p in row["speed_checks"] if p["status"] != "pass"]
