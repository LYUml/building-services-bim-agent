"""Run a model readback or conversion and independently replay its observations."""

from .exchange_files import record
from .exchange_session import convert, directory, select
from .model_adapters import TARGETS, Host


def _execute(source, root, *, adapter, frame, brief, target, host, verify):
    root = directory(root, verify)
    if target is not None and target not in TARGETS:
        raise ValueError("Select an available conversion target")
    selection = select(source, adapter=adapter, frame=frame, brief=brief, host=host)
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    files = selection.save_source(root, verify)
    converted = convert(root, target, selection, verify, files) if target is not None else None
    summary = dict(
        schema="bsa.model-exchange/1",
        target=target,
        conversion=converted,
        **selection.summary(),
        scope="Replay covers recorded fields. Native detailing, analysis readiness and drawing acceptance require separate checks.",
    )
    record(root, "report.json", dict(summary, files=files), verify)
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
