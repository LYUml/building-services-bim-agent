"""Fixed operations inside the private Revit floor-issue session."""
def floor_members(doc, level_id, secondary=False):
    ids = {}
    for category in ("OST_DuctCurves","OST_FlexDuctCurves","OST_DuctTerminal","OST_MechanicalEquipment",
                     "OST_DuctFitting","OST_DuctAccessory"):
        elements = DB.FilteredElementCollector(doc).OfCategory(getattr(DB.BuiltInCategory,category)).WhereElementIsNotElementType()
        for element in elements:
            lev = level_for(doc,element)
            option = element.DesignOption
            alternate = bool(option and not option.IsPrimary)
            if lev and lev.Id.Value==level_id and alternate==secondary:
                ids[element.Id.Value]=element.UniqueId
    return ids


def supply_context(doc, frame):
    """Observe the connected upstream members without adding them to the sheet scope."""
    target = JOB["supply_equipment"]
    terminal = doc.GetElement(JOB["target_terminal"])
    if terminal is None:
        raise ValueError("No work order terminal")
    items = {}
    def observe(e):
        if e is None or (e.DesignOption and not e.DesignOption.IsPrimary):
            raise ValueError("The supply path leaves the main or primary model")
        key = e.Id.Value
        if key not in items:
            row = dict(id=key,uid=e.UniqueId,category=str(e.Category.BuiltInCategory),
                       type_id=e.GetTypeId().Value,ports=end_ports(e,True))
            if row["category"] == "OST_DuctFitting" and e.MEPModel:
                row["part_type"] = str(e.MEPModel.PartType)
            flow = e.get_Parameter(DB.BuiltInParameter.RBS_DUCT_FLOW_PARAM)
            row["flow_l_s"] = round(flow.AsDouble()*28.316846592,6) if flow and flow.HasValue else None
            items[key] = row
        return items[key]
    current = observe(terminal)
    visited = set()
    while current["id"] not in visited and current["uid"] != target:
        visited.add(current["id"])
        incoming = []
        for p in current["ports"]:
            if p["system_type"] != "SupplyAir":continue
            for key,j in p["peers"]:
                neighbour = observe(doc.GetElement(DB.ElementId(key)))
                if p["direction"] == "In":incoming.append(neighbour)
        if len(incoming)!=1 or current["category"]=="OST_MechanicalEquipment":break
        current = incoming[0]
    context = dict(elements=[items[k] for k in sorted(items)])
    # Revit can report a system loss even when the base-equipment link is empty.
    # Keep that quantity distinct from any pressure calculated for this routing.
    try:
        ports = [p for p in terminal.MEPModel.ConnectorManager.Connectors
                 if p.Domain==DB.Domain.DomainHvac and str(p.ConnectorType)=="End"]
        system = ports[0].MEPSystem if len(ports)==1 else None
        if system:
            context["system"] = dict(uid=system.UniqueId, name=system.Name,
                well_connected=bool(system.IsWellConnected),multiple_networks=bool(system.IsMultipleNetwork),
                critical_pa=round(DB.UnitUtils.ConvertFromInternalUnits(
                    system.PressureLossOfCriticalPath,DB.UnitTypeId.Pascals),6))
    except Exception as exc:
        context["pressure_unavailable"]=str(exc)
    frame["supply_context"] = context

