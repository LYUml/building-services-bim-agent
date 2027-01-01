"""Private, independently replaceable cases. The case.json receipt is published last."""
from pathlib import Path
import shutil

from bsa import workspace
from bsa.module_contract import read_json
from bsa.source_refs import file_hash
from . import case_store
from .case_store import (
    RIGHTS as RIGHTS, SCHEMA as SCHEMA, checked_file as checked_file,
    project_key as project_key, sample_identity as sample_identity,
)
from .sample_catalogue import SAMPLES as SAMPLES, attribution as attribution

def extract(model, out, project, rights, source, *, architecture=None, revit=None, runner=None):
    from .case_features import ifc_features, revit_features

    model, out = Path(model).resolve(), Path(out).resolve()
    link = Path(architecture).resolve() if architecture else None
    project = project_key(project)
    if rights not in RIGHTS or not isinstance(source, str) or not 1 <= len(source.strip()) <= 500:
        raise ValueError("Declare source attribution and local use rights")
    if not workspace.intake_output(out) or out.exists():
        raise ValueError("Select a fresh case directory in the project")
    for path in [model, link] if link else [model]:
        if not workspace.allowed(path) or not path.is_file():
            raise ValueError("Select existing project model files")
    kind = model.suffix.lower()
    if kind not in (".rvt", ".ifc") or (link and kind != ".rvt"):
        raise ValueError("Use a saved RVT with optional architectural RVT, or one IFC")
    out.mkdir(parents=True)
    if kind == ".rvt":
        from .native import capture
        evidence = capture(model, link, out, revit, runner)
        observed = read_json(out / "native.json")
        features = revit_features(observed)
    else:
        folder = out / "source"
        folder.mkdir()
        original = file_hash(model)
        local = folder / model.name
        shutil.copyfile(model, local)
        if file_hash(local) != original:
            raise ValueError("IFC changed during copy")
        features = ifc_features(local)
        if file_hash(model) != original or file_hash(local) != original:
            raise ValueError("IFC changed during extraction")
        evidence = dict(files={model.name: original}, application="IfcOpenShell 0.8.5")
    return publish(out, project, rights, source, evidence, features)


def publish(out, project, rights, source, evidence, features):
    from bsa.storey_issue import write
    return case_store.publish(out, project, rights, source, evidence, features, write=write)


def load(folder):
    from .case_admission import replay
    return case_store.load(folder, replay=replay)


def verify(folder):
    record = load(folder)
    record.pop("rooms")
    return dict(record, integrity_pass=True, design_accepted=False)


def inspect(folder, *, section="rooms", uid=None, offset=0, limit=20):
    """Read a bounded page. A UID selects a room's terminals or a member's direct edges."""
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("Use a nonnegative offset and a page of 1–50 records")
    if section not in ("rooms", "terminals", "sheets", "members", "edges", "exceptions"):
        raise ValueError("Unknown inspection section")
    if uid and section not in ("terminals", "edges"):
        raise ValueError("Use a room UID for terminals or a member UID for edges")
    folder = Path(folder).resolve()
    record = load(folder)
    if section == "exceptions":
        from .case_exceptions import exceptions
        rows = exceptions(folder, record)
    elif section == "rooms":
        rows = [dict({k: v for k, v in r.items() if k != "terminals"}, terminal_count=len(r["terminals"]))
                for r in record["rooms"]]
    elif section == "sheets":
        rows = read_json(folder / "rooms.json")["sheets"]
    elif section == "terminals":
        if uid and uid not in {r["uid"] for r in record["rooms"]}:
            raise ValueError("Unknown room UID")
        rows = [dict(t, room_uid=r["uid"]) for r in record["rooms"] if not uid or r["uid"] == uid
                for t in r["terminals"]]
    else:
        network = read_json(folder / "network.json")
        if section == "members":
            rows = network["elements"]
        else:
            if uid and uid not in {e["uid"] for e in network["elements"]}:
                raise ValueError("Unknown member UID")
            rows = [e for e in network["edges"] if not uid or uid in e["owners"]]
    return dict(project=record["project"], section=section, offset=offset, total=len(rows),
                records=rows[offset:offset+limit], source=record["evidence"]["files"],
                basis=record["network_basis"], design_accepted=False)
