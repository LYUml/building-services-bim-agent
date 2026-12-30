"""IFC4 result annotations, independent of the building and service projections."""

from importlib.metadata import version

from ....readback import result_grid
from ....readback.comparison import compare
from ....source_refs import file_hash
from .. import PRECISION, read
from ..writer import projection
from . import reader, writer


def write(model, grid, target, *, host=None):
    if target.exists():
        raise ValueError("Use a new IFC result path")
    result_grid.inspect(model, grid)
    output = projection(model)
    writer.populate(output, model.spaces[0], grid)
    with target.open("x", encoding="ascii", newline="\n") as stream:
        stream.write(output.m.to_string())


def reopen(model, grid, source, *, host=None):
    import ifcopenshell

    before = file_hash(source)
    observed = read(source, frame=model.frame, host=None)
    check = compare(model, observed.model, precision=PRECISION)
    if check["status"] != "preserved":
        raise ValueError("IFC result differs from its original room and glazing")
    native = ifcopenshell.open(str(source))
    if native.schema != "IFC4":
        raise ValueError("Expected IFC4 result annotations")
    try:
        saved, ids, triangles = reader.extract(native)
        geometry = result_grid.compare(observed.model, grid, saved)
    except (KeyError, AttributeError, RuntimeError, IndexError, TypeError) as exc:
        raise ValueError("Invalid IFC workplane record or geometry") from exc
    if file_hash(source) != before or observed.evidence["source_sha256"] != before:
        raise ValueError("IFC field changed during readback")
    return dict(
        grid=saved,
        ids=ids,
        evidence=dict(
            model_sha256=before,
            host=dict(ifcopenshell=version("ifcopenshell"), schema=native.schema),
            geometry=geometry,
            room=check,
            tessellated_triangles=triangles,
            surface_styles=len(native.by_type("IfcSurfaceStyle")),
            group_global_id=native.by_type("IfcGroup")[0].GlobalId,
        ),
    )
