"""Cross-check IFC owner declarations, unique port IDs and directional connections."""

from collections import defaultdict

from ...readback import Port
from .properties import DIRECTION, DISTRIBUTION, port_properties
from .shapes import placement, vector


def _section(data):
    shape = data.get("Section")
    d, w, h = (data.get(k) for k in ("Diameter_m", "Width_m", "Height_m"))
    if d is not None:
        if w is not None or h is not None or shape not in (None, "round"):
            raise ValueError("Conflicting IFC port diameter and section")
        return "round", (d,)
    if w is not None and h is not None:
        if shape == "round":
            raise ValueError("Conflicting IFC port width and round section")
        # Nominal width and height alone do not distinguish oval and rectangular.
        return (shape, (w, h)) if shape else (None, ())
    return shape, ()


def _systems(item):
    return {
        rel.RelatingGroup.Name
        for rel in getattr(item, "HasAssignments", ())
        if rel.is_a("IfcRelAssignsToGroup") and rel.RelatingGroup.is_a("IfcSystem") and rel.RelatingGroup.Name
    }


class Ports:
    def __init__(self, model, report, owners, scale, strict):
        self.members = defaultdict(list)
        self.peers = defaultdict(list)
        self.ids = {}
        self.scale = scale
        self.strict = strict
        for entry in report["ports"]:
            guid = entry["guid"]
            declarations = entry["owner_evidence"]
            if (
                len(entry["owner_guids"]) != 1
                or len(declarations) != 1
                or declarations[0]["owner_guid"] != entry["owner_guids"][0]
                or not declarations[0]["scoped_owner"]
            ):
                raise ValueError(
                    "Missing or ambiguous IFC port owner. Inspect with bsa_ifc_port_inventory: " + guid
                )
            uid = owners[entry["owner_guids"][0]]
            item = model.by_guid(guid)
            data = port_properties(model, item, scale)
            if strict and (not data.get("PortID") or item.Name != data["PortID"]):
                raise ValueError("IFC port identity changed")
            if strict and data.get("Service") in DISTRIBUTION:
                if (item.PredefinedType, item.SystemType) != DISTRIBUTION[data["Service"]]:
                    raise ValueError("Distribution port type or service changed")
            self.ids[guid] = (uid, data.get("PortID", guid))
            self.members[uid].append((entry, item, data))
        seen = set()
        self.reverse_links = 0
        for link in report["connections"]:
            a, b = link["port_guids"]
            if a == b or (a, b) in seen or a not in self.ids or b not in self.ids:
                raise ValueError("Duplicate, unsupported or self-connected IFC port relationship")
            seen.add((a, b))
            if (b, a) in seen:
                if set(link["flow_directions"]) not in ({"SOURCEANDSINK"}, {"NOTDEFINED"}):
                    raise ValueError("Conflicting reversed IFC port relationships")
                self.reverse_links += 1
                continue
            self.peers[a].append(self.ids[b])
            self.peers[b].append(self.ids[a])

    def read(self, owner, uid, native):
        ports = []
        systems = _systems(owner)
        native["ports"] = {}
        for row, item, data in self.members[uid]:
            _, pid = self.ids[item.GlobalId]
            native["ports"][pid] = item.GlobalId
            matrix = placement(item, self.scale)
            names = _systems(item) or systems
            group = data.get("System")
            if self.strict and (names != {group} if group else bool(names)):
                raise ValueError("IFC system assignment differs from port property")
            if not group and len(names) == 1:
                group = next(iter(names))
            shape, size = _section(data)
            peers = tuple(sorted(self.peers[item.GlobalId]))
            # A generic IFC placement alone does not establish an outward face normal.
            ports.append(
                Port(
                    id=pid,
                    origin_m=tuple(row["origin_m"]) if row["origin_m"] else None,
                    normal=vector(matrix, 2) if data.get("NormalObserved") else None,
                    width_axis=vector(matrix, 0) if data.get("WidthObserved") else None,
                    direction=DIRECTION.get(item.FlowDirection),
                    shape=shape,
                    size_m=size,
                    service=data.get("Service"),
                    system=group,
                    flow_l_s=data.get("Flow_L_s"),
                    assigned_l_s=data.get("Assigned_L_s"),
                    connected=bool(peers) if data.get("ConnectionObserved", True) else None,
                    peers=peers,
                )
            )
        return tuple(ports)
