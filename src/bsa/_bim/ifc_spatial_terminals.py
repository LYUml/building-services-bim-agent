"""IFC terminal envelopes, original-entity checks and native preview geometry."""

from contextlib import contextmanager
import json
import uuid

import numpy as np

from . import box_geometry
from .source_refs import file_hash as digest

METHODS = (__file__, box_geometry.__file__)


@contextmanager
def checked_models(source, target, changed_error, schema_error):
    """Reopen both files independently and confirm the bytes stayed put through replay."""
    import ifcopenshell.validate

    before = digest(source), digest(target)
    original = ifcopenshell.open(str(source))
    model = ifcopenshell.open(str(target))
    for entity in original:
        if model.by_id(entity.id()).to_string() != entity.to_string():
            raise ValueError(changed_error)
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(model, logger, express_rules=True)
    if logger.statements:
        raise ValueError(schema_error)
    yield original, model
    if before != (digest(source), digest(target)):
        raise ValueError("IFC source or output changed during native replay")


def _properties(row):
    return dict(
        InputID=row["id"],
        MaximumFlow_L_s=row["maximum_flow_L_s"],
        MinimumFlow_L_s=row["minimum_flow_L_s"],
        GeometryScope="source-classified bounding envelope only",
        BasisJSON=json.dumps(row["basis"], sort_keys=True),
        ProductJSON=json.dumps(row["product"], sort_keys=True),
    )


def write(source, target, rows):
    import ifcopenshell
    import ifcopenshell.api as api

    namespace = uuid.uuid5(uuid.NAMESPACE_URL, digest(source))
    model = ifcopenshell.open(str(source))
    body = next(c for c in model.by_type("IfcGeometricRepresentationSubContext") if c.ContextIdentifier == "Body")
    for row in rows:
        guid = ifcopenshell.guid.compress(uuid.uuid5(namespace, "terminal:" + row["id"]).hex)
        if any(o.GlobalId == guid for o in model.by_type("IfcRoot")):
            raise ValueError("Terminal GUID collision")
        obj = model.create_entity(
            "IfcAirTerminal", GlobalId=guid, Name=row["id"], Tag="BSA_SPATIAL:" + row["id"],
            PredefinedType="NOTDEFINED",
        )
        w, d, h = row["size_m"]
        vertices = [(0, 0, 0), (w, 0, 0), (w, d, 0), (0, d, 0), (0, 0, h), (w, 0, h), (w, d, h), (0, d, h)]
        faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        rep = api.run("geometry.add_mesh_representation", model, context=body, vertices=[vertices], faces=[faces])
        api.run("geometry.assign_representation", model, product=obj, representation=rep)
        matrix = np.eye(4)
        matrix[:3, 3] = row["origin_m"]
        api.run("geometry.edit_object_placement", model, product=obj, matrix=matrix, is_si=True)
        model.create_entity(
            "IfcRelContainedInSpatialStructure",
            GlobalId=ifcopenshell.guid.compress(uuid.uuid5(namespace, "containment:" + row["id"]).hex),
            RelatedElements=[obj], RelatingStructure=model.by_guid(row["space_guid"]),
        )
        pset = api.run("pset.add_pset", model, product=obj, name="BSA_SpatialTerminal")
        api.run("pset.edit_pset", model, pset=pset, properties=_properties(row))
    target.parent.mkdir(parents=True)
    model.write(str(target))


def inspect(source, target, rows):
    import ifcopenshell.geom
    from ifcopenshell.util import element

    with checked_models(source, target, "Original IFC entity changed", "Saved IFC schema/EXPRESS validation failed") as (_, model):
        namespace = uuid.uuid5(uuid.NAMESPACE_URL, digest(source))
        settings = ifcopenshell.geom.settings()
        settings.set(settings.USE_WORLD_COORDS, True)
        terminals = [o for o in model.by_type("IfcAirTerminal") if (o.Tag or "").startswith("BSA_SPATIAL:")]
        records = []
        for row in rows:
            matches = [o for o in terminals if o.Tag == "BSA_SPATIAL:" + row["id"]]
            if len(matches) != 1:
                raise ValueError("Exact saved terminal identity required")
            obj = matches[0]
            expected_guid = ifcopenshell.guid.compress(uuid.uuid5(namespace, "terminal:" + row["id"]).hex)
            if obj.GlobalId != expected_guid or obj.PredefinedType != "NOTDEFINED" or obj.HasPorts:
                raise ValueError("Terminal stable identity/type or unsupported ports differ")
            shape = ifcopenshell.geom.create_shape(settings, obj)
            vertices = np.array(shape.geometry.verts).reshape(-1, 3)
            faces = np.array(shape.geometry.faces).reshape(-1, 3)
            lo, size, volume = box_geometry.box_mesh(vertices, faces)
            if not np.allclose(lo, row["origin_m"], atol=1e-7, rtol=0) or not np.allclose(size, row["size_m"], atol=1e-7, rtol=0):
                raise ValueError("Saved terminal geometry differs")
            container = element.get_container(obj)
            if container is None or container.GlobalId != row["space_guid"]:
                raise ValueError("Saved terminal space differs")
            props = element.get_psets(obj)["BSA_SpatialTerminal"]
            if any(props.get(k) != v for k, v in _properties(row).items()):
                raise ValueError("Saved terminal source/flow properties differ")
            records.append(dict(id=row["id"], guid=obj.GlobalId, space_guid=container.GlobalId, volume_m3=volume))
        if len(terminals) != len(rows):
            raise ValueError("Extra saved terminal envelopes")
        return records


def represented_context(target, foreground):
    import ifcopenshell

    model = ifcopenshell.open(str(target))
    return [
        o.GlobalId for o in [*model.by_type("IfcSpace"), *model.by_type("IfcElement")]
        if o.GlobalId not in foreground and o.Representation
    ]


def verify_preview_geometry(target, foreground, context, preview):
    from . import ifc_preview

    selected = foreground + context
    requested, background = set(selected), set(context)
    vertices, triangles, ports, context_ports, omitted = 0, 0, [], [], None
    lower, upper = [], []
    for guid, v, f, p, missing in ifc_preview.meshes(target, selected):
        vertices += len(v)
        triangles += len(f)
        lower.append(v.min(axis=0))
        upper.append(v.max(axis=0))
        if missing is not None:
            omitted = [g for g in missing if g not in requested]
        if guid in background:
            context_ports += p
        else:
            ports += p
    lo, hi = np.min(lower, axis=0), np.max(upper, axis=0)
    if preview["vertices"] != vertices or preview["triangles"] != triangles or preview["world_bounds_m"] != [lo.tolist(), hi.tolist()]:
        raise ValueError("Preview mesh inventory differs from saved native geometry")
    if (
        preview["ports"] != ports or preview["context_ports_not_drawn"] != context_ports
        or preview["omitted_element_guids"] != omitted or preview["display_origin_m"] != ((lo + hi) / 2).tolist()
    ):
        raise ValueError("Preview port/context/origin replay differs")
