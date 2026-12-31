"""Rank feasible branch groups and coordinate services across the full floor."""

from collections import Counter


def rank(banks):
    # Require all project limits first. Minimise outdoor volume, then installed
    # envelope, design fan input and duct area. Do not equate these with annual cost.
    return tuple(
        round(sum(bank["metrics"][k] for bank in banks), 5)
        for k in ("q", "equipment", "fan_w", "area", "length")
    )


def coordinate(groups, air, *, check_services=None):
    """Retry feasible whole networks when local choices conflict across the floor."""
    from .service_clearance import check_spacing
    from .interference import planned

    def verify(banks):
        check_spacing(banks, air)
        planned({k: d for b in banks for k, d in b["network"]["ducts"].items()}, {})
        if check_services is not None:
            check_services(banks)

    ordered = [sorted(group, key=rank) for group in groups]
    baseline = [v[0] for v in ordered]
    try:
        verify([b for selected in baseline for b in selected])
    except ValueError as exc:
        first = str(exc)
    else:
        return baseline, None

    # Check each prefix before extending it. A collision between two fixed
    # networks cannot be fixed by adding an unrelated third network.
    rejects = Counter()

    def search(i, prefix):
        if i == len(ordered):
            return []
        for candidate in ordered[i]:
            current = prefix + candidate
            try:
                verify(current)
            except ValueError as exc:
                rejects[str(exc)] += 1
                continue
            rest = search(i + 1, current)
            if rest is not None:
                return [candidate, *rest]
        return None

    result = search(0, [])
    if result is None:
        raise ValueError(f"{first}. No compatible floor grouping among retained routes")

    def describe(parts):
        return [
            [
                dict(rooms=list(b["rooms"]), unit=b["unit"], sign=b["sign"])
                for b in group
            ]
            for group in parts
        ]

    return result, dict(
        cause=first,
        before=describe(baseline),
        after=describe(result),
        before_metrics=rank([b for group in baseline for b in group]),
        rejected=dict(rejects),
        policy="First compatible combination of retained groupings in local rank order",
    )


def coordinated_services(model, b, scene, air, *, route_choices=None):
    """Use the same service and access checks for layout and resizing."""
    services = None
    if "condensate" in air or "heat_rejection" in air or "separate_exhaust" in air:
        from . import bank_dx, bank_exhaust_route, gravity_branch

        obstacles = gravity_branch.architecture(model)
        site = bank_dx.site(model, air) if "heat_rejection" in air else None
        separate = (
            (
                route_choices
                if route_choices is not None
                else bank_exhaust_route.prepare(model, scene, air)
            )
            if "separate_exhaust" in air
            else None
        )

        def services(candidate):
            if separate:

                def finish(supplement, additional):
                    blocked = [*obstacles, *additional]
                    if site:
                        return bank_dx.routes(
                            candidate, b, blocked, site, separate=supplement
                        )
                    if "condensate" in air:
                        return dict(condensate=gravity_branch.routes(candidate, b, blocked))
                    return {}

                return bank_exhaust_route.arrange(
                    separate,
                    candidate,
                    model["ifc_scope"]["separate_exhaust"],
                    air,
                    finish,
                )
            if site:
                return bank_dx.routes(candidate, b, obstacles, site)
            return dict(condensate=gravity_branch.routes(candidate, b, obstacles))

    return services
