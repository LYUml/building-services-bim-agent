"""Compile one set of submitted decisions and independently replay service checks on reopen."""

from bsa.roomair import native
from bsa.field import spaces
from . import layout, installation, audit, low_speed


def compile_submission(m, b, p, levels, rooms):
    parts = None
    if b.get("split"):
        if "choices" not in p or not p["choices"]:
            raise ValueError("Missing split decisions")
        _, source, routes, scored = layout.resolve(m, b, p["choices"])
        if "parallel_service" in b["split"]:
            from . import service_zones

            parts = service_zones.mapping(rooms, b, p["choices"])
            rooms = [c["zone"] for c in parts]
            if p.get("service_zones") != {r["key"]: r["zone_key"] for r in rooms}:
                raise ValueError("Changed circuit service zones")
        if "rooms" in p:
            original = native.checked(rooms, p["rooms"], b, circuits=parts)
            if any(
                v["coords"] != q["coords"]
                or v.get("terminal", "TMRA") != q.get("terminal", "TMRA")
                for v, q in zip(original, source, strict=True)
            ):
                raise ValueError("Decision and air placement disagree")
    else:
        source = p["rooms"]
    rows = native.checked(rooms, source, b, circuits=parts)
    a = native.system(m, levels, rows, b, service_rooms=rooms)
    if parts is not None:
        a["circuit_map"] = parts
    if b.get("split"):
        from . import indoor_height

        indoor_height.validate(p, m, b, rooms, rows, a)
        installation.compile_job(a, rooms, rows, routes, b)
        a["outcome"] = scored
        if "balanced_ventilation" in b["split"]:
            from . import outdoor_air

            outdoor_air.install(m, b, a, p)
        elif "balanced_ventilation" in p:
            raise ValueError("Unrequested direct ventilation")
    return rows, a


def replay(m, b, levels, rooms, a, rows, receipt):
    measured = native.audit(a, rooms, rows, b, receipt)
    if not b.get("split"):
        return measured, None
    service = audit.review(m, b, levels, a, measured, receipt)
    if "balanced_ventilation" in a:
        from . import outdoor_air

        service["balanced_ventilation"] = outdoor_air.replay(m, b, a, receipt)
    if "circuit_map" in a:
        rooms = [c["zone"] for c in a["circuit_map"]]
    service["outcome"] = a["outcome"]
    for r, t in zip(rooms, measured, strict=True):
        detail = service["rooms"][t["key"]]
        air = detail["air"]
        t["balanced_pa"] = air["fan_pa"]
        p = spaces.polygon(r)
        points = layout.grid(p)
        air["dirty_coverage"] = layout.coverage(
            p,
            points,
            t["coords"][:2],
            [air["dirty_t50_m"]],
            stable=bool(b["split"].get("setout_tolerance_m")),
        )[0]
        low_speed.assess(p, points, t["coords"][:2], air, b)
        from . import reach

        if reach.use_network(b):
            t["low_duty"] = reach.duty(r, t["coords"], air, b)
        t["services"] = detail
    return measured, service


def verify_reach(plan, rooms, measured, b):
    from . import reach

    network = any("low_duty" in t for t in plan["outlet_review"].values())
    result = reach.study(rooms, measured, b, network=network)
    if plan["outlet_review"] != result:
        raise ValueError("Changed single-outlet assessment after reopen")
    return result


def lookup(receipt):
    return {**(receipt.get("services") or {}).get("items", {}), **receipt["items"]}
