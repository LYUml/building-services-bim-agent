"""Safe format discovery. Never import host SDKs or dispatch code named by a model."""

from importlib.util import find_spec
from pathlib import Path

from .. import workspace
from . import ADAPTERS, TARGETS, Host


def formats(*, blender=None):
    host = Host(blender)
    entries = {}
    for name, adapter in ADAPTERS.items():
        missing = [key for key in adapter.modules if find_spec(key) is None]
        requirement = None
        if adapter.host_check:
            try:
                adapter.host_check(host)
            except (ValueError, OSError) as exc:
                requirement = str(exc)
        entries[name] = dict(
            inputs=list(adapter.inputs) or ["capture_folder"],
            writes=name in TARGETS,
            filename="model" + adapter.extension if name in TARGETS else None,
            projection=adapter.projection is not None,
            workplane=adapter.workplane is not None or name == "exchange",
            net_glazing=adapter.net_glazing,
            **(
                {
                    "target_options": dict(
                        schema=adapter.options.schema,
                        net_glazing=adapter.options.net_glazing,
                        filename="model" + (adapter.options.extension or adapter.extension),
                    )
                }
                if adapter.options
                else {}
            ),
            description=adapter.description,
            missing_modules=missing,
            host_requirement=requirement,
            dependencies_detected=not missing and not requirement,
        )
    return dict(
        schema="bsa.model-formats/1",
        formats=entries,
        scope="Dependency discovery for the full adapter profile. No host or file has been opened.",
    )


def detect(source):
    """Only choose among explicitly registered input suffixes or receipt folders."""
    path = Path(source).resolve()
    if not workspace.allowed(path) or not path.exists():
        raise ValueError("Select an existing project input")
    if path.is_dir():
        if (path / "capture.json").is_file() != (path / "reopen.json").is_file():
            return "revit"
        raise ValueError("A folder input must contain one Revit capture or reopen receipt")
    if path.suffix.lower() == ".rvt":
        raise ValueError(
            "Select the saved Revit inspection folder from bsa_capture_air_design or bsa_reopen_hvac instead of a raw RVT"
        )
    matches = [
        (len(suffix), name)
        for name, item in ADAPTERS.items()
        for suffix in item.inputs
        if path.name.lower().endswith(suffix)
    ]
    if not matches:
        raise ValueError("Unknown model extension. Use bsa readback formats for supported inputs")
    longest = max(length for length, _ in matches)
    candidates = {name for length, name in matches if length == longest}
    if len(candidates) > 1 and path.suffix.lower() == ".xml":
        from .xml_root import inspect_xml

        root = inspect_xml(path, root_only=True)
        candidates = {name for name in candidates if ADAPTERS[name].xml_root == root}
        if not candidates:
            raise ValueError("Unknown XML model root")
    if len(candidates) != 1:
        raise ValueError("Ambiguous model extension. Select the input adapter explicitly")
    return candidates.pop()
