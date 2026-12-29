"""Untrimmed net glass from four WCS corners of a single model-space 3DFACE."""

from ...readback import Glazing
from ...readback.glazing import locate
from .tags import attach

LAYER = "A-GLAZ"
COUNT = "BSA net glass faces"


def write(doc, layout, model, owners):
    if not model.glazing:
        return
    doc.layers.new(LAYER, dxfattribs=dict(color=151, lineweight=18))
    doc.header.custom_vars.append(COUNT, str(len(model.glazing)))
    for owner, group in locate(model).items():
        for uid, record in group.items():
            points = [tuple(1000 * x for x in p) for p in record["polygon_m"]]
            item = layout.add_3dface(points, dxfattribs=dict(layer=LAYER))
            attach(item, "glazing", frame=model.frame, uid=uid, room=owners[owner])


def measure(item, uid, owner, scale, spaces, native):
    if item.dxftype() != "3DFACE" or item.dxf.layer.upper() != LAYER:
        raise ValueError("Expected a net glass 3DFACE on A-GLAZ")
    points = [tuple(x * scale for x in p) for p in item.wcs_vertices()]
    pane = Glazing.measured(uid, points, spaces, space_uid=owner)
    native[uid] = dict(
        kind="glazing", handle=item.dxf.handle, space_uid=pane.space_uid, measured_net_m2=pane.area_m2
    )
    return pane


def external(layout, scale, spaces, native):
    return tuple(
        measure(item, "W-Dxf" + item.dxf.handle, None, scale, spaces, native)
        for item in layout
        if item.dxf.layer.upper() == LAYER
    )


def tagged(doc, rows, scale, spaces, native):
    declared = [v for k, v in doc.header.custom_vars if k == COUNT]
    if declared != ([str(len(rows))] if rows else []):
        raise ValueError("Missing or unexpected DXF glazing")
    owners = {native[s.uid]["rings"][0]: s.uid for s in spaces}
    if any(host not in owners for _, _, host in rows):
        raise ValueError("Unresolved DXF glazing host handle")
    return tuple(measure(item, uid, owners[host], scale, spaces, native) for item, uid, host in rows)
