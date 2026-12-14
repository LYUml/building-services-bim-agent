"""Constant-section elbows for documented geometry in a private Revit job."""
# ruff: noqa: F821

import math
from System.Collections.Generic import List


def rectangular_end(f, face, normal, center, width_axis, part):
    c = DB.ConnectorElement.CreateDuctConnector(
        f,
        DB.Mechanical.DuctSystemType.Fitting,
        DB.ConnectorProfileType.Rectangular,
        face.Reference,
    )
    for name, key in (
        ("width_mm", DB.BuiltInParameter.CONNECTOR_WIDTH),
        ("height_mm", DB.BuiltInParameter.CONNECTOR_HEIGHT),
    ):
        p = c.get_Parameter(key)
        if not p or p.IsReadOnly or not p.Set(part[name] / 304.8):
            raise ValueError("Unable to size rectangular connector")
    f.Regenerate()
    # A hosted connector can be rotated a quarter turn relative to a swept face.
    if abs(c.CoordinateSystem.BasisX.DotProduct(width_axis)) < 0.999999:
        direction = c.CoordinateSystem.BasisX
        angle = math.atan2(
            direction.CrossProduct(width_axis).DotProduct(normal),
            direction.DotProduct(width_axis),
        )
        DB.ElementTransformUtils.RotateElement(
            f, c.Id, DB.Line.CreateBound(center, center + normal), angle
        )
        f.Regenerate()
    if (
        abs(c.CoordinateSystem.BasisX.DotProduct(width_axis)) < 0.999999
        or abs(c.Width * 304.8 - part["width_mm"]) > 0.01
        or abs(c.Height * 304.8 - part["height_mm"]) > 0.01
    ):
        raise ValueError("Rectangular connector orientation or size differs")


def swept_bend(doc, part, family_path, title):
    """Sweep a constant profile. End connectors reference the actual planar faces."""
    f = doc.Application.NewFamilyDocument(family_path)
    bp = DB.BuiltInParameter
    pipe = part["pipe"]
    try:
        tx = DB.Transaction(f, "Create two-ended fitting")
        tx.Start()
        try:
            cat = (
                DB.BuiltInCategory.OST_PipeFitting
                if pipe
                else DB.BuiltInCategory.OST_DuctFitting
            )
            f.OwnerFamily.FamilyCategory = f.Settings.Categories.get_Item(cat)
            f.OwnerFamily.get_Parameter(bp.FAMILY_ALWAYS_VERTICAL).Set(0)
            f.OwnerFamily.get_Parameter(bp.FAMILY_CONTENT_PART_TYPE).Set(
                int(DB.PartType.Elbow)
            )
            fm = f.FamilyManager
            if fm.CurrentType is None:
                fm.NewType(title)
            else:
                fm.RenameCurrentType(title)
            radius = part["radius_mm"] / 304.8
            rectangular = "width_mm" in part
            x, y = [DB.XYZ(*v).Normalize() for v in part["rays"]]
            z = x.CrossProduct(y).Normalize()
            turn = (math.pi - x.AngleTo(y)) / 2
            tangent = radius * math.tan(turn)
            takeout = tangent + part["tail_mm"] / 304.8
            a, b = x.Multiply(takeout), y.Multiply(takeout)
            arc = DB.Arc.Create(
                x.Multiply(tangent),
                y.Multiply(tangent),
                (x + y).Normalize().Multiply(radius * (1 / math.cos(turn) - 1)),
            )
            path = DB.CurveLoop()
            first = DB.Line.CreateBound(a, arc.GetEndPoint(0))
            path.Append(first)
            path.Append(arc)
            path.Append(DB.Line.CreateBound(arc.GetEndPoint(1), b))
            hoop = DB.CurveLoop()
            if rectangular:
                w, h = (y, z) if part["width_in_plane"] else (z, y)
                w = w.Multiply(part["width_mm"] / 609.6)
                h = h.Multiply(part["height_mm"] / 609.6)
                corners = [a - w - h, a + w - h, a + w + h, a - w + h]
                for i in range(4):
                    hoop.Append(DB.Line.CreateBound(corners[i - 1], corners[i]))
            else:
                rim = part["diameter_mm"] / 609.6
                for i in (0, 1):
                    hoop.Append(
                        DB.Arc.Create(
                            a, rim, i * math.pi, (i + 1) * math.pi, z.CrossProduct(x), z
                        )
                    )
            loops = List[DB.CurveLoop]()
            loops.Add(hoop)
            shape = DB.GeometryCreationUtilities.CreateSweptGeometry(
                path, 0, first.GetEndParameter(0), loops
            )
            form = DB.FreeFormElement.Create(f, shape)
            f.Regenerate()
            opts = DB.Options()
            opts.ComputeReferences = True
            faces = [
                face
                for s in form.get_Geometry(opts)
                if isinstance(s, DB.Solid)
                for face in s.Faces
                if isinstance(face, DB.PlanarFace)
            ]
            for normal, at in [(x, a), (y, b)]:
                (face,) = [
                    v
                    for v in faces
                    if v.FaceNormal.DotProduct(normal) > 0.999999
                    and abs((v.Origin - at).DotProduct(normal)) < 1e-7
                ]
                if rectangular:
                    width_axis = z.CrossProduct(normal) if part["width_in_plane"] else z
                    rectangular_end(f, face, normal, at, width_axis, part)
                    continue
                if pipe:
                    c = DB.ConnectorElement.CreatePipeConnector(
                        f, DB.Plumbing.PipeSystemType.Fitting, face.Reference
                    )
                else:
                    c = DB.ConnectorElement.CreateDuctConnector(
                        f,
                        DB.Mechanical.DuctSystemType.Fitting,
                        DB.ConnectorProfileType.Round,
                        face.Reference,
                    )
                size = c.get_Parameter(bp.CONNECTOR_RADIUS)
                if size and not size.IsReadOnly:
                    size.Set(rim)
                else:
                    c.get_Parameter(bp.CONNECTOR_DIAMETER).Set(2 * rim)
            if tx.Commit() != DB.TransactionStatus.Committed:
                raise ValueError("Fitting family creation rolled back")
        finally:
            if tx.GetStatus() == DB.TransactionStatus.Started:
                tx.RollBack()
        file = os.path.join(os.path.dirname(JOB["output"]), title + ".rfa")
        f.SaveAs(file)
        loaded = f.LoadFamily(doc)
        if not loaded:
            raise ValueError("Fitting name collision")
        return doc.GetElement(next(iter(loaded.GetFamilySymbolIds())))
    finally:
        f.Close(False)


