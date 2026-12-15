"""Native editable Revit schedules, a mechanical plan and sheets for a measured storey."""
from System import Guid
from System.Collections.Generic import List


FIELDS = (
    ("BSA Issue Group", "c45f641f-6444-400e-af5d-5becd1ae5801", "", 1),
    ("BSA Member ID", "86566437-7869-4b9b-81ec-cbadad1e7872", "Revit ID", 45),
    ("BSA Nominal Section", "550dfd15-1f44-4895-a4c0-ec9bb233cc10", "Section (mm)", 72),
    ("BSA Issue Airflow", "270ad434-c90f-4def-94c4-dcaa56dfe0ef", "Flow (L/s)", 42),
    ("BSA Section Velocity", "9f446497-43e1-47ad-bb04-fccfcff3fac9", "Mean (m/s)", 42),
    ("BSA Hydraulic Diameter", "8f9ebc27-361c-4060-aab9-e34908473a67", "Dh (mm)", 40),
    ("BSA Section Area", "d8c572a3-8f40-46e1-bd78-d541eaa05156", "Area (m2)", 40),
)


def bind_fields(doc, filename):
    app = doc.Application
    cats = app.Create.NewCategorySet()
    for item in ("OST_DuctCurves","OST_FlexDuctCurves","OST_DuctTerminal"):
        cats.Insert(DB.Category.GetCategory(doc,getattr(DB.BuiltInCategory,item)))
    previous = app.SharedParametersFilename
    try:
        with open(filename,"w",encoding="utf-16") as stream:
            stream.write("# BSA temporary Revit shared definitions\n*META\tVERSION\tMINVERSION\nMETA\t2\t1\n"
                         "*GROUP\tID\tNAME\n*PARAM\tGUID\tNAME\tDATATYPE\tDATACATEGORY\tGROUP\tVISIBLE\tDESCRIPTION\tUSERMODIFIABLE\n")
        app.SharedParametersFilename = filename
        shared = app.OpenSharedParameterFile()
        group = shared.Groups.Create("BSA Air Distribution")
        result = []
        for name,uid,heading,width in FIELDS:
            guid = Guid(uid)
            element = DB.SharedParameterElement.Lookup(doc,guid)
            if element is None:
                options = DB.ExternalDefinitionCreationOptions(name,DB.SpecTypeId.String.Text)
                options.GUID = guid
                definition = group.Definitions.Create(options)
                binding = app.Create.NewInstanceBinding(cats)
                if not doc.ParameterBindings.Insert(definition,binding,DB.GroupTypeId.Data):
                    raise ValueError("Could not bind "+name)
                element = DB.SharedParameterElement.Lookup(doc,guid)
            if element is None or element.Name != name:
                raise ValueError("Native parameter identity differs for "+name)
            result.append(element.Id)
        return result
    finally:
        app.SharedParametersFilename = previous


def schedule_text(doc,name,size):
    for style in DB.FilteredElementCollector(doc).OfClass(DB.TextNoteType):
        p=style.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        if p and p.AsString()==name:
            if abs(style.get_Parameter(DB.BuiltInParameter.TEXT_SIZE).AsDouble()*304.8-size)>.001:
                raise ValueError("Existing schedule style has a different size")
            return style.Id
    style=doc.GetElement(doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType)).Duplicate(name)
    style.get_Parameter(DB.BuiltInParameter.TEXT_SIZE).Set(size/304.8)
    return style.Id


def new_schedule(doc, group, field_ids, styles, width_factor=1):
    category = getattr(DB.BuiltInCategory,group["category"])
    view = DB.ViewSchedule.CreateSchedule(doc,DB.Category.GetCategory(doc,category).Id)
    view.Name = group["name"]
    view.BodyTextTypeId,view.HeaderTextTypeId,view.TitleTextTypeId=styles
    definition = view.Definition
    definition.IsItemized = True
    for index,field_id in enumerate(field_ids):
        field = definition.AddField(DB.ScheduleFieldType.Instance,field_id)
        if index == 0:
            field.IsHidden = True
            definition.AddFilter(DB.ScheduleFilter(field.FieldId,DB.ScheduleFilterType.Equal,group["key"]))
        else:
            field.ColumnHeading = FIELDS[index][2]
            field.SheetColumnWidth = FIELDS[index][3]*width_factor/304.8
            if index == 1:
                definition.AddSortGroupField(DB.ScheduleSortGroupField(field.FieldId))
    return view


