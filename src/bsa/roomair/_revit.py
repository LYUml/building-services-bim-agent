"""Private room context extension for the Revit batch job."""
# ruff: noqa: F821


def diffuser_solids(f, size, detail):
    # Square face envelope, round factory neck and a separate proposed
    # side-entry plenum. The inlet port is created on the host plate.
    ceiling = -size[2] * 0.5 - detail.get("extension_mm", 0) * 0.001
    collar = ceiling + detail["above_mm"] * 0.001
    base = collar - detail["neck_length_mm"] * 0.001
    top = size[2] * 0.5 - 0.012
    normal = [0.0, 0.0, 1.0]
    solid(f, normal, [0, 0, top], [size[1] - 0.024, size[0] - 0.024], top - collar)
    solid(
        f,
        normal,
        [0, 0, base],
        [detail["face_mm"] * 0.001] * 2,
        base - ceiling + detail["projection_mm"] * 0.001,
    )
    center = pt([0, 0, base])
    r = detail["neck_mm"] / 609.6
    loop = DB.CurveArray()
    for sign in (-1, 1):
        a = DB.XYZ.BasisX.Multiply(sign * r)
        b = DB.XYZ.BasisY.Multiply(sign * r)
        loop.Append(DB.Arc.Create(center + a, center - a, center + b))
    profile = DB.CurveArrArray()
    profile.Append(loop)
    plane = DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, center)
    f.FamilyCreate.NewExtrusion(
        True, profile, DB.SketchPlane.Create(f, plane), (collar - base) / 0.3048
    )


def diffuser_measurements(instance):
    # Measure in symbol coordinates so rotations do not inflate face dimensions.
    result = []
    for item in instance.get_Geometry(DB.Options()):
        if not isinstance(item, DB.GeometryInstance):
            continue
        for body in item.GetSymbolGeometry():
            if not isinstance(body, DB.Solid) or body.Volume <= 0:
                continue
            box = body.GetBoundingBox()
            a = box.Transform.OfPoint(box.Min)
            b = box.Transform.OfPoint(box.Max)
            width, depth = (b.X - a.X) * 304.8, (b.Y - a.Y) * 304.8
            # Revit inflates the bounding box of curved faces. Measure every
            # actual rim arc at both ends, separately from the volume check.
            arcs = [edge.AsCurve() for edge in body.Edges]
            arcs = [arc for arc in arcs if isinstance(arc, DB.Arc)]
            if arcs:
                if not all(
                    abs(arc.Radius - arcs[0].Radius) < 1e-7
                    and abs(arc.Center.X) + abs(arc.Center.Y) < 1e-7
                    for arc in arcs
                ) or not all(
                    any(abs(arc.Center.Z - z) < 1e-7 for arc in arcs)
                    for z in [a.Z, b.Z]
                ):
                    raise ValueError("Check concentric diffuser neck rims")
                width = depth = arcs[0].Radius * 609.6
            result.append(
                [
                    width,
                    depth,
                    a.Z * 304.8,
                    b.Z * 304.8,
                    body.Volume * 304.8**3,
                    len(arcs),
                ]
            )
    return result


def orient_survey(doc):
    angle = JOB["project_angle"]
    location = doc.ActiveProjectLocation
    # Verify the actual direction returned by the host, including its angle convention.
    for candidate in (-angle, angle):
        position = app.Create.NewProjectPosition(0.0, 0.0, 0.0, candidate)
        location.SetProjectPosition(DB.XYZ.Zero, position)
        doc.Regenerate()
        x, y, z = coord(pt([1, 0, 0]), doc)
        if abs(x - math.cos(angle)) + abs(y + math.sin(angle)) + abs(z) < 1e-8:
            return
    raise ValueError("Shared coordinates do not recover the survey axis")


def read_frame(doc):
    basis = [coord(pt(p), doc) for p in ([0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1])]
    edges = []
    lines = (
        DB.FilteredElementCollector(doc)
        .OfCategory(DB.BuiltInCategory.OST_RoomSeparationLines)
        .WhereElementIsNotElementType()
    )
    for line in lines:
        curve = line.GeometryCurve
        ends = [curve.GetEndPoint(i) for i in (0, 1)]
        edges.append(
            dict(
                uid=line.UniqueId,
                internal_m=[coord(p) for p in ends],
                shared_m=[coord(p, doc) for p in ends],
            )
        )
    return dict(basis_m=basis, edges=edges)


def room_enclosure(doc, levels):
    if JOB.get("project_angle"):
        orient_survey(doc)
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
        segments = record.get("separators")
        if segments is None:
            segments = [
                (a, b)
                for r in record["boundaries"]
                for a, b in zip(r["ring"], r["ring"][1:])
            ]
        for a, b in segments:
            start, end = pt(a + [z]), pt(b + [z])
            if start.DistanceTo(end) <= app.ShortCurveTolerance:
                raise ValueError("Room separation below Revit tolerance " + str((a, b)))
            curves.Append(DB.Line.CreateBound(start, end))
        if curves.Size:
            doc.Create.NewRoomBoundaryLines(sketch, curves, plan)
            doc.Regenerate()
        for r in record["boundaries"]:
            x, y = r["seed"]
            room = doc.Create.NewRoom(level, DB.UV(x / 0.3048, y / 0.3048))
            room.Number = r["key"]
            room.get_Parameter(BIP.ROOM_NAME).Set(r["kind"])
            lines = [r[k] for k in ("target", "program", "control") if r.get(k)]
            if lines:
                room.get_Parameter(BIP.ALL_MODEL_INSTANCE_COMMENTS).Set(
                    " || ".join(lines)
                )
            room.get_Parameter(BIP.ROOM_UPPER_OFFSET).Set(r["h"] / 0.3048)
        for name, pieces in record["objects"].items():
            if not pieces:
                continue
            model = DB.DirectShape.CreateElement(
                doc, DB.ElementId(DB.BuiltInCategory.OST_GenericModel)
            )
            model.ApplicationId = "BSA"
            model.ApplicationDataId = level.Name + " " + name
            if name.startswith(("CZ-","MA-","SE-")):
                if not DB.NamingUtils.IsValidName(model.ApplicationDataId):
                    raise ValueError("Invalid ceiling coordination name")
                model.Name = model.ApplicationDataId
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


