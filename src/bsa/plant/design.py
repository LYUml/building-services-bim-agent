"""Rank complete system variants under the same loads and terminal reach criterion."""

import json
from . import network, duty
from .stations import arrangements
from bsa.field.design import files


def plan(m, b):
    zones = duty.zones(m, b)
    p, n, h, L, W = duty.shell(m, b)
    count = len(zones) // n
    flow = [r["q"] for r in zones]
    candidates = []
    errors = set()
    # Generate each pair against its actual half-strips. Never relax the
    # physical constraints or move an already submitted proposal at issue.
    for offset, stations, reach in arrangements(
        p, L, W, count, b["terminal_distance_m"]
    ):
        spec = dict(shaft_x=offset, stations=stations, flow=flow)
        try:
            result = network.evaluate(m, b, spec, zones, select=True)
        except ValueError as e:
            errors.add(str(e))
            continue
        spec["mm"] = {k: d["mm"] for k, d in result["ducts"].items()}
        pa = result["plant"]["static_pa"]
        # Heuristic distance penalty normalised by each half-zone dimension.
        # The maximum reach remains a hard limit on every candidate.
        centrality = sum(
            (x - (j + 0.5 - count / 2) * L / count) ** 2 / (L / (2 * count))
            + (y - 0.25 * W) ** 2 / (W / 4)
            for j, (x, y) in enumerate(stations)
        )
        score = (
            result["length_m"]
            + 0.35 * result["surface_m2"]
            + 0.08 * sum(pa)
            + n * centrality
        )
        candidates.append(
            dict(
                spec=spec,
                score=round(score, 5),
                length_m=result["length_m"],
                surface_m2=result["surface_m2"],
                static_pa=pa,
                pressure_revision=result["pressure_revision"],
                max_reach_m=reach,
            )
        )
    if not candidates:
        raise ValueError("No physical scheme. " + " / ".join(sorted(errors)))
    ranked = sorted(candidates, key=lambda x: x["score"])
    selected = []
    for item in ranked:
        if any(r["spec"]["shaft_x"] == item["spec"]["shaft_x"] for r in selected):
            continue
        selected.append(item)
        if len(selected) == 3:
            break
    best = ranked[0]["spec"]
    result = network.evaluate(m, b, best, zones)
    return dict(
        building=m["building"],
        zones=zones,
        spec=best,
        options=selected,
        candidates=len(candidates),
        pressure_revision=ranked[0]["pressure_revision"],
        review=[
            "Check access, fire dampers, penetration support, fan curves and product selections.",
            "Review throw, CO2, acoustic design, controls and operating energy. Verify all design inputs.",
        ],
        construction_approved=False,
        **result,
    )


def run(model, brief, out, *, weather=None):
    if str(model).lower().endswith(".ifc"):
        from . import banks

        return banks.run(model, brief, out, weather=weather)
    if weather is not None:
        raise ValueError("Shared air simulation requires a named IFC floor")
    inputs, hashes, d = files(model, brief, out)
    result = plan(*inputs)
    result["input_sha256"] = hashes
    d.parent.mkdir(parents=True, exist_ok=True)
    with d.open("x", encoding="utf8") as fp:
        json.dump(result, fp, allow_nan=False)
    return dict(
        plan=str(d),
        zones=len(result["zones"]),
        flow_m3h=result["plant"]["q"],
        options=len(result["options"]),
        construction_approved=False,
    )
