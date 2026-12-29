"""Bind explicit, declarative output properties to caller-selected writers only."""

from dataclasses import dataclass, replace
from pathlib import Path

from . import workspace
from .exchange_files import record
from .model_adapters import ADAPTERS
from .readback.codec import load_json
from .source_refs import file_hash


@dataclass(frozen=True, slots=True)
class Options:
    path: Path
    digest: str
    document: dict
    prepared: dict

    def receipt(self, root, files, verify):
        if file_hash(self.path) != self.digest:
            raise ValueError("Target options changed during conversion")
        key = "target-options.json"
        files[key] = record(root, key, self.document, verify)
        return dict(target_options=dict(file=key, sha256=self.digest, configured=sorted(self.prepared)))


def bind(path, names, model):
    """Validate all requested properties before writing or opening an output."""
    if path is None:
        return None
    path = Path(path).resolve()
    if not workspace.allowed(path) or not path.is_file():
        raise ValueError("Select target options in the permitted workspace")
    digest = file_hash(path)
    data = load_json(path)
    if file_hash(path) != digest:
        raise ValueError("Target options changed during binding")
    if (
        not isinstance(data, dict)
        or set(data) != {"schema", "targets", "frame"}
        or data["schema"] != "bsa.target-options/1"
        or data["frame"] != model.frame
        or not isinstance(data["targets"], dict)
        or not data["targets"]
    ):
        raise ValueError("Expected target options in the selected coordinate frame")
    configured = {}
    for name, settings in data["targets"].items():
        if name not in names:
            raise ValueError("Options cannot select an additional writer: " + name)
        adapter = ADAPTERS[name]
        profile = adapter.options
        if profile is None or not isinstance(settings, dict) or settings.get("schema") != profile.schema:
            raise ValueError("Unsupported target options for " + name)
        writer, compare = profile.prepare(model, settings)
        configured[name] = replace(
            adapter,
            write=writer,
            projection=compare,
            net_glazing=profile.net_glazing,
            extension=profile.extension or adapter.extension,
        )
    return Options(path, digest, data, configured)
