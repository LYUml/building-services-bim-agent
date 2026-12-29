"""Run a model readback or conversion and independently replay its observations."""

import json
from pathlib import Path

from . import workspace
from .model_adapters import ADAPTERS, Host, read_model
from .observed_air import review
from .readback import to_document
from .readback.codec import dump_json, load_json
from .readback.comparison import compare
from .readback.quality import inventory
from .source_refs import file_hash


def _criteria(path):
    if path is None:
        return None, None
    path = Path(path).resolve()
    if not workspace.allowed(path) or not path.is_file():
        raise ValueError("Select a permitted, separate air duty schedule")
    digest = file_hash(path)
    data = load_json(path)
    if not isinstance(data, dict) or file_hash(path) != digest:
        raise ValueError("Invalid or changed air duty schedule")
    return data, digest


def _assess(observation, brief):
    return dict(
        evidence=observation.evidence,
        native=observation.native,
        limitations=observation.limitations,
        inventory=inventory(observation.model),
        air=review(observation.model, brief) if brief is not None else None,
    )


def _status(assessment):
    return (assessment["air"] or {}).get("status", "not_requested")


def _decisions(assessment):
    if not assessment["air"]:
        return []
    return [
        (item["check"], item["components"], item["status"])
        for branch in assessment["air"]["branches"]
        for item in branch["findings"]
    ]


def _file(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Missing or external model exchange artifact: " + name)
    return path


def _record(root, name, data, verify):
    if verify:
        path = _file(root, name)

        def canonical(content):
            return json.dumps(
                content, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
            )

        if canonical(load_json(path)) != canonical(data):
            raise ValueError("Model exchange replay differs: " + name)
    else:
        path = root / name
        dump_json(path, data)
    return file_hash(path)


def _convert(root, target, source, assessment, brief, host, verify, files):
    adapter = ADAPTERS[target]
    name = "model" + adapter.extension
    if not verify:
        adapter.write(source.model, root / name, host=host)
    path = _file(root, name)
    files[name] = file_hash(path)
    reopened = read_model(target, path, frame=source.model.frame, host=host)
    if file_hash(path) != files[name]:
        raise ValueError("Converted file changed during inspection")
    evaluated = _assess(reopened, None if adapter.projection else brief)
    files["reopened.json"] = _record(root, "reopened.json", to_document(reopened.model), verify)
    files["reopened-quality.json"] = _record(root, "reopened-quality.json", evaluated, verify)
    changes = (
        adapter.projection(source.model, reopened)
        if adapter.projection
        else compare(source.model, reopened.model, precision=adapter.precision)
    )
    if brief is not None and not adapter.projection:
        changes["same_air_decisions"] = _decisions(assessment) == _decisions(evaluated)
        if not changes["same_air_decisions"]:
            changes["status"] = "changed"
    files["comparison.json"] = _record(root, "comparison.json", changes, verify)
    return dict(
        file=name,
        status=changes["status"],
        differences=len(changes["differences"]),
        air="not_applicable" if adapter.projection else _status(evaluated),
        limitations=reopened.limitations,
    )


def _execute(source, root, *, adapter, frame, brief, target, host, verify):
    root = Path(root).resolve()
    if verify:
        if not workspace.allowed(root) or not root.is_dir():
            raise ValueError("Select a saved model exchange directory")
    elif not workspace.intake_output(root) or root.exists():
        raise ValueError("Select a fresh output directory under runs or the selected project")
    if target is not None and (target not in ADAPTERS or ADAPTERS[target].write is None):
        raise ValueError("Select an available conversion target")
    criteria, brief_hash = _criteria(brief)
    observation = read_model(adapter, source, frame=frame, host=host)
    assessment = _assess(observation, criteria)
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    files = {
        "observation.json": _record(root, "observation.json", to_document(observation.model), verify),
        "quality.json": _record(root, "quality.json", assessment, verify),
    }
    converted = None
    if target is not None:
        converted = _convert(root, target, observation, assessment, criteria, host, verify, files)
    counts = assessment["inventory"]
    summary = dict(
        schema="bsa.model-exchange/1",
        adapter=adapter,
        frame=frame,
        target=target,
        brief_sha256=brief_hash,
        air=_status(assessment),
        conversion=converted,
        counts={k: counts[k] for k in ("elements", "ports", "spaces", "reciprocal_pairs")},
        gaps={
            k: len(counts[k])
            for k in (
                "open_ports",
                "invalid_references",
                "unresolved_references",
                "duplicate_marks",
                "missing_element_fields",
                "missing_port_fields",
            )
        },
        limitations=observation.limitations,
        design_accepted=False,
        scope="Replay covers recorded fields. Native detailing, analysis readiness and drawing acceptance require separate checks.",
    )
    _record(root, "report.json", dict(summary, files=files), verify)
    return dict(summary, replayed=verify, artifacts=sorted([*files, "report.json"]))


def run(source, out, *, adapter, frame, brief=None, target=None, blender=None):
    return _execute(
        source,
        out,
        adapter=adapter,
        frame=frame,
        brief=brief,
        target=target,
        host=Host(blender),
        verify=False,
    )


def verify(source, run_dir, *, adapter, frame, brief=None, target=None, blender=None):
    return _execute(
        source,
        run_dir,
        adapter=adapter,
        frame=frame,
        brief=brief,
        target=target,
        host=Host(blender),
        verify=True,
    )
