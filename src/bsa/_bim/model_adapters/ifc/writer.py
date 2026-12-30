"""Write IFC4 exchange products with real nested ports and explicit connections."""

import json
from collections import defaultdict
from importlib.metadata import version
from uuid import NAMESPACE_URL, uuid5

from ...readback import envelopes
from ...readback.primitives import ensure_writable
from ...readback.sections import delta
from . import architecture, glazing
from .geometry import ORIGIN, Geometry
from .properties import AIR, CLASSES, DISTRIBUTION, FLOW, assign_port, attributes


def _class(e):
    if e.box and e.box.kind == "split_indoor":
        return "IfcUnitaryEquipment"
    if e.box and e.box.kind == "light_fixture":
        return "IfcLightFixture"
    if e.ports and all(p.service == "electrical" for p in e.ports):
        if e.role == "fitting":
            return "IfcJunctionBox"
        if e.role == "terminal":
            return "IfcOutlet"
        if e.role == "equipment":
            return "IfcElectricDistributionBoard"
    if e.role == "fitting" and e.ports and all(p.service == "water_distribution" for p in e.ports):
        return "IfcPipeFitting"
    if e.ports and all(p.service in AIR for p in e.ports):
        if e.role == "terminal":
            return "IfcAirTerminal"
        if e.role == "fitting":
            return "IfcDuctFitting"
    return CLASSES[e.role]


def _units(m):
    length = m.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")
    area = m.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE")
    time = m.createIfcSIUnit(None, "TIMEUNIT", None, "SECOND")
    flow = m.createIfcDerivedUnit(
        [m.createIfcDerivedUnitElement(length, 3), m.createIfcDerivedUnitElement(time, -1)],
        "VOLUMETRICFLOWRATEUNIT",
        None,
    )
    return m.createIfcUnitAssignment([length, area, time, flow])


def guid(frame, *parts):
    from ifcopenshell.guid import compress

    name = json.dumps(["BSA IFC4", frame, *parts], ensure_ascii=False, separators=(",", ":"))
    return compress(uuid5(NAMESPACE_URL, name).hex)


