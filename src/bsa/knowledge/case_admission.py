"""Rebuild a scoped air-design decision from saved evidence before each use."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from bsa import air_design_review as air
from bsa import workspace
from bsa.project_inputs import relative_file
from bsa.source_refs import file_hash
from bsa.storey_issue import write
from . import case_store
from .case_features import revit_features


def normalize(data):
    """Project a native air capture into the case inventory without guessing floor names."""
    rooms = [dict(r, level=None) for r in data["architecture"]["rooms"]]
    elements = []
    for e in data["elements"]:
        ports = [dict(p, connector_type="Curve" if e["category"] == "OST_DuctCurves" and p["id"] > 1
                      else "End") for p in e["ports"]]
        elements.append(dict(e, ports=ports, point_mm=e.get("xyz_mm"), type=e.get("type_id")))
    return dict(rooms=rooms, elements=elements, sheets=[])


def assess(brief, folder):
    if (folder / "pressure.json").exists():
        raise ValueError("This admission profile requires native critical sections")
    spec = air.read(brief)
    if spec.get("complete_supply_coverage") is not True or spec.get("require_pressure") is not True:
        raise ValueError("Reviewed references require complete downstream coverage and pressure checks")
    report = air.run(brief, [folder])
    case, = report["cases"]
    issues = [f for f in case["findings"] if f["status"] != "pass"]
    if case["pressure"]["status"] != "pass":
        issues.append(dict(check="pressure", status=case["pressure"]["status"], evidence=case["pressure"]))
    data, capture = air.read_case(folder)
    if capture["observed_sha256"] != case["observation_sha256"]:
        raise ValueError("Reopened observation changed during assessment")
    raw = normalize(data)
    features = revit_features(raw)
    accepted = {}
    for number, binding in spec["rooms"].items():
        candidates = [r for r in features["rooms"] if r["number"] == number and
                      (not binding.get("room_uid") or r["uid"] == binding["room_uid"])]
        if len(candidates) != 1 or candidates[0]["geometry"] == "missing_or_ambiguous":
            issues.append(dict(check="unique_room_geometry", room=number, status="pending"))
            continue
        room = candidates[0]
        terminals = [t for t in room["terminals"] if t["system"] == "SupplyAir"]
        marks = binding["terminals"]
        if (sorted(t["mark"] or "" for t in terminals) != sorted(marks) or
                any(t["uid"] != case["components"].get(t["mark"], {}).get("uid") or
                    t["connection"] != "reciprocal_contact" or not (t["flow_l_s"] or 0) > 0
                    for t in terminals)):
            issues.append(dict(check="unique_room_supplies", room=number, status="pending"))
            continue
        accepted[room["uid"]] = dict(number=number, terminals=marks, discharge=binding["discharge"])
    status = air.status([case, *issues])
    review = dict(status=status, findings=issues, scope=spec["scope"], brief_sha256=report["brief_sha256"],
                  reviewed_rooms=accepted if status == "pass" else {}, observation_sha256=case["observation_sha256"],
                  model_sha256=case["model_sha256"], link_sha256=case["link_sha256"],
                  scoped_metrics=case["metrics"], critical_drop_pa=case["pressure"].get("critical_drop_pa"),
                  method=case["pressure"].get("method"), design_accepted=False)
    return review, raw, features, capture


def copy_brief(brief, dest):
    """Copy just the bound JSON inputs into an isolated basis directory."""
    spec = air.read(brief)
    refs = [spec["duty_source"], *spec.get("service_by_equipment", {}).values()]
    if spec.get("service_requirement"):
        refs.append(spec["service_requirement"])
    for ref in refs:
        name = Path(ref["file"])
        if name.anchor or ".." in name.parts or name.suffix.lower() != ".json":
            raise ValueError("Admission requires local JSON references under the brief directory")
        source = relative_file(brief.parent, ref["file"])
        if file_hash(source) != ref["sha256"]:
            raise ValueError("Changed admission source")
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copyfile(source, target)
    target = dest / brief.name
    if target.exists():
        raise ValueError("A brief cannot be its own admission evidence")
    shutil.copyfile(brief, target)
    return target


def admit(capture, brief, out, project, source, rights="local-authorized"):
    capture, brief, out = (Path(p).resolve() for p in (capture, brief, out))
    project = case_store.project_key(project)
    if (not all(workspace.allowed(p) for p in (capture, brief)) or not workspace.intake_output(out)
            or out.exists() or rights not in case_store.RIGHTS or not isinstance(source, str)
            or not 1 <= len(source.strip()) <= 500):
        raise ValueError("Select authorised local evidence, attribution and a fresh case directory")
    result, raw, features, receipt = assess(brief, capture)
    if result["status"] != "pass":
        return dict(result, published=False)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "record"
        (folder / "source").mkdir(parents=True)
        inputs = {}
        for key in ("model", "link"):
            path = relative_file(capture, receipt[key])
            if path.name in inputs or path.suffix.lower() != ".rvt":
                raise ValueError("Expected two distinct Revit project files")
            inputs[path.name] = receipt[key + "_sha256"]
            shutil.copyfile(path, folder / "source" / path.name)
            receipt[key] = "source/" + path.name
        shutil.copyfile(capture / "reopened.json", folder / "reopened.json")
        write(folder / "capture.json", receipt)
        write(folder / "native.json", raw)
        copied = copy_brief(brief, folder / "basis")
        proof = dict(brief=copied.name, capture_sha256=file_hash(folder / "capture.json"), review=result)
        evidence = dict(files=inputs, application=receipt["application"], revit_exit_code=receipt["revit_exit_code"],
                        observation_sha256=file_hash(folder / "native.json"), admission=proof)
        case_store.publish(folder, project, rights, source, evidence, features, write=write)
        case_store.load(folder, replay=replay)
        if out.exists():
            raise ValueError("Case output already exists")
        folder.rename(out)
    return dict(result, published=True, receipt=str(out / "case.json"))


def replay(folder, evidence, index):
    proof = evidence["admission"]
    root = folder / "basis"
    if root.resolve() != root or file_hash(case_store.checked_file(folder, "capture.json")) != proof["capture_sha256"]:
        raise ValueError("Changed review evidence")
    brief = case_store.checked_file(root, proof["brief"])
    result, raw, fresh, receipt = assess(brief, folder)
    files = {Path(receipt[k]).name: receipt[k + "_sha256"] for k in ("model", "link")}
    if (result["status"] != "pass" or result != proof["review"] or files != evidence["files"]
            or fresh["rooms"] != index["rooms"] or raw != air.read(folder / "native.json")):
        raise ValueError("Stored case no longer agrees with the scoped native review")
    return result
