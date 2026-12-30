"""Explicit IFC property units and application identity. No hidden serialized model."""

from ...readback.model import number

CLASSES = {
    "duct": "IfcDuctSegment",
    "flex_duct": "IfcDuctSegment",
    "pipe": "IfcPipeSegment",
    "cable": "IfcCableSegment",
    "fitting": "IfcFlowFitting",
    "accessory": "IfcFlowController",
    "terminal": "IfcFlowTerminal",
    "equipment": "IfcDistributionFlowElement",
    "other": "IfcDistributionElement",
}


PSET = "BSA_ModelExchange"
FLOW = {"in": "SINK", "out": "SOURCE", "both": "SOURCEANDSINK"}
DIRECTION = {v: k for k, v in FLOW.items()}
AIR = ("supply_air", "return_air", "exhaust_air")
DISTRIBUTION = {"electrical": ("CABLE", "ELECTRICAL"), "water_distribution": ("PIPE", "WATERSUPPLY")}


def attributes(model, owner, props, *, gid, name=PSET):
    items = []
    for key, value in props.items():
        if value is None:
            continue
        if isinstance(value, tuple):
            kind, value = value
        else:
            kind = {str: "IfcText", float: "IfcReal", int: "IfcInteger", bool: "IfcBoolean"}[type(value)]
        nominal = model.create_entity(kind, value)
        items.append(model.createIfcPropertySingleValue(key, None, nominal, None))
    if items:
        pset = model.createIfcPropertySet(gid("properties", owner.GlobalId, name), None, name, None, items)
        model.createIfcRelDefinesByProperties(
            gid("defines", owner.GlobalId, name), None, None, None, [owner], pset
        )


def assign_port(model, entity, p, gid):
    attributes(
        model,
        entity,
        dict(
            PortID=p.id,
            Service=p.service,
            System=p.system,
            Section=p.shape,
            Diameter_m=p.size_m[0] if p.size_m and p.shape == "round" else None,
            Width_m=p.size_m[0] if len(p.size_m) == 2 else None,
            Height_m=p.size_m[1] if len(p.size_m) == 2 else None,
            Flow_L_s=p.flow_l_s,
            Assigned_L_s=p.assigned_l_s,
            NormalObserved=p.normal is not None,
            WidthObserved=p.width_axis is not None,
            ConnectionObserved=p.connected is not None,
        ),
        gid=gid,
    )
    standard = {}
    if p.flow_l_s is not None:
        standard["VolumetricFlowRate"] = ("IfcVolumetricFlowRateMeasure", p.flow_l_s / 1000)
    if entity.PredefinedType == "DUCT":
        if len(p.size_m) == 2:
            for name, size in zip(("NominalWidth", "NominalHeight"), p.size_m):
                standard[name] = ("IfcPositiveLengthMeasure", float(size))
        attributes(model, entity, standard, gid=gid, name="Pset_DistributionPortTypeDuct")
    elif entity.PredefinedType == "PIPE":
        if p.shape == "round" and p.size_m:
            standard["NominalDiameter"] = ("IfcPositiveLengthMeasure", float(p.size_m[0]))
        attributes(model, entity, standard, gid=gid, name="Pset_DistributionPortTypePipe")


def properties(owner, name=PSET):
    """Read a single occurrence set without overriding duplicate or inherited fields."""
    candidates = [
        rel.RelatingPropertyDefinition
        for rel in owner.IsDefinedBy
        if rel.is_a("IfcRelDefinesByProperties")
        and rel.RelatingPropertyDefinition.is_a("IfcPropertySet")
        and rel.RelatingPropertyDefinition.Name == name
    ]
    if len(candidates) > 1:
        raise ValueError(f"Duplicate {name} for {owner.GlobalId}")
    result = {}
    for prop in candidates[0].HasProperties if candidates else ():
        if prop.Name in result:
            raise ValueError(f"Duplicate IFC property {prop.Name}")
        if prop.is_a("IfcPropertySingleValue") and prop.NominalValue is not None:
            if name == PSET and prop.Unit is not None:
                raise ValueError("BSA exchange fields have fixed explicit units")
            result[prop.Name] = prop.NominalValue.wrappedValue if name == PSET else prop
    return result


def _flow_unit(unit):
    if not unit or not unit.is_a("IfcDerivedUnit") or unit.UnitType != "VOLUMETRICFLOWRATEUNIT":
        return None
    # Only claim a conversion proved by a metre/time decomposition.
    from ifcopenshell.util.unit import get_prefix_multiplier

    powers = {}
    scale = 1.0
    for item in unit.Elements:
        base = item.Unit
        if not base.is_a("IfcSIUnit") or base.Name in powers:
            return None
        powers[base.Name] = item.Exponent
        scale *= get_prefix_multiplier(base.Prefix) ** item.Exponent
    return scale * 1000 if powers == {"METRE": 3, "SECOND": -1} else None


def _standard(model, port, scale):
    from ifcopenshell.util.unit import get_prefix_multiplier, get_property_unit

    result = {}
    for kind in ("Duct", "Pipe"):
        items = properties(port, "Pset_DistributionPortType" + kind)
        for key, out in (
            ("NominalWidth", "Width_m"),
            ("NominalHeight", "Height_m"),
            ("NominalDiameter", "Diameter_m"),
            ("VolumetricFlowRate", "Flow_L_s"),
        ):
            prop = items.get(key)
            if prop is None:
                continue
            if key == "VolumetricFlowRate":
                if not prop.NominalValue.is_a("IfcVolumetricFlowRateMeasure"):
                    continue
                factor = _flow_unit(get_property_unit(prop, model))
            elif prop.NominalValue.is_a() not in ("IfcPositiveLengthMeasure", "IfcLengthMeasure"):
                continue
            elif prop.Unit is None:
                factor = scale
            elif prop.Unit.is_a("IfcSIUnit") and prop.Unit.Name == "METRE":
                factor = get_prefix_multiplier(prop.Unit.Prefix)
            else:
                continue
            if factor is not None:
                value = number(prop.NominalValue.wrappedValue) * factor
                if out in result and abs(result[out] - value) > 1e-8:
                    raise ValueError("Conflicting standard port fields")
                result[out] = value
    return result


def port_properties(model, port, scale):
    data = properties(port)
    for key, value in _standard(model, port, scale).items():
        if key in data and abs(number(data[key]) - value) > 1e-8:
            raise ValueError("IFC property conflicts with BSA field " + key)
        data.setdefault(key, value)
    for key in ("NormalObserved", "WidthObserved", "ConnectionObserved"):
        if key in data and type(data[key]) is not bool:
            raise ValueError("Invalid IFC observation flag")
    return data
