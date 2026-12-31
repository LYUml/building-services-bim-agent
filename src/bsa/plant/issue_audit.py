"""Read-only release gate between native authoring and simulation or plotting."""

from bsa import revit_services
from bsa.source_refs import file_hash

from . import service_capture
from .review_evidence import bind_previous as bind_previous, certificate as certificate
from .service_topology import AIR_TYPES as AIR_TYPES, PIPE_TYPES as PIPE_TYPES, intended as intended
from .native_checks import duty as duty, room_settings as room_settings, verify as verify


def run(plan, model, folder, revit, runner, *, source=None):
    folder.mkdir()
    evidence = revit_services.observe(model, folder, revit, runner)
    result = dict(
        native=evidence,
        status="review",
        design_accepted=False,
        source_sha256=source,
        author_sha256=file_hash(folder.parent / "reopened.json"),
    )
    try:
        if evidence["sha256"] != file_hash(model):
            raise ValueError("Reopened issue changed or host did not exit cleanly")
        graph = service_capture.reports(folder, evidence)
        capture = service_capture.read(folder / "services.json", evidence["capture_sha256"])
        result.update(verify(plan, capture, graph), status="verified")
    except ValueError as error:
        result["reason"] = str(error)
        raise
    finally:
        revit_services.write(folder / "check.json", result)
    return result
