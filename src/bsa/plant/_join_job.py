"""Private standalone writer. Reopen verification runs in a separate host."""
# ruff: noqa: F821

import json
import traceback

try:
    app = __revit__.Application
    if app.Documents.Size or __revit__.ActiveUIDocument is not None:
        raise ValueError("Need a dedicated idle host")
    doc = app.OpenDocumentFile(JOB["model"])
    try:
        if (
            doc.IsFamilyDocument
            or doc.IsModelInCloud
            or doc.IsWorkshared
            or doc.IsReadOnly
            or os.path.normcase(doc.PathName) != os.path.normcase(JOB["model"])
        ):
            raise ValueError("Expected the approved local working copy")
        result = install(doc, JOB["joints"])
        doc.Save()
    finally:
        doc.Close(False)
except Exception:
    result = dict(error=traceback.format_exc())
with open(JOB["output"] + ".tmp", "w", encoding="utf8") as fp:
    json.dump(result, fp, allow_nan=False)
os.rename(JOB["output"] + ".tmp", JOB["output"])
