"""Persist case manifests and verify local files before replaying any review."""

from pathlib import Path
import re

from bsa import workspace
from bsa.module_contract import read_json
from bsa.source_refs import file_hash
from .sample_catalogue import SAMPLES, attribution

RIGHTS = ("local-authorized", "host-sample", "CC-BY-4.0")
SCHEMA = "bsa.model-case/1"


def project_key(project):
    if not isinstance(project, str) or not re.fullmatch(r"[\w.-]{1,96}", project):
        raise ValueError("Use a stable project key across all disciplines and revisions")
    return project.casefold()


def sample_identity(evidence):
    return next(((family, path) for family, path, digest in SAMPLES.values()
                 if digest in evidence["files"].values()), None)


def publish(out, project, rights, source, evidence, features, *, write):
    network = features.pop("network")
    identity = sample_identity(evidence)
    if identity:
        source = attribution(*identity)
        rights = "CC-BY-4.0"
    write(out / "network.json", network)
    write(out / "rooms.json", features)
    hashes = {name: file_hash(out / name) for name in ("rooms.json", "network.json")}
    if "observation_sha256" in evidence:
        hashes["native.json"] = evidence["observation_sha256"]
    receipt = dict(schema=SCHEMA, project=project, sample_family=identity[0] if identity else None,
                   rights=rights, attribution=source.strip(), counts=features["counts"], evidence=evidence,
                   data_sha256=hashes, network_basis=network["basis"], design_accepted=False)
    write(out / "case.json", receipt)
    return dict(receipt=str(out / "case.json"), **receipt)


def checked_file(folder, name):
    path = folder / name
    if not name or Path(name).name != name or path.resolve().parent != folder or not path.is_file():
        raise ValueError("Expected a local case file inside the selected directory")
    return path


def load(folder, *, replay):
    folder = Path(folder).resolve()
    if not workspace.allowed(folder):
        raise ValueError("Case folder outside project")
    case = read_json(checked_file(folder, "case.json"))
    if case["schema"] != SCHEMA or case["rights"] not in RIGHTS:
        raise ValueError("Unknown case schema or rights")
    project_key(case["project"])
    evidence = case["evidence"]
    required = {"rooms.json", "network.json"}
    if "observation_sha256" in evidence:
        required.add("native.json")
        if evidence["revit_exit_code"] != 0 or case["data_sha256"].get("native.json") != evidence["observation_sha256"]:
            raise ValueError("Invalid Revit receipt")
    if set(case["data_sha256"]) != required or not evidence["files"]:
        raise ValueError("Incomplete model case")
    identity = sample_identity(evidence)
    if identity:
        # A re-labelled receipt cannot bypass the cross-discipline exclusion or attribution.
        case.update(sample_family=identity[0], rights="CC-BY-4.0", attribution=attribution(*identity))
    source = folder / "source"
    if source.resolve() != source:
        raise ValueError("Case sources must be local")
    for root, hashes in ((source, evidence["files"]), (folder, case["data_sha256"])):
        for name, expected in hashes.items():
            if file_hash(checked_file(root, name)) != expected:
                raise ValueError("Stale case evidence: " + name)
    features = read_json(folder / "rooms.json")
    if features["counts"] != case["counts"]:
        raise ValueError("Case counts disagree")
    for room in features["rooms"]:
        room.pop("review", None)
        room.pop("layout_evidence", None)
    if "admission" in evidence:
        result = replay(folder, evidence, features)
        for room in features["rooms"]:
            if room["uid"] in result["reviewed_rooms"]:
                room["review"] = result
    return dict(case, rooms=features["rooms"], ifc_project=features.get("ifc_project"), directory=folder.name)