def covered_length(intervals):
    """Count a probe on a common solid face once. Preserve every real gap."""
    stop = 0.0
    length = 0.0
    for low, high in sorted(intervals):
        length += max(0.0, high - max(low, stop))
        stop = max(stop, high)
    return length


def air_openings(doc, cuts):
    """Measure two clear spans and the adjacent uncut wall depth on reopened solids."""
    walls = []
    for item in collect(doc, DB.DirectShape):
        if item.ApplicationId == "BSA" and item.ApplicationDataId.endswith(" WALL"):
            for obj in item.get_Geometry(DB.Options()):
                if isinstance(obj, DB.Solid) and obj.Volume > 0:
                    box = obj.GetBoundingBox()
                    corners = [box.Transform.OfPoint(v) for v in (box.Min, box.Max)]
                    walls.append((obj, corners))
    result = {}
    angle = JOB.get("project_angle", 0)

    def point(x, y, z):
        return pt(
            [
                x * math.cos(angle) - y * math.sin(angle),
                x * math.sin(angle) + y * math.cos(angle),
                z,
            ]
        )

    def thickness(a, b):
        occupied = []
        line = DB.Line.CreateBound(a, b)
        for obj, corners in walls:
            if min(v.Z for v in corners) > max(a.Z, b.Z) or max(
                v.Z for v in corners
            ) < min(a.Z, b.Z):
                continue
            hit = obj.IntersectWithCurve(line, DB.SolidCurveIntersectionOptions())
            for i in range(hit.SegmentCount):
                edge = hit.GetCurveSegment(i)
                occupied.append(
                    sorted(a.DistanceTo(edge.GetEndPoint(j)) for j in (0, 1))
                )
            hit.Dispose()
        return covered_length(occupied) * 0.3048

    for cut in cuts:
        x, y, z = cut["centre_m"]
        width = cut["opening_m"]
        span = width + 0.02
        rise = cut.get("height_m", width) + 0.02
        depth = cut["depth_m"] / 2 + 0.02

        def probe(along, cross):
            if "along" in cut:
                u, v = cut["along"]
                return point(x + v * along + u * cross, y - u * along + v * cross, z)
            if cut.get("axis", 0) == 1:
                return point(x + cross, y + along, z)
            return point(x + along, y + cross, z)

        key = cut.get("probe") or cut["duct"]
        if key in result:
            raise ValueError("Duplicate wall opening probe " + key)
        result[key] = [
            span - thickness(probe(0, -span / 2), probe(0, span / 2)),
            rise - thickness(point(x, y, z - rise / 2), point(x, y, z + rise / 2)),
            thickness(probe(-depth, 0), probe(depth, 0)),
            thickness(probe(-depth, -span / 2), probe(depth, -span / 2)),
        ]
        if "height_m" in cut:
            # Check both jambs, head, sill and the four corners just inside
            # the proposed hole. All probes use the actual reopened solids.
            def normal(side, dz):
                offset = DB.XYZ(0, 0, dz / 0.3048)
                return thickness(
                    probe(-depth, side).Add(offset), probe(depth, side).Add(offset)
                )

            result[key].extend(
                [normal(span / 2, 0), normal(0, -rise / 2), normal(0, rise / 2)]
            )
            result[key].extend(
                normal(s * (width / 2 - 0.005), t * (cut["height_m"] / 2 - 0.005))
                for s in (-1, 1)
                for t in (-1, 1)
            )
    return result


def room_check(doc):
    rooms = (
        DB.FilteredElementCollector(doc)
        .OfCategory(DB.BuiltInCategory.OST_Rooms)
        .WhereElementIsNotElementType()
    )
    notes = {}
    program = {}
    control = {}
    for room in rooms:
        value = room.get_Parameter(BIP.ALL_MODEL_INSTANCE_COMMENTS).AsString() or ""
        for line in value.split(" || "):
            if line.startswith(("People ", "Ventilation ")):
                program[room.Number] = [
                    room.get_Parameter(BIP.ROOM_NAME).AsString(),
                    line,
                ]
            elif line.startswith(("Heat ", "Control ")):
                if room.Number in control:
                    raise ValueError("Repeated room control " + room.Number)
                control[room.Number] = line
            elif line:
                notes[room.Number] = line
    result = dict(
        solar_targets=notes,
        areas=dict((v.Number, v.Area * 0.3048**2) for v in rooms),
        context=[
            mark(e) for e in collect(doc, DB.DirectShape) if e.ApplicationId == "BSA"
        ],
    )
    if program:
        result["program"] = program
    if control:
        result["control"] = control
    if "project_angle" in JOB:
        result["frame"] = read_frame(doc)
    cuts = [c for lv in JOB["levels"] for c in lv.get("air_openings", [])]
    if cuts:
        result["air_openings"] = air_openings(doc, cuts)
    service = [c for lv in JOB["levels"] for c in lv.get("service_openings", [])]
    if service:
        result["service_openings"] = air_openings(doc, service)
    return result
