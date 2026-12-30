"""Read IFC2X3 and IFC4 without using names or proximity to fabricate connections."""

from ...ifc_port_inventory import inspect_model
from ...readback import SCHEMA, Element, Model, Space, envelopes
from ..base import Observation
from . import architecture, glazing, shapes
from .ports import Ports
from .properties import CLASSES, properties


def _role(item):
    if item.is_a("IfcDuctSegment"):
        return "flex_duct" if item.PredefinedType == "FLEXIBLESEGMENT" else "duct"
    for kind, name in (
        ("IfcPipeSegment", "pipe"),
        ("IfcCableSegment", "cable"),
        ("IfcLightFixture", "equipment"),
        ("IfcAirTerminal", "terminal"),
        ("IfcFlowFitting", "fitting"),
        ("IfcFlowController", "accessory"),
        ("IfcFlowMovingDevice", "equipment"),
        ("IfcEnergyConversionDevice", "equipment"),
    ):
        if item.is_a(kind):
            return name
    return "other"


def _element(item, uid, props, ports, native, scale, strict):
    matrix = shapes.placement(item, scale)
    role = props.get("Role", _role(item))
    if strict:
        if (
            role not in CLASSES
            or not item.is_a(CLASSES[role])
            or type(props.get("OriginObserved")) is not bool
        ):
            raise ValueError("Missing or incompatible IFC product role or placement flag")
        if role in ("duct", "flex_duct") and role != _role(item):
            raise ValueError("Duct type conflicts with recorded role")
        if role == "cable" and item.PredefinedType != "CABLESEGMENT":
            raise ValueError("Cable type conflicts with recorded role")

    def rotate(axis):
        from ...readback.sections import unit

        if matrix is None:
            raise ValueError("Missing IFC placement for coordination envelope")
        return unit(tuple(float(v) for v in matrix[:3, :3] @ axis))

    box = envelopes.extract(props, rotate=rotate) if strict else None
    if box:
        if box.kind == "light_fixture" and not item.is_a("IfcLightFixture"):
            raise ValueError("Expected a lighting fixture for the reserved luminaire")
        if item.ObjectType != box.reference or (
            box.kind == "split_indoor"
            and (not item.is_a("IfcUnitaryEquipment") or item.PredefinedType != "SPLITSYSTEM")
        ):
            raise ValueError("Inconsistent IFC coordination envelope type or reference")
    element = Element(
        box=box,
        uid=uid,
        role=role,
        mark=item.Tag or None,
        ports=ports.read(item, uid, native),
        origin_m=shapes.world(matrix, scale) if props.get("OriginObserved", True) else None,
        axis_m=shapes.axis(item, matrix, scale, strict=strict),
        length_m=props.get("Length_m"),
        outer_diameter_m=props.get("OuterDiameter_m"),
        fitting=props.get("Fitting"),
        flow_l_s=props.get("Flow_L_s"),
    )
    if strict:
        native["swept_envelope"] = shapes.check_sweep(item, element, matrix, scale)
    return element


def read(source, *, frame, host):
    from ifcopenshell.util.unit import calculate_unit_scale, get_project_unit

    model, report = inspect_model(source, positions=True)
    project = model.by_type("IfcProject")[0]
    metadata = properties(project)
    strict = bool(metadata)
    if strict and (metadata.get("Schema") != SCHEMA or metadata.get("Frame") != frame):
        raise ValueError("Selected frame or schema differs from the IFC exchange")
    scale = calculate_unit_scale(model) if get_project_unit(model, "LENGTHUNIT") else None
    objects = model.by_type("IfcDistributionElement") + model.by_type("IfcSpace")
    ids = [item.GlobalId for item in objects] + [p["guid"] for p in report["ports"]]
    if len(set(ids)) != len(ids) or not all(ids):
        raise ValueError("Duplicate or empty IFC product GlobalId")
    info = {item.GlobalId: properties(item) for item in objects}
    owners = {guid: props["UID"] if strict else guid for guid, props in info.items()}
    ports = Ports(model, report, owners, scale, strict)
    elements, spaces = [], []
    native = {}
    for item in objects:
        guid = item.GlobalId
        uid = owners[guid]
        props = info[guid]
        native[uid] = dict(global_id=guid, kind=item.is_a())
        if item.is_a("IfcSpace"):
            matrix = shapes.placement(item, scale)
            loops, height = shapes.room(item, matrix, scale, strict=strict, native=native[uid])
            spaces.append(
                Space(
                    uid=uid,
                    number=item.Name or None,
                    name=item.LongName or None,
                    loops_m=loops,
                    height_m=height if height is not None else props.get("Height_m"),
                    area_m2=props.get("Area_m2"),
                )
            )
        else:
            elements.append(_element(item, uid, props, ports, native[uid], scale, strict))
    parts = architecture.read(model, metadata, scale, native) if strict else ()
    panes = glazing.read(model, metadata, scale, native, spaces)
    evidence = {key: report[key] for key in ("source_sha256", "schema", "counts", "preprocessor")}
    evidence.update(
        length_scale_m=scale,
        paired_reverse_links=ports.reverse_links,
        exchange_profile=strict,
        spaces_without_supported_profile=sum(not s.loops_m for s in spaces),
        swept_envelopes_checked=sum(row.get("swept_envelope", False) for row in native.values()),
    )
    limitations = [
        "IFC projection covers distribution elements, explicit ports and supported vertical space extrusions in project coordinates.",
        "Straight round or rectangular runs with proved end frames can carry swept envelopes. Equipment, fittings and flexible runs have no inferred body. No wall thickness, family detail or drawing views are transferred.",
    ]
    if panes:
        evidence["measured_glazing_faces"] = len(panes)
        limitations.append(
            "Net glass is measured from 3D survey annotations. IfcWindow products, frames and operability are outside this projection."
        )
    if parts:
        limitations.append(
            "Tagged architectural envelopes are coordination references. Opening and stair volumes are virtual. No host family or voiding relations inferred."
        )
    if not strict:
        limitations.append(
            "External IFC. Unknown service, section orientation, duties and unsupported bodies stay unverified."
        )
    if scale is None:
        limitations.append("Missing length unit. Placed geometry is unavailable.")
    return Observation(
        Model(frame=frame, elements=tuple(elements), spaces=tuple(spaces), architecture=parts, glazing=panes),
        evidence,
        native,
        tuple(limitations),
    )
