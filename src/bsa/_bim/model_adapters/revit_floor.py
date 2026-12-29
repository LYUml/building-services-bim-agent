"""Extract a relocatable architectural reference from the same verified Revit inspection."""

from ..readback.floor_context import SCHEMA, FloorContext
from ..readback.model import number, point

KINDS = {"OST_Doors": "door", "OST_Windows": "window"}


def _metres(p):
    return tuple(n / 1000 for n in point(p))


def project(data, model, evidence):
    survey = data.get("architecture")
    if not survey or not model.spaces or not (survey.get("openings") or survey.get("ceilings")):
        return None
    rooms = [dict(uid=r.uid, number=r.number, loops_m=r.loops_m) for r in model.spaces]
    openings = [
        dict(
            uid=o["uid"],
            kind=KINDS[o["category"]],
            origin_m=_metres(o["xyz_mm"]),
            axis=o["axis"],
            width_m=number(o["width_mm"]) / 1000,
        )
        for o in survey.get("openings", [])
    ]
    faces = []
    lookup = {}
    for i, c in enumerate(survey.get("ceilings", []), 1):
        uid = c["uid"]
        faces.append(
            dict(
                uid=f"{uid}/bottom/{i}",
                host_uid=uid,
                loops_m=[[_metres(p) for p in ring] for ring in c["loops_mm"]],
            )
        )
        lookup[(survey["link_id"], c["id"])] = uid
    hosts = {}
    for item in data["elements"]:
        ref = item.get("host_face")
        if item["category"] == "OST_DuctTerminal" and ref and tuple(ref) in lookup:
            hosts[item["uid"]] = lookup[tuple(ref)]
    return FloorContext.read(
        dict(
            schema=SCHEMA,
            frame=model.frame,
            basis="Linked Revit inspection. Opening insertion points, family widths, hand directions and ceiling undersides.",
            source_sha256=evidence["observed_sha256"],
            rooms=rooms,
            openings=openings,
            soffits=faces,
            terminal_hosts=hosts,
        )
    )
