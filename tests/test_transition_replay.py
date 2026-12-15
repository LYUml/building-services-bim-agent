"""Opt-in fault injection on a private copy of a previously staged air network."""

import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from bsa import revit_batch, revit_services
from bsa.module_contract import read_json
from bsa.source_refs import file_hash

# Delete only the *marks* of previously recorded secondary fittings in a test copy.
# No author, designer or recovery code runs under the fixture's edit permission.
OMIT = """
import os, traceback
from System import Int64
from Autodesk.Revit import DB
app = __revit__.Application
try:
    if app.Documents.Size or __revit__.ActiveUIDocument is not None:
        raise ValueError("Dedicated process required")
    doc = app.OpenDocumentFile(JOB["model"])
    try:
        if (doc.IsFamilyDocument or doc.IsWorkshared or doc.IsModelInCloud
            or doc.IsReadOnly or os.path.normcase(doc.PathName) != os.path.normcase(JOB["model"])):
            raise ValueError("Expected a local test copy")
        tx = DB.Transaction(doc,"Controlled omission of secondary duct marks")
        tx.Start()
        try:
            for uid, original in JOB["marks"].items():
                e = doc.GetElement(uid)
                if (e is None or int(e.Category.Id.Value) != int(DB.BuiltInCategory.OST_DuctFitting)
                    or e.MEPModel.PartType != DB.PartType.Transition):
                    raise ValueError("Expected a native duct transition")
                field = e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
                if not field or field.AsString() != original or not field.Set(""):
                    raise ValueError("Wrong original mark")
            if tx.Commit() != DB.TransactionStatus.Committed:
                raise ValueError("Test transaction rolled back")
        finally:
            if tx.GetStatus() == DB.TransactionStatus.Started:
                tx.RollBack()
        doc.Save()
        answer = dict(omitted=len(JOB["marks"]), probe=Int64(9007199254740993),
                      ids=[doc.GetElement(uid).Id.Value for uid in JOB["marks"]])
    finally:
        doc.Close(False)
except Exception:
    answer = dict(error=traceback.format_exc())
write_native_receipt(JOB["output"], answer)
"""


@pytest.mark.skipif(
    not os.environ.get("BSA_TEST_TRANSITION_CASE"),
    reason="Needs a private staged reconciliation containing native secondary duct transitions",
)
def test_restore_missing_transition_marks(tmp_path, monkeypatch):
    root = Path(os.environ["BSA_TEST_TRANSITION_CASE"]).resolve()
    revit = os.environ["BSA_TEST_REVIT"]
    runner = os.environ["BSA_TEST_PYREVIT"]
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    source = root / "before/submitted.rvt"
    record = read_json(root / "reconcile.json")
    original = record["before"]["sha256"]
    assert file_hash(source) == original
    assert (
        record["staging"] and file_hash(root / "Duties.json") == record["duties_sha256"]
    )
    secondary = read_json(root / "connections/work/edit.json")["secondary"]
    expected = {r["uid"]: r["id"] for r in secondary}
    assert expected and len(expected) == len(secondary)
    test = tmp_path / "Omitted.rvt"
    shutil.copyfile(source, test)
    assert file_hash(test) == original
    result = tmp_path / "omitted.json"
    proc = revit_batch.start(
        tmp_path / "host",
        revit,
        runner,
        dict(model=str(test), output=str(result), marks=expected),
        OMIT,
    )
    try:
        evidence = revit_batch.wait(result, proc)
        assert evidence["omitted"] == len(expected)
        assert evidence["probe"] == 9007199254740993
        assert all(type(n) is int and n > 0 for n in evidence["ids"])
        assert len(set(evidence["ids"])) == len(expected)
    finally:
        revit_batch.wait_for_exit(proc, timeout=120)
    stamp = file_hash(test)
    assert stamp != original
    duties = tmp_path / "schedule.json"
    revit_services.write(
        duties, dict(read_json(root / "Duties.json"), model_sha256=stamp)
    )
    out = tmp_path / "review"
    status = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            "from bsa.cli import main; raise SystemExit(main())",
            "coordination",
            "reconcile-airflow",
            str(test),
            str(duties),
            "--stage-presets",
            "--out",
            str(out),
            "--revit",
            revit,
            "--runner",
            runner,
        ],
        capture_output=True,
    )
    assert file_hash(source) == original and file_hash(test) == stamp
    assert status.returncode == 2 and (out / "reconcile.json").is_file(), status.stderr[
        -1100:
    ]
    review = read_json(out / "reconcile.json")
    assert review["status"] == "review" and not (out / "Air.rvt").exists()
    assert review.get("verified_transition_marks") == len(expected), review.get(
        "reason"
    )
    assert review["before"]["transition_candidates"] == len(expected)
    assert review["after"]["unmarked"] == record["before"]["unmarked"]
    assert review["after"]["open_ports"] == record["after"]["open_ports"]
    for key in ("presets", "closed_disagreements", "traced", "remaining_components"):
        assert review[key] == record[key]
    actual = read_json(out / "after/services.json")
    assert {
        e["unique_id"]: e["mark"]
        for e in actual["elements"]
        if e["unique_id"] in expected
    } == expected
