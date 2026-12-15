"""Run inside a dedicated Revit external command with project-bound paths from the controller."""
import json
import os
import time
import traceback
from Autodesk.Revit import DB
from System.Collections.Generic import List


def publish(path,data):
    with open(path+".tmp","w",encoding="utf-8") as stream:
        json.dump(data,stream,ensure_ascii=False,allow_nan=False,default=lambda v:int(str(v)))
    os.replace(path+".tmp",path)


def read_json(path):
    with open(path,encoding="utf-8-sig") as stream:
        return json.load(stream)


def same(a,b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def inspect_documents(doc, original_sheet_ids):
    sheets = []
    for sheet in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        if sheet.Id.Value in original_sheet_ids or sheet.IsPlaceholder:continue
        record = dict(number=sheet.SheetNumber,name=sheet.Name,id=sheet.Id.Value,uid=sheet.UniqueId,plans=[],schedules=[],titleblocks=[],
                      issue_date=sheet.get_Parameter(DB.BuiltInParameter.SHEET_ISSUE_DATE).AsString(),
                      text=[n.Text for n in DB.FilteredElementCollector(doc,sheet.Id).OfClass(DB.TextNote) if n.OwnerViewId==sheet.Id])
        for block in DB.FilteredElementCollector(doc,sheet.Id).OfCategory(DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType():
            record["titleblocks"].append(block.UniqueId)
        for vp_id in sheet.GetAllViewports():
            viewport = doc.GetElement(vp_id)
            view = doc.GetElement(viewport.ViewId)
            notes = [{"uid":n.UniqueId,"text":n.Text,"xy_mm":point_mm(n.Coord),"leaders_mm":[point_mm(leader.End) for leader in n.GetLeaders()]} for n in DB.FilteredElementCollector(doc,view.Id).OfClass(DB.TextNote)
                     if n.OwnerViewId==view.Id]
            dims=[dict(id=d.Id.Value,value=d.ValueString) for d in DB.FilteredElementCollector(doc,view.Id).OfClass(DB.Dimension)
                  if d.OwnerViewId==view.Id]
            record["plans"].append(dict(name=view.Name,id=view.Id.Value,scale=view.Scale,dimensions=dims,
                level=view.GenLevel.Name if isinstance(view,DB.ViewPlan) and view.GenLevel else None,notes=notes))
            if JOB.get("target_terminal"):
                visible=DB.FilteredElementCollector(doc,view.Id).OfCategory(DB.BuiltInCategory.OST_DuctTerminal).WhereElementIsNotElementType()
                record["plans"][-1]["target_visible"]=any(e.UniqueId==JOB["target_terminal"] for e in visible)
            if JOB.get("air_order"):
                low,high=sheet.Outline.Min,sheet.Outline.Max
                record["paper_mm"]=[(high.U-low.U)*304.8,(high.V-low.V)*304.8]
                def paper_rect(outline):
                    p,q=outline.MinimumPoint,outline.MaximumPoint
                    return [(p.X-low.U)*304.8,(p.Y-low.V)*304.8,(q.X-low.U)*304.8,(q.Y-low.V)*304.8]
                box=view.CropBox
                centre=box.Transform.OfPoint(box.Min.Add(box.Max).Multiply(.5))
                record["plans"][-1].update(viewport_mm=paper_rect(viewport.GetBoxOutline()),
                    crop_center_mm=point_mm(centre)[:2],
                    crop_size_mm=[(box.Max.X-box.Min.X)*304.8,(box.Max.Y-box.Min.Y)*304.8],
                    crop_x=[box.Transform.BasisX.X,box.Transform.BasisX.Y],
                    crop_y=[box.Transform.BasisY.X,box.Transform.BasisY.Y],
                    label_mm=paper_rect(viewport.GetLabelOutline()),crop_active=view.CropBoxActive,
                    viewport_uid=viewport.UniqueId,uid=view.UniqueId)
        if JOB.get("air_order"):
            record["plans"].sort(key=lambda p:-len(p["notes"]))
        for instance in DB.FilteredElementCollector(doc,sheet.Id).OfClass(DB.ScheduleSheetInstance):
            if instance.IsTitleblockRevisionSchedule:continue
            schedule = doc.GetElement(instance.ScheduleId)
            grid = schedule.GetTableData().GetSectionData(DB.SectionType.Body)
            cells = [[schedule.GetCellText(DB.SectionType.Body,i,j) for j in range(grid.FirstColumnNumber,grid.LastColumnNumber+1)]
                     for i in range(grid.FirstRowNumber,grid.LastRowNumber+1)]
            record["schedules"].append(dict(name=schedule.Name,id=schedule.Id.Value,cells=cells))
        if JOB.get("air_order"):
            record["duty_notes"]=[dict(uid=n.UniqueId,text=n.Text) for n in
                DB.FilteredElementCollector(doc,sheet.Id).OfClass(DB.TextNote) if n.OwnerViewId==sheet.Id]
        sheets.append(record)
    return sorted(sheets,key=lambda s:s["number"])


def export_sheets(doc,sheets,directory):
    export_ids=List[DB.ElementId]()
    for sheet in sheets:export_ids.Add(DB.ElementId(sheet["id"]))
    if sheets:
        pdf=DB.PDFExportOptions()
        pdf.Combine=True
        pdf.FileName="Mechanical floor issue"
        if not doc.Export(directory,export_ids,pdf):raise ValueError("Native PDF sheet export failed")
        options=DB.DWGExportOptions()
        options.MergedViews=True
        options.TargetUnit=DB.ExportUnit.Millimeter
        if not doc.Export(directory,"Mechanical",export_ids,options):raise ValueError("Native DWG sheet export failed")


def await_instruction(path):
    deadline = time.monotonic()+300
    while not os.path.isfile(path):
        if os.path.isfile(os.path.join(os.path.dirname(path),"planning-error.txt")) or time.monotonic()>=deadline:
            raise ValueError("The checked project instruction was not returned")
        time.sleep(.25)
    return read_json(path)


def execute_document():
    if __revit__.ActiveUIDocument is not None:
        raise ValueError("The native operation requires its own empty Revit session")
    app = __revit__.Application
    path = JOB["model"]
    scope = read_json(JOB["member_index"])
    members = {int(key):uid for rows in scope["members"].values() for key,uid in rows}
    opts = DB.OpenOptions()
    if DB.BasicFileInfo.Extract(path).IsWorkshared:
        opts.DetachFromCentralOption = DB.DetachFromCentralOption.DetachAndPreserveWorksets
    doc = app.OpenDocumentFile(DB.ModelPathUtils.ConvertUserVisiblePathToModelPath(path),opts)
    if doc.IsFamilyDocument or doc.IsLinked or (doc.PathName and not same(doc.PathName,path)):
        raise ValueError("The private working RVT path does not match the work order")
    originals = {v.Id.Value for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet)}
    prior = JOB.get("prior_sheets")
    if prior:
        for sheet in prior["sheets"]:
            e = doc.GetElement(sheet["uid"])
            if not isinstance(e,DB.ViewSheet) or e.Id.Value != sheet["id"]:
                raise ValueError("The prior issued sheets do not match this model")
            originals.remove(e.Id.Value)
    if JOB.get("air_order"):
        members = floor_members(doc,scope["level_id"])
        other_options = floor_members(doc,scope["level_id"],secondary=True)
        excluded = read_storey(doc,scope["level"],JOB["link"],other_options,scope["level_id"])["elements"]
    before = read_storey(doc,scope["level"],JOB["link"],members,scope.get("level_id"))
    if JOB.get("supply_equipment"):supply_context(doc,before)
    publish(JOB["before"],before)
    if JOB.get("air_order"):
        correction = await_instruction(JOB["correction"])
        if correction:
            apply_air_change(doc,correction)
        before = read_storey(doc,scope["level"],JOB["link"],members,scope.get("level_id"))
        if JOB.get("supply_equipment"):supply_context(doc,before)
        publish(JOB["modified"],before)
    if JOB["action"]=="inventory":
        if not doc.Close(False):raise ValueError("Could not close the private inventory")
        return dict(application=app.VersionBuild,operation="inventory")
    if JOB["action"]=="issue":
        deadline = time.monotonic()+240
        while not os.path.isfile(JOB["work"]):
            if os.path.isfile(os.path.join(os.path.dirname(JOB["work"]),"planning-error.txt")) or time.monotonic()>=deadline:
                doc.Close(False)
                raise ValueError("The source-bound room and schedule plan was not available")
            time.sleep(.25)
        work = read_json(JOB["work"])
        if prior:
            refresh_storey(doc,work,prior)
        else:
            author_storey(doc,before,work)
        if JOB.get("label_decision"):
            try:
                review_air_sheet(doc,originals,work)
            except:
                # This is a private working copy. No output model has been saved.
                if not doc.IsModifiable and not __revit__.ActiveUIDocument and same(doc.PathName,path):
                    doc.Close(False)
                raise
    elif JOB["action"]=="benchmark":
        author_submission(doc,read_json(JOB["benchmark_geometry"]),JOB["benchmark_root"])
    else:
        raise ValueError("Unknown native operation")
    if __revit__.ActiveUIDocument or (doc.PathName and not same(doc.PathName,path)) or doc.IsModifiable:
        raise ValueError("Native document state changed before saving")
    save = DB.SaveAsOptions()
    if doc.IsWorkshared:
        central = DB.WorksharingSaveAsOptions()
        central.SaveAsCentral = True
        save.SetWorksharingOptions(central)
    target = JOB["issued"]
    if os.path.exists(target):raise ValueError("An issued RVT already exists")
    doc.SaveAs(target,save)
    if doc.IsModified or not doc.Close(False):raise ValueError("The issued model did not close after saving")
    reopened = app.OpenDocumentFile(target)
    if not same(reopened.PathName,target) or reopened.IsModified:raise ValueError("The saved issue did not reopen cleanly")
    after = read_storey(reopened,scope["level"],JOB["link"],members,scope.get("level_id"))
    if JOB.get("supply_equipment"):supply_context(reopened,after)
    if JOB.get("air_order"):
        other = floor_members(reopened,scope["level_id"],secondary=True)
        if (other != other_options or
                read_storey(reopened,scope["level"],JOB["link"],other,scope["level_id"])["elements"] != excluded):
            raise ValueError("A member outside the issued design option changed")
        publish(os.path.join(os.path.dirname(JOB["receipt"]),"preserved-options.json"),excluded)
    sheets = inspect_documents(reopened,originals)
    publish(JOB["after"],after)
    publish(JOB["sheets"],sheets)
    export_sheets(reopened,sheets,JOB["plots"])
    if reopened.IsModified or not reopened.Close(False):raise ValueError("Could not close the reopened, unmodified issue")
    return dict(application=app.VersionBuild,saved_closed_reopened=True,level=scope["level"],sheets=len(sheets))


try:
    result = execute_document()
except Exception:
    result = dict(error=traceback.format_exc())
    publish(JOB["receipt"],result)
    if __revit__.ActiveUIDocument is None:
        for owned in list(__revit__.Application.Documents):
            if (owned.IsValidObject and not owned.IsLinked and not owned.IsModified and not owned.IsModifiable and owned.PathName
                    and any(same(owned.PathName,p) for p in (JOB["model"],JOB["issued"]))):
                owned.Close(False)
else:
    publish(JOB["receipt"],result)
