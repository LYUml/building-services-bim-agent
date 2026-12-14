"""Inject three independent faults in a fresh, disposable copy of the court regression."""

from pathlib import Path
import argparse
from hashlib import sha256
import json
import shutil

from bsa import revit_batch


COMMAND = """
import json
import os
import traceback
from Autodesk.Revit import DB

def write_copy():
    app = __revit__.Application
    if app.Documents.Size or __revit__.ActiveUIDocument is not None:
        raise ValueError("Dedicated empty host required")
    doc = app.OpenDocumentFile(JOB["model"])
    try:
        if (doc.IsFamilyDocument or doc.IsModelInCloud or doc.IsWorkshared
                or os.path.normcase(doc.PathName)!=os.path.normcase(JOB["model"])):
            raise ValueError("Wrong development copy")
        def mark(e):
            p=e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
            return p.AsString() if p and p.HasValue else None
        def part(name):
            element = doc.GetElement(JOB["targets"][name])
            if element is None or mark(element)!=name:
                raise ValueError("Missing test item "+name)
            return element
        supply, extract, main = part("S001A"), part("E002A"), part("MS002A")
        tx=DB.Transaction(doc,"Controlled native fault regression")
        tx.Start()
        try:
            duty=supply.LookupParameter("Design airflow")
            if not duty or duty.IsReadOnly or not duty.Set(0.0):
                raise ValueError("Test duty unchanged")
            end,=list(extract.MEPModel.ConnectorManager.Connectors)
            mate,=[r for r in end.AllRefs if r.Owner.Id!=extract.Id and r.ConnectorType==DB.ConnectorType.End]
            end.DisconnectFrom(mate)
            ids=DB.ElementTransformUtils.CopyElement(doc,main.Id,DB.XYZ(0,0,0.05/0.3048))
            copy,=[doc.GetElement(i) for i in ids if isinstance(doc.GetElement(i),DB.Mechanical.Duct)]
            copy.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).Set("Offset")
            doc.Regenerate()
            if tx.Commit()!=DB.TransactionStatus.Committed:
                raise ValueError("Controlled faults did not commit")
        finally:
            if tx.GetStatus()==DB.TransactionStatus.Started:
                tx.RollBack()
        if os.path.normcase(doc.PathName)!=os.path.normcase(JOB["model"]):
            raise ValueError("Wrong save location")
        doc.Save()
        return dict(edited=["S001A","E002A","MS002A","Offset"])
    finally:
        doc.Close(False)

try:
    result=write_copy()
except Exception:
    result=dict(error=traceback.format_exc())
with open(JOB["output"]+".part","w",encoding="utf8") as dst:
    json.dump(result,dst)
os.rename(JOB["output"]+".part",JOB["output"])
"""


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def prepare(folder, revit, runner):
    from check_court import verify

    result = verify(folder)
    source = folder / "issue/Air.rvt"
    items = json.loads((folder / "read/services.json").read_bytes())["elements"]
    targets = {}
    for name in ("S001A", "E002A", "MS002A"):
        (uid,) = [x["unique_id"] for x in items if x["mark"] == name]
        targets[name] = uid
    key = result["evidence"]["model_sha256"]
    dest = folder / "faults"
    dest.mkdir()
    model = dest / "Faults.rvt"
    shutil.copyfile(source, model)
    if digest(model) != key:
        raise ValueError("Wrong source copy")
    output = dest / "result.json"
    proc = revit_batch.start(
        dest / "host",
        revit,
        runner,
        dict(model=str(model), output=str(output), targets=targets),
        COMMAND,
    )
    try:
        revit_batch.wait(output, proc)
    finally:
        revit_batch.wait_for_exit(proc, timeout=120)
    if digest(source) != key or digest(model) == key:
        raise ValueError("Unexpected Revit file hashes")
    return model


def verify_faults(folder):
    from check_court import verify

    verify(folder)

    def require(value, label):
        if not value:
            raise ValueError("Native fault regression failed at " + label)

    def read(folder, source):
        receipt = json.loads((folder / "reopen.json").read_bytes())["model"]
        require(
            receipt["sha256"] == digest(source) == digest(folder / "submitted.rvt"),
            "model",
        )
        key = digest(folder / "services.json")
        require(receipt["capture_sha256"] == key, "capture")

        def report(name, stem):
            path = folder / name
            data = json.loads(path.read_bytes())
            require(
                digest(path) == receipt[stem + "_sha256"]
                and data["capture_sha256"] == key,
                name,
            )
            return data

        return (
            receipt,
            report("physical-paths.json", "paths"),
            report("service-intersections.json", "interference"),
        )

    base, clean, axes = read(folder / "trace", folder / "issue/Air.rvt")
    fault, bad, moved = read(folder / "diagnosis", folder / "faults/Faults.rvt")
    require(base["sha256"] != fault["sha256"], "separate model")
    require(base["revit_exit_code"] == fault["revit_exit_code"] == 0, "Revit exit")
    require(
        not clean["faults"]
        and not clean["pending"]
        and not axes["overlaps"]
        and not axes["skipped"],
        "original",
    )
    require(
        clean["reciprocal_pairs"] == 24
        and clean["terminal_ports"] == bad["terminal_ports"] == 4,
        "inventory",
    )
    pairs = {x["terminal"]["mark"]: x["equipment"]["mark"] for x in clean["paths"]}
    require(
        pairs
        == {"S001A": "AH01W", "E001A": "AH01W", "S002A": "AH02W", "E002A": "AH02W"},
        "original destinations",
    )
    require(
        all(abs(x["duty_m3h"] - 360) < 0.1 for x in clean["paths"]), "original duties"
    )
    require(
        fault["open_ports"] == 4 and bad["reciprocal_pairs"] == 23, "open connectors"
    )
    require(
        any(x["mark"] == "S001A" and x.get("m3h") == 0 for x in bad["faults"]),
        "zero supply",
    )
    require(
        any(x["mark"] == "E002A" and x.get("references") == 0 for x in bad["faults"]),
        "disconnected extract",
    )
    require(
        any(set(x["marks"]) == {"MS002A", "Offset"} for x in moved["overlaps"]),
        "overlap",
    )
    remaining = {x["terminal"]["mark"]: x["equipment"]["mark"] for x in bad["paths"]}
    require(
        remaining.get("E001A") == "AH01W"
        and remaining.get("S002A") == "AH02W"
        and "E002A" not in remaining,
        "retained destinations",
    )
    return dict(
        original=base["sha256"],
        copy=fault["sha256"],
        retained=remaining,
        findings=len(bad["faults"]),
        pending=len(bad["pending"]),
    )


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("folder", type=Path)
    cmd.add_argument("--check", action="store_true")
    cmd.add_argument("--revit", type=Path)
    cmd.add_argument("--runner", type=Path)
    args = cmd.parse_args()
    if args.check:
        print(json.dumps(verify_faults(args.folder.resolve()), indent=2))
    elif args.revit and args.runner:
        print(prepare(args.folder.resolve(), args.revit, args.runner))
    else:
        cmd.error("provide --revit and --runner to create the disposable copy")
