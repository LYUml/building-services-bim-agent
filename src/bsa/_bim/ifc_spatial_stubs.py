"""Saved IFC inlet frames, hollow straight stubs, directed ports and flow inputs."""

import json
import math

import numpy as np

from . import circular_geometry as circular
from .ifc_spatial_inlets import project_guid, project_namespace
from .ifc_spatial_terminals import checked_models

METHODS = (__file__, circular.__file__)


def inlet_frames(source, records):
    import ifcopenshell
    from ifcopenshell.util import element, placement, unit

    model = ifcopenshell.open(str(source))
    if not math.isclose(unit.calculate_unit_scale(model), 1, rel_tol=0, abs_tol=1e-12):
        raise ValueError("Existing circular authoring requires a metre-unit source")
    frames = {}
    for name, record in records.items():
        port = model.by_guid(record["port_guid"])
        matrix = placement.get_local_placement(port.ObjectPlacement)
        normal = matrix[:3, 2]
        axis = int(np.argmax(abs(normal)))
        if (
            not np.allclose(abs(normal), np.eye(3)[axis], atol=1e-8, rtol=0)
            or port.FlowDirection != "SINK" or port.ConnectedTo or port.ConnectedFrom
        ):
            raise ValueError("Unconnected cardinal SINK inlet required")
        terminal = model.by_guid(record["terminal_guid"])
        flow = element.get_psets(terminal)["BSA_SpatialTerminal"]
        frames[name] = dict(
            start=matrix[:3, 3], normal=normal, axis=axis,
            terminal_guid=terminal.GlobalId, inlet_guid=port.GlobalId,
            system_guid=record["system_guid"], system_type=port.SystemType,
            space_guid=element.get_container(terminal).GlobalId,
            maximum_flow_L_s=flow["MaximumFlow_L_s"], minimum_flow_L_s=flow["MinimumFlow_L_s"],
        )
    return frames


def stub_row(name, frame, values, basis):
    start, normal, axis = frame["start"], frame["normal"], frame["axis"]
    length = values["length_m"]
    end = start + normal * length
    outer = values["internal_diameter_m"] + 2 * values["wall_thickness_m"]
    origin = start.copy() - outer / 2
    origin[axis] = min(start[axis], end[axis])
    size = [outer] * 3
    size[axis] = length
    near, far = [outer / 2] * 3, [outer / 2] * 3
    near[axis] = 0 if normal[axis] > 0 else length
    far[axis] = length - near[axis]
    device = dict(
        ifc_class="IfcDuctSegment", origin_m=origin.tolist(), size_m=size,
        properties=dict(InternalDiameter_m=values["internal_diameter_m"], OutsideDiameter_m=outer),
        ports=[
            dict(id="terminal", direction="SOURCE", offset_m=near),
            dict(id="upstream", direction="SINK", offset_m=far),
        ],
    )
    circular.specification(device)
    inherited = {k: v for k, v in frame.items() if k not in ("start", "normal", "axis")}
    return dict(id=name, **inherited, device=device, basis=basis)


def write(source, target, rows):
    import ifcopenshell
    import ifcopenshell.api as api

    model = ifcopenshell.open(str(source))
    body = next(c for c in model.by_type("IfcGeometricRepresentationSubContext") if c.ContextIdentifier == "Body")
    namespace = project_namespace(model)
    guids = {
        (row["id"], role): project_guid(namespace, role, row["id"])
        for row in rows for role in ("stub", "stub-terminal", "stub-upstream")
    }
    if set(guids.values()) & {obj.GlobalId for obj in model.by_type("IfcRoot")}:
        raise ValueError("Stub GUID collision")
    for row in rows:
        device = row["device"]
        obj = model.create_entity(
            "IfcDuctSegment", GlobalId=guids[row["id"], "stub"],
            Name=row["id"] + "_stub", PredefinedType="RIGIDSEGMENT",
        )
        circular.author(model, body, obj, device)
        model.create_entity(
            "IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(),
            RelatedElements=[obj], RelatingStructure=model.by_guid(row["space_guid"]),
        )
        model.create_entity(
            "IfcRelAssignsToGroup", GlobalId=ifcopenshell.guid.new(),
            RelatedObjects=[obj], RelatingGroup=model.by_guid(row["system_guid"]),
        )
        pset = api.run("pset.add_pset", model, product=obj, name="BSA_DesignInputs")
        properties = dict(
            device["properties"], StubBasisJSON=json.dumps(row["basis"], sort_keys=True),
            InputPortGUID=row["inlet_guid"], MaximumFlow_L_s=row["maximum_flow_L_s"],
            MinimumFlow_L_s=row["minimum_flow_L_s"],
        )
        api.run("pset.edit_pset", model, pset=pset, properties=properties)
        normals = circular.specification(device)["normals"]
        for declared in device["ports"]:
            port = api.run("system.add_port", model, element=obj)
            port.GlobalId = guids[row["id"], "stub-" + declared["id"]]
            port.Name = declared["id"]
            port.FlowDirection = declared["direction"]
            port.PredefinedType = "DUCT"
            port.SystemType = row["system_type"]
            matrix = circular.frame(normals[declared["id"]])
            matrix[:3, 3] = np.array(device["origin_m"]) + declared["offset_m"]
            api.run("geometry.edit_object_placement", model, product=port, matrix=matrix, is_si=True)
            if declared["id"] == "terminal":
                api.run("system.connect_port", model, port1=port, port2=model.by_guid(row["inlet_guid"]), direction="SOURCE")
    target.parent.mkdir(parents=True)
    model.write(str(target))


