"""Only compare quantities with matching meanings across the two engines."""

import re
import sqlite3
from contextlib import closing

from .. import annual_series
from ..source_refs import file_hash
from . import geometry, profiles


def _warnings(db, folder):
    rows = db.execute(
        "SELECT ErrorType,ErrorMessage FROM Errors WHERE ErrorType>=0 ORDER BY ErrorIndex"
    ).fetchall()
    if any(row["ErrorType"] != 0 for row in rows):
        raise ValueError("Severe or fatal entry in EnergyPlus SQL")
    end = (folder / "eplusout.end").read_text(encoding="utf8")
    count = re.search(r"--\s*(\d+) Warning", end)
    if not count:
        raise ValueError("Missing native EnergyPlus warning count")
    warnings = int(count.group(1))
    return dict(
        reported_count=warnings,
        messages=[r["ErrorMessage"] for r in rows],
        requires_review=bool(warnings or rows),
    )


def results(folder, request, hourly, output):
    sql = folder / "eplusout.sql"
    before = file_hash(sql)
    with closing(sqlite3.connect(sql.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        model = geometry.measure(db, request["geometry"])
        warnings = _warnings(db, folder)
        envelope = {}
        if "energyplus_envelope" in request["geometry"]:
            from . import materials

            envelope["envelope"] = materials.check(db, request["geometry"])
    data = profiles.read(annual_series.read(sql))
    if file_hash(sql) != before:
        raise ValueError("EnergyPlus database changed during the calculation")
    delta = profiles.check_schedules(hourly, data)
    profiles.write(output, data)
    return dict(
        **profiles.summarize(data),
        **envelope,
        geometry=model,
        warnings=warnings,
        maximum_schedule_gap_kwh=delta,
        design_accepted=False,
        scope="Separate ideal-loads model. Compare lighting and plug schedules only. No HVAC electricity estimate.",
    )
