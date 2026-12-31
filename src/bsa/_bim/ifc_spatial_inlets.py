"""IFC terminal placements, declared inlet ports and inherited project identities."""

import json
import uuid

import numpy as np

from . import circular_geometry
from .ifc_spatial_terminals import checked_models
from .source_refs import file_hash as digest

METHODS = (__file__, circular_geometry.__file__)


def project_namespace(model):
    projects = model.by_type("IfcProject")
    if len(projects) != 1:
        raise ValueError("One inherited IFC project identity required")
    return uuid.uuid5(uuid.NAMESPACE_URL, projects[0].GlobalId)


def project_guid(namespace, role, name):
    import ifcopenshell.guid

    return ifcopenshell.guid.compress(uuid.uuid5(namespace, role + ":" + name).hex)


def stable(source, role, name):
    """Resolve one identity independently when there is no live authoring model."""
    import ifcopenshell

    before = digest(source)
    model = ifcopenshell.open(str(source))
    guid = project_guid(project_namespace(model), role, name)
    if digest(source) != before:
        raise ValueError("IFC source changed during identity lookup")
    return guid


def envelope_frames(source, terminals):
    import ifcopenshell
    from ifcopenshell.util import element, placement, unit

    model = ifcopenshell.open(str(source))
    scale = unit.calculate_unit_scale(model)
    frames = {}
    for name, terminal in terminals.items():
        obj = model.by_guid(terminal["guid"])
        props = element.get_psets(obj)["BSA_SpatialTerminal"]
        size = json.loads(props["BasisJSON"])["size_m"]["value"]
        matrix = placement.get_local_placement(obj.ObjectPlacement)
        matrix[:3, 3] *= scale
        frames[name] = size, matrix
    return frames


def write(source, target, rows, systems):
    import ifcopenshell
    import ifcopenshell.api as api

    model = ifcopenshell.open(str(source))
    namespace = project_namespace(model)
    groups = {key: project_guid(namespace, "system", key) for key in systems}
    inlets = {row["id"]: project_guid(namespace, "inlet", row["id"]) for row in rows}
    if (set(groups.values()) | set(inlets.values())) & {obj.GlobalId for obj in model.by_type("IfcRoot")}:
        raise ValueError("Inlet/system GUID collision")
    assigned = {
        key: model.create_entity(
            "IfcDistributionSystem", GlobalId=groups[key], Name=key, PredefinedType=basis["predefined_type"]
        )
        for key, basis in systems.items()
    }
    for row in rows:
        obj = model.by_guid(row["guid"])
        port = api.run("system.add_port", model, element=obj)
        port.GlobalId = inlets[row["id"]]
        port.Name = row["id"] + "_inlet"
        port.FlowDirection = "SINK"
        port.PredefinedType = "DUCT"
        port.SystemType = row["basis"]["system"]["predefined_type"]
        matrix = circular_geometry.frame(row["axis"])
        matrix[:3, 3] = row["point_m"]
        api.run("geometry.edit_object_placement", model, product=port, matrix=matrix, is_si=True)
        api.run("system.assign_system", model, products=[obj], system=assigned[row["basis"]["system"]["id"]])
        pset = api.run("pset.add_pset", model, product=port, name="BSA_InletBasis")
        properties = dict(Diameter_m=row["diameter_m"], BasisJSON=json.dumps(row["basis"], sort_keys=True))
        api.run("pset.edit_pset", model, pset=pset, properties=properties)
    target.parent.mkdir(parents=True)
    model.write(str(target))


def inspect(source, target, rows, systems):
    from ifcopenshell.util import element, placement, system, unit

    with checked_models(
        source, target, "Original IFC entity changed during inlet authoring", "Port IFC schema/EXPRESS validation failed"
    ) as (original, model):
        scale = unit.calculate_unit_scale(model)
        if (
            len(model.by_type("IfcDistributionPort")) != len(original.by_type("IfcDistributionPort")) + len(rows)
            or len(model.by_type("IfcDistributionSystem")) != len(original.by_type("IfcDistributionSystem")) + len(systems)
            or len(model.by_type("IfcRelConnectsPorts")) != len(original.by_type("IfcRelConnectsPorts"))
        ):
            raise ValueError("Unexpected added ports,systems or links")
        namespace = project_namespace(original)
        records = []
        for row in rows:
            obj = model.by_guid(row["guid"])
            ports = system.get_ports(obj)
            if len(ports) != 1:
                raise ValueError("Exactly one declared terminal inlet required")
            port = ports[0]
            matrix = placement.get_local_placement(port.ObjectPlacement)
            point = matrix[:3, 3] * scale
            group_basis = row["basis"]["system"]
            if (
                port.GlobalId != project_guid(namespace, "inlet", row["id"]) or port.Name != row["id"] + "_inlet"
                or port.FlowDirection != "SINK" or port.PredefinedType != "DUCT"
                or port.SystemType != group_basis["predefined_type"] or port.ConnectedFrom or port.ConnectedTo
            ):
                raise ValueError("Inlet identity/direction/type or unintended connection differs")
            if not np.allclose(point, row["point_m"], atol=1e-8, rtol=0) or not np.allclose(matrix[:3, 2], row["axis"], atol=1e-8, rtol=0):
                raise ValueError("Saved inlet position/outward axis differs")
            props = element.get_psets(port)["BSA_InletBasis"]
            if props.get("Diameter_m") != row["diameter_m"] or props.get("BasisJSON") != json.dumps(row["basis"], sort_keys=True):
                raise ValueError("Saved inlet source/diameter differs")
            expected = project_guid(namespace, "system", group_basis["id"])
            if {s.GlobalId for s in system.get_element_systems(obj)} != {expected}:
                raise ValueError("Saved terminal system differs")
            group = model.by_guid(expected)
            if group.Name != group_basis["id"] or group.PredefinedType != group_basis["predefined_type"]:
                raise ValueError("Saved system identity/type differs")
            records.append(dict(
                terminal=row["id"], terminal_guid=obj.GlobalId, port_guid=port.GlobalId,
                point_m=point.tolist(), outward_axis=matrix[:3, 2].tolist(),
                diameter_m=row["diameter_m"], system_guid=expected,
            ))
        return records