def _inspect_ports(model, obj, row, namespace):
    from ifcopenshell.util import placement, system

    ports = system.get_ports(obj)
    if len(ports) != 2:
        raise ValueError("Exactly two saved stub ports required")
    device = row["device"]
    normals = circular.specification(device)["normals"]
    links = set()
    for declared in device["ports"]:
        guid = project_guid(namespace, "stub-" + declared["id"], row["id"])
        port = model.by_guid(guid)
        if (
            port not in ports or port.FlowDirection != declared["direction"]
            or port.PredefinedType != "DUCT" or port.SystemType != row["system_type"]
        ):
            raise ValueError("Saved stub port identity/direction/type differs")
        matrix = placement.get_local_placement(port.ObjectPlacement)
        point = np.array(device["origin_m"]) + declared["offset_m"]
        normal = normals[declared["id"]]
        if not np.allclose(matrix[:3, 3], point, atol=1e-8, rtol=0) or not np.allclose(matrix[:3, 2], normal, atol=1e-8, rtol=0):
            raise ValueError("Saved stub port point/axis differs")
        if declared["id"] == "terminal":
            links.add((port.GlobalId, row["inlet_guid"]))
            inlet = model.by_guid(row["inlet_guid"])
            im = placement.get_local_placement(inlet.ObjectPlacement)
            if not np.allclose(im[:3, 3], matrix[:3, 3], atol=1e-8, rtol=0) or not np.allclose(im[:3, 2], -matrix[:3, 2], atol=1e-8, rtol=0):
                raise ValueError("Stub/inlet faces do not coincide and oppose")
        elif port.ConnectedTo or port.ConnectedFrom:
            raise ValueError("Upstream stub boundary must remain explicitly open")
    return links


def _links(model):
    return {(r.RelatingPort.GlobalId, r.RelatedPort.GlobalId) for r in model.by_type("IfcRelConnectsPorts")}


