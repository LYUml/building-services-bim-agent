"""Rank complete system variants under the same loads and terminal reach criterion."""

import json
from . import network, duty
from bsa.field.design import files


def plan(m, b):
    zones = duty.zones(m, b)
    p, n, h, L, W = duty.shell(m, b)
    count = len(zones) // n
    flow = [r["q"] for r in zones]
    candidates = []
    errors = set()
    # The ends of each main and the runouts both change material quantities.
    # Include a compact envelope without moving inner pairs towards the shaft.
    step = min(
        0.45,
        max(0.02, (L / 2 - 4.65) * 0.45),
        max(0.02, (L / (2 * count) - 1.24) * 0.8),
    )
    for offset in (0, -step, step, -0.8, 0.8):
        for y in sorted({max(2.06, W / 4 - d) for d in (0, 0.3, 0.6, 0.82)}):
            for skew, inset in ((0, 0), (0.28, 0), (-0.28, 0), (0, 0.34), (0, 0.64)):
                stations = [
                    [
                        round(
                            (j + 0.5 - count / 2) * L / count
                            + skew
                            + (inset if j == 0 else -inset if j == count - 1 else 0),
                            5,
                        ),
                        round(y, 5),
                    ]
                    for j in range(count)
                ]
                spec = dict(shaft_x=offset, stations=stations, flow=flow)
                try:
                    result = network.evaluate(m, b, spec, zones, select=True)
                except ValueError as e:
                    errors.add(str(e))
                    continue
                spec["mm"] = {k: d["mm"] for k, d in result["ducts"].items()}
                pa = result["plant"]["static_pa"]
                # Fixed brief score. Centrality penalises shortening by clustering endpoints.
                centrality = sum(
                    (x - (j + 0.5 - count / 2) * L / count) ** 2 + (y - 0.25 * W) ** 2
                    for j, (x, y) in enumerate(stations)
                )
                score = (
                    result["length_m"]
                    + 0.35 * result["surface_m2"]
                    + 0.08 * sum(pa)
                    + 2 * n * centrality
                )
                candidates.append(
                    dict(
                        spec=spec,
                        score=round(score, 5),
                        length_m=result["length_m"],
                        surface_m2=result["surface_m2"],
                        static_pa=pa,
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
        review=[
            "Check access, fire dampers, penetration support, fan curves and product selections.",
            "Review throw, CO2, acoustic design, controls and operating energy. Verify all design inputs.",
        ],
        construction_approved=False,
        **result,
    )


def run(model, brief, out):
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
