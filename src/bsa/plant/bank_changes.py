"""Compare installation, duty, controls and annual effects by stable room identity."""


def dx_effects(previous, current):
    old = previous.get("pairs", {})
    new = current.get("pairs", {})
    if old and not new or new and new.keys() != current["units"].keys():
        raise ValueError("Incomplete DX pairs on changed floor")
    return {
        k: (
            "Removed"
            if k not in new
            else "Added"
            if k not in old
            else "Reselected"
            if new[k]["model"] != old[k]["model"] or new[k]["valve"] != old[k]["valve"]
            else "Revised"
            if new[k] != old[k]
            else "Retained"
        )
        for k in sorted(set(old) | set(new))
    }


def installation(item):
    """Ignore regenerated marks during comparison of physical routes."""
    return [
        (
            port["side"],
            port["position_m"],
            [
                (duct["service"], duct["diameter_mm"], duct["start_m"], duct["end_m"])
                for duct in port["runs"]
            ],
        )
        for port in item["routes"]
    ]


def operation(item):
    return [
        (p["path_pa"], p["balance_pa"], [d["flow_m3h"] for d in p["runs"]])
        for p in item["routes"]
    ]


def drain_effects(before, after):
    old = before.get("drains", {})
    new = after.get("drains", {})
    results = {}
    for name in sorted(set(old) | set(new)):
        if name not in new:
            if name in after["units"]:
                raise ValueError("Retained unit lost its drain " + name)
            status = "Removed"
        elif name not in old:
            status = "Added"
        elif any(
            old[name][k] != new[name][k]
            for k in ("pipe", "receiver", "start_m", "end_m", "bore_mm", "fall_mm")
        ):
            status = "Rerouted"
        else:
            status = "Retained"
        results[name] = dict(
            installation=status,
            changed=[
                k
                for k in ("bound_lph", "peak_lph", "annual_kg", "capacity_lph")
                if old.get(name, {}).get(k) != new.get(name, {}).get(k)
            ],
        )
    return results


def compare(prior_sha, before, after):
    old = before["rooms"]
    new = after["rooms"]
    if not old or old.keys() != new.keys():
        raise ValueError("Changed IFC room coverage")
    changes = {}
    review = []
    prior = before.get("separate_exhaust", {})
    current = after.get("separate_exhaust", {})
    if any(
        g not in current or current[g]["service"] != r["service"]
        for g, r in prior.items()
    ):
        raise ValueError("Lost separate service or changed duty direction")
    changes_aux = {
        g: sorted(k for k, v in r.items() if prior.get(g, {}).get(k) != v)
        for g, r in current.items()
    }
    for guid, b in new.items():
        a = old[guid]
        delta = [
            k
            for k in (
                "requirements",
                "unit",
                "unit_type",
                "terminal",
                "pairs",
                "supply_lps",
                "trim_w",
                "nc_bound",
            )
            if a[k] != b[k]
        ]
        if a.get("control") != b.get("control"):
            delta.append("controls")
        if installation(a) != installation(b):
            delta.append("route")
        if operation(a) != operation(b):
            delta.append("flow_or_pressure")
        affected = "requirements" in delta
        concerns = []
        if not affected:
            for name in ("comfort", "sensitivity", "reach_fraction", "available_m"):
                if b[name] < a[name]:
                    concerns.append(name)
            if b["unmet_h"] > a["unmet_h"]:
                concerns.append("unmet_h")
            if b["nc_bound"] > a["nc_bound"]:
                concerns.append("nc_bound")
            if concerns:
                review.append(dict(guid=guid, room=b["room"], worse=concerns))
        changes[guid] = dict(
            changed=delta,
            scope="demand" if affected else ("shared" if delta else "retained"),
            review=concerns,
        )
    return dict(
        previous_issue_sha256=prior_sha,
        previous=before,
        current=after,
        effects=changes,
        **({"separate_effects": changes_aux} if current else {}),
        **(
            dict(dx_effects=dx_effects(before, after))
            if "pairs" in before or "pairs" in after
            else {}
        ),
        **(
            dict(drain_effects=drain_effects(before, after))
            if "drains" in before or "drains" in after
            else {}
        ),
        review=review,
        construction_approved=False,
    )


def summary(change):
    groups = {s: [] for s in ("demand", "shared", "retained")}
    for guid, effect in change["effects"].items():
        groups[effect["scope"]].append(change["current"]["rooms"][guid]["key"])
    return dict(
        previous_issue_sha256=change["previous_issue_sha256"],
        status="hold" if change["review"] else "awaiting_visual_review",
        **groups,
        review=change["review"],
        **(
            {"separate_effects": change["separate_effects"]}
            if "separate_effects" in change
            else {}
        ),
        **(dict(dx_effects=change["dx_effects"]) if "dx_effects" in change else {}),
        **(
            dict(drain_effects=change["drain_effects"])
            if "drain_effects" in change
            else {}
        ),
        rollback="Retain the original issue and review any regression before adoption.",
    )