def make_sheet(doc, title_id, number, name, work):
    sheet = DB.ViewSheet.Create(doc,title_id)
    sheet.SheetNumber = number
    sheet.Name = name
    for field,value in (("SHEET_DRAWN_BY","BSA"),("SHEET_CHECKED_BY","Model readback"),
                        ("SHEET_ISSUE_DATE",work["issue_date"])):
        p=sheet.get_Parameter(getattr(DB.BuiltInParameter,field))
        if p and not p.IsReadOnly:p.Set(value)
    doc.Regenerate()
    return sheet


def air_viewports(doc, plan, original, work, width, height):
    # Determine extents in the host's crop axes, not the linked file's axes.
    transform=plan.CropBox.Transform.Inverse
    def local(p):
        xyz=transform.OfPoint(DB.XYZ(p[0]/304.8,p[1]/304.8,plan.GenLevel.Elevation))
        return (xyz.X*304.8,xyz.Y*304.8)
    rooms=[local(p) for room in original["rooms"] for ring in room["loops_mm"] for p in ring]
    members=[]
    for e in original["elements"]:
        if e.get("bounds_mm"):
            a,b=e["bounds_mm"]
            members.extend(local((x,y)) for x in (a[0],b[0]) for y in (a[1],b[1]))
        else:
            members.extend(local(p) for p in e["path_mm"])
    annotations=[local(n[k]) for n in work["notes"] for k in ("xy_mm","leader_mm") if k in n]
    specs=storey_layout(rooms,members,annotations,width*304.8,height*304.8)
    views=[plan]
    if len(specs)==2:
        key=doc.GetElement(plan.Duplicate(DB.ViewDuplicateOption.Duplicate))
        key.Name=plan.Name+" / Key plan"
        views.append(key)
    result=[]
    for index,(view,(rect,scale,x,y)) in enumerate(zip(views,specs)):
        box=view.CropBox
        a,b,c,d=[v/304.8 for v in rect]
        box.Min,box.Max=DB.XYZ(a,b,box.Min.Z),DB.XYZ(c,d,box.Max.Z)
        view.CropBox,view.CropBoxActive,view.CropBoxVisible=box,True,False
        view.Scale=scale
        title=view.get_Parameter(DB.BuiltInParameter.VIEW_DESCRIPTION)
        if title and not title.IsReadOnly:
            title.Set("Whole floor" if index else "Air distribution")
        for item in ("OST_DuctCurves","OST_FlexDuctCurves","OST_DuctTerminal","OST_DuctFitting","OST_MechanicalEquipment","OST_RvtLinks"):
            cat=DB.Category.GetCategory(doc,getattr(DB.BuiltInCategory,item))
            if cat and view.IsCategoryOverridable(cat.Id):
                settings=view.GetCategoryOverrides(cat.Id)
                if item=="OST_RvtLinks":
                    settings.SetHalftone(True)
                else:
                    settings.SetProjectionLineWeight(2)
                    settings.SetCutLineWeight(2)
                view.SetCategoryOverrides(cat.Id,settings)
        # Preserve existing system filters and their line colours. Solid
        # projection fills obscure the actual duct edges on monochrome plots.
        for element in original["elements"]:
            if element["category"] not in ("OST_DuctCurves","OST_DuctFitting","OST_FlexDuctCurves"):
                continue
            eid=DB.ElementId(element["id"])
            settings=view.GetElementOverrides(eid)
            settings.SetSurfaceForegroundPatternVisible(False)
            settings.SetSurfaceBackgroundPatternVisible(False)
            view.SetElementOverrides(eid,settings)
        result.append((view,x,y))
    if len(views)==2:
        # Native detail lines identify the primary crop on the whole-floor plan.
        tr=plan.CropBox.Transform
        a,b,c,d=specs[0][0]
        corners=[]
        for x,y in ((a,b),(c,b),(c,d),(a,d)):
            p=tr.OfPoint(DB.XYZ(x/304.8,y/304.8,0))
            corners.append(DB.XYZ(p.X,p.Y,plan.GenLevel.Elevation))
        for start,end in zip(corners,corners[1:]+corners[:1]):
            doc.Create.NewDetailCurve(views[1],DB.Line.CreateBound(start,end))
    return result


