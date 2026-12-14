"""Fixed Revit operations for approved joint sets, also used by design authors.

Nearest connector and native fitting dispatch adapted from conector_perto and
liga in revit-hydro-designer tools/m6g_rede_final.py. MIT, Copyright (c) 2026
Thayna Barreiro. See bsa/_water/hydro_vendor/LICENSE and upstream.json.
"""
# ruff: noqa: F821

import os
from Autodesk.Revit import DB
from Autodesk.Revit.Exceptions import RegenerationFailedException


def connections(e):
    cm = (
        e.ConnectorManager
        if isinstance(e, DB.MEPCurve)
        else e.MEPModel.ConnectorManager
    )
    return [c for c in cm.Connectors if c.ConnectorType == DB.ConnectorType.End]


def nearest(e, point, number):
    best, dmin = None, float("inf")
    for c in connections(e):
        distance = c.Origin.DistanceTo(point)
        if distance < dmin:
            best, dmin = c, distance
    if best is None or int(best.Id) != number or dmin * 304.8 > 0.001:
        raise ValueError("Connector moved or identity changed")
    return best


def identify(doc, p):
    elem = doc.GetElement(p["uid"])
    if (
        not elem
        or elem.Pinned
        or elem.GroupId != DB.ElementId.InvalidElementId
        or elem.DesignOption is not None
        or isinstance(elem, DB.FamilyInstance)
        and elem.SuperComponent is not None
        or elem.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).AsString()
        != p["mark"]
    ):
        raise ValueError("Owner changed or not editable")
    (end,) = [c for c in connections(elem) if int(c.Id) == p["port"]]
    pos = doc.ActiveProjectLocation.GetProjectPosition(end.Origin)
    xyz = [pos.EastWest, pos.NorthSouth, pos.Elevation]
    if (
        end.IsConnected
        or max(abs(x * 0.3048 - y) for x, y in zip(xyz, p["point"])) > 1e-6
    ):
        raise ValueError("Position or status changed")
    return nearest(elem, end.Origin, p["port"])


def connect(doc, item):
    ends = [identify(doc, p) for p in item["ports"]]
    a, b = ends[:2]
    kind = item["kind"]
    if "sweep" in item:
        fit = place_bend(doc, item, ends)
    elif kind == "tee":
        fit = doc.Create.NewTeeFitting(a, b, ends[2])
    elif kind == "elbow":
        fit = doc.Create.NewElbowFitting(a, b)
    elif kind == "transition":
        fit = doc.Create.NewTransitionFitting(a, b)
    elif kind == "union":
        fit = doc.Create.NewUnionFitting(a, b)
    elif kind == "device":
        join_faces(a, b)
        return None
    else:
        raise ValueError("Unexpected joint type")
    if not fit or not fit.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).Set(
        item["id"]
    ):
        raise ValueError("Failed to mark the fitting")
    return fit.UniqueId


class JointFailures(DB.IFailuresPreprocessor):
    def __init__(self, events):
        self.events = events

    def PreprocessFailures(self, access):
        rollback = False
        for msg in access.GetFailureMessages():
            severity = msg.GetSeverity()
            self.events.append(
                dict(
                    message=msg.GetDescriptionText(),
                    ids=[int(k.Value) for k in msg.GetFailingElementIds()],
                    severity=str(severity),
                )
            )
            if severity != DB.FailureSeverity.Warning:
                rollback = True
        if rollback:
            return DB.FailureProcessingResult.ProceedWithRollBack
        return DB.FailureProcessingResult.Continue


def relocate(doc, group):
    lines = {}
    updated = []
    for item in group:
        vertex = item["offset"]["vertex_m"]
        ports = []
        for p in item["ports"]:
            end = identify(doc, p)
            line = end.Owner.Location.Curve
            points = lines.setdefault(
                p["uid"], [line.GetEndPoint(0), line.GetEndPoint(1)]
            )
            i = 0 if end.Origin.DistanceTo(line.GetEndPoint(0)) < 1e-6 else 1
            delta = [(a - b) / 0.3048 for a, b in zip(vertex, p["point"])]
            points[i] = end.Origin + internal_vector(doc, delta)
            ports.append(dict(p, point=vertex))
        updated.append(dict(item, ports=ports))
    for uid, points in sorted(lines.items()):
        doc.GetElement(uid).Location.Curve = DB.Line.CreateBound(*points)
    doc.Regenerate()
    return updated


