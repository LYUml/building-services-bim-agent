"""IFC4 service system membership and independent checks of engineering quantities."""

from collections import defaultdict
from math import isclose

from bsa.model_adapters.ifc.properties import attributes, properties
from bsa.model_adapters.ifc.writer import projection

PSET = "BSA_DesignSection"
TYPE = {"electrical": "ELECTRICAL", "water_distribution": "WATERSUPPLY", "supply_air": "VENTILATION"}


def _systems(model):
    members, services = defaultdict(list), {}
    for e in model.elements:
        if not e.ports:
            continue
        values = {(p.system, TYPE[p.service]) for p in e.ports}
        if len(values) != 1:
            raise ValueError("Combined issue requires single-service branch components")
        (system, service), = values
        if services.setdefault(system, service) != service:
            raise ValueError("Duplicate system name across services")
        members[system].append(e.uid)
    return services, members


def write(model, schedule, native):
    if native.exists():
        raise ValueError("Use an unoccupied model path")
    writer = projection(model)
    f = writer.m
    services, members = _systems(model)
    items = {uid: f.by_guid(writer.gid("element", uid)) for uid in (e.uid for e in model.elements)}
    for uid, row in schedule.items():
        attributes(f, items[uid], row, gid=writer.gid, name=PSET)
    for sys in f.by_type("IfcDistributionSystem"):
        sys.PredefinedType = services[sys.Name]
        rel, = sys.IsGroupedBy
        rel.RelatedObjects = list(rel.RelatedObjects) + [items[k] for k in members[sys.Name]]
    f.write(str(native))


def audit(native, observed, schedule):
    import ifcopenshell

    f = ifcopenshell.open(str(native))
    services, members = _systems(observed.model)
    systems = f.by_type("IfcDistributionSystem")
    if len(systems) != len(services) or {s.Name for s in systems} != set(services):
        raise ValueError("IFC system identity changed")
    for sys in systems:
        expected = set()
        for uid in members[sys.Name]:
            owner = observed.native[uid]
            expected.add(owner["global_id"])
            expected.update(owner["ports"].values())
        groups = sys.IsGroupedBy
        if (sys.PredefinedType != services[sys.Name] or len(groups) != 1
                or len(groups[0].RelatedObjects) != len(expected)
                or {i.GlobalId for i in groups[0].RelatedObjects} != expected):
            raise ValueError("IFC service membership changed at " + sys.Name)
    for element in observed.model.elements:
        uid = element.uid
        item = f.by_guid(observed.native[uid]["global_id"])
        values = properties(item, PSET)
        reference = schedule.get(uid, {})
        if values.keys() != reference.keys():
            raise ValueError("Missing or extra design section on " + uid)
        for key, expected in reference.items():
            prop = values[key]
            v = prop.NominalValue.wrappedValue
            matches = v == expected if isinstance(expected, str) else (
                type(v) in (float, int) and isclose(v, expected, abs_tol=1e-8, rel_tol=1e-10)
            )
            if not matches or prop.Unit is not None:
                raise ValueError("IFC scheduled quantity changed at " + uid + "/" + key)
        if element.ports and element.ports[0].service == "electrical":
            role = {"equipment": "IfcElectricDistributionBoard", "terminal": "IfcOutlet",
                    "cable": "IfcCableSegment", "fitting": "IfcJunctionBox"}[element.role]
            if item.is_a() != role:
                raise ValueError("Wrong electrical entity at " + uid)
    return dict(systems=services, sections=len(schedule), owner_assignments=sum(map(len, members.values())))
