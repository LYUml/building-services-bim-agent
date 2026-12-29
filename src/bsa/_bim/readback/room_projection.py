"""Compare independently reopened room envelopes for space-only adapters."""

from math import fsum

from .comparison import glazing_differences
from .locations import locate_terminals


def compare_spaces(source, reopened, *, measure, length_limit, area_limit, net_glazing=False):
    from .footprints import polygon

    observed = {s.uid: s for s in reopened.model.spaces}
    if observed.keys() != {s.uid for s in source.spaces}:
        raise ValueError("Missing or additional space in room projection")
    metrics = []
    differences = []
    footprints = {}
    for i, space in enumerate(sorted(source.spaces, key=lambda s: s.uid), 1):
        result = observed[space.uid]
        if (space.number, space.name) != (result.number, result.name):
            raise ValueError("Changed room identity: " + space.uid)
        expected, z, height = measure(i, space, reopened.native[space.uid])
        if result.height_m is None:
            raise ValueError("Missing uniform height in reopened room: " + space.uid)
        shape, _ = polygon(result, z_tolerance_m=length_limit)
        floor = result.loops_m[0][0][2]
        footprints[space.uid] = (shape, floor, result.height_m)
        row = dict(
            uid=space.uid,
            area_m2=shape.area,
            volume_m3=shape.area * result.height_m,
            holes=len(shape.interiors),
            height_error_m=abs(result.height_m - height),
            floor_error_m=abs(floor - z),
            boundary_error_m=shape.boundary.hausdorff_distance(expected.boundary),
            footprint_difference_m2=shape.symmetric_difference(expected).area,
        )
        if (
            len(expected.interiors) != row["holes"]
            or row["footprint_difference_m2"] > area_limit
            or max(row["height_error_m"], row["floor_error_m"], row["boundary_error_m"]) > length_limit
        ):
            differences.append(row)
        metrics.append(row)
    glazing = {}
    if net_glazing and (source.glazing or reopened.model.glazing):
        differences.extend(glazing_differences(source, reopened.model, tolerance=length_limit))
        glazing = dict(
            glazing=dict(
                count=len(reopened.model.glazing),
                net_glass_m2=fsum(p.area_m2 for p in reopened.model.glazing),
            )
        )
    return dict(
        **glazing,
        status="changed" if differences else "spaces_only",
        differences=differences,
        rooms=metrics,
        limits=dict(length_m=length_limit, area_m2=area_limit),
        omitted=dict(
            elements=len(source.elements),
            ports=sum(len(e.ports) for e in source.elements),
            **({"architecture": len(source.architecture)} if source.architecture else {}),
            **({"glazing": len(source.glazing)} if source.glazing and not net_glazing else {}),
        ),
        terminal_locations=locate_terminals(source, footprints, boundary_m=length_limit),
        simulation_executed=False,
        design_accepted=False,
    )
