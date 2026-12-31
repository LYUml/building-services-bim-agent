"""Run and independently verify coordination providers for CLI and floor workflows."""
from pathlib import Path

from . import module_contract, modules, workspace


def run_provider(request, provider, out, *, runtime=None, disabled=False):
    if not workspace.allowed(request) or not workspace.intake_output(out):
        raise ValueError("Use a source-bound project module request and a fresh project output")
    result = modules.run(request, provider, out, runtime=runtime, disabled=disabled)
    modules.verify_result(Path(out) / "result.json")
    return result


def rooms(request, out, *, upstream=None, deps=None, disabled=()):
    request = Path(request).resolve()
    if not workspace.allowed(request) or not workspace.intake_output(out):
        raise ValueError("Use a project room request and a fresh project output")
    capability = module_contract.read_json(request)["capability"]
    providers = {
        "spatial.surface-room-recognition": "moosas.surface-room-recognition",
        "spatial.ifc-room-recognition": "moosas.ifc-room-recognition",
    }
    if capability not in providers:
        raise ValueError("Expected a supported MOOSAS recognition request")
    provider = providers[capability]
    return run_provider(request, provider, out, runtime={"upstream": upstream, "deps": deps},
                        disabled=provider in disabled)
