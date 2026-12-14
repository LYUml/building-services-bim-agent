"""Issue and independently reopen a complete model-bound storey through the Revit API."""
from collections import Counter
from datetime import date
import json
import math
from pathlib import Path
import shutil
import time

from . import revit_batch, storey_rooms, storey_schedule, workspace
from .source_refs import file_hash

CATEGORIES = {"OST_DuctCurves":"Ducts","OST_FlexDuctCurves":"Flex Ducts","OST_DuctTerminal":"Air Terminals"}
TITLE = {"Ducts":"Rigid ducts","Flex Ducts":"Flexible ducts","Air Terminals":"Air terminals"}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path,value):
    target=Path(path)
    stage=target.with_suffix(".tmp")
    with stage.open("x",encoding="utf-8") as stream:
        json.dump(value,stream,ensure_ascii=False,allow_nan=False)
    stage.replace(target)


def schedule_member(element):
    category=CATEGORIES[element["category"]]
    ports=[]
    for c in element["ports"]:
        sizes=c["size_mm"]
        p=dict(domain="hvac",shape=c["shape"].lower())
        if len(sizes)==1:p["diameter"]=sizes[0]
        if len(sizes)==2:p.update(width=sizes[0],height=sizes[1])
        ports.append(p)
    def numeric(raw):
        return dict(exists=raw is not None,storage_type="Double",raw=raw)
    params={"RBS_CURVE_"+k+"_PARAM":numeric(element["section_mm"][k]/304.8 if k in element["section_mm"] else None)
            for k in ("DIAMETER","WIDTH","HEIGHT")}
    q=element["flow_l_s"]
    params["RBS_DUCT_FLOW_PARAM"]=numeric(q/28.316846592 if q is not None else None)
    return storey_schedule.member(dict(element_id=element["id"],unique_id=element["uid"],parameters=params,
                                     mep={"connectors":ports}),category)


