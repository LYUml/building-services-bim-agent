"""Input checks for concept tasks."""

from pathlib import Path

from ..engine import ProjectError
from ..workflow_sources import local_path, read_json
from ..workspace import ROOT
from .context import ValidationContext


def check_concept_section(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import (
        cad_overlay,
        cad_sheet,
        concept_facade,
        concept_layout,
        concept_section,
        ifc_native,
        route_drawing_qa,
    )

    if set(task) - {"id", "kind", "depends_on", "basis", "requires_pass", "description"}:
        raise ProjectError(
            "concept section inherits exact facade/source/layout; replacement/runtime fields forbidden"
        )
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "concept_facade":
        raise ProjectError("concept section requires earlier native concept facade")
    facade_task = prior[parent]
    producer = prior[facade_task["depends_on"]]
    basis = local_path(root, task.get("basis"))
    inputs.add(basis)
    concept_section.validate_basis(read_json(basis), read_json(local_path(root, producer["project"])))
    inputs.update(
        Path(m.__file__).resolve()
        for m in (
            concept_section,
            concept_facade,
            concept_layout,
            ifc_native,
            cad_sheet,
            route_drawing_qa,
            cad_overlay,
        )
    )
    inputs.add(ROOT / "pyproject.toml")


def check_climate_context(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from .. import annual_energy, climate_context

    if set(task) - {"id", "kind", "weather", "basis", "requires_pass", "description"}:
        raise ProjectError(
            "candidate climate context requires exact weather/basis; runtime/geometry fields forbidden"
        )
    files = [local_path(root, task.get(k)) for k in ("weather", "basis")]
    inputs.update(files)
    climate_context.prepare(*files)
    inputs.update(Path(m.__file__).resolve() for m in (climate_context, annual_energy))
    inputs.update(
        ROOT / "adapters/honeybee-scene" / name
        for name in ("climate_worker.py", "dependencies.json", "requirements.txt")
    )


def check_honeybee_scene(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import (
        concept_facade,
        concept_layout,
        honeybee_scene,
        thermal_binding,
        thermal_geometry,
        thermal_windows,
    )

    if set(task) - {"id", "kind", "depends_on", "basis", "requires_pass", "description"}:
        raise ProjectError(
            "Honeybee scene inherits native facade/source/layout; replacement/runtime fields forbidden"
        )
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "concept_facade":
        raise ProjectError("Honeybee scene requires earlier native concept facade")
    inputs.update(honeybee_scene.source_files(local_path(root, task.get("basis"))))
    inputs.update(
        Path(m.__file__).resolve()
        for m in (
            honeybee_scene,
            concept_facade,
            concept_layout,
            thermal_binding,
            thermal_geometry,
            thermal_windows,
        )
    )
    inputs.update(
        ROOT / "adapters/honeybee-scene" / name
        for name in ("worker.py", "dependencies.json", "requirements.txt")
    )


def check_concept_facade(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import (
        box_geometry,
        circular_geometry,
        concept_facade,
        concept_layout,
        concept_spaces,
        thermal_binding,
        thermal_geometry,
        thermal_windows,
    )

    if set(task) - {"id", "kind", "depends_on", "basis", "requires_pass", "description"}:
        raise ProjectError("concept facade inherits exact model/source/layout; replacement fields forbidden")
    parent = task.get("depends_on")
    if parent not in prior:
        raise ProjectError("concept facade requires earlier concept BIM task")
    producer = prior[parent]
    if producer["kind"] != "bim" or not producer.get("concept_layout"):
        raise ProjectError("concept facade requires earlier BIM with concept_layout")
    basis = local_path(root, task.get("basis"))
    inputs.add(basis)
    concept_facade.settings(read_json(basis))
    inputs.update(
        Path(m.__file__).resolve()
        for m in (
            concept_facade,
            concept_layout,
            concept_spaces,
            box_geometry,
            circular_geometry,
            thermal_binding,
            thermal_geometry,
            thermal_windows,
        )
    )


def check_bim(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from .. import bim, box_geometry, concept_spaces

    inputs.update(Path(m.__file__).resolve() for m in (bim, concept_spaces, box_geometry))
    if "concept_layout" in task:
        from .. import (
            concept_layout,
            thermal_binding,
            thermal_geometry,
            thermal_windows,
        )

        settings = local_path(root, task["concept_layout"])
        inputs.add(settings)
        concept_layout.validate_settings(read_json(settings))
        bim_source = read_json(local_path(root, task["project"]))
        if bim_source.get("geometry_scope") != bim.CONCEPT_SCOPE:
            raise ProjectError("concept layout requires explicit concept BIM scope")
        inputs.update(
            Path(m.__file__).resolve()
            for m in (concept_layout, thermal_binding, thermal_geometry, thermal_windows)
        )


RULES = (
    (("concept_section",), check_concept_section),
    (("climate_context",), check_climate_context),
    (("honeybee_scene",), check_honeybee_scene),
    (("concept_facade",), check_concept_facade),
    (("bim",), check_bim),
)
