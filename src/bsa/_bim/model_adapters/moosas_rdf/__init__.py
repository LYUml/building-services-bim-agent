"""Native Turtle model projection through a separately installed MOOSAS worker."""

import shutil
from pathlib import Path

from ... import moosas_runtime, work_area
from ...readback import Model, Space
from ...readback.footprints import polygon
from ...readback.model import number, point
from ...readback.room_projection import compare_spaces
from ...readback.room_shell import measure_shell
from ...source_refs import file_hash
from .. import isolated
from ..base import Observation
from . import glazing
from .staging import prepare

PROFILE = "bsa.moosas-rdf/1"
LIMIT = 1e-6


def _call(job, action):
    worker = Path(__file__).with_name("worker.py")
    return isolated.execute(
        job,
        "MOOSAS RDF",
        moosas_runtime.command(worker, action),
        extra=dict(MPLCONFIGDIR=str(job / "plots"), OMP_NUM_THREADS="1"),
    )


def build(job, model, *, openings=None):
    """Write a native model inside an empty, private exchange job."""
    prepare(job, model, openings=openings)
    _call(job, "write")
    return job / "model.ttl"


def write(model, target, *, host):
    if target.exists():
        raise ValueError("Use a new RDF path")
    with work_area.scratch() as job:
        with build(job, model).open("rb") as src, target.open("xb") as dest:
            shutil.copyfileobj(src, dest)


def _observations(rows, *, tagged):
    from shapely import from_wkt

    rooms = []
    native = {}
    for key, record in sorted(rows.items()):
        loops = [[point(p) for p in ring] for ring in record["faces"]]
        shell = measure_shell(loops)
        if shell.height is None:
            raise ValueError("Expected a uniform MOOSAS RDF ceiling height")
        boundary = from_wkt(record["boundary"], on_invalid="ignore")
        if boundary is None or boundary.geom_type != "Polygon" or boundary.is_empty or not boundary.is_valid:
            raise ValueError("Expected a valid MOOSAS room boundary")
        drift = shell.footprint.symmetric_difference(boundary).area
        gap = shell.footprint.boundary.hausdorff_distance(boundary.boundary)
        area = shell.footprint.area
        diff = number(record["reported_area_m2"], positive=True) - area
        error = number(record["reported_height_m"], positive=True) - shell.height
        if tagged and max(abs(diff), abs(error), drift, gap) > LIMIT:
            raise ValueError("MOOSAS room summary differs from the measured shell: " + key)
        space = Space(**record["identity"], loops_m=shell.loops(), height_m=shell.height, area_m2=area)
        native[space.uid] = dict(
            space_id=key,
            faces=len(loops),
            glazing=record["glazing"],
            skylights=record["skylights"],
            reported_area_m2=record["reported_area_m2"],
            area_delta_m2=diff,
            boundary_difference_m2=drift,
            boundary_gap_m=gap,
            reported_height_m=record["reported_height_m"],
            height_delta_m=error,
            measured_volume_m3=shell.volume,
            measured_area_m2=area,
        )
        rooms.append(space)
    return rooms, native


def read(source, *, frame, host):
    with work_area.scratch() as job:
        staged = job / "model.ttl"
        digest = file_hash(source)
        shutil.copyfile(source, staged)
        if file_hash(staged) != digest:
            raise ValueError("RDF source changed during staging")
        result = _call(job, "read")
        if file_hash(staged) != digest:
            raise ValueError("MOOSAS modified the staged input")
    tagged = result["profile"] is not None
    if tagged and (result["profile"] != PROFILE or result["frame"] != frame):
        raise ValueError("Unexpected MOOSAS RDF profile or coordinate frame")
    spaces, native = _observations(result["rooms"], tagged=tagged)
    panes = tuple(glazing.read(result["rooms"], spaces, native))
    return Observation(
        Model(frame=frame, elements=(), spaces=tuple(spaces), glazing=panes),
        dict(
            source_sha256=digest,
            runtime=moosas_runtime.identity(),
            profile=result["profile"],
            simulation_executed=False,
            design_accepted=False,
            quantity_conflicts=sum(
                max(
                    abs(i["area_delta_m2"]),
                    abs(i["height_delta_m"]),
                    i["boundary_difference_m2"],
                    i["boundary_gap_m"],
                )
                > LIMIT
                for i in native.values()
            ),
        ),
        native,
        (
            "Room shells and identified net glass. Adjacency, exposure, HVAC and thermal properties are unverified."
            if panes
            else "Room shells only. Adjacency, exposure, HVAC, loads, schedules and conditioning are unverified.",
            "Untagged windows and skylights are counted only. Retain the source RDF for material and operating data."
            if panes
            else "Windows and skylights are counted only. Preserve the original RDF for simulation settings and glazing.",
        ),
    )


def _measure(i, space, native):
    return polygon(space)[0], space.loops_m[0][0][2], space.height_m


def compare(source, reopened):
    if reopened.evidence.get("profile") != PROFILE:
        raise ValueError("Missing BSA room identities in MOOSAS RDF")
    return compare_spaces(
        source, reopened, measure=_measure, length_limit=LIMIT, area_limit=LIMIT, net_glazing=True
    )
