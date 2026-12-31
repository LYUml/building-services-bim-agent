"""Coupled sensible/latent load, catalogue, spatial, pressure and throw checks."""

import json
from pathlib import Path
from bsa.air_coverage import (
    SightGrid as SightGrid,
    throw_grid as throw_grid,
)
from bsa.field import spaces
from bsa.field.design import files
from .survey import prepare, flatten
from .design_brief import validate as validate
from .selection import solve as solve
from .thermal_loads import duty as duty
from .air_path import (
    diffuser as diffuser,
    performance as performance,
    hydraulic as hydraulic,
    hydraulic_path as hydraulic_path,
)
from bsa.unit_selection.capacity import choose as choose
from .placement import positions as positions
from bsa.unit_selection.temperatures import (
    heating as heating,
    cooling as cooling,
    sizing_heat as sizing_heat,
)


def plan(m, b, hashes):
    validate(b)
    if b.get("split"):
        from bsa.split_system.layout import plan as plan_split

        return plan_split(m, b, hashes)
    levels = prepare(m, b)
    rows = []
    obstacles = spaces.parse(m)
    for r in flatten(levels):
        try:
            rows.append(solve(r, b, obstacles[r["floor"]]))
        except ValueError as exc:
            raise ValueError(r["id"] + " / " + str(exc)) from exc
    return dict(
        building=m["building"],
        input_sha256=hashes,
        rooms=rows,
        review=[
            "Outdoor siting, refrigerant safety and drainage",
            "Check throw at heating, low speed and nonisothermal conditions",
            "Confirm fan curves, access, acoustics and envelope on site",
        ],
        construction_approved=False,
    )


def check_scope(m, b, hashes):
    evidence = m.get("ifc_scope")
    if "scope" not in b.get("ifc", {}) and evidence is None:
        return
    if (
        not evidence
        or "scope" not in b.get("ifc", {})
        or evidence.get("issues") != []
        or evidence.get("brief_sha256") != hashes[1]
        or evidence.get("ifc_sha256") != m.get("ifc_sha256")
        or sorted(
            r["id"] for r in evidence["rooms"].values() if r["status"] == "selected"
        )
        != m["scope_ids"]
    ):
        raise ValueError(
            "Rebuild the named room scope from the original IFC and current brief"
        )


def run(model, brief, out, *, revise_from=None, weather=None):
    if Path(model).suffix.lower() == ".ifc":
        from bsa.split_system.ifc_survey import dispatch

        def shared():
            from bsa.plant import banks

            if revise_from:
                raise ValueError(
                    "Use issue-room-air with the prior shared issue for a change"
                )
            return banks.run(model, brief, out, weather=weather)

        return dispatch(
            "design",
            model,
            brief,
            out,
            lambda prepared: run(
                prepared, brief, out, revise_from=revise_from, weather=weather
            ),
            shared=shared if weather is not None else None,
        )
    (m, b), hashes, dest = files(model, brief, out)
    check_scope(m, b, hashes)
    from bsa.split_system import winter_weather

    if winter_weather.requested(b):
        from bsa import workspace

        if not weather or not workspace.allowed(weather):
            raise ValueError("Supply project --weather for winter selection")
        b = winter_weather.prepare(b, weather)
    if revise_from:
        from bsa.split_system import revision

        result = revision.plan(m, b, hashes, revision.snapshot(revise_from, dest))
    else:
        result = plan(m, b, hashes)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf8") as f:
        json.dump(result, f, allow_nan=False)
    return dict(
        rooms=len(set(result["service_zones"].values()))
        if "service_zones" in result
        else len(result["rooms"]),
        **(dict(circuits=len(result["rooms"])) if "service_zones" in result else {}),
        plan=str(dest),
        **(
            dict(indoor_height=result["indoor_height"]["status"],
                 height_failures=sorted(k for k, v in result["indoor_height"]["circuits"].items()
                                        if v["status"] == "fail"))
            if "indoor_height" in result else {}
        ),
        **({"revision": result["revision"]} if revise_from else {}),
        coverage_review=[r["key"] for r in result["rooms"] if not r["geometry_screen"]],
        construction_approved=False,
    )
