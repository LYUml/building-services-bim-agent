"""Compare reopened circuit pairs, flow and line data with the original duty."""

import math

from . import capacity
from . import catalogue as rating
from .winter import conditions, point


def study(rows, service, b):
    """Rebuild the equipment decision at the final controls and actual pipe routes."""
    spec = b["split"].get("winter_duty")
    results = {}
    sources = {}
    for r in rows:
        k = r["key"]
        route = service["rooms"][k]
        pair = (r["indoor"], r["outdoor"])
        if k in results or route["outdoor"] != pair[1] or r.get("zone_key", k) != route.get("zone_key", k):
            raise ValueError("Winter circuit identity mismatch " + k)
        temps = conditions(b, r)
        required = capacity.targets(r, b["loads"]["margin"])
        selected = capacity.select(required, b["devices"], temperatures=temps)
        if tuple(selected[:2]) != pair or not math.isclose(r["q_lps"], selected[5], abs_tol=1e-5):
            raise ValueError("Reopened pair or flow differs from winter selection " + k)
        value = point(selected, temps)
        pipes = route["refrigerant"]
        rec = dict(
            zone=r.get("zone_key", k),
            indoor=pair[0],
            outdoor=pair[1],
            load_w=r["heating_w"],
            required_w=required["heating_w"],
            rated_w=selected[4],
            net_w=value,
            limit_w=None if value is None else min(selected[4], value),
            indoor_db_c=temps[0] if temps else None,
            liquid_m=pipes["liquid_m"],
            gas_m=pipes["gas_m"],
            lift_m=pipes["lift_m"],
            status="review",
            rejected=[],
        )
        results[k] = rec
        if temps is None or value is None:
            rec["reason"] = (
                "No pinned pair or project temperatures"
                if temps is None
                else "Outside the interpolation range"
            )
            continue
        rec["headroom_w"] = rec["limit_w"] - rec["required_w"]
        for device in sorted(b["devices"], key=lambda v: v[2]):
            ref = rating.POINTS[tuple(device[:2])]
            flow, book, page, chart = ref[5:9]
            url, sha = rating.SOURCES[book]
            sources[book] = dict(url=url, sha256=sha)
            details = dict(chart=chart, book=book, page=page, airflow_m3_min=flow)
            if device == selected:
                rec.update(details)
                break
            nominal = capacity.available(device)
            if all(nominal[q] >= v for q, v in required.items()):
                at_point = point(device, temps)
                rec["rejected"].append(
                    dict(
                        **details,
                        indoor=device[0],
                        outdoor=device[1],
                        net_w=at_point,
                        deficit_w=rec["required_w"] - at_point,
                    )
                )
    if not results or results.keys() != service["rooms"].keys():
        raise ValueError("Incomplete winter circuit inventory")
    return dict(
        circuits=results,
        outdoor_db_c=b["loads"]["cold_c"],
        margin=b["loads"]["margin"],
        outdoor_wb_c=spec["wet_bulb_c"] if spec else None,
        basis=spec["basis"] if spec else "saturation_bound",
        source=spec["source"]
        if spec
        else "Coincident wet bulb unknown. Dry bulb bounds the chart screen only.",
        selection_sha256=b["references"].get("units_sha256"),
        sources=sources,
        reference_line_m=5,
        reference_lift_m=0,
        status="review",
        installation_verified=False,
    )
