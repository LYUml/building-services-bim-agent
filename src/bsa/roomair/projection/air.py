"""Translate a recirculating design into directed, paired air interfaces in metres and L/s."""

from collections import defaultdict
from math import cos, dist, isclose, sin

from bsa.readback import CoordinationBox, Element, Port
from bsa.readback.sections import delta, unit


def _opposite(vec):
    return tuple(-v for v in vec)


def _link(mark, run, duty, connections):
    supply = run["system"] == "S"
    suffix = duty["key"][1:]
    a, b = run["a"], run["b"]
    expected = ("U" + suffix, "S" + suffix) if supply else ("R" + suffix, "U" + suffix)
    if (a, b) != expected or run["system"] not in ("S", "E"):
        raise ValueError("Room circuit endpoints differ from scheduled service")
    q = duty["q_lps"]
    if not isclose(run["q"], q * 3.6, abs_tol=0.000051) or run["mm"] != duty["diameter_mm"]:
        raise ValueError("Room flow or size differs from the design schedule")
    start, end = tuple(run["start"]), tuple(run["end"])
    tangent = unit(delta(end, start))
    # Native E on the intake branch of this recirculating unit is the room return.
    values = dict(
        shape="round",
        size_m=(run["mm"] / 1000,),
        service="supply_air" if supply else "return_air",
        system=duty["key"] + ("-SA" if supply else "-RA"),
        flow_l_s=q,
        connected=True,
    )
    ports = []
    for node, here, there, pos, normal in (
        (a, "out", "in", start, tangent),
        (b, "in", "out", end, _opposite(tangent)),
    ):
        connections[node].append(
            Port(id=here, direction=here, normal=normal, origin_m=pos, peers=((mark, there),), **values)
        )
        ports.append(
            Port(
                id=there,
                direction=there,
                normal=_opposite(normal),
                origin_m=pos,
                peers=((node, here),),
                **values,
            )
        )
    return Element(
        uid=mark,
        mark=mark,
        role="duct",
        ports=tuple(ports),
        flow_l_s=q,
        axis_m=(start, end),
        length_m=dist(start, end),
    )


def _device(mark, node, duty, ports):
    indoor = node["kind"] == "AHU"
    if len(ports) != (2 if indoor else 1):
        raise ValueError("Missing or duplicated room device connection")
    angle = node["angle"]
    # The model contains only the indoor unit. The outdoor model stays in the schedule.
    ref = duty["indoor"] if indoor else (node["selection"] if mark.startswith("S") else None)
    return Element(
        uid=mark,
        mark=mark,
        role="equipment" if indoor else "terminal",
        origin_m=tuple(node["xyz"]),
        flow_l_s=duty["q_lps"],
        ports=tuple(ports),
        box=CoordinationBox(
            kind="split_indoor" if indoor else "terminal",
            reference=ref,
            size_m=tuple(node["size"]),
            x_axis=(cos(angle), sin(angle), 0.0),
        ),
    )


def circuit(duty, nodes, ducts):
    j = duty["key"][1:]
    attached = defaultdict(list)
    for mark in ("BS" + j, "BR" + j):
        yield _link(mark, ducts[mark], duty, attached)
    for mark in ("U" + j, "S" + j, "R" + j):
        yield _device(mark, nodes[mark], duty, attached[mark])


def duties(frame, rows):
    branches = []
    for t in rows:
        j = t["key"][1:]
        branches.append(
            dict(supply=dict(mark="U" + j, port="out"), terminal_duties_l_s={"S" + j: t["q_lps"]})
        )
    return dict(
        schema="bsa.air-readback/1",
        basis="Selected cooling duty from the replayed equipment schedule. Tolerances check file transfer only.",
        frame=frame,
        joint_tolerance_m=0.0001,
        size_tolerance_m=0.00001,
        flow_tolerance_l_s=0.001,
        branches=branches,
        passages=[],
    )