def internal_vector(doc, vector):
    # Recover the rotation from the same shared frame as the native reader.
    def coordinates(p):
        pos = doc.ActiveProjectLocation.GetProjectPosition(p)
        return DB.XYZ(pos.EastWest, pos.NorthSouth, pos.Elevation)

    origin = coordinates(DB.XYZ.Zero)
    value = DB.XYZ(*vector)
    return DB.XYZ(
        *[
            value.DotProduct((coordinates(e) - origin).Normalize())
            for e in (DB.XYZ.BasisX, DB.XYZ.BasisY, DB.XYZ.BasisZ)
        ]
    )


def load_bends(doc, entries):
    symbols = {}
    for item in entries:
        if "sweep" not in item:
            continue
        part = item["sweep"]
        # Internal coordinates include the project location's rotation. Build
        # the sweep in its working plane, including non-horizontal planes.
        rays = []
        for p in item["ports"]:
            if "offset" in item:
                r = internal_vector(doc, item["offset"]["faces"][p["mark"]]["ray"])
            else:
                r = identify(doc, p).CoordinateSystem.BasisZ.Negate()
            rays.append(tuple(round(v, 10) + 0.0 for v in (r.X, r.Y, r.Z)))
        part["rays"] = tuple(sorted(rays))
        profile = (
            (part["width_mm"], part["height_mm"], part["width_in_plane"])
            if "width_mm" in part
            else part["diameter_mm"]
        )
        key = (part["pipe"], profile, part["radius_mm"], part["tail_mm"], part["rays"])
        if key not in symbols:
            # Generated family names remain local to this job. No input path or
            # project text controls the location of a Revit family file.
            import hashlib

            title = (
                "BSA Elbow " + hashlib.sha256(str(key).encode("ascii")).hexdigest()[:12]
            )
            found = [
                f
                for f in DB.FilteredElementCollector(doc).OfClass(DB.Family)
                if f.Name == title
            ]
            if found:
                raise ValueError(
                    "Existing fitting family requires explicit reuse verification"
                )
            symbols[key] = swept_bend(doc, part, JOB["family"], title).UniqueId
        item["symbol"] = symbols[key]
    return len(symbols)


