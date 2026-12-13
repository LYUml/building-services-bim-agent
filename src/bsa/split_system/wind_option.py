"""Create a separate siting option from a verified model and hourly duty."""

from functools import lru_cache
import json
import math
from pathlib import Path

from bsa import workspace
from bsa.field.design import files
from bsa.plant.issue import save
from bsa.roomair import design
from bsa.roomair.energy import sha
from . import layout, wind


def compare(rows, summary, outlets):
    hours = {k: t["component_hours"] for k, t in outlets.items()}

    def quantity(kind, key):
        return sum(r["services"][kind][key] for r in rows)

    return dict(
        component_hours=hours,
        unit_hours=sum(hours.values()),
        peak_unit_hours=max(hours.values()),
        cooling_unit_hours=sum(t["cooling_hours"] for t in outlets.values()),
        heating_unit_hours=sum(t["heating_hours"] for t in outlets.values()),
        liquid_m=quantity("refrigerant", "liquid_m"),
        gas_m=quantity("refrigerant", "gas_m"),
        drain_plan_m=quantity("condensate", "plan_m"),
        worst_dba=max(o["worst_dba"] for o in summary.values()),
        minimum_clean=min(r["stress"]["clean"] for r in rows),
        minimum_loaded=min(r["stress"]["loaded"] for r in rows),
        quality={k: v["quality"] for k, v in summary.items()},
    )


def allowed(candidate, prior, protect_modes):
    checks = ["component_hours"]
    if protect_modes:
        checks += ["cooling_hours", "heating_hours"]
    return all(candidate[k] <= prior[k] for k in checks)


def options(m, b, archive, service, receipt, annual, folder, *, protect_modes=False):
    if type(protect_modes) is not bool:
        raise ValueError("Use a boolean for protect_modes")
    if not b["split"].get("setout_tolerance_m") or not b["split"].get("all_storeys"):
        raise ValueError(
            "Require installation tolerance and a simultaneous window survey"
        )
    if annual["base"].get("solar_targets"):
        raise ValueError("Use an unmodified base case for comparison")
    profiles = {}
    view = wind.evaluate(m, b, service, receipt, annual, folder, profiles=profiles)
    if not view["units"] or view["missing_weather_hours"]:
        raise ValueError("Require a verified axis and complete station wind data")

    @lru_cache(maxsize=None)
    def at(key, u, v):
        # Clockwise from true north. The installer axis is (v, -u).
        return wind.compare(math.degrees(math.atan2(v, -u)) % 360, *profiles[key])

    def protect(key, along):
        h = at(key, *along)
        prior = view["units"]["O" + key[1:]]
        return h["component_hours"] if allowed(h, prior, protect_modes) else None

    _, rows, routes, old = layout.resolve(m, b, archive["choices"])
    if any(q["failed"] for q in old.values()):
        raise ValueError("Correct the original hard limits before optimizing wind")
    for k, r in routes.items():
        v = view["units"]["O" + k[1:]]
        u, w = r["slot"]["along"]
        if abs(
            math.remainder(v["discharge_deg"] - math.degrees(math.atan2(w, -u)), 360)
        ) > 1e-5 or any(
            at(k, u, w)[field] != v[field]
            for field in ("component_hours", "cooling_hours", "heating_hours")
        ):
            raise ValueError(
                "Original layout does not agree with the reopened outlet " + k
            )
    before = compare(rows, old, view["units"])
    choices, rows, routes, summary = layout.resolve(m, b, wind_hours=protect)
    if any(t["failed"] for t in summary.values()):
        raise ValueError("Wind alternative failed project constraints")
    proposed = {"O" + k[1:]: at(k, *r["slot"]["along"]) for k, r in routes.items()}
    after = compare(rows, summary, proposed)
    increases = {
        mode: [tag for tag, v in proposed.items() if v[mode] > view["units"][tag][mode]]
        for mode in ("cooling_hours", "heating_hours")
    }
    if protect_modes and any(increases.values()):
        raise ValueError("A protected duty increased")
    result = dict(
        before=before,
        after=after,
        proposal_search=summary,
        status="alternative"
        if after["unit_hours"] < before["unit_hours"]
        else "no_reduction",
        prior_wind=view,
        protect_modes=protect_modes,
        proposed_wind=proposed,
        increased_exposure=increases,
        site_verified=False,
        construction_approved=False,
        scope="Retain the prior simulated coil hours and station weather. Minimize summed unit-hours with no increase per outlet, then compare original service quality. Inspect all tradeoffs and reissue before use.",
    )
    return choices, result


def run(model, brief, issued, out, *, protect_modes=False):
    (m, b), inputs, d = files(model, brief, out)
    design.validate(b)
    root = Path(issued).resolve()
    names = {
        "Revit": "Air.rvt",
        "Readback": "reopened.json",
        "Services": "services.json",
        "Proposal": "plan.json",
        "Annual": "energy/annual.json",
        "SQL": "energy/base/eplusout.sql",
        "Weather": "energy/base/climate.epw",
        "Issue": "issue.json",
    }
    paths = {k: (root / v).resolve() for k, v in names.items()}
    if not all(p.is_relative_to(root) and workspace.allowed(p) for p in paths.values()):
        raise ValueError("Use the original project issue")

    def hashes():
        return dict(
            zip(("Model", "Brief"), (sha(model), sha(brief)), strict=True),
            **{k: sha(p) for k, p in paths.items()},
        )

    locked = hashes()

    def read(k):
        return json.loads(paths[k].read_bytes())

    doc = read("Issue")
    if (
        inputs != [locked["Model"], locked["Brief"]]
        or doc["revit_exit"] != 0
        or doc["checks_failed"]
        or doc["services_review"] != "pass"
        or any(
            doc["sha256"].get(k) != locked[k]
            for k in (
                "Model",
                "Brief",
                "Revit",
                "Readback",
                "Services",
                "Proposal",
                "Annual",
            )
        )
    ):
        raise ValueError("Changed or incomplete reopened issue")
    choices, result = options(
        m,
        b,
        read("Proposal"),
        read("Services"),
        read("Readback"),
        read("Annual"),
        root / "energy",
        protect_modes=protect_modes,
    )
    if hashes() != locked:
        raise ValueError("Inputs changed during optimization")
    d.mkdir(exist_ok=False, parents=True)
    save(
        d / "plan.json",
        dict(
            building=m["building"],
            input_sha256=inputs,
            construction_approved=False,
            choices=choices,
        ),
    )
    save(
        d / "wind-option.json",
        dict(result, source_sha256=locked, proposal_sha256=sha(d / "plan.json")),
    )
    return dict(
        status=result["status"],
        before=result["before"],
        after=result["after"],
        increased_exposure=result["increased_exposure"],
        protect_modes=protect_modes,
        proposal=str(d / "plan.json"),
        review=str(d / "wind-option.json"),
        site_verified=False,
        construction_approved=False,
    )