def add_plan(doc, original, work, title_id):
    level_id = DB.ElementId(original["level_id"])
    source_views = [v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)
                    if not v.IsTemplate and v.ViewType == DB.ViewType.FloorPlan and v.GenLevel and v.GenLevel.Id == level_id]
    targets = set(e["id"] for e in original["elements"] if e["category"]=="OST_DuctCurves")
    def score(v):
        ids = DB.FilteredElementCollector(doc,v.Id).OfCategory(DB.BuiltInCategory.OST_DuctCurves).ToElementIds()
        return (len(targets.intersection(i.Value for i in ids)),v.Discipline==DB.ViewDiscipline.Mechanical)
    if source_views:
        base = max(source_views,key=score)
        plan = doc.GetElement(base.Duplicate(DB.ViewDuplicateOption.Duplicate))
    else:
        family = next(v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType) if v.ViewFamily==DB.ViewFamily.FloorPlan)
        plan = DB.ViewPlan.Create(doc,family.Id,level_id)
    plan.Name = work["plan_name"]
    plan.ViewTemplateId = DB.ElementId.InvalidElementId
    plan.Discipline = DB.ViewDiscipline.Mechanical
    plan.DetailLevel = DB.ViewDetailLevel.Fine
    if work.get("compact_floor"):
        for name in ("OST_Sections","OST_Elev","OST_Callouts","OST_ReferenceViewer"):
            category_id = getattr(DB.BuiltInCategory,name,None)
            category = DB.Category.GetCategory(doc,category_id) if category_id else None
            if category and plan.CanCategoryBeHidden(category.Id):
                plan.SetCategoryHidden(category.Id,True)
    for item in ("OST_DuctCurves","OST_FlexDuctCurves","OST_DuctTerminal","OST_DuctFitting","OST_MechanicalEquipment","OST_RvtLinks"):
        cat = DB.Category.GetCategory(doc,getattr(DB.BuiltInCategory,item))
        if plan.CanCategoryBeHidden(cat.Id):plan.SetCategoryHidden(cat.Id,False)
    sheet = make_sheet(doc,title_id,work["plan_sheet"],work["plan_name"],work)
    low,high = sheet.Outline.Min,sheet.Outline.Max
    if work.get("compact_floor"):
        placements=air_viewports(doc,plan,original,work,high.U-low.U,high.V-low.V)
    else:
        box = plan.CropBox
        pts = [p for room in original["rooms"] for ring in room["loops_mm"] for p in ring]
        pts += [p for e in original["elements"] for p in (e["bounds_mm"] or [])]
        local = [box.Transform.Inverse.OfPoint(DB.XYZ(*[v/304.8 for v in p])) for p in pts]
        pad = 4500/304.8
        a,b = min(p.X for p in local)-pad,min(p.Y for p in local)-pad
        c,d = max(p.X for p in local)+pad,max(p.Y for p in local)+pad
        box.Min,box.Max = DB.XYZ(a,b,box.Min.Z),DB.XYZ(c,d,box.Max.Z)
        plan.CropBox,plan.CropBoxActive,plan.CropBoxVisible = box,True,False
        for scale in (50,75,100,125,150,200,250,300,500):
            if (c-a)/scale < (high.U-low.U)*.78 and (d-b)/scale < (high.V-low.V)*.78:
                plan.Scale = scale
                break
        placements=[(plan,.45,.52)]
    style = doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType)
    if work.get("compact_floor") and plan.Scale<=25:
        style=schedule_text(doc,"BSA Plan 3.5 mm",3.5)
    for note in work["notes"]:
        x,y = note["xy_mm"]
        text=DB.TextNote.Create(doc,plan.Id,DB.XYZ(x/304.8,y/304.8,plan.GenLevel.Elevation),note["text"],style)
        if "leader_mm" in note:
            ex,ey=note["leader_mm"]
            leader=text.AddLeader(DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L if ex<x else DB.TextNoteLeaderTypes.TNLT_STRAIGHT_R)
            leader.End=DB.XYZ(ex/304.8,ey/304.8,plan.GenLevel.Elevation)
    doc.Regenerate()
    for view,x,y in placements:
        center = DB.XYZ(low.U+x*(high.U-low.U),low.V+y*(high.V-low.V),0)
        DB.Viewport.Create(doc,sheet.Id,view.Id,center)
    DB.StartingViewSettings.GetStartingViewSettings(doc).ViewId = sheet.Id
    return sheet