def inspect(source, target, rows):
    import ifcopenshell.geom
    from ifcopenshell.util import element, system

    with checked_models(
        source, target, "Original inlet/model entity changed", "Stub IFC schema/EXPRESS validation failed"
    ) as (original, model):
        if (
            len(model.by_type("IfcDuctSegment")) != len(original.by_type("IfcDuctSegment")) + len(rows)
            or len(model.by_type("IfcDistributionPort")) != len(original.by_type("IfcDistributionPort")) + 2 * len(rows)
        ):
            raise ValueError("Unexpected stub/port coverage")
        if (
            len(model.by_type("IfcElement")) != len(original.by_type("IfcElement")) + len(rows)
            or len(model.by_type("IfcDistributionSystem")) != len(original.by_type("IfcDistributionSystem"))
        ):
            raise ValueError("Unexpected added physical elements or systems")
        settings = ifcopenshell.geom.settings()
        settings.set(settings.USE_WORLD_COORDS, True)
        circular.configure(settings)
        namespace = project_namespace(original)
        records, expected_links = [], set()
        for row in rows:
            obj = model.by_guid(project_guid(namespace, "stub", row["id"]))
            shape = ifcopenshell.geom.create_shape(settings, obj)
            geometry = circular.verify(obj, row["device"], shape)
            vertices = np.array(shape.geometry.verts).reshape(-1, 3)
            origin = np.array(row["device"]["origin_m"])
            end = origin + row["device"]["size_m"]
            if (
                not np.allclose(vertices.min(axis=0), origin, atol=circular.BOUNDS_TOLERANCE_M, rtol=0)
                or not np.allclose(vertices.max(axis=0), end, atol=circular.BOUNDS_TOLERANCE_M, rtol=0)
            ):
                raise ValueError("Saved stub body bounds differ from inlet-derived stations")
            if (
                not obj.is_a("IfcDuctSegment") or obj.PredefinedType != "RIGIDSEGMENT"
                or element.get_container(obj).GlobalId != row["space_guid"]
                or {s.GlobalId for s in system.get_element_systems(obj)} != {row["system_guid"]}
            ):
                raise ValueError("Saved stub space/system differs")
            props = element.get_psets(obj)["BSA_DesignInputs"]
            if (
                props.get("StubBasisJSON") != json.dumps(row["basis"], sort_keys=True)
                or props.get("MaximumFlow_L_s") != row["maximum_flow_L_s"]
                or props.get("MinimumFlow_L_s") != row["minimum_flow_L_s"]
                or props.get("InputPortGUID") != row["inlet_guid"]
            ):
                raise ValueError("Saved stub source/flow properties differ")
            expected_links.update(_inspect_ports(model, obj, row, namespace))
            records.append(dict(
                terminal=row["id"], stub_guid=obj.GlobalId, inlet_guid=row["inlet_guid"],
                geometry=geometry, maximum_flow_L_s=row["maximum_flow_L_s"], minimum_flow_L_s=row["minimum_flow_L_s"],
            ))
        if (
            _links(model) != _links(original) | expected_links
            or len(model.by_type("IfcRelConnectsPorts")) != len(original.by_type("IfcRelConnectsPorts")) + len(rows)
        ):
            raise ValueError("Saved directed stub/inlet links differ")
        return records


def straight_sections(source, stubs):
    """Recover native dimensions and directed endpoints for the pressure calculation."""
    import ifcopenshell
    from ifcopenshell.util import element, placement, system, unit

    model = ifcopenshell.open(str(source))
    scale = unit.calculate_unit_scale(model)
    for record in stubs:
        obj = model.by_guid(record["stub_guid"])
        body = [r for r in obj.Representation.Representations if r.RepresentationIdentifier == "Body"]
        if len(body) != 1 or len(body[0].Items) != 1:
            raise ValueError("Exact saved straight-wall body required")
        solid = body[0].Items[0]
        profile = solid.SweptArea
        if not solid.is_a("IfcExtrudedAreaSolid") or not profile.is_a("IfcCircleHollowProfileDef"):
            raise ValueError("Saved circular hollow profile required")
        diameter = 2 * (profile.Radius - profile.WallThickness) * scale
        length = solid.Depth * scale
        ports = system.get_ports(obj)
        starts = [p for p in ports if p.FlowDirection == "SINK"]
        ends = [p for p in ports if p.FlowDirection == "SOURCE"]
        if len(starts) != 1 or len(ends) != 1:
            raise ValueError("Directed saved stub boundary ports required")
        start = placement.get_local_placement(starts[0].ObjectPlacement)[:3, 3] * scale
        end = placement.get_local_placement(ends[0].ObjectPlacement)[:3, 3] * scale
        if not math.isclose(math.dist(start, end), length, rel_tol=0, abs_tol=1e-8):
            raise ValueError("Saved profile length differs from native port separation")
        properties = element.get_psets(obj)["BSA_DesignInputs"]
        section = dict(
            stub_guid=obj.GlobalId, space_guid=element.get_container(obj).GlobalId,
            inlet_port_guid=starts[0].GlobalId, outlet_port_guid=ends[0].GlobalId,
            native_length_m=length, native_internal_diameter_m=diameter,
            inlet_point_m=start.tolist(), outlet_point_m=end.tolist(),
            inherited_stub_basis=json.loads(properties["StubBasisJSON"]),
        )
        flows = dict(maximum=properties["MaximumFlow_L_s"], minimum=properties["MinimumFlow_L_s"])
        yield record["terminal"], section, flows
