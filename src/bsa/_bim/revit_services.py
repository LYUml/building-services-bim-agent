"""Capture whole-model port evidence from detached job copies without design inputs."""

from collections import Counter
import json
from pathlib import Path
import shutil

from . import revit_batch, workspace
from .cad_intake import export_dwg
from .source_refs import file_hash


def write(out, data):
    with out.open("x", encoding="utf8") as f:
        json.dump(data, f, indent=2, allow_nan=False)


def observe(model, out, revit, runner):
    copy = out / "submitted.rvt"
    shutil.copyfile(model, copy)
    digest = file_hash(model)
    if file_hash(copy) != digest:
        raise ValueError("RVT changed during isolation")
    receipt = out / "services.json"
    reader = Path(__file__).with_name("_read_services.py")
    job = dict(model=str(copy), output=str(receipt))
    proc = revit_batch.start(
        out / "host", revit, runner, job, reader.read_text(encoding="utf8")
    )
    try:
        capture = revit_batch.wait(receipt, proc, timeout=600)
    finally:
        code = revit_batch.wait_for_exit(proc, timeout=120)
    if file_hash(copy) != digest or file_hash(model) != digest:
        raise ValueError("RVT changed during native review")
    if capture.get("schema") != "reopened-services/1":
        raise ValueError("Unrecognized native readback")
    elements = capture["elements"]
    ports = [p for item in elements for p in item["connectors"]]
    return dict(
        sha256=digest,
        reader_sha256=file_hash(reader),
        runner_sha256=file_hash(runner),
        revit_exit_code=code,
        revit_build=capture["revit_build"],
        capture_sha256=file_hash(receipt),
        elements=len(elements),
        by_class=dict(Counter(e["native_class"] for e in elements)),
        ports=len(ports),
        open_ports=sum(not p["physically_connected"] for p in ports),
        without_ports=sum(not e["connectors"] for e in elements),
        unmarked=sum(not (e["mark"] or "").strip() for e in elements),
        links=len(capture["link_instances"]),
        warnings=len(capture["warnings"]),
    )


def run(model, out, *, revit, runner, drawings=(), autocad=None):
    """Read only standalone submissions. Reports cover the host file, excluding linked documents."""
    source, out = Path(model).resolve(), Path(out).resolve()
    if not workspace.intake_output(out) or out.exists():
        raise ValueError("Use a new project directory")
    if not isinstance(drawings, (tuple, list)) or len(drawings) > 32:
        raise ValueError("Supply up to 32 DWGs per run")
    sheets = [Path(x).resolve() for x in drawings]
    if len(set(sheets)) != len(sheets):
        raise ValueError("Duplicate DWG")
    if sheets and (
        not autocad
        or Path(autocad).name.lower() != "accoreconsole.exe"
        or not Path(autocad).is_file()
    ):
        raise ValueError("DWG inspection needs AutoCAD Core Console")
    for p, suffix in [(source, ".rvt"), *((s, ".dwg") for s in sheets)]:
        if not workspace.allowed(p) or p.suffix.lower() != suffix or not p.is_file():
            raise ValueError("Use existing project RVT and DWG files")
    hashes = [file_hash(p) for p in [source, *sheets]]
    out.mkdir(parents=True, exist_ok=False)
    native = observe(source, out, revit, runner)
    result = dict(
        schema="bsa.hvac-reopen/1",
        model=native,
        sheets=[],
        design_accepted=False,
        visual_review="pending",
        scope="Standalone host HVAC and pipe ports plus native DWG exports. Excludes linked contents. No engineering verdict.",
    )
    for i, dwg in enumerate(sheets, 1):
        dxf = export_dwg(dwg, out / f"sheet-{i:02}", Path(autocad))
        result["sheets"].append(
            dict(
                sha256=hashes[i],
                export=dxf.relative_to(out).as_posix(),
                export_sha256=file_hash(dxf),
                autocad_sha256=file_hash(autocad),
            )
        )
    if (
        hashes != [file_hash(p) for p in [source, *sheets]]
        or hashes[0] != native["sha256"]
    ):
        raise ValueError("A submission changed during inspection")
    write(out / "reopen.json", result)
    return result
