"""Bind new or saved annual studies to an unchanged source model and a separate destination."""

from pathlib import Path

from bsa import design_search_workflow as studies, workspace
from bsa.optimization import decision
from bsa.optimization.receipts import _manifest, _same
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash
from bsa.system_design import evidence


def source(path, name):
    p = Path(path).resolve()
    if not workspace.allowed(p) or not p.is_file():
        raise ValueError("An existing permitted " + name + " is required")
    return p


def destination(folder, model, brief, upstream, verify, fresh_inputs):
    root = Path(folder).resolve()
    if not workspace.intake_output(root):
        raise ValueError("Use a separate building study folder in runs or the selected project")
    for p in [model, brief, *fresh_inputs]:
        if p is not None and Path(p).resolve().is_relative_to(root):
            raise ValueError("Keep source inputs separate from the new run")
    if upstream is not None:
        reference = Path(upstream).resolve()
        if (reference.is_relative_to(root) or root.is_relative_to(reference)
                or not workspace.intake_output(reference) or not reference.is_dir()):
            raise ValueError("A completed annual study in a separate permitted directory is required")
    receipt = None
    if verify:
        f = root / "manifest.json"
        if f.is_symlink() or not f.is_file():
            raise ValueError("A completed integrated building study is required")
        receipt = load_json(f)
        _same(_manifest(root), receipt["artifacts"], "building inventory")
    elif root.exists():
        raise ValueError("Create the building optimization in a fresh directory")
    return root, receipt


def study(model, root, verify, *, air_study, air, workers, **thermal):
    if air_study is None:
        if air is None:
            raise ValueError("Supply a saved air study or an annual distribution problem")
        upstream = root / "air-study"
        action = studies.verify if verify else studies.run
        action(air, upstream, model=model, workers=workers, **thermal)
    else:
        if air is not None or any(v is not None for v in thermal.values()):
            raise ValueError("A saved study already binds its weather, engines and annual inputs")
        upstream = Path(air_study).resolve()
    problem = load_json(upstream / "problem.json")
    if (problem["evaluator"] != "distribution" or problem["distribution"]["operation"]["method"] != "annual"
            or problem["site"]["model"]["adapter"] != "ifc"):
        raise ValueError("Expected a routed annual IFC distribution study")
    ledger = load_json(upstream / "search.json")
    if ledger["inputs"]["model"] != file_hash(model):
        raise ValueError("The building differs from the one used for the annual study")
    if ledger["candidates"]:
        saved, digest, _ = decision.read_study(upstream)
    else:
        receipt = load_json(upstream / "manifest.json")
        _same(dict(artifacts=_manifest(upstream), inputs=ledger["inputs"]), receipt, "empty air catalogue")
        saved, digest = ledger, file_hash(upstream / "search.json")
    if (saved["policy"] != problem["policy"] or saved["evaluator"] != problem["evaluator"]
            or saved["inputs"]["model"] != file_hash(model)):
        raise ValueError("Inconsistent annual catalogue, policy or model")
    refs = dict(annual_inputs=saved["inputs"], search_sha256=digest,
                annual_manifest_sha256=file_hash(upstream / "manifest.json"))
    return upstream, problem, saved, refs


def seal(root, receipt, refs, upstream, verify):
    manifest = upstream / "manifest.json"
    _same(file_hash(manifest), refs["annual_manifest_sha256"], "annual manifest during calculation")
    if upstream != root / "air-study":
        _same(_manifest(upstream), load_json(manifest)["artifacts"], "annual files during calculation")
    inventory = _manifest(root)
    if upstream == root / "air-study":
        embedded = {k.removeprefix("air-study/"): v for k, v in inventory.items()
                    if k.startswith("air-study/") and k != "air-study/manifest.json"}
        _same(embedded, load_json(manifest)["artifacts"], "embedded annual files during calculation")
    data = dict(inputs=refs, artifacts=inventory)
    if verify:
        _same(data, receipt, "building evidence")
    else:
        evidence.record(root / "manifest.json", data, False)