def project_title_type(doc):
    titles=[t for t in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_TitleBlocks)
            .WhereElementIsNotElementType() if isinstance(t,DB.FamilyInstance)]
    if titles:
        return max(titles,key=lambda t:t.get_BoundingBox(doc.GetElement(t.OwnerViewId)).Max.X-
                   t.get_BoundingBox(doc.GetElement(t.OwnerViewId)).Min.X).GetTypeId()
    types=list(DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType())
    if not types:raise ValueError("The project requires a loaded drawing title block")
    return types[0].Id


def issue_frame(doc,title_id,path,office):
    family=doc.EditFamily(doc.GetElement(title_id).Family)
    tr=DB.Transaction(family,"Prepare office issue frame")
    try:
        tr.Start()
        words={"Consultant","Address","Phone"}
        if office=="residential":
            words.update(("Fax","E-mail","Email","www.autodesk.com","www.autodesk.com/"))
            for image in list(DB.FilteredElementCollector(family).OfClass(DB.ImageInstance)):
                family.Delete(image.Id)
        if office:
            for note in list(DB.FilteredElementCollector(family).OfClass(DB.TextNote)):
                lines={line.strip() for line in note.Text.splitlines() if line.strip()}
                trial=office=="residential" and ("Consultant" in note.Text or "autodesk.com" in note.Text.lower())
                if trial or (lines and lines.issubset(words)):family.Delete(note.Id)
        # DWG export renders Revit's automatic print clock at the Unix epoch.
        # Retain the editable issue date and remove the separate print clock.
        for label in list(DB.FilteredElementCollector(family).OfClass(DB.AnnotationLabel)):
            fields=[f.GetParameterDefinition(family).BuiltInParameter for f in label.GetParameterFormatting()]
            if fields in ([DB.BuiltInParameter.SHEET_DATE],[DB.BuiltInParameter.SHEET_FILE_PATH]):family.Delete(label.Id)
        if tr.Commit()!=DB.TransactionStatus.Committed:raise ValueError("Could not prepare office issue frame")
        family.SaveAs(path)
    finally:
        if tr.GetStatus()==DB.TransactionStatus.Started:tr.RollBack()
        if not family.IsModified:family.Close(False)


def write_group(doc,group):
    for member in group["rows"]:
        e = doc.GetElement(DB.ElementId(member["id"]))
        if not e or e.UniqueId != member["uid"]:
            raise ValueError("Schedule member changed before issue")
        for spec,value in zip(FIELDS,[group["key"]]+member["cells"]):
            p = e.get_Parameter(Guid(spec[1]))
            if not p or p.IsReadOnly or (p.AsString() != value and not p.Set(value)):
                raise ValueError("Could not write native member field "+spec[0])


