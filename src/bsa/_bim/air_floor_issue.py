"""Issue and revise a saved mechanical floor, including model-bound native sheets."""
import math
import hashlib
import json
import os
from pathlib import Path

from . import air_floor_change, air_floor_duties, air_floor_notes, revit_batch, storey_issue, storey_rooms, work_area, workspace
from .source_refs import file_hash
from .storey_sheet_check import verify


def local_rvt(folder, name):
    path = (folder/name).resolve()
    if path.parent != folder or path.suffix.lower() != ".rvt" or not path.is_file():
        raise ValueError("Expected a local RVT filename in the specified project folder")
    return path


def previous(root):
    report = storey_issue.read(root/"air-issue.json")
    if report.get("status")!="pass" or not report.get("saved_closed_reopened"):
        raise ValueError("A reopened and accepted prior issue is required")
    snapshot = root/"order.json"
    if (snapshot.exists() or report.get("order_snapshot")) and (
            snapshot.is_symlink() or not snapshot.is_file() or file_hash(snapshot)!=report["order_sha256"]):
        raise ValueError("The prior work order no longer matches the issue")
    model = local_rvt(root/"model",report["model_file"])
    if file_hash(model)!=report["model_sha256"]:
        raise ValueError("The saved model differs from the prior issue")
    return report, model


def plan(inventory, recognized, out, order, ink_tree=None):
    from .air_floor_labels import layout
    work = storey_issue.make_work(inventory,recognized,out)
    terminal = next(e for e in inventory["elements"] if e["uid"]==order["terminal"]["uid"])
    cells = storey_issue.storey_schedule.printed(storey_issue.schedule_member(terminal))
    x,y = terminal["path_mm"][0][:2]
    work["notes"].append(dict(key="terminal-"+terminal["uid"],xy_mm=[x,y],leader_mm=[x,y],
                              text="SA {}   {} mm\r{} L/s".format(terminal["mark"],cells[1],cells[2])))
    work["compact_floor"] = True
    layout(work, inventory, order, ink_tree)
    return work


def note_index(sheets, work):
    sheet = next(s for s in sheets if s["number"]==work["plan_sheet"])
    view = sheet["plans"][0]
    clean = lambda s:s.strip().replace("\r\n","\n").replace("\r","\n")
    notes = {}
    for spec in work["notes"]:
        found = [n for n in view["notes"] if clean(n["text"])==clean(spec["text"])
                 and math.dist(n["xy_mm"][:2],spec["xy_mm"])<=.1]
        if len(found)!=1:
            raise ValueError("Could not bind the issued text note to "+spec["key"])
        notes[spec["key"]] = dict(uid=found[0]["uid"],text=found[0]["text"])
    return dict(plan_id=view["id"],notes=notes,sheets=[dict(id=s["id"],uid=s["uid"]) for s in sheets],
                viewports=[dict(uid=p["uid"],viewport_uid=p["viewport_uid"],scale=p["scale"]) for p in sheet["plans"]])


def coordinate_labels(work, measured, inventory, recognized, out, order, autocad):
    import ezdxf
    from . import cad_intake, storey_plan_ink
    [source] = (out/"provisional").glob("*.dwg")
    dxf = cad_intake.export_dwg(source,out/"plan-readback",autocad)
    tree, stats = storey_plan_ink.read(ezdxf.readfile(dxf).modelspace(),work["notes"])
    final = plan(inventory,recognized,out,order,tree)
    final["duty_block"] = work["duty_block"]
    changes = []
    for a,b in zip(work["notes"],final["notes"],strict=True):
        key=a["key"]
        if b["key"]!=key or a["text"]!=b["text"]:
            raise ValueError("Repositioning cannot change the label register")
        if a!=b:
            changes.append(dict(b,uid=measured["notes"][key]["uid"],before=a))
    return final, dict(curves=stats,changes=changes,dwg_sha256=file_hash(source),readback_sha256=file_hash(dxf))