def fit_batch(doc, entries, report):
    # Some routing failures appear only at transaction commit. Isolate those
    # groups by replaying both halves against the last committed document.
    events = []
    joined = []
    failed = []
    tx = DB.Transaction(doc, "Install designed MEP joints")
    tx.Start()
    opts = tx.GetFailureHandlingOptions()
    opts.SetFailuresPreprocessor(JointFailures(events))
    opts.SetClearAfterRollback(True)
    tx.SetFailureHandlingOptions(opts)
    try:
        for group in entries:
            part = DB.SubTransaction(doc)
            part.Start()
            try:
                rows = relocate(doc, group) if len(group) > 1 else group
                done = [dict(id=item["id"], uid=connect(doc, item)) for item in rows]
                if part.Commit() != DB.TransactionStatus.Committed:
                    raise ValueError("Component transaction failed")
                joined.extend(done)
            except RegenerationFailedException:
                raise
            except Exception as error:
                if part.GetStatus() == DB.TransactionStatus.Started:
                    part.RollBack()
                failed.extend(dict(id=item["id"], reason=str(error)) for item in group)
        ok = tx.Commit() == DB.TransactionStatus.Committed
    finally:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()
    report["trials"].append(
        dict(
            ids=[r["id"] for group in entries for r in group],
            committed=ok,
            events=events,
        )
    )
    if ok:
        report["joined"].extend(joined)
        report["holds"].extend(failed)
    elif len(entries) > 1:
        mid = len(entries) // 2
        fit_batch(doc, entries[:mid], report)
        fit_batch(doc, entries[mid:], report)
    else:
        report["holds"].extend(
            dict(id=r["id"], reason="Revit rollback", events=events) for r in entries[0]
        )


def fitting_ids(doc):
    found = set()
    for category in (
        DB.BuiltInCategory.OST_PipeFitting,
        DB.BuiltInCategory.OST_DuctFitting,
    ):
        for e in (
            DB.FilteredElementCollector(doc)
            .OfCategory(category)
            .WhereElementIsNotElementType()
        ):
            found.add(e.UniqueId)
    return found


def name_secondary(doc, report, old):
    # Revit can add reducers at one or both ends of a tee. Give every new
    # reducer an identity tied to its parent. Never relabel existing content.
    primary = {j["uid"]: j["id"] for j in report["joined"] if j["uid"]}
    extra = fitting_ids(doc) - old - set(primary)
    created = []
    if not extra:
        return created
    tx = DB.Transaction(doc, "Mark automatic transitions")
    tx.Start()
    try:
        for uid in sorted(extra):
            e = doc.GetElement(uid)
            links = [
                (primary[p.Owner.UniqueId], int(p.Id))
                for c in connections(e)
                for p in c.AllRefs
                if p.Owner.UniqueId in primary and c.IsConnectedTo(p)
            ]
            if len(links) != 1 or len(connections(e)) != 2:
                raise ValueError("Unexpected additional fitting")
            parent, number = links[0]
            name = parent + "-T" + str(number)
            if not e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).Set(name):
                raise ValueError("Cannot identify automatic transition")
            created.append(dict(id=name, uid=uid, parent=parent))
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError("Automatic fitting naming rolled back")
    finally:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()
    return created


def install(doc, entries):
    old = fitting_ids(doc)
    report = dict(joined=[], holds=[], trials=[], families=load_bends(doc, entries))
    rows = {r["id"]: r for r in entries}
    groups = []
    for r in entries:
        if "offset" not in r:
            groups.append([r])
        elif r["id"] == r["offset"]["batch"][0]:
            groups.append([rows[tag] for tag in r["offset"]["batch"]])
    for i in range(0, len(groups), 32):
        fit_batch(doc, groups[i : i + 32], report)
        with open(
            os.path.join(os.path.dirname(JOB["output"]), "progress.txt"),
            "a",
            encoding="utf8",
        ) as fp:
            fp.write(
                "%s installed, %s held, %s trials\n"
                % (len(report["joined"]), len(report["holds"]), len(report["trials"]))
            )
    report["secondary"] = name_secondary(doc, report, old)
    return report
