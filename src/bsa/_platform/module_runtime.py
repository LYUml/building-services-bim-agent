"""Execute one concrete provider and replay its retained evidence without the registry."""
import json
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

from . import module_contract, module_source
from .source_refs import file_hash as digest
from .workspace import ROOT, allowed, input_batch


def runtime_methods():
    """Shared by the dispatch entry point, result replay and engineering projections."""
    return (
        module_source("modules.py"),
        Path(__file__),
        *module_contract.method_paths(),
        module_source("workspace.py"),
        module_source("source_refs.py"),
        module_source("runtime_evidence.py"),
        module_source("providers/__init__.py"),
        module_source("provider_workflow/__init__.py"),
    )


def method_paths(provider):
    evidence = getattr(provider, "EVIDENCE", provider)
    schemas = ("bsa.module-request/1", "bsa.module-result/1", evidence.PAYLOAD)
    return [
        *runtime_methods(),
        Path(evidence.__file__),
        *(module_source(name) for name in getattr(evidence, "EVIDENCE_METHODS", ())),
        *(ROOT / "contracts/modules" / module_contract.SCHEMAS[schema] for schema in schemas),
    ]


def _artifacts(folder, exclude=None):
    return {p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file() and p != exclude}


def run(request_path, provider, out, *, runtime=None, disabled=False):
    """The trusted caller binds a provider module. Requests only supply data."""
    request_path, out = Path(request_path).resolve(), Path(out).resolve()
    if not allowed(request_path) or not allowed(out):
        raise ValueError("Request and output must be in the tool repository or explicit host project workspace")
    request_sha = digest(request_path)
    request = module_contract.validate(module_contract.read_json(request_path), "bsa.module-request/1")
    provider.validate_request(request)
    pins = {str(request_path): request_sha}
    paths = {}
    for role, row in request["sources"].items():
        if Path(row["path"]).is_absolute():
            raise ValueError("Relative repository-local source paths required")
        p = (request_path.parent / row["path"]).resolve()
        if not allowed(p) or not p.is_file() or digest(p) != row["sha256"]:
            raise ValueError("Module source missing or changed")
        pins[str(p)] = row["sha256"]
        paths[role] = p
    for p in method_paths(provider):
        pins[str(p.resolve())] = digest(p)
    runtime = runtime or {}
    protected = [Path(p) for p in pins] + [Path(p).resolve() for p in runtime.values() if p is not None]
    if out.exists() or any(out == p or out in p.parents for p in protected):
        raise ValueError("New module output separate from all sources/runtimes required")
    out.mkdir(parents=True)
    if disabled:
        execution = dict(
            status="unavailable", payload=None, pins={},
            diagnostics=[dict(code="provider_disabled", message="Selected provider is disabled by host configuration")],
        )
    else:
        execution = provider.execute(request, paths, runtime, out)
    for name, sha in execution["pins"].items():
        if name in pins and pins[name] != sha:
            raise ValueError("Conflicting module source snapshots")
        pins[name] = sha
    if any(digest(Path(p)) != sha for p, sha in pins.items()):
        raise ValueError("Module source or provider changed during execution")
    scope = getattr(provider, "ACCEPTANCE_SCOPE",
                    "Scoped spatial exchange only;thermal,airflow,MEP,regulatory and full design acceptance remain separate")
    result = dict(
        schema="bsa.module-result/1", request=dict(path=str(request_path), sha256=request_sha),
        project_id=request["project_id"], scenario_id=request["scenario_id"], capability=request["capability"],
        provider=provider.DESCRIPTION,
        execution=dict(status=execution["status"], diagnostics=execution["diagnostics"]),
        acceptance=dict(status="pending", scope=scope), inputs=pins, artifacts={name: digest(p) for name, p in _artifacts(out).items()},
        payload_schema=provider.PAYLOAD, payload=execution["payload"], design_accepted=False,
    )
    try:
        module_contract.validate(result, "bsa.module-result/1")
        if result["payload"] is not None and result["payload"]["coordinate_frame"] != request["coordinate_frame"]:
            raise ValueError("Provider changed the common coordinate frame")
    except ValueError as exc:
        if result["execution"]["status"] != "completed":
            raise
        result["execution"] = dict(status="failed", diagnostics=[dict(code="payload_contract_invalid", message=str(exc))])
        result["payload"] = None
        module_contract.validate(result, "bsa.module-result/1")
    if any(digest(Path(p)) != sha for p, sha in pins.items()):
        raise ValueError("Module inputs changed during result validation")
    (out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


class SavedResult:
    """Select and verify against the same parsed result, including unavailable providers."""

    def __init__(self, path):
        self.path = Path(path).resolve()
        self._result = module_contract.validate(module_contract.read_json(self.path), "bsa.module-result/1")
        self.provider_id = self._result["provider"]["id"]

    def _check_files(self, provider):
        path, result = self.path, self._result
        if result["provider"] != provider.DESCRIPTION:
            raise ValueError("Module provider identity differs")
        if result["payload_schema"] != provider.PAYLOAD:
            raise ValueError("Module payload schema differs from provider")
        outside = any(not allowed(Path(name)) for name in result["inputs"])
        trusted = ({Path(p).resolve() for p in provider.external_inputs()}
                   if outside and hasattr(provider, "external_inputs") else set())
        for name, sha in result["inputs"].items():
            p = Path(name).resolve()
            if not (allowed(p) or p in trusted) or digest(p) != sha:
                raise ValueError("Module input evidence changed: " + str(p))
        for name, sha in result["artifacts"].items():
            p = (path.parent / name).resolve()
            if not p.is_relative_to(path.parent) or digest(p) != sha:
                raise ValueError("Module artifact evidence changed")
        source = Path(result["request"]["path"]).resolve()
        if not allowed(source):
            raise ValueError("Module request outside selected workspace")
        if result["inputs"].get(str(source)) != result["request"]["sha256"]:
            raise ValueError("Module request identity differs")
        request = module_contract.validate(module_contract.read_json(source), "bsa.module-request/1")
        provider.validate_request(request)
        for row in request["sources"].values():
            p = (source.parent / row["path"]).resolve()
            if Path(row["path"]).is_absolute() or not allowed(p):
                raise ValueError("Module source outside selected workspace")
            if result["inputs"].get(str(p)) != row["sha256"]:
                raise ValueError("Module omitted a declared request source")
        for p in method_paths(provider):
            if result["inputs"].get(str(p.resolve())) != digest(p):
                raise ValueError("Module omitted current method/schema evidence")
        if set(_artifacts(path.parent, path)) != set(result["artifacts"]):
            raise ValueError("Module artifact inventory differs")
        if any(result[k] != request[k] for k in ("project_id", "scenario_id", "capability")):
            raise ValueError("Module request/result correspondence differs")
        if result["payload"] is not None and result["payload"]["coordinate_frame"] != request["coordinate_frame"]:
            raise ValueError("Module frame correspondence differs")
        return result

    def verify(self, provider):
        result = self._check_files(provider)
        if hasattr(provider, "verify_evidence"):
            provider.verify_evidence(result, self.path)
        return result


def _file_identities(path, result):
    """Preserve physical identity even if a replacement file has identical bytes."""
    files = [path, *(Path(p) for p in result["inputs"]), *(path.parent / p for p in result["artifacts"])]
    identities = []
    for file in files:
        physical = file.resolve(strict=True)
        stat = physical.stat()
        identities.append((physical, stat.st_dev, stat.st_ino))
    return tuple(identities)


@dataclass(frozen=True, slots=True)
class VerifiedResult:
    """A single operation's completed producer. Every reuse rechecks all evidence files."""

    path: Path
    provider: ModuleType
    _workspace: object = field(init=False, repr=False)
    _sha: str = field(init=False, repr=False)
    _files: tuple = field(init=False, repr=False)

    def __post_init__(self):
        with input_batch() as workspace:
            path = Path(self.path).absolute()
            if workspace.resolve(path) != path:
                raise ValueError("Expected a physical module result in the selected workspace")
            object.__setattr__(self, "path", path)
            object.__setattr__(self, "_workspace", workspace)
            object.__setattr__(self, "_sha", digest(path))
            saved = SavedResult(path)
            result = saved._check_files(self.provider)
            if result["execution"]["status"] != "completed":
                raise ValueError("Only completed module results can be inherited")
            object.__setattr__(self, "_files", _file_identities(path, result))
            saved.verify(self.provider)
            self.check(path)

    def check(self, path):
        """Return a freshly parsed result only while its verified files are unchanged."""
        with input_batch() as workspace:
            if (workspace != self._workspace or Path(path).absolute() != self.path
                    or workspace.resolve(path) != self.path):
                raise ValueError("Verified module workspace or result path changed")
            try:
                if digest(self.path) != self._sha:
                    raise ValueError("Verified module receipt changed")
                result = SavedResult(self.path)._check_files(self.provider)
                if _file_identities(self.path, result) != self._files or digest(self.path) != self._sha:
                    raise ValueError("Verified module file identity changed")
                return result
            except OSError as exc:
                raise ValueError("Verified module file missing or unreadable") from exc
