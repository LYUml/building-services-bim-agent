"""Transform selected centreline designs back to the measured building frame."""

from collections import defaultdict
from dataclasses import replace
from math import dist

from bsa import readback
from bsa.service_routes.geometry import asset

KINDS = {"WALL": "wall", "COLUMN": "column", "RAILING": "railing", "STAIRS": "stair_zone",
         "WINDOW": "window_opening", "DOOR": "door_opening", "ENTRANCE_DOOR": "door_opening"}


class Frame:
    def __init__(self, site):
        self.transform = site["to_model"]
        self.name = site["scope"]["frame"]
        self.x = tuple(self.transform["x_axis"])
        self.y = tuple(self.transform["y_axis"])

    def point(self, p):
        return tuple(origin + x * p[0] + y * p[1] + z * p[2] for origin, x, y, z in zip(
            self.transform["origin_m"], self.x, self.y, self.transform["z_axis"], strict=True
        ))

    def loops(self, item):
        return tuple(tuple(self.point(p) for p in ring) for ring in item["loops_m"])


def _spaces(site, frame):
    for r in [*site["rooms"], *site["transit_rooms"]]:
        yield readback.Space(uid=r["id"], number=r["id"], name=r["kind"], height_m=r["height_m"],
                            area_m2=r["area_m2"], loops_m=frame.loops(r))


def _references(site, frame):
    """Carry supported architectural prisms without modifying or cutting any wall."""
    for part in site["obstacles"]:
        if part["kind"] in KINDS:
            yield readback.ArchitecturalPart(
                uid="ref-" + part["id"], source_uid=part["id"], kind=KINDS[part["kind"]],
                height_m=part["height_m"], loops_m=frame.loops(part),
            )


def _owner(frame, origin, uid, part, ports):
    role = dict(source="equipment", terminal="terminal").get(part["kind"], "fitting")
    values = {}
    if role == "fitting":
        values.update(fitting=part["kind"])
    else:
        c = part["connection"]
        size = tuple(hi - lo for lo, hi in zip(c["box_min_m"], c["box_max_m"], strict=True))
        values.update(box=readback.CoordinationBox(
            kind=role, size_m=size, x_axis=frame.x, reference="Connection reserve only"
        ), flow_l_s=ports[0].flow_l_s)
    return readback.Element(uid=uid, role=role, mark=uid, ports=tuple(ports),
                            origin_m=frame.point(origin), **values)


def elements(frame, grid, tree, data, *, service="supply_air", prefix="", reserve=False):
    """Place runs between reserved faces, using bore and outside sizes separately."""
    role = {"supply_air": "duct", "water_distribution": "pipe", "electrical": "cable"}[service]
    groups = defaultdict(list)
    for r, seg in zip(tree["runs"], data, strict=True):
        start, end = frame.point(r["start_m"]), frame.point(r["end_m"])
        length = dist(start, end)
        vector = tuple((b - a) / length for a, b in zip(start, end, strict=True))
        ends = []
        uid = seg["id"]
        flow = None if role == "cable" else r["flow_l_s"]
        diameter = seg["outer_m"] if role == "cable" else seg["diameter_m"]
        for node, p, label, sign in ((r["a"], start, "in", -1), (r["b"], end, "out", 1)):
            owner = prefix + asset(node, tree["nodes"][node])
            values = dict(origin_m=p, shape="round", size_m=(diameter,),
                          service=service, system=prefix + tree["source"], flow_l_s=flow, connected=True)
            side = "out" if label == "in" else "in"
            key = side if tree["nodes"][node]["kind"] != "tee" or side == "in" else side + "-" + uid
            ends.append(readback.Port(id=label, direction=label, normal=tuple(sign * x for x in vector),
                                      peers=((owner, key),), **values))
            groups[node].append(readback.Port(id=key, direction=side, normal=tuple(-sign * x for x in vector),
                                              peers=((uid, label),), **values))
        outer = seg["outer_m"] if reserve and role != "cable" else None
        yield readback.Element(uid=uid, mark=uid, role=role, ports=tuple(ends), axis_m=(start, end),
                               flow_l_s=flow, length_m=length, outer_diameter_m=outer)
    for node, part in sorted(tree["nodes"].items()):
        item = _owner(frame, grid.xyz[node], prefix + asset(node, part), part, groups[node])
        if reserve and item.role == "fitting":
            item = replace(item, box=readback.CoordinationBox(kind="junction", size_m=(grid.diameter,) * 3,
                           x_axis=frame.x, reference="Branch or turn reservation only"))
        yield item


def project(grid, trees, results):
    frame = Frame(grid.site)
    branches, items = [], []
    for tree, result in zip(trees, results, strict=True):
        items.extend(elements(frame, grid, tree, result["segments"]))
        duties = {tid: grid.demand[r] for r, tid in tree["outlets"].items()}
        branches.append(dict(supply=dict(mark=tree["source"], port="out"), terminal_duties_l_s=duties))
    brief = dict(schema="bsa.air-readback/1", frame=frame.name,
                 basis=grid.site["brief"]["service"]["source"], joint_tolerance_m=1e-6,
                 size_tolerance_m=1e-7, flow_tolerance_l_s=1e-6, branches=branches, passages=[])
    model = readback.Model(frame=frame.name, elements=tuple(items), spaces=tuple(_spaces(grid.site, frame)),
                           architecture=tuple(_references(grid.site, frame)))
    return model, brief
