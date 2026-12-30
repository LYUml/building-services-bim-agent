"""Use actual branch axes, connection faces and explicit outer reservations."""

from dataclasses import replace

from bsa import readback
from bsa.distribution_model.project import Frame, elements, project

SERVICES = {"air": ("supply_air", ""), "water": ("water_distribution", "W-"), "power": ("electrical", "E-")}


def combined(groups, lights):
    """Groups contain (grid, trees, hydraulic or electrical results) in a common frame."""
    air = groups["air"]
    base, brief = project(*air)
    site = air[0].site
    frame = Frame(site)
    items, schedule = [], {}
    for name, (service, prefix) in SERVICES.items():
        grid, trees, cases = groups[name]
        if any(grid.site[k] != site[k] for k in ("to_model", "frame", "model_sha256")):
            raise ValueError("Unmatched source model or reference frame")
        for tree, case in zip(trees, cases, strict=True):
            segments = case["segments"]
            items.extend(elements(frame, grid, tree, segments, service=service, prefix=prefix, reserve=True))
            for seg in segments:
                row = dict(Section=seg["section"], ReservedDiameter_m=grid.diameter,
                           OuterDiameter_m=seg["outer_m"], DutyService=service)
                if name == "power":
                    row.update(Connected_kW=seg["connected_kw"], DesignCurrent_A=seg["design_a"],
                               ConductorLength_m=seg["length_m"])
                else:
                    row["Bore_m"] = seg["diameter_m"]
                schedule[seg["id"]] = row
    for item, size in lights:
        tag = "L-" + item["id"]
        box = readback.CoordinationBox(kind="light_fixture", size_m=tuple(size), x_axis=frame.x,
                                       reference="Lighting calculation reservation only")
        items.append(readback.Element(uid=tag, mark=tag, role="equipment", ports=(),
                                      origin_m=frame.point(item["centre_m"]), box=box))
    # Preserve the measured host solids as tagged references. In particular,
    # an existing board or light cannot be confused with a proposed device.
    known = {b.source_uid for b in base.architecture}
    context = list(base.architecture)
    for o in site["obstacles"]:
        if o["id"] not in known:
            context.append(readback.ArchitecturalPart(uid="ref-" + o["id"], kind="obstacle",
                           source_uid=o["id"], loops_m=frame.loops(o), height_m=o["height_m"]))
    return replace(base, elements=tuple(items), architecture=tuple(context)), brief, schedule
