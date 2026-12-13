"""Mechanically alter three copies of the development rig. Use only with trusted local job files."""

import argparse
import json
from pathlib import Path
from hashlib import sha256
import shutil
from bsa import revit_batch
from bsa.plant import native, readback

BODY = r"""def fault(doc, ids, kind):
    def edit():
        if kind=="break":
            term=placed(doc.GetElement(ids["S11"]))[0]
            end=next(q for q in term.AllRefs if q.ConnectorType==DB.ConnectorType.End and mark(q.Owner)=="BS11")
            term.DisconnectFrom(end)
        elif kind=="swap":
            a=doc.GetElement(ids["S11"])
            b=doc.GetElement(ids["S21"])
            left=a.LookupParameter("Design airflow")
            right=b.LookupParameter("Design airflow")
            q1,q2=left.AsDouble(),right.AsDouble()
            left.Set(q2)
            right.Set(q1)
        elif kind=="label":
            for note in collect(doc, DB.TextNote):
                if note.Text.startswith("S11 "):
                    note.Text="S11   D450\r1111 m3/h"
        doc.Regenerate()
    transaction(doc,"Control",edit)
def run():
    results={}
    for kind in ["break","label","swap"]:
        original=app.OpenDocumentFile(JOB["copy"])
        target=os.path.join(folder,kind+".rvt")
        try:
            fault(original,JOB["ids"],kind)
            original.SaveAs(target)
        finally:original.Close(False)
        reopened=app.OpenDocumentFile(target)
        try:results[kind]=inspect(reopened,JOB["ids"])
        finally:reopened.Close(False)
    return results

try:result=run()
except Exception:result={"error":traceback.format_exc()}
with open(JOB["output"]+".tmp","w",encoding="utf8") as fp:json.dump(result,fp)
os.rename(JOB["output"]+".tmp",JOB["output"])
"""


def load(p):
    return json.loads(p.read_bytes())


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def run(model, brief, bundle, out, revit, runner):
    m, b = load(model), load(brief)
    p = load(bundle / "plan.json")
    data = load(bundle / "reopened.json")
    expected = load(bundle / "issue.json")["sha256"]
    for k, f in [
        ("Revit", bundle / "Air.rvt"),
        ("Model", model),
        ("Brief", brief),
        ("Proposal", bundle / "plan.json"),
    ]:
        if digest(f) != expected[k]:
            raise ValueError("Check " + k)
    if m["building"] != "118861198":
        raise ValueError("Only the development control fixture is supported")
    readback.audit(m, b, p, data)
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    copy = out / "Control.rvt"
    shutil.copyfile(bundle / "Air.rvt", copy)
    job = dict(
        ids={k: item["uid"] for k, item in data["items"].items()},
        output=str(out / "receipt.json"),
        copy=str(copy),
    )
    source = Path(native.__file__).with_name("_revit.py").read_text(encoding="utf8")
    prefix, sep, _ = source.partition("def run():")
    if not sep:
        raise ValueError("Check host version")
    proc = revit_batch.start(out / "host", revit, runner, job, prefix + BODY)
    try:
        observed = revit_batch.wait(out / "receipt.json", proc)
    finally:
        status = revit_batch.wait_for_exit(proc, timeout=120)
    if (
        digest(copy) != expected["Revit"]
        or digest(bundle / "Air.rvt") != expected["Revit"]
    ):
        raise ValueError("Baseline changed")
    checks = {
        "break": ["S11 / physical break", "BS11 / physical break"],
        "label": ["S11 / annotation missing"],
        "swap": ["BS11 / duct duty", "BS21 / duct duty"],
    }
    results = {}
    for k, messages in checks.items():
        r = observed[k]
        items = r["items"]
        if k == "swap" and (
            abs(items["VS2"]["q"] - data["items"]["VS2"]["q"]) > 0.1
            or any(
                abs(items[a]["q"] - data["items"][other]["q"]) > 0.1
                for a, other in (("BS11", "BS21"), ("BS21", "BS11"))
            )
        ):
            raise ValueError("Swap did not preserve total or exchange terminal duties")
        try:
            readback.audit(m, b, p, r)
        except ValueError as exc:
            if not all(t in str(exc) for t in messages):
                raise
            results[k] = dict(
                messages=messages,
                duct_m3h={x: round(items[x]["q"], 2) for x in ("VS2", "BS11", "BS21")},
                model=digest(out / (k + ".rvt")),
            )
        else:
            raise ValueError("Control incorrectly accepted " + k)
    proof = dict(baseline=expected["Revit"], revit_exit=status, controls=results)
    (out / "controls.json").write_text(json.dumps(proof, indent=2), encoding="utf8")
    return proof


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("model", "brief", "bundle", "out", "revit", "runner"):
        parser.add_argument("--" + key, type=Path, required=True)
    print(run(**vars(parser.parse_args())))
