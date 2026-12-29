"""Catalogue and measured installation checks independent of annual candidate acceptance."""

from bsa.readback.clearance import Scene
from bsa.readback.footprints import polygon
from bsa.split_system import indoor_height

from .. import products
from ..projection.joints import LIMIT_M
from . import access, catalogue, fit
from .section import section


def check(level, measured, circuit_checks, brief):
    """Assess only reconstructed indoor circuits. Keep nominal dimensions and observations separate."""
    owners = {e.uid: e for e in measured.elements}
    rooms = {r.uid: r for r in measured.spaces}
    circuits = {c["zone"]: c for c in circuit_checks["circuits"]}
    if (
        set(circuits) != {r["key"] for r in level.rooms}
        or len(circuits) != len(circuit_checks["circuits"])
        or circuit_checks["floor"] != level.source_id
        or measured.frame != level.model.frame
    ):
        raise ValueError("Mismatched level or circuit selection")
    scene = Scene(measured, tolerance=LIMIT_M)
    system = dict(
        nodes={
            e.uid: dict(size=e.box.size_m, xyz=e.origin_m)
            for e in measured.elements
            if e.box and e.role == "equipment"
        }
    )
    actual = [dict(r, z=rooms[r["id"]].loops_m[0][0][2], h=rooms[r["id"]].height_m) for r in level.rooms]
    heights = indoor_height.study({}, brief, actual, level.rows, system=system)
    results = {}
    for r, t in zip(actual, level.rows, strict=True):
        zone = r["key"]
        room = rooms[r["id"]]
        shape, _ = polygon(room, z_tolerance_m=LIMIT_M)
        c = circuits[zone]
        unit = owners[c["supply"]["source"]]
        supply = owners[c["supply"]["end"]]
        ret = owners[c["return_air"]["source"]]
        height = heights["circuits"][zone]
        if (
            room.uid != c["room"]
            or height["unit"] != unit.uid
            or c["return_air"]["end"] != unit.uid
            or height["indoor"] != unit.box.reference
        ):
            raise ValueError("Changed installation reference for " + zone)
        plane, view = section(measured, room, shape, unit, supply, ret, c)
        profile = products.for_indoor(height["indoor"])
        if profile:
            height = profile.height(height)
        indoor = fit.indoor(plane, scene, shape, unit, height)
        outlet = fit.outlet(scene, shape, r["z"], supply, c["supply"], brief["limits"]["free_m"])
        fan = catalogue.fan(t["indoor"], t["outdoor"], c["supply"]["flow_l_s"], c["pressure"]["external_pa"])
        results[zone] = dict(
            mounting=height,
            casing=indoor,
            diffuser=outlet,
            fan=fan,
            section=view,
            **fit.findings(height, indoor, outlet, fan),
        )
        if profile:
            access.assess(profile, plane, shape, scene, unit, c, brief, results[zone])
    sources = catalogue.sources(results.values())
    return dict(
        schema="bsa.indoor-installation/1",
        floor=level.source_id,
        status="hold" if any(d["holds"] for d in results.values()) else "review",
        units=results,
        sources=sources,
        field_verified=False,
        construction_approved=False,
        assumptions=[
            "The casing is shown centred on the measured project axis. Verify actual flange positions.",
            "The diffuser cut assumes a ceiling flush with the allocation underside and a side-entry plenum.",
            "Both possible control sides are screened in plan. Confirm the correct hand and clear service path.",
            "No slab, continuous overhead void, supports, ceiling level or room height is field verified.",
            *(
                [
                    "Check both plasterboard inspection panels for each possible hand at the assumed ceiling.",
                    "The 300 mm safeguard is applied to each straight run from 2200 through 2500 mm.",
                    "The published pressure range does not establish installed fan duty or filter losses.",
                    "The installation and technical drawings differ on outlet flange width (742 and 745 mm).",
                ]
                if "capacity" in sources
                else [
                    "The H-tap value is a separate interpolation. It does not replace the target pressure or include unmodelled losses."
                ]
            ),
        ],
    )