def refresh_storey(doc, work, prior):
    tr = DB.Transaction(doc,"Refresh measured issue notes and native schedule fields")
    tr.Start()
    try:
        for note in work["notes"]:
            old = prior["notes"][note["key"]]
            instance = doc.GetElement(old["uid"])
            if (not isinstance(instance,DB.TextNote) or instance.OwnerViewId.Value != prior["plan_id"]
                    or instance.Text.strip() != old["text"].strip()):
                raise ValueError("The previously issued note changed before revision")
            x,y = note["xy_mm"]
            instance.Coord = DB.XYZ(x/304.8,y/304.8,instance.Coord.Z)
            instance.Text = note["text"]
            leaders = list(instance.GetLeaders())
            if "leader_mm" in note:
                ex,ey=note["leader_mm"]
                leader = leaders[0] if leaders else instance.AddLeader(
                    DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L if ex<x else DB.TextNoteLeaderTypes.TNLT_STRAIGHT_R)
                leader.End=DB.XYZ(ex/304.8,ey/304.8,instance.Coord.Z)
            elif leaders:
                instance.RemoveLeaders()
        for group in work["groups"]:
            write_group(doc,group)
        if work.get("duty_block"):place_duty_notes(doc,work,prior)
        if tr.Commit()!=DB.TransactionStatus.Committed:
            raise ValueError("Could not save the refreshed sheets")
    finally:
        if tr.GetStatus()==DB.TransactionStatus.Started:tr.RollBack()


def author_storey(doc, original, work):
    title_id=project_title_type(doc)
    frame=None
    if work.get("office_title") or work.get("compact_floor"):
        original_type=doc.GetElement(title_id).get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
        frame=os.path.join(os.path.dirname(work["definition_file"]),
                           "Sales Office Sheet.rfa" if work.get("office_title") else "Air Distribution Sheet.rfa")
        issue_frame(doc,title_id,frame,bool(work.get("office_title")))
    tr = DB.Transaction(doc,"Issue measured storey plan and native air schedules")
    tr.Start()
    try:
        if frame:
            import clr
            loaded=clr.Reference[DB.Family]()
            if not doc.LoadFamily(frame,loaded):raise ValueError("Could not load the issue sheet frame")
            title_id=next(i for i in loaded.Value.GetFamilySymbolIds() if
                          doc.GetElement(i).get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()==original_type)
        if work.get("office_title"):
            for key,placeholder,value in (("PROJECT_NAME","Project Name",work["office_title"]),
                        ("PROJECT_NUMBER","Project Number","M04_01_2024_001"),("CLIENT_NAME","Owner",""),
                        ("PROJECT_ISSUE_DATE","Issue Date",work["issue_date"])):
                p=doc.ProjectInformation.get_Parameter(getattr(DB.BuiltInParameter,key))
                if p and not p.IsReadOnly and (p.AsString() or "") in ("",placeholder):p.Set(value)
        ids = bind_fields(doc,work["definition_file"])
        body=schedule_text(doc,"BSA Schedule 3.5 mm",3.5)
        heading=schedule_text(doc,"BSA Schedule 5 mm",5)
        plan_sheet=add_plan(doc,original,work,title_id)
        factor=1
        if work.get("compact_floor") and (plan_sheet.Outline.Max.U-plan_sheet.Outline.Min.U)*304.8>=1100:
            body=schedule_text(doc,"BSA Schedule 4.5 mm",4.5)
            heading=schedule_text(doc,"BSA Schedule 6 mm",6)
            factor=1.25
        sheets = {}
        for group in work["groups"]:
            write_group(doc,group)
            schedule = new_schedule(doc,group,ids,(body,body,heading),factor)
            number = group["sheet"]
            if number not in sheets:sheets[number]=make_sheet(doc,title_id,number,work["level"]+" / Air duties",work)
            sheet = sheets[number]
            low,high = sheet.Outline.Min,sheet.Outline.Max
            x = low.U+(high.U-low.U)*(.06 if group["column"]==0 else .45)
            y = high.V-(high.V-low.V)*.08-group["offset_mm"]/304.8
            DB.ScheduleSheetInstance.Create(doc,sheet.Id,schedule.Id,DB.XYZ(x,y,0))
        doc.Regenerate()
        if work.get("duty_block"):place_duty_notes(doc,work,None)
        if tr.Commit()!=DB.TransactionStatus.Committed:raise ValueError("Native sheet transaction did not commit")
    except:
        if tr.GetStatus()==DB.TransactionStatus.Started:tr.RollBack()
        raise
