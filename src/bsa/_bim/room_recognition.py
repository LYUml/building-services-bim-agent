"""Recognize rooms from GEO surfaces with BSA's in-package MOOSAS geometry engine."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
from importlib.metadata import version
import json
import os
from pathlib import Path
import traceback

from . import moosas, workspace
from .source_refs import file_hash as digest


def spaces(model, *, interior_rings=False):
    rows = []
    for space in model.spaceList:
        footprint = space.force_2d()
        if footprint.geom_type != "Polygon" or (footprint.interiors and not interior_rings):
            raise ValueError("The spatial-polygons/1 exchange requires a single exterior ring")
        rows.append(dict(id=str(space.id), area_m2=float(space.area), height_m=float(space.height),
                         floor_elevation_m=float(space.floor.level + space.floor.offset),
                         is_open=bool(space.is_open()),
                         boundary_vertices=[list(p[:2]) for p in footprint.exterior.coords]))
        if interior_rings:
            rows[-1]["interior_rings"] = [[list(p[:2]) for p in ring.coords] for ring in footprint.interiors]
    return sorted(rows, key=lambda row: row["id"])


def run(source, out, *, interior_rings=False, single_enclosure=False, portable=False):
    source, out = Path(source).resolve(), Path(out).resolve()
    if not workspace.allowed(source) or not workspace.intake_output(out) or source.suffix.lower() != ".geo":
        raise ValueError("Select project GEO surfaces and a new project output")
    package = Path(moosas.__file__).parent
    manifest = json.loads((package / "upstream.json").read_text(encoding="utf-8"))
    methods = [package / part for part in (*manifest["files"], *manifest["adaptations"], "__init__.py", "upstream.json",
               "model/io/dispatch.py", "db/template/library.json")]
    inputs = {str(path): digest(path) for path in [source, Path(__file__).resolve(), *methods]}
    out.mkdir(parents=True, exist_ok=False)
    report = dict(implementation="bsa.moosas", upstream_commit=manifest["commit"], inputs=inputs,
                  execution="failed", spaces=[], simulation_executed=False, design_accepted=False,
                  point_grid_m=1e-9, saved_reload_matches=False)
    # The portable file exchange must not carry local installation or project paths.
    log_path = Path(os.devnull) if portable else out / "worker.log"
    with log_path.open("w", encoding="utf-8") as log, redirect_stdout(log), redirect_stderr(log):
        try:
            from .moosas.model import MoosasModel
            from .moosas.transform.options import TransformOptions
            from .moosas.transform.pipeline import transform
            from .moosas.utils.constant import geom

            report["dependencies"] = {p: version(p) for p in ("numpy", "shapely", "scipy", "networkx")}
            original = geom.POINT_PRECISION
            level_area = geom.LEVEL_MIN_AREA
            room_area = geom.ROOM_MIN_AREA
            width, area_grid = geom.ROOM_MIN_DIMENSION, geom.AREA_PRECISION
            try:
                geom.POINT_PRECISION = report["point_grid_m"]
                if single_enclosure:
                    # The native storey is identified independently. A shaft or closet alone
                    # is allowed to occupy less area than MOOSAS's whole-level discovery cutoff.
                    geom.LEVEL_MIN_AREA = 0.0
                    # The native room is already selected. Keep small bounded
                    # closets for the subsequent independent shape comparison.
                    geom.ROOM_MIN_AREA = 0.0
                    geom.ROOM_MIN_DIMENSION = 0.0
                    geom.AREA_PRECISION = 1e-6
                    report["native_room_area_grid_m2"] = geom.AREA_PRECISION
                    report["level_selected_from_native_room"] = True
                # These single shells come from known closed polygons. The generic
                # coplanar cleaner can erase short returns and change room topology.
                options = TransformOptions(solve_redundant=False) if single_enclosure else None
                if options is not None:
                    report["solve_redundant"] = options.solve_redundant
                model = transform(str(source), options=options, stdout=log)
                report["spaces"] = spaces(model,interior_rings=interior_rings)
                saved = out / "recognized.xml"
                model.save(saved)
                report["saved_reload_matches"] = spaces(MoosasModel.load(saved),interior_rings=interior_rings) == report["spaces"]
                if not report["saved_reload_matches"]:
                    raise ValueError("The saved XML/GEO geometry differs from the recognized room")
                report["execution"] = "completed"
            finally:
                geom.POINT_PRECISION = original
                geom.LEVEL_MIN_AREA = level_area
                geom.ROOM_MIN_AREA = room_area
                geom.ROOM_MIN_DIMENSION, geom.AREA_PRECISION = width, area_grid
                report["point_grid_restored"] = geom.POINT_PRECISION == original
        except Exception as exc:
            traceback.print_exc(file=log)
            report["diagnostic"] = dict(type=type(exc).__name__, message=str(exc))
    if any(digest(Path(path)) != sha for path, sha in inputs.items()):
        raise ValueError("Room geometry or implementation changed during recognition")
    report["artifacts"] = {p.name: digest(p) for p in out.iterdir() if p.is_file()}
    if not portable:
        (out / "probe.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    result = run(args.source, args.out)
    if result["execution"] != "completed":
        raise SystemExit(result["diagnostic"]["message"])
