"""Issue and revise a saved mechanical floor, including model-bound native sheets."""
import math
import hashlib
import json
from pathlib import Path

from . import air_floor_change, air_floor_duties, air_floor_notes, revit_batch, storey_issue, storey_rooms, workspace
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


def plan(inventory, recognized, out, order):
    from shapely.geometry import box
    work = storey_issue.make_work(inventory,recognized,out)
    terminal = next(e for e in inventory["elements"] if e["uid"]==order["terminal"]["uid"])
    cells = storey_issue.storey_schedule.printed(storey_issue.schedule_member(terminal))
    x,y = terminal["path_mm"][0][:2]
    work["notes"].append(dict(key="terminal-"+terminal["uid"],xy_mm=[x-2600,y+1200],leader_mm=[x,y],
                              text="SA {}   {} mm\r{} L/s".format(terminal["mark"],cells[1],cells[2])))
    # Allow room notes to move out of small service spaces while keeping their
    # leader on the original room. Reserve the text footprint at drawing scale.
    work["compact_floor"] = True
    occupied = []
    obstacles = [box(*e["bounds_mm"][0][:2],*e["bounds_mm"][1][:2]) for e in inventory["elements"]
                 if e.get("bounds_mm")]
    for note in sorted(work["notes"],key=lambda n:(not n["key"].startswith("terminal-"),n["key"])):
        x,y = note["xy_mm"]
        anchor = note.get("leader_mm",[x,y])
        lines = note["text"].splitlines()
        w,h = max(map(len,lines))*100, len(lines)*220
        options = [(x,y)]+[(x+dx*r,y+dy*r) for r in (750,1400,2100,3000,4000)
                           for dx,dy in ((-1,1),(1,1),(-1,-1),(1,-1),(0,1),(0,-1),(-1,0),(1,0))]
        def score(point):
            a,b = point
            frame = box(a-100,b-h-100,a+w+100,b+100)
            collisions = sum(frame.intersection(old).area for old in occupied)
            ink = sum(frame.intersection(old).area for old in obstacles)
            return (collisions,ink,math.dist(point,(x,y)))
        a,b = min(options,key=score)
        occupied.append(box(a-100,b-h-100,a+w+100,b+100))
        note["xy_mm"] = [a,b]
        if (a,b)!=(x,y) or "leader_mm" in note:
            note["leader_mm"] = anchor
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
    shutil.copyfile(link,folder/link.name)
    index = out/"selection.json"
    storey_issue.write(index,dict(level=order["level"],level_id=order["level_id"],members={}))
    job = storey_issue.job_paths(out,model,folder/link.name,index,"issue")
    if "supply_path" in order:
        job["supply_equipment"]=order["supply_path"]["equipment"]["uid"]
    job.update(air_order=True,target_terminal=order["terminal"]["uid"],correction=str(out/"correction.json"),modified=str(out/"corrected-inventory.json"),
               prior_sheets=parent["sheet_identity"] if parent else None)
    (out/"plots").mkdir()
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
    return result
