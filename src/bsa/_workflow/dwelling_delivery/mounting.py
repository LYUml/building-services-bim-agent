"""Collect native installation decisions separately from annual-screen results."""

from bsa.roomair.installation import catalogue


def _screen(report):
    return {
        k: dict(holds=r["holds"], review=r["review"], status=r["status"]) for k, r in report["units"].items()
    }


def assemble(level, checks, source):
    primary = checks[source]
    variants = {k: _screen(c) for k, c in checks.items()}
    mismatches = [k for k, v in variants.items() if v != variants[source]]
    holds = {key for rows in variants.values() for key, d in rows.items() if d["holds"]}
    low = {
        key
        for rows in variants.values()
        for key, d in rows.items()
        if "below_minimum_unit_height" in d["holds"]
    }
    hold = "mounting_height" if low else "installation" if holds or mismatches else ""
    return dict(
        floor=level.source_id,
        drawing_source=source,
        hold=hold,
        held_zones=sorted(holds),
        height_failures=sorted(low),
        decision_disagreements=mismatches,
        assumptions=primary["assumptions"],
        units=primary["units"],
        by_target={
            key: {
                zone: dict(**v, margin_mm=checks[key]["units"][zone]["mounting"].get("margin_mm"))
                for zone, v in by_zone.items()
            }
            for key, by_zone in variants.items()
        },
    )


def collect(reports, *, legacy):
    held = sorted(k for r in reports for k in r["held_zones"])
    low = sorted(k for r in reports for k in r["height_failures"])
    summary = dict(
        status="hold" if any(r["hold"] for r in reports) else "review",
        held_zones=held,
        height_failures=low,
        field_verified=False,
        decision_disagreements={
            r["floor"]: r["decision_disagreements"] for r in reports if r["decision_disagreements"]
        },
        file=None if legacy else "installation.json",
        legacy_drawings=legacy,
        construction_approved=False,
    )
    sources = catalogue.sources(unit for report in reports for unit in report["units"].values())
    return dict(schema="bsa.dwelling-installation/1", sources=sources, summary=summary, floors=reports)