def make_work(original, recognized, out):
    from shapely.geometry import LineString, Point, Polygon
    elements=original["elements"]
    by_category={cat:[] for cat in CATEGORIES}
    for element in elements:
        if element["category"] in by_category:
            spec=schedule_member(element)
            by_category[element["category"]].append(dict(id=spec["id"],uid=spec["uid"],cells=storey_schedule.printed(spec)))
    groups=[]
    level=original["level"]
    sheet_level="L"+level[6:].strip() if level.lower().startswith("level ") else level
    columns=[]
    for cat,rows in by_category.items():
        for start in range(0,len(rows),42):
            idx=len(groups)
            title=TITLE[CATEGORIES[cat]]
            part=rows[start:start+42]
            height=len(part)+5
            available=[i for i,h in enumerate(columns) if h+height<=56]
            if not available:
                available=[len(columns)]
                columns.extend([0,0])
            col=min(available,key=lambda i:columns[i])
            groups.append(dict(category=cat,key=level+"-"+str(idx+1),column=col%2,offset_mm=columns[col]*10,
                               name="{} / {} / {:02}".format(level,title,1+start//42),
                               sheet="M-{}-{:03}".format(sheet_level,601+col//2),rows=part))
            columns[col]+=height
    notes=[dict(key="room-"+str(room["id"]),xy_mm=room["label_xy_mm"],text="{}  {}\r{:.2f} m2".format(room["number"],room["name"],room["recognized_area_m2"]))
           for room in recognized]
    room_labels = {r["id"]:r["label_xy_mm"] for r in recognized}
    used = set()
    for room in original["rooms"]:
        rings = [[p[:2] for p in ring] for ring in room["loops_mm"]]
        ring_order = sorted(rings,key=lambda ring:Polygon(ring).area,reverse=True)
        boundary = Polygon(ring_order[0],ring_order[1:])
        candidates = []
        for element in elements:
            if element["category"]!="OST_DuctCurves" or element["id"] in used or not element["flow_l_s"]:
                continue
            points=element["path_mm"]
            if len(points)<2:continue
            line=LineString([p[:2] for p in points])
            if line.length<600:continue
            center=line.interpolate(.5,normalized=True)
            if boundary.covers(center):
                candidates.append((min(line.length,4000),abs(element["flow_l_s"]),element["id"],element,center))
        if not candidates:continue
        _,_,eid,element,center=max(candidates)
        values=storey_schedule.printed(schedule_member(element))
        anchor=room_labels[room["id"]]
        choices=[(center.x+dx,center.y+dy) for dx,dy in ((450,1100),(-1400,900),(500,-900),(-1200,-800))]
        position=max(choices,key=lambda pt:(boundary.covers(Point(pt)),Point(pt).distance(Point(anchor))))
        notes.append(dict(key="duct-in-room-"+str(room["id"]),xy_mm=position,leader_mm=[center.x,center.y],
                          text="D {}   {} mm\r{} L/s".format(eid,values[1],values[2])))
        used.add(eid)
    for device in elements:
        if device["category"]!="OST_MechanicalEquipment" or "vav" not in (device["family"] or "").lower():
            continue
        discharge=[p for p in device["ports"] if p["direction"]=="Out" and p["system_type"]=="SupplyAir"]
        if len(discharge)!=1 or device["flow_l_s"] is None:continue
        port=discharge[0]
        label=" x ".join("{:.1f}".format(d) for d in port["size_mm"])
        x,y=port["xyz_mm"][:2]
        mark=device["mark"] or str(device["id"])
        if not mark.upper().startswith("VAV"):mark="VAV "+mark
        notes.append(dict(key="equipment-"+str(device["id"]),xy_mm=[x-900,y+850],leader_mm=[x,y],text="{}   {} mm\r{:.2f} L/s".format(
            mark,label,device["flow_l_s"])))
    return dict(level=level,plan_name=level+" / Air distribution",plan_sheet="M-"+sheet_level+"-201",issue_date=date.today().isoformat(),
                groups=groups,notes=notes,definition_file=str(out/"Schedule definitions.txt"))


def job_paths(out,model,link,index,action):
    return dict(action=action,model=str(model),link=str(link),member_index=str(index),before=str(out/"inventory.json"),
                after=str(out/"reopened.json"),sheets=str(out/"sheets.json"),issued=str(model.parent/(model.stem+" - Issue.rvt")),
                receipt=str(out/"native.json"),plots=str(out/"plots"),work=str(out/"issue-plan.json"))


def native_code():
    root=Path(__file__).parent
    return "\n".join((root/p).read_text(encoding="utf-8") for p in ("native_storey_reader.py","storey_layout.py","native_storey_views.py","native_storey_job.py"))


def prepare_views(geometry,inventory,out):
    """Prepare offline editable native views for an operator holding this same model."""
    out=Path(out).resolve()
    if not workspace.intake_output(out):raise ValueError("Select a fresh native view package directory")
    source,native=read(geometry),read(inventory)
    elements={e["id"]:e for e in source["elements"]}
    if native["level"]!=source["level"]:raise ValueError("Native geometry and member census levels differ")
    for category in CATEGORIES.values():
        for member in native["groups"][category]:
            e=elements[member["element_id"]]
            if member["unique_id"]!=e["uid"]:raise ValueError("Native geometry and member census identities differ")
            sizes={}
            for kind in ("DIAMETER","WIDTH","HEIGHT"):
                p=member["parameters"].get("RBS_CURVE_"+kind+"_PARAM",{})
                if p.get("exists") and p.get("storage_type")=="Double":sizes[kind]=p["raw"]*304.8
            e["section_mm"]=sizes
    out.mkdir(parents=True,exist_ok=False)
    rooms=storey_rooms.recognise(source["rooms"],out/"rooms")
    work=make_work(source,rooms,out)
    write(out/"room-areas.json",rooms)
    write(out/"issue-plan.json",work)
    writer=Path(__file__).with_name("native_storey_views.py").read_text(encoding="utf-8")
    # The native runtime receives the original geometry from an independent read of the working model.
    # Embed the fixed view writer and JSON data only. Paths are supplied by the operator.
    body=(writer+"\nimport json, os\nwork=json.loads("+repr(json.dumps(work,allow_nan=False))+")\n"
          "work['definition_file']=os.path.join(ROOT,'Schedule definitions.txt')\n"
          "if original['level']!=work['level']:raise ValueError('The active level differs from the plan')\n"
          "author_storey(doc,original,work)\n")
    (out/"edit.py").write_text(body,encoding="utf-8")
    return dict(entry=str(out/"edit.py"),plan=str(out/"issue-plan.json"),rooms=len(rooms),sheets=1+len({g["sheet"] for g in work["groups"]}))


def stage(models,selection,out):
    if not workspace.intake_output(out):
        raise ValueError("Select a new project output for the copied native models")
    canonical=read(selection)
    if canonical.get("schema")!="bsa.public-storey-selection/1":raise ValueError("Invalid native member selection")
    name=canonical.get("model_file","Snowdon Towers Sample HVAC.rvt")
    files=canonical.get("model_files")
    link_name=canonical["architecture"]+".rvt"
    if (Path(name).name!=name or Path(link_name).name!=link_name or not name.lower().endswith(".rvt") or
            (files and (name not in files or link_name not in files or
             any(Path(f).name!=f or not f.lower().endswith(".rvt") for f in files)))):
        raise ValueError("Source models must be local RVT filenames")
    source=Path(models)/name
    if file_hash(source)!=canonical["model_sha256"]:raise ValueError("The selected mechanical RVT differs from the work order")
    out.mkdir(parents=True,exist_ok=False)
    dest=out/"model"
    dest.mkdir()
    sources=[Path(models)/f for f in files] if files else sorted(Path(models).glob("Snowdon Towers Sample *.rvt"))
    for path in sources:
        if files and file_hash(path)!=files[path.name]:raise ValueError("The model package differs from the source selection")
        shutil.copyfile(path,dest/path.name)
    model=dest/source.name
    link=dest/(canonical["architecture"]+".rvt")
    if not link.is_file():raise ValueError("Missing selected architectural RVT")
    (out/"plots").mkdir()
    index=out/"member-index.json"
    shutil.copyfile(selection,index)
    return model,link,index


def office_selection(reopened, model, link, out, level_id):
    """Bind the complete training floor after native VAV authoring to its verified saved model."""
    data=read(reopened)
    if data["action"]!="inspect" or data["model_modified"] or file_hash(model)!=data["model_sha256"]:
        raise ValueError("A verified reopened office model is required")
    if file_hash(link)!=data["link_sha256"]:raise ValueError("The project architecture changed")
    levels={round(r["loops_mm"][0][0][2],1) for r in data["architecture"]["rooms"]}
    if len(levels)!=1:raise ValueError("The public office selection must describe exactly one storey")
    groups={}
    for e in data["elements"]:
        groups.setdefault(e["category"],[]).append((e["id"],e["uid"]))
    write(out,dict(schema="bsa.public-storey-selection/1",model_sha256=data["model_sha256"],level="Sales floor",level_id=level_id,office_title=True,
                   openings=data["architecture"].get("openings", []),
                   model_file=model.name,architecture=link.stem,model_files={model.name:data["model_sha256"],
                   link.name:data["link_sha256"]},source_inventory_sha256=file_hash(reopened),members=groups))


def compare(before,after,sheets,work):
    if before!=after:
        old={r["uid"]:r for r in before["elements"]}
        new={r["uid"]:r for r in after["elements"]}
        changed=[uid for uid in old.keys()&new.keys() if old[uid]!=new[uid]]
        raise ValueError("Saved mechanical or spatial inventory changed: "+str(changed[:5]))
    sheet_map={s["number"]:s for s in sheets}
    plan=sheet_map[work["plan_sheet"]]
    if any(len(s["titleblocks"])!=1 for s in sheets):
        raise ValueError("Incomplete native title block or floor plan placement")
    if work.get("compact_floor"):
        from .storey_layout import verify_floor_coverage, verify_floor_views
        verify_floor_views(plan,work["plan_name"],before["level"])
        verify_floor_coverage(plan["plans"],after,work["notes"])
    elif len(plan["plans"])!=1:
        raise ValueError("Incomplete native floor plan placement")
    if (work.get("office_title") or work.get("compact_floor")) and any(s["issue_date"]!=work["issue_date"] for s in sheets):
        raise ValueError("The reopened sheet issue date differs from the issue plan")
    view=plan["plans"][0]
    normal=lambda s:s.replace("\r","\n").strip()
    if (view["level"]!=before["level"] or Counter(normal(n["text"]) for n in view["notes"]) !=
            Counter(normal(n["text"]) for n in work["notes"])):
        raise ValueError("Reopened plan datum or room annotations differ")
    for expected_note in work["notes"]:
        actual_note=next(n for n in view["notes"] if normal(n["text"])==normal(expected_note["text"]))
        ends=actual_note["leaders_mm"]
        if (math.dist(actual_note["xy_mm"][:2],expected_note["xy_mm"])>.1 or
                len(ends)!=int("leader_mm" in expected_note) or
                (ends and math.dist(ends[0][:2],expected_note["leader_mm"])>.1)):
            raise ValueError("Reopened plan note position or leader differs for "+expected_note["text"])
    checked=0
    for group in work["groups"]:
        schedule=next(s for s in sheet_map[group["sheet"]]["schedules"] if s["name"]==group["name"])
        actual=Counter(tuple(row) for row in schedule["cells"] if row and row[0][:1] in ("D","F","T") and " " in row[0])
        expected=Counter(tuple(m["cells"]) for m in group["rows"])
        if actual!=expected:raise ValueError("Reopened native schedule fields differ in "+group["name"])
        checked+=sum(expected.values())
    return dict(rooms=len(before["rooms"]),spaces=len(before["spaces"]),native_members=len(before["elements"]),
                schedule_members=checked,native_sheets=len(sheets),plan_scale=view["scale"],saved_closed_reopened=True)


def run(models,selection,out,*,revit,runner,autocad=None):
    out,selection=Path(out).resolve(),Path(selection).resolve()
    model,link,index=stage(models,selection,out)
    job=job_paths(out,model,link,index,"issue")
    proc=revit_batch.start(out/"host",revit,runner,job,native_code())
    inventory=out/"inventory.json"
    deadline=time.monotonic()+360
    while not inventory.exists():
        revit_batch.check_engine_log(out/"host")
        if (out/"native.json").exists():revit_batch.wait(out/"native.json",proc,1)
        if proc.poll() is not None or time.monotonic()>=deadline:raise RuntimeError("Native inventory was not returned")
        time.sleep(.5)
    before=read(inventory)
    try:
        recognized=storey_rooms.recognise(before["rooms"],out/"rooms")
        write(out/"room-areas.json",recognized)
        work=make_work(before,recognized,out)
        if read(index).get("office_title"):
            from .storey_callouts import reserve
            work["office_title"]="Sales Office"
            openings = read(index).get("openings", [])
            work["note_reservations"] = reserve(work["notes"], before["rooms"], before["elements"], openings)
            if any(r["status"] != "pass" for r in work["note_reservations"]):
                write(out/"pending-labels.json", work["note_reservations"])
                raise ValueError("No clear office label placement. See pending-labels.json")
        write(job["work"],work)
    except Exception as exc:
        (out/"planning-error.txt").write_text(str(exc),encoding="utf-8")
        revit_batch.wait_for_exit(proc, timeout=120)
        raise
    try:
        native=revit_batch.wait(job["receipt"],proc,600)
    finally:
        exit_code=revit_batch.wait_for_exit(proc, timeout=120)
    if not native.get("saved_closed_reopened"):raise ValueError("Missing native save and reopen receipt")
    sheets=read(job["sheets"])
    result=compare(before,read(job["after"]),sheets,work)
    if autocad:
        from .storey_sheet_check import verify
        result["cad"]=verify(job["plots"],sheets,work,out/"cad",autocad)
        if work.get("note_reservations"):
            import ezdxf
            from .storey_callouts import exported_boxes
            plan, = [sheet for sheet in sheets if sheet["number"] == work["plan_sheet"]]
            doc = ezdxf.readfile(out / "cad" / str(plan["id"]) / "source-export.dxf")
            audit = exported_boxes(doc, before["elements"], work["notes"], openings)
            write(out / "callout-review.json", audit)
            if audit["status"] != "pass":
                raise ValueError("Overlap on the reopened plan. See callout-review.json")
            result["callout_review"] = audit
    result.update(model_sha256=file_hash(job["issued"]),application=native["application"],issued=job["issued"],revit_exit_code=exit_code,
                  native_plot=str(out/"plots"/"Mechanical floor issue.pdf"))
    write(out/"storey-issue.json",result)
    return result