def run(order_file, models, out, *, revit, runner, autocad, prior=None):
    order_file, models, out = (Path(p).resolve() for p in (order_file,models,out))
    if not workspace.allowed(order_file) or not workspace.intake_output(out):
        raise ValueError("Select a project work order and fresh issue directory")
    order_bytes = order_file.read_bytes()
    order_digest = hashlib.sha256(order_bytes).hexdigest()
    order = json.loads(order_bytes.decode("utf-8-sig"))
    air_floor_change.validate(order)
    if "supply_path" in order:
        from .air_supply_route import passages
        passages(order)
    source = local_rvt(models,order["model"])
    link = local_rvt(models,order["link"])
    samples = Path(revit).resolve().parent/"Samples"
    if not workspace.allowed(models) and models!=samples:
        raise ValueError("Select project models or the installed Revit sample directory")
    if source==link or order["files"]!={p.name:file_hash(p) for p in (source,link)}:
        raise ValueError("The original project model and architecture must match the floor order")
    parent = None
    if prior is not None:
        prior = Path(prior).resolve()
        if not workspace.allowed(prior):
            raise ValueError("Select a prior issue inside the project")
        parent, source = previous(prior)
        if (parent["original_sha256"]!=order["files"][order["model"]] or
                parent["link_sha256"]!=order["files"][order["link"]] or parent["level_id"]!=order["level_id"]):
            raise ValueError("The previous issue belongs to a different floor or project")
        link = local_rvt(source.parent,order["link"])
        if file_hash(link)!=parent["link_sha256"]:
            raise ValueError("The previous architectural link has changed")
    out.mkdir(parents=True,exist_ok=False)
    order_snapshot = out/"order.json"
    with order_snapshot.open("xb") as stream:
        stream.write(order_bytes)
    folder = out/"model"
    folder.mkdir()
    import shutil
    model = folder/order["model"]
    shutil.copyfile(source,model)
    staged_input = model.lstat()
    shutil.copyfile(link,folder/link.name)
    index = out/"selection.json"
    storey_issue.write(index,dict(level=order["level"],level_id=order["level_id"],members={}))
    job = storey_issue.job_paths(out,model,folder/link.name,index,"issue")
    if "supply_path" in order:
        job["supply_equipment"]=order["supply_path"]["equipment"]["uid"]
    job.update(air_order=True,target_terminal=order["terminal"]["uid"],correction=str(out/"correction.json"),modified=str(out/"corrected-inventory.json"),
               prior_sheets=parent["sheet_identity"] if parent else None)
    (out/"plots").mkdir()
    (out/"provisional").mkdir()
    job.update(work=str(out/"provisional-plan.json"),preview_dir=str(out/"provisional"),
               preview=str(out/"provisional-sheets.json"),label_decision=str(out/"label-review.json"))
    extra = Path(__file__).with_name("native_air_change.py").read_text(encoding="utf-8")
    proc = revit_batch.start(out/"host",revit,runner,job,extra+"\n"+storey_issue.native_code())
    try:
        from .public_floor import wait_for
        # Native jobs report terminal errors to native.json while awaiting their next instruction.
        wait_for(Path(job["before"]),out,proc,600)
        original = storey_issue.read(job["before"])
        first = air_floor_change.reconcile(order,original,revised=bool(parent))
        storey_issue.write(out/"initial-review.json",first)
        air_floor_duties.preflight(order,original,first["route"])
        storey_issue.write(job["correction"],first["correction"])
        wait_for(Path(job["modified"]),out,proc,300)
        modified = storey_issue.read(job["modified"])
        updated = air_floor_change.reconcile(order,modified,revised=bool(parent))
        if updated["status"]!="pass":
            raise ValueError("The proposed native correction did not satisfy the design order: "+str(updated))
        expected_change = air_floor_change.verify_change(original,modified,updated["route"],order["position_tolerance_mm"])
        storey_issue.write(out/"modified-geometry.json",expected_change)
        checked = air_floor_duties.readback(order,original,modified,updated["route"],revised=bool(parent))
        storey_issue.write(out/"modified-duties.json",checked)
        if checked["status"]!="pass":
            raise ValueError("Airflow change outside the reviewed branch. See modified-duties.json")
        recognized = storey_rooms.recognise(modified["rooms"],out/"rooms")
        storey_issue.write(out/"room-areas.json",recognized)
        work = plan(modified,recognized,out,order)
        work["duty_block"]=air_floor_notes.section(work,order,checked)
        if parent and set(parent["sheet_identity"]["notes"])!={n["key"] for n in work["notes"]}:
            raise ValueError("The revised floor requires a new annotation layout")
        storey_issue.write(job["work"],work)
        wait_for(Path(job["preview"]),out,proc,480)
        draft = storey_issue.read(job["preview"])
        measured = note_index(draft,work)
        work, decision = coordinate_labels(work,measured,modified,recognized,out,order,autocad)
        storey_issue.write(out/"issue-plan.json",work)
        storey_issue.write(job["label_decision"],decision)
        native = revit_batch.wait(job["receipt"],proc,600)
    except BaseException as exc:
        (out/"planning-error.txt").write_text(str(exc),encoding="utf-8")
        raise
    finally:
        exit_code = revit_batch.wait_for_exit(proc,120)
    after = storey_issue.read(job["after"])
    sheets = storey_issue.read(job["sheets"])
    final = air_floor_change.reconcile(order,after,revised=bool(parent))
    duties = air_floor_duties.readback(order,original,after,final["route"],revised=bool(parent))
    storey_issue.write(out/"reopened-duties.json",duties)
    if duties!=checked or duties["status"]!="pass":
        raise ValueError("Reopened airflow changed. See reopened-duties.json")
    if not native["saved_closed_reopened"] or final["status"]!="pass":
        raise ValueError("The independently reopened issue failed the work order")
    storey_issue.write(out/"final-review.json",final)
    changed = air_floor_change.verify_change(original,after,final["route"],order["position_tolerance_mm"])
    if changed != expected_change:
        raise ValueError("The physical branch change differs after reopening")
    result = storey_issue.compare(modified,after,sheets,work)
    if result["schedule_members"]!=duties["scheduled"]:
        raise ValueError("Incomplete airflow schedule coverage")
    result["duty_review"] = air_floor_duties.summary(duties,file_hash(out/"reopened-duties.json"))
    if not any(p["target_visible"] for sheet in sheets for p in sheet["plans"]):
        raise ValueError("The issued mechanical plan does not display the specified terminal")
    identities = note_index(sheets,work)
    if identities!=measured:
        raise ValueError("The native notes or views changed identity after plan coordination")
    result["label_review"] = dict(curves=decision["curves"],repositioned=len(decision["changes"]),
                                  review_sha256=file_hash(job["label_decision"]))
    identities["duty_notes"]=air_floor_notes.capture(sheets,work,
        parent["sheet_identity"].get("duty_notes",{}) if parent else {})
    if parent:
        old = parent["sheet_identity"]
        if (identities["sheets"]!=old["sheets"] or identities["plan_id"]!=old["plan_id"] or
                ("viewports" in old and identities["viewports"]!=old["viewports"]) or
                any(row["uid"] != old["notes"][key]["uid"] for key,row in identities["notes"].items())):
            raise ValueError("Original sheet, view or annotation identities changed in the revised issue")
    result.update(cad=verify(job["plots"],sheets,work,out/"cad",autocad),model_file=Path(job["issued"]).name,
                  preserved_alternative_members=len(storey_issue.read(out/"preserved-options.json")),
                  schema="bsa.air-floor-issue/1",status=final["status"],level_id=order["level_id"],
                  original_sha256=order["files"][order["model"]],link_sha256=order["files"][order["link"]],
                  model_sha256=file_hash(job["issued"]),order_sha256=order_digest,order_snapshot=order_snapshot.name,
                  prior_model_sha256=parent["model_sha256"] if parent else None,
                  issued=job["issued"],revit_exit_code=exit_code,sheet_identity=identities,changes=changed,
                  correction=first["correction"],saved_closed_reopened=native["saved_closed_reopened"])
    if any(file_hash(p)!=order_digest for p in (order_file, order_snapshot)):
        raise ValueError("The work order changed during issue")
    storey_issue.write(out/"air-issue.json",result)
    # Only this private input was superseded. The issued RVT still needs its link.
    if (result["status"] == "pass" and result["saved_closed_reopened"] and exit_code == 0
            and model.parent == folder and model != Path(job["issued"]) and model != source
            and os.environ.get("BSA_KEEP_ENERGY_RAW") != "1"):
        expected = result["prior_model_sha256"] or result["original_sha256"]
        work_area.retire_copy(model, staged_input, expected, source=source)
    return result
