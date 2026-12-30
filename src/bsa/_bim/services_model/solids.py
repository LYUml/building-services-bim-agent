"""IFC4 schema rules and measured extents of every saved service volume."""

import numpy as np


def _local(vertices, frame):
    rotation = np.array([frame[k + "_axis"] for k in "xyz"])
    if not np.allclose(rotation @ rotation.T, np.eye(3), atol=1e-9, rtol=0):
        raise ValueError("Orthogonal placement required")
    return (vertices - frame["origin_m"]) @ rotation.T


def _expected(e, layout, frame):
    if e.box:
        half = np.array(e.box.size_m) / 2
        centre = _local(np.asarray(e.origin_m), frame)
        return centre - half, centre + half
    ends = _local(np.asarray(e.axis_m), frame)
    span = np.abs(ends[1] - ends[0])
    along = span > 1e-7
    if along.sum() != 1 or along[2]:
        raise ValueError("Expected horizontal orthogonal runs")
    pad = np.where(along, 0, layout[e.uid]["ReservedDiameter_m"] / 2)
    return ends.min(axis=0) - pad, ends.max(axis=0) + pad


def read(native, observed, schedule, frame):
    """Reconstruct each routing reserve from saved geometry and contain the host mesh."""
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.validate

    f = ifcopenshell.open(str(native))
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f, log, express_rules=True)
    if log.statements:
        raise ValueError("IFC schema check failed " + str(log.statements[0]["message"])[:300])
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    measured = {}
    for e in observed.model.elements:
        obj = f.by_guid(observed.native[e.uid]["global_id"])
        shape = ifcopenshell.geom.create_shape(settings, obj)
        verts = np.asarray(shape.geometry.verts).reshape(-1, 3)
        points = _local(verts, frame)
        if not len(points) or not np.isfinite(points).all():
            raise ValueError("Invalid IFC geometry for " + e.uid)
        lo, hi = _expected(e, schedule, frame)
        actual_lo = points.min(axis=0)
        actual_hi = points.max(axis=0)
        if np.any(actual_lo < lo - 1e-7) or np.any(actual_hi > hi + 1e-7):
            raise ValueError("Saved IFC solid escaped routing reserve " + e.uid)
        measured[e.uid] = dict(lo=lo.tolist(), hi=hi.tolist(), vertices=len(verts),
                               body_min_m=actual_lo.tolist(), body_max_m=actual_hi.tolist())
    return dict(express_findings=0, containment_checks=len(measured), reservations=measured)