def place_duty_notes(doc, work, previous):
    """Lay out editable rows below existing schedules using their native paper bounds."""
    if not work.get("duty_block"):return
    block = work["duty_block"]
    [sheet] = [s for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet)
               if s.SheetNumber == block["sheet"] and not s.IsPlaceholder]
    old = previous.get("duty_notes",{}) if previous else {}
    low,high = sheet.Outline.Min,sheet.Outline.Max
    w=high.U-low.U
    scale=1/304.8
    header,body=(6,4.5) if w/scale>=1100 else (5,3.5)
    styles={n:schedule_text(doc,"BSA Schedule {:g} mm".format(n),n) for n in (header,body)}
    doc.Regenerate()
    tables=[item.get_BoundingBox(sheet) for item in DB.FilteredElementCollector(doc,sheet.Id).OfClass(DB.ScheduleSheetInstance)
            if not item.IsTitleblockRevisionSchedule]
    if not tables or not all(tables):
        raise ValueError("Expected measured native schedule bounds")
    rows=[]
    start=DB.XYZ(low.U+w*.06,high.V-50*scale,0)
    for key in block["order"]:
        spec=block["lines"][key]
        style=styles[header if spec["heading"] else body]
        if key in old:
            row=doc.GetElement(old[key]["uid"])
            if (not isinstance(row,DB.TextNote) or row.OwnerViewId.Value!=sheet.Id.Value
                    or row.Text.strip()!=old[key]["text"].strip()):
                raise ValueError("The previously issued duty note changed")
            row.Text=spec["text"]
        else:
            row=DB.TextNote.Create(doc,sheet.Id,start,spec["text"],style)
        rows.append((row,spec["heading"]))
    doc.Regenerate()
    boxes=[row.get_BoundingBox(sheet) for row,_ in rows]
    width=max(box.Max.X-box.Min.X for box in boxes)+6*scale
    options=[]
    for fraction in (.45,.06):
        x=low.U+w*fraction
        if x+width>low.U+w*.82:continue
        occupied=[b.Min.Y for b in tables if b.Max.X>=x-4*scale and b.Min.X<=x+width]
        y=min(occupied or [high.V-40*scale])-20*scale
        options.append((y,x))
    if not options:
        raise ValueError("No available width below native schedules for duty notes")
    y,x=max(options)
    for i,(row,title) in enumerate(rows):
        box=boxes[i]
        if i and title:y-=9*scale
        row.Coord=DB.XYZ(x+row.Coord.X-box.Min.X,y+row.Coord.Y-box.Max.Y,0)
        y-=box.Max.Y-box.Min.Y+(4 if title else 1.5)*scale
    doc.Regenerate()
    prior=high.V
    for row,title in rows:
        box=row.get_BoundingBox(sheet)
        if (box.Max.Y>=prior or box.Min.Y<low.V+30*scale or box.Max.X>low.U+w*.82
                or box.Min.X<low.U+20*scale or any(box.Max.Y>=b.Min.Y and box.Min.Y<=b.Max.Y
                   and box.Min.X<=b.Max.X and box.Max.X>=b.Min.X for b in tables)):
            raise ValueError("Native duty note clashes with a schedule or the sheet boundary")
        prior=box.Min.Y

def review_air_sheet(doc, originals, work):
    """Hold the private document open until the controller reviews projected curves."""
    sheets=inspect_documents(doc,originals)
    [sheet]=[s for s in sheets if s["number"]==work["plan_sheet"]]
    ids=List[DB.ElementId]()
    ids.Add(DB.ElementId(sheet["id"]))
    opts=DB.DWGExportOptions()
    opts.MergedViews=True
    opts.TargetUnit=DB.ExportUnit.Millimeter
    if not doc.Export(JOB["preview_dir"],"Plan",ids,opts):
        raise ValueError("Could not export the provisional plan")
    publish(JOB["preview"],sheets)
    decision=await_instruction(JOB["label_decision"])
    tr=DB.Transaction(doc,"Coordinate plan notes with projected architecture")
    tr.Start()
    try:
        for change in decision["changes"]:
            instance=doc.GetElement(change["uid"])
            if (not isinstance(instance,DB.TextNote) or instance.OwnerViewId.Value!=sheet["plans"][0]["id"]
                    or instance.Text.strip()!=change["text"].strip()):
                raise ValueError("The measured plan note has changed")
            if list(instance.GetLeaders()):instance.RemoveLeaders()
            x,y=change["xy_mm"]
            instance.Coord=DB.XYZ(x/304.8,y/304.8,instance.Coord.Z)
            if "leader_mm" in change:
                ex,ey=change["leader_mm"]
                leader=instance.AddLeader(DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L if ex<x else DB.TextNoteLeaderTypes.TNLT_STRAIGHT_R)
                leader.End=DB.XYZ(ex/304.8,ey/304.8,instance.Coord.Z)
        if tr.Commit()!=DB.TransactionStatus.Committed:
            raise ValueError("Native plan note corrections failed")
    finally:
        if tr.GetStatus()==DB.TransactionStatus.Started:tr.RollBack()

def apply_air_change(doc, correction):
    ids = List[DB.ElementId]()
    for index, member in enumerate(correction["members"]):
        e = doc.GetElement(member["uid"])
        if not e or e.Id.Value != member["id"]:
            raise ValueError("A scoped branch member was replaced before the edit")
        if index == 0:
            terminal = e
        ids.Add(e.Id)
    tr = DB.Transaction(doc,"Apply coordinated diffuser airflow and position")
    tr.Start()
    try:
        q = terminal.get_Parameter(DB.BuiltInParameter.RBS_DUCT_FLOW_PARAM)
        target = correction["target_l_s"]/28.316846592
        if not q or q.IsReadOnly or (abs(q.AsDouble()-target)>1e-10 and not q.Set(target)):
            raise ValueError("Could not update the native terminal duty")
        delta = DB.XYZ(*[v/304.8 for v in correction["delta_mm"]])
        if delta.GetLength() > 1e-8:
            DB.ElementTransformUtils.MoveElements(doc,ids,delta)
        if tr.Commit()!=DB.TransactionStatus.Committed:
            raise ValueError("Native connected branch correction did not commit")
    finally:
        if tr.GetStatus()==DB.TransactionStatus.Started:
            tr.RollBack()
