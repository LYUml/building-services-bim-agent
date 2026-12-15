"""Capture whole-model port evidence from detached job copies without design inputs."""

from collections import Counter
import json
from pathlib import Path
import shutil

from . import revit_batch, workspace
from .cad_intake import export_dwg
from .source_refs import file_hash
from bsa.plant import air_readback, continuity, interference, transition_marks


def write(out, data):
    with out.open("x", encoding="utf8") as f:
        json.dump(data, f, indent=2, allow_nan=False)


def warning_locations(capture):
    """Keep explicit Revit IDs distinct from leads based on the system name."""
    marks = {e["id"]: e["mark"] for e in capture["elements"]}
    systems = {}
    for e in capture["elements"]:
        for port in e["connectors"]:
            name = port.get("system")
            if name:
                systems.setdefault(name, set()).add(e["id"])

    def owners(ids):
        return [dict(id=i, mark=marks.get(i)) for i in sorted(ids)]

    rows, members = [], {}
    for w in capture["warnings"]:
        message = w["message"]
        hint = None
        if not w["ids"]:
            # Multiple prefixes can match if the system name contains a colon.
            prefixes = [message[:i] for i, c in enumerate(message) if c in ":："]
            matches = [name for name in prefixes if name in systems]
            if len(matches) == 1:
                hint = matches[0]
                if hint not in members:
                    members[hint] = owners(systems[hint])
        rows.append(
            dict(
                message=message,
                failing=owners(w["ids"]),
                references=owners(w.get("reference_ids", [])),
                system_name_hint=hint,
            )
        )
    return dict(warnings=rows, system_members=members)


def observe(model, out, revit, runner):
    copy = out / "submitted.rvt"
    shutil.copyfile(model, copy)
    digest = file_hash(model)
    if file_hash(copy) != digest:
        raise ValueError("RVT changed during isolation")
    receipt = out / "services.json"
    reader = Path(__file__).with_name("_read_services.py")
    tables = reader.with_name("_air_tables.py")
    drain_fields = Path(continuity.__file__).with_name("_drain_fields.py")
    job = dict(model=str(copy), output=str(receipt), tables=True)
    proc = revit_batch.start(
        out / "host",
        revit,
        runner,
        job,
        "\n\n".join(
            p.read_text(encoding="utf8") for p in (tables, drain_fields, reader)
        ),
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
    terminals = [
        p
        for item in elements
        if item["role"] == "DuctTerminal"
        for p in item["connectors"]
        if p["domain"] == continuity.AIR
    ]
    metadata = dict(
        sha256=digest,
        reader_sha256=file_hash(reader),
        table_reader_sha256=file_hash(tables),
        drain_reader_sha256=file_hash(drain_fields),
        air_schedules=len(capture.get("air_tables", [])),
        unreadable_air_schedules=sum(
            "unavailable" in t for t in capture.get("air_tables", [])
        ),
        runner_sha256=file_hash(runner),
        revit_exit_code=code,
        revit_build=capture["revit_build"],
        capture_sha256=file_hash(receipt),
        elements=len(elements),
        by_class=dict(Counter(e["native_class"] for e in elements)),
        ports=len(ports),
        calculated_terminal_ports=sum(
            p.get("flow_configuration") == "Calculated" for p in terminals
        ),
        assigned_but_zero_terminal_ports=sum(
            (p.get("assigned_flow_m3h") or 0) > 0 and p.get("flow_m3h") == 0
            for p in terminals
        ),
        open_ports=sum(not p["physically_connected"] for p in ports),
        without_ports=sum(not e["connectors"] for e in elements),
        unmarked=sum(not (e["mark"] or "").strip() for e in elements),
        links=len(capture["link_instances"]),
        warnings=len(capture["warnings"]),
    )
    schedule = air_readback.inspect(capture)
    path = out / "airflow-cells.json"
    write(path, dict(capture_sha256=metadata["capture_sha256"], **schedule))
    metadata.update(
        airflow_cells_file=path.name,
        airflow_cells_sha256=file_hash(path),
        verified_airflow_cells=len(schedule["verified_cells"]),
        airflow_cell_faults=len(schedule["faults"]),
        airflow_cell_holds=len(schedule["pending"]),
    )
    transitions = transition_marks.inspect(capture)
    if transitions["proposals"] or transitions["pending"]:
        path = out / "unmarked-fittings.json"
        write(path, dict(capture_sha256=metadata["capture_sha256"], **transitions))
        metadata.update(
            unmarked_fittings_file=path.name,
            unmarked_fittings_sha256=file_hash(path),
            transition_candidates=len(transitions["proposals"]),
            unidentified_fittings=len(transitions["pending"]),
        )
    crossings = interference.native(elements)
    path = out / "service-intersections.json"
    write(path, dict(capture_sha256=metadata["capture_sha256"], **crossings))
    metadata.update(
        interference_file=path.name,
        interference_sha256=file_hash(path),
        straight_runs_checked=crossings["checked"],
        skipped_runs=len(crossings["skipped"]),
        straight_overlaps=len(crossings["overlaps"]),
    )
    locations = warning_locations(capture)
    graph = continuity.inspect(elements, locations["warnings"])
    if "rectangular_joints" in graph:
        metadata["rectangular_joint_profiles"] = graph["rectangular_joints"]["counts"]
    drains = graph["condensate"]
    path = out / "physical-paths.json"
    write(path, dict(capture_sha256=metadata["capture_sha256"], **graph))
    metadata.update(
        paths_file=path.name,
        paths_sha256=file_hash(path),
        physical_pairs=graph["reciprocal_pairs"],
        air_terminal_ports=graph["terminal_ports"],
        traced_to_equipment=len(graph["paths"]),
        continuity_faults=len(graph["faults"]),
        continuity_holds=len(graph["pending"]),
        condensate_routes=len(drains["routes"]),
        condensate_named_ports=drains["named_ports"],
        condensate_ambiguous_ports=drains["ambiguous_ports"],
        condensate_untraced_ports=drains["untraced_ports"],
        condensate_faults=len(drains["faults"]),
        condensate_holds=len(drains["pending"]),
        condensate_warning_leads=len(drains["warning_leads"]),
    )
    if capture["warnings"]:
        path = out / "warnings.json"
        rows = locations["warnings"]
        write(
            path,
            dict(
                capture_sha256=metadata["capture_sha256"],
                scope="Failing IDs and references come from Revit. System membership based on message text is a lead for inspection only.",
                **locations,
            ),
        )
        metadata.update(
            warning_file=path.name,
            warning_sha256=file_hash(path),
            warnings_without_failing_ids=sum(not r["failing"] for r in rows),
            warnings_with_system_leads=sum(bool(r["system_name_hint"]) for r in rows),
        )
    return metadata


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