def align(doc, inst, aim, number):
    # The MEP placement transform may orient a fitting using its primary
    # connector. The two live normals determine the frame unambiguously.
    ports = sorted(connections(inst), key=lambda c: int(c.Id))
    if len(ports) != 2:
        raise ValueError("Expected two ends. Found " + str(len(ports)))
    current = ports[number].CoordinateSystem.BasisZ
    rot = current.CrossProduct(aim)
    angle = current.AngleTo(aim)
    if angle > 1e-8:
        if rot.GetLength() < 1e-8:
            rot = ports[1 - number].CoordinateSystem.BasisZ
        origin = inst.GetTransform().Origin
        DB.ElementTransformUtils.RotateElement(
            doc, inst.Id, DB.Line.CreateBound(origin, origin + rot.Normalize()), angle
        )
        doc.Regenerate()


def place_bend(doc, item, ends):
    symbol = doc.GetElement(item["symbol"])
    if not symbol.IsActive:
        symbol.Activate()
        doc.Regenerate()
    part = item["sweep"]
    take = (
        item["offset"]["takeout_mm"]
        if "offset" in item
        else part["radius_mm"] + part["tail_mm"]
    ) / 304.8
    vertex = ends[0].Origin
    legs = []
    for c in ends:
        line = c.Owner.Location.Curve
        start = c.Origin.DistanceTo(line.GetEndPoint(0)) < 1e-6
        far = line.GetEndPoint(1 if start else 0)
        ray = (far - vertex).Normalize()
        if (far.DistanceTo(vertex) - take) * 304.8 < part["minimum_straight_mm"] - 1e-5:
            raise ValueError("Remaining straight below minimum")
        legs.append((c.Owner.Id, c.Id, ray, vertex + ray.Multiply(take), far, start))
    instance = doc.Create.NewFamilyInstance(
        vertex, symbol, DB.Structure.StructuralType.NonStructural
    )
    doc.Regenerate()
    if not all(
        any(
            c.CoordinateSystem.BasisZ.DotProduct(leg[2]) > 0.999999
            for c in connections(instance)
        )
        for leg in legs
    ):
        for i, leg in enumerate(legs):
            align(doc, instance, leg[2], i)
    aligned = []
    for owner, number, ray, p, far, start in legs:
        pins = [
            c
            for c in connections(instance)
            if c.CoordinateSystem.BasisZ.DotProduct(ray) > 0.999999
        ]
        if len(pins) != 1:
            raise ValueError(
                "Fitting direction differs at %s, observed %s"
                % (ray, [str(c.CoordinateSystem.BasisZ) for c in connections(instance)])
            )
        aligned.append(p - pins[0].Origin)
    if aligned[0].DistanceTo(aligned[1]) * 304.8 > 0.001:
        raise ValueError(
            "Fitting end offsets differ by %.4f mm"
            % (aligned[0].DistanceTo(aligned[1]) * 304.8)
        )
    if aligned[0].GetLength() > 1e-8:
        DB.ElementTransformUtils.MoveElement(doc, instance.Id, aligned[0])
        doc.Regenerate()
    for owner, number, ray, p, far, start in legs:
        doc.GetElement(owner).Location.Curve = (
            DB.Line.CreateBound(p, far) if start else DB.Line.CreateBound(far, p)
        )
    doc.Regenerate()
    for owner, number, ray, p, far, start in legs:
        tip = nearest(doc.GetElement(owner), p, int(number))
        pin = min(connections(instance), key=lambda c: c.Origin.DistanceTo(p))
        if (
            pin.Origin.DistanceTo(p) * 304.8 > 0.001
            or pin.CoordinateSystem.BasisZ.DotProduct(tip.CoordinateSystem.BasisZ)
            > -0.999999
            or pin.Shape != tip.Shape
            or (
                abs(pin.Width - tip.Width) * 304.8 > 0.01
                or abs(pin.Height - tip.Height) * 304.8 > 0.01
                or abs(
                    pin.CoordinateSystem.BasisX.DotProduct(tip.CoordinateSystem.BasisX)
                )
                < 0.999999
                if "width_mm" in part
                else abs(pin.Radius - tip.Radius) * 609.6 > 0.01
            )
        ):
            raise ValueError("Unmatched elbow end")
        join_faces(tip, pin)
    return instance
