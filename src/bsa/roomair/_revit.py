"""Private room context extension for the Revit batch job."""
# ruff: noqa: F821


def room_enclosure(doc, levels):
    for i, level in enumerate(levels):
        record = JOB["levels"][i]
        z = record["z"]
        typ = next(
            t
            for t in collect(doc, DB.ViewFamilyType)
            if t.ViewFamily == DB.ViewFamily.FloorPlan
        )
        plan = DB.ViewPlan.Create(doc, typ.Id, level.Id)
        plan.Name = "Room boundaries - " + level.Name
        sketch = DB.SketchPlane.Create(
            doc, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, pt([0, 0, z]))
        )
        curves = DB.CurveArray()
        for r in record["boundaries"]:
            for c in profile(r["ring"], z):
                curves.Append(c)
        if curves.Size:
            doc.Create.NewRoomBoundaryLines(sketch, curves, plan)
            doc.Regenerate()
        for r in record["boundaries"]:
            x, y = r["seed"]
            room = doc.Create.NewRoom(level, DB.UV(x / 0.3048, y / 0.3048))
            room.Number = r["key"]
            room.get_Parameter(BIP.ROOM_NAME).Set(r["kind"])
            if r.get("target"):
                room.get_Parameter(BIP.ALL_MODEL_INSTANCE_COMMENTS).Set(r["target"])
            room.get_Parameter(BIP.ROOM_UPPER_OFFSET).Set(r["h"] / 0.3048)
        for name, pieces in record["objects"].items():
            if not pieces:
                continue
            model = DB.DirectShape.CreateElement(
                doc, DB.ElementId(DB.BuiltInCategory.OST_GenericModel)
            )
            model.ApplicationId = "BSA"
            model.ApplicationDataId = level.Name + " " + name
            parts = List[DB.GeometryObject]()
            for q in pieces:
                loops = List[DB.CurveLoop]()
                for ring in q["rings"]:
                    loops.Add(profile(ring, q["z"]))
                parts.Add(
                    DB.GeometryCreationUtilities.CreateExtrusionGeometry(
                        loops, DB.XYZ.BasisZ, q["h"] / 0.3048
                    )
                )
            model.SetShape(parts)
            tag(model, model.ApplicationDataId)


def room_check(doc):
    rooms = (
        DB.FilteredElementCollector(doc)
        .OfCategory(DB.BuiltInCategory.OST_Rooms)
        .WhereElementIsNotElementType()
    )
    return dict(
        solar_targets=dict(
            (v.Number, v.get_Parameter(BIP.ALL_MODEL_INSTANCE_COMMENTS).AsString())
            for v in rooms
            if v.get_Parameter(BIP.ALL_MODEL_INSTANCE_COMMENTS).AsString()
        ),
        areas=dict((v.Number, v.Area * 0.3048**2) for v in rooms),
        context=[
            mark(e) for e in collect(doc, DB.DirectShape) if e.ApplicationId == "BSA"
        ],
    )
