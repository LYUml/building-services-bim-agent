"""Fire, lighting, climate and energy simulation."""

import json
from pathlib import Path

from ..engine import ProjectError
from ..source_refs import file_hash as digest
from ..workflow_artifacts import IFC_ARTIFACTS
from .context import Execution, Outcome


def temperature_probe(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from .. import fds_temperature

    if task["kind"] == "fds_temperature_review":
        payload = fds_temperature.verify(ctx.local(task["report"]).parent)
        status, reason = fds_temperature.review_status(payload, task.get("check"))
        folder.mkdir()
        (folder / "probe-review.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return Outcome(status, reason)
    if ctx.host.fds_release is None:
        return Outcome("pending", fds_temperature.MISSING_RELEASE)
    release = Path(ctx.host.fds_release).resolve()
    payload = fds_temperature.run(release, ctx.local(task["source"]), folder)
    if digest(release) != payload["release_sha256"]:
        raise ProjectError("FDS host release changed during execution")
    ctx.runtime_inputs[str(release)] = payload["release_sha256"]
    status, reason = fds_temperature.review_status(payload, task.get("check"))
    return Outcome(status, reason)


def annual_energy_ifc(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC producer did not pass")
    if not ctx.host.energyplus:
        return Outcome("pending", "EnergyPlus executable not supplied for IFC-bound annual analysis")
    from ..thermal_binding import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    payload = run(
        ctx.local(task["project"]),
        ctx.local(task["binding"]),
        source,
        ctx.local(task["weather"]),
        folder,
        ctx.host.energyplus,
    )
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "saved IFC space geometry/GUID coverage bound to actual annual simulation; boundary/material/HVAC/domain acceptance pending",
    )


def annual_energy(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task.get("depends_on")
    if parent and ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream thermal preparation did not pass;annual simulation not executed")
    if ctx.host.energyplus:
        from ..annual_energy import run

        project = ctx.out / parent / "bound-project.json" if parent else ctx.local(task["project"])
        payload = run(project, ctx.local(task["weather"]), folder, ctx.host.energyplus)
        return Outcome(
            "pass" if payload["calculated_checks_pass"] else "fail",
            "complete hourly EPW calendar and weather-only annual SQL checks; thermal supply and lighting electricity separated; native completion-flag discrepancies retained; real building/plant/domain acceptance pending",
        )
    return Outcome("pending", "EnergyPlus executable not supplied for annual weather analysis")


def energy(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if ctx.host.energyplus:
        from ..energy import run

        run(ctx.local(task["project"]), folder, ctx.host.energyplus)
        return Outcome(
            "pass", "design-day engine execution; no annual energy or physical HVAC routing asserted"
        )
    return Outcome("pending", "EnergyPlus executable not supplied")


def climate_context(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if not ctx.host.honeybee_python:
        return Outcome(
            "pending", "isolated Ladybug/Honeybee Python runtime not supplied; climate context not executed"
        )
    from ..climate_context import run as climate

    payload = climate(ctx.local(task["weather"]), ctx.local(task["basis"]), folder, ctx.host.honeybee_python)
    return Outcome(
        "pass" if payload["climate_checks_pass"] else "fail",
        "Source-record station climate and true-north solar context only; no parcel/site selection, obstruction shading or building performance acceptance",
    )


def honeybee_scene(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream native facade did not pass; scene conversion not executed")
    if not ctx.host.honeybee_python:
        return Outcome(
            "pending", "isolated Honeybee Python runtime not supplied; scene conversion not executed"
        )
    from ..honeybee_scene import run as scene

    facade_task = ctx.producer(parent)
    producer = ctx.producer(facade_task["depends_on"])
    payload = scene(
        ctx.out / parent / "facade.ifc",
        ctx.local(producer["project"]),
        ctx.local(producer["concept_layout"]),
        ctx.local(facade_task["basis"]),
        ctx.local(task["basis"]),
        folder,
        ctx.host.honeybee_python,
    )
    return Outcome(
        "pass" if payload["geometry_checks_pass"] else "fail",
        "Native-source Honeybee scene/grid conversion only; solver_ready=false, no annual sDA/ASE/DGP or complete scene acceptance",
    )


def lighting(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if ctx.host.radiance_bin:
        from ..lighting import run

        payload = run(ctx.local(task["project"]), folder, ctx.host.radiance_bin)
        return Outcome(
            "pass" if payload["calculated_checks_pass"] else "fail",
            "IES-backed Radiance direct/reflected sensor illuminance; source evidence, grid convergence, actual geometry and full lighting acceptance pending",
        )
    return Outcome("pending", "Radiance binary directory not supplied")


HANDLERS = {
    "fds_temperature_review": temperature_probe,
    "fds_temperature_probe": temperature_probe,
    "annual_energy_ifc": annual_energy_ifc,
    "annual_energy": annual_energy,
    "energy": energy,
    "climate_context": climate_context,
    "honeybee_scene": honeybee_scene,
    "lighting": lighting,
}
