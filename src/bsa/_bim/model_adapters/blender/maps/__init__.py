"""Transfer analysis surfaces through isolated Blender background sessions."""

import shutil
from dataclasses import replace
from math import dist
from struct import Struct

from .... import work_area
from ....readback import (
    from_document,
    result_fields,
    result_grid,
    result_mesh,
    to_document,
)
from ....readback.codec import dump_json
from ....readback.comparison import compare
from ....readback.glazing import locate
from ....source_refs import file_hash
from ... import result_layout
from ...base import Host
from .. import PRECISION, _launch

_VERTEX = Struct("<3f")


def _payload(model, grid):
    return dict(
        field=result_fields.describe(grid["field"]),
        cells=[
            dict(
                values=result_fields.reading(row, grid["field"]),
                facets=result_mesh.facets(row),
                rgb=row["rgb"],
            )
            for row in grid["cells"]
        ],
        plan=result_layout.plan(model, grid["field"]),
    )


def write(model, grid, target, *, host=None):
    if target.exists():
        raise ValueError("Use a new Blender workplane path")
    result_grid.inspect(model, grid)
    with work_area.scratch() as job:
        dump_json(job / "input.json", to_document(replace(model, glazing=())))
        dump_json(job / "grid.json", _payload(model, grid))
        _launch(host or Host(), job, "write-map", panes=locate(model))
        with (job / "model.blend").open("rb") as source, target.open("xb") as stream:
            shutil.copyfileobj(source, stream)


def _vertices(grid):
    """Expected binary32 host coordinates. Reject rounding that collapses distinct vertices."""
    table = {}
    sensors = {}
    for row in grid["cells"]:
        corners = set()
        for ring in row["loops_m"]:
            for p in ring:
                key = _VERTEX.unpack(_VERTEX.pack(*p))
                if key in table and table[key] != p:
                    raise ValueError("Blender cannot preserve distinct workplane vertices in this frame")
                table[key] = p
                corners.add(key)
        sensors[row["sensor"]] = corners
    return table, sensors


def _measured(grid, mapped):
    table, sensors = _vertices(grid)
    resolution = max(dist(k, p) for k, p in table.items())
    if resolution > PRECISION["loops_m"]:
        raise ValueError("Use a local frame within Blender's supported precision")
    count = 0
    for row in mapped["cells"]:
        triangles = row.pop("faces")
        if {tuple(p) for face in triangles for p in face} != sensors.get(row["sensor"]):
            raise ValueError("Moved or unexpected Blender workplane vertex")
        row["loops_m"] = result_mesh.measured(triangles)
        count += len(triangles)
    return dict(field=mapped["field"], cells=mapped["cells"]), count, resolution


def reopen(model, grid, source, *, host=None):
    before = file_hash(source)
    with work_area.scratch() as job:
        path = job / "model.blend"
        shutil.copyfile(source, path)
        if file_hash(path) != before:
            raise ValueError("Blender staging differs from the original")
        result = _launch(host or Host(), job, "read-map", frame=model.frame)
        if file_hash(source) != before or file_hash(path) != before:
            raise ValueError("Blender result changed while inspecting it")
    observed = from_document(result["model"])
    check = compare(model, observed, precision=PRECISION)
    if check["status"] != "preserved":
        raise ValueError("Blender result differs from its room and net glass")
    mapped = result["map"]
    saved, count, resolution = _measured(grid, mapped)
    geometry = result_grid.compare(observed, grid, saved, resolution=resolution)
    plan = mapped["plan"]
    result_layout.check(result_layout.plan(model, grid["field"]), plan, eps=PRECISION["loops_m"])
    return dict(
        grid=saved,
        ids=mapped["ids"],
        evidence=dict(
            model_sha256=before,
            host=result["evidence"],
            room=check,
            geometry=geometry,
            projected_glazing=len(plan["panes"]),
            labels=len(plan["labels"]),
            camera=plan["camera"],
            legend_patches=len(grid["field"]["legend"]),
            tessellated_triangles=count,
            binary32_error_m=resolution,
        ),
    )