class Writer:
    def __init__(self, frame, count=0, panes=0):
        import ifcopenshell

        self.m = ifcopenshell.file(schema="IFC4")
        self.frame = frame
        self.geom = Geometry(self.m)
        self.systems = defaultdict(list)
        self.ports = {}
        self.project = self.m.createIfcProject(
            self.gid("project"),
            None,
            "BSA exchange",
            None,
            None,
            None,
            None,
            [self.geom.context],
            _units(self.m),
        )
        attributes(
            self.m,
            self.project,
            dict(
                Frame=frame,
                Schema="bsa.model-readback/1",
                **({"ArchitecturalParts": count} if count else {}),
                **({"NetGlazingFaces": panes} if panes else {}),
            ),
            gid=self.gid,
        )
        self.building = self.m.create_entity(
            "IfcBuilding",
            GlobalId=self.gid("building"),
            Name="Model scope",
            ObjectPlacement=self.geom.placement(),
            CompositionType="ELEMENT",
        )
        self.aggregate(self.project, [self.building])

    def gid(self, *parts):
        return guid(self.frame, *parts)

    def aggregate(self, parent, objects):
        if objects:
            self.m.createIfcRelAggregates(
                self.gid("aggregate", parent.GlobalId), None, None, None, parent, objects
            )

    def element(self, e):
        base = (
            e.origin_m
            or (e.axis_m[0] if e.axis_m else None)
            or next((p.origin_m for p in e.ports if p.origin_m), None)
        )
        kwargs = {}
        if e.box:
            kwargs.update(Description="Coordination envelope only", ObjectType=e.box.reference)
            if e.box.kind == "split_indoor":
                kwargs.update(PredefinedType="SPLITSYSTEM")
        if e.role in ("duct", "flex_duct"):
            kwargs["PredefinedType"] = "FLEXIBLESEGMENT" if e.role == "flex_duct" else "RIGIDSEGMENT"
        cls = _class(e)
        if cls == "IfcCableSegment":
            kwargs["PredefinedType"] = "CABLESEGMENT"
        elif cls == "IfcJunctionBox":
            kwargs["PredefinedType"] = "POWER"
        elif cls == "IfcOutlet":
            kwargs["PredefinedType"] = "POWEROUTLET"
        item = self.m.create_entity(
            cls,
            GlobalId=self.gid("element", e.uid),
            Name=e.mark or e.uid,
            Tag=e.mark,
            ObjectPlacement=self.geom.placement(base, parent=self.building.ObjectPlacement) if base else None,
            Representation=self.geom.element(e, base),
            **kwargs,
        )
        attributes(
            self.m,
            item,
            dict(
                UID=e.uid,
                Role=e.role,
                OriginObserved=e.origin_m is not None,
                Length_m=e.length_m,
                OuterDiameter_m=e.outer_diameter_m,
                Flow_L_s=e.flow_l_s,
                Fitting=e.fitting,
                **envelopes.properties(e.box),
            ),
            gid=self.gid,
        )
        if e.ports:
            ports = [self.port(e, item, base, p) for p in e.ports]
            self.m.createIfcRelNests(self.gid("ports", e.uid), None, None, None, item, ports)
        return item

    def port(self, e, item, base, p):
        placement = None
        if p.origin_m:
            placement = self.geom.placement(
                delta(p.origin_m, base), parent=item.ObjectPlacement, normal=p.normal, width=p.width_axis
            )
        kind = (
            "DUCT"
            if p.service in AIR or e.role in ("duct", "flex_duct")
            else "PIPE"
            if e.role == "pipe"
            else None
        )
        system = "VENTILATION" if p.service in AIR else None
        if p.service in DISTRIBUTION:
            kind, system = DISTRIBUTION[p.service]
        native = self.m.create_entity(
            "IfcDistributionPort",
            GlobalId=self.gid("port", e.uid, p.id),
            Name=p.id,
            ObjectPlacement=placement,
            FlowDirection=FLOW.get(p.direction),
            PredefinedType=kind,
            SystemType=system,
        )
        assign_port(self.m, native, p, self.gid)
        self.ports[e.uid, p.id] = native
        if p.system:
            self.systems[p.system].append(native)
        return native

    def space(self, s):
        base = s.loops_m[0][0] if s.loops_m else ORIGIN
        item = self.m.create_entity(
            "IfcSpace",
            GlobalId=self.gid("space", s.uid),
            Name=s.number,
            LongName=s.name,
            CompositionType="ELEMENT",
            ObjectPlacement=self.geom.placement(base, parent=self.building.ObjectPlacement),
            Representation=self.geom.space(s, base),
        )
        attributes(
            self.m,
            item,
            dict(UID=s.uid, Area_m2=s.area_m2, Height_m=s.height_m if not s.loops_m else None),
            gid=self.gid,
        )
        return item

    def build(self, model, index):
        items = [self.element(e) for e in model.elements]
        items.extend(architecture.make(self, p) for p in model.architecture)
        if items:
            self.m.createIfcRelContainedInSpatialStructure(
                self.gid("containment"), None, None, None, items, self.building
            )
        spaces = {s.uid: self.space(s) for s in model.spaces}
        self.aggregate(self.building, list(spaces.values()))
        if model.glazing:
            glazing.make(self, model, spaces)
        for key, peer in index.pairs():
            a, b = self.ports[key], self.ports[peer]
            if a.FlowDirection == "SINK" or b.FlowDirection == "SOURCE":
                a, b = b, a
            self.m.createIfcRelConnectsPorts(self.gid("connects", key, peer), None, None, None, a, b, None)
        for name, ports in self.systems.items():
            system = self.m.create_entity(
                "IfcDistributionSystem", GlobalId=self.gid("system", name), Name=name
            )
            self.m.createIfcRelAssignsToGroup(
                self.gid("members", name), None, None, None, ports, None, system
            )


def projection(model):
    if version("ifcopenshell") != "0.8.5":
        raise ValueError("Pinned IfcOpenShell 0.8.5 required")
    index = ensure_writable(model)
    writer = Writer(model.frame, len(model.architecture), len(model.glazing))
    writer.build(model, index)
    return writer


def write(model, target, *, host):
    if target.exists():
        raise ValueError("Use a new IFC path")
    projection(model).m.write(str(target))
