"""Bounded corrections on a newly authored job. No existing document is edited."""
# ruff: noqa: F821


def feedback_end(owner, target, air):
    ends = placed(owner) if air else pipe_ends(owner)
    matches = [
        c for c in ends if c.Origin.DistanceTo(target) <= (0.0001 if air else 0.0002)
    ]
    if len(matches) != 1:
        raise ValueError("Ambiguous job face on " + mark(owner))
    return matches[0]


def job_owner(doc, ids, key):
    e = doc.GetElement(ids[key])
    if (
        e is None
        or mark(e) != key
        or e.Pinned
        or e.GroupId != DB.ElementId.InvalidElementId
        or e.DesignOption is not None
        or isinstance(e, DB.FamilyInstance)
        and e.SuperComponent is not None
    ):
        raise ValueError("Missing or protected job element " + key)
    return e


def service_faces(doc, ids, table, tag, side):
    row = JOB[table][tag]
    target = pt(row["start" if side == "a" else "end"])
    run = job_owner(doc, ids, tag)
    owner = job_owner(doc, ids, row[side])
    air = table == "ducts"
    first = feedback_end(run, target, air)
    second = feedback_end(owner, target, air)
    size = row["mm" if air else "nominal_mm"]
    expected_type = "DomainHvac" if air else "DomainPiping"
    if (
        any(
            c.Domain.ToString() != expected_type
            or c.Shape != DB.ConnectorProfileType.Round
            or abs(c.Radius * 609.6 - size) > 0.01
            for c in (first, second)
        )
        or first.CoordinateSystem.BasisZ.DotProduct(second.CoordinateSystem.BasisZ)
        > -0.9997
    ):
        raise ValueError("Face size or direction differs on " + tag + " / " + side)
    return first, second


def terminal_driver(doc, ids, key):
    e = job_owner(doc, ids, key)
    fields = list(e.GetParameters("Design airflow"))
    if (
        len(fields) != 1
        or fields[0].IsReadOnly
        or fields[0].IsShared
        or fields[0].Definition.GetDataType() != DB.SpecTypeId.AirFlow
    ):
        raise ValueError("Preserve unavailable or controlled air duties at " + key)
    return fields[0]


def feedback_scan(doc, ids):
    fixes = []
    seen = set()
    for table in ("ducts", "pipes"):
        for tag, row in sorted(JOB[table].items()):
            for side in ("a", "b"):
                c, p = service_faces(doc, ids, table, tag, side)
                key = row[side]
                if not physical_pair(c, p):
                    if any(
                        pin.IsConnected
                        or any(
                            r.ConnectorType == DB.ConnectorType.End
                            and r.Owner.Id != pin.Owner.Id
                            for r in pin.AllRefs
                        )
                        for pin in (c, p)
                    ):
                        raise ValueError(
                            "Occupied or asymmetric connection on " + tag + " / " + key
                        )
                    fixes.append(
                        dict(
                            action="join",
                            run=tag,
                            table=table,
                            side=side,
                            owner=key,
                            run_port=int(c.Id),
                            owner_port=int(p.Id),
                            point_m=coord(c.Origin),
                        )
                    )
                if table == "ducts" and JOB["nodes"][key]["kind"] == "terminal":
                    if (
                        key in seen
                        or row["q"] <= 0
                        or p.AssignedDuctFlowConfiguration.ToString() != "Preset"
                    ):
                        raise ValueError("Invalid terminal source at " + key)
                    seen.add(key)
                    field = terminal_driver(doc, ids, key)
                    q = field.AsDouble() * factor if field.HasValue else None
                    if q is None or q <= 0 or abs(q - row["q"]) > 0.01:
                        fixes.append(
                            dict(
                                action="bind",
                                owner=key,
                                run=tag,
                                before_m3h=q,
                                target_m3h=row["q"],
                            )
                        )
                    elif abs(p.AssignedFlow * factor - row["q"]) > 0.01:
                        raise ValueError("Terminal parameter does not drive " + key)
    if seen != set(k for k, r in JOB["nodes"].items() if r["kind"] == "terminal"):
        raise ValueError("Incomplete design terminal coverage")
    return fixes


def restore_job(doc, ids):
    """One corrective transaction at most. A failed recheck discards the unsaved document."""
    feedback = dict(
        status="review",
        changes=[],
        attempts=0,
        source="Generated service graph and branch duties",
    )
    placement["feedback"] = feedback
    fixes = feedback_scan(doc, ids)
    feedback["changes"] = fixes
    if fixes:

        def restore():
            for row in fixes:
                if row["action"] == "bind":
                    param = terminal_driver(doc, ids, row["owner"])
                    if not param.Set(row["target_m3h"] / factor):
                        raise ValueError(
                            "Cannot write terminal flow at " + row["owner"]
                        )
                else:
                    c, p = service_faces(
                        doc, ids, row["table"], row["run"], row["side"]
                    )
                    if (
                        int(c.Id) != row["run_port"]
                        or int(p.Id) != row["owner_port"]
                        or c.IsConnected
                        or p.IsConnected
                    ):
                        raise ValueError("Joint state changed during repair")
                    join_faces(c, p)
            doc.Regenerate()
            if feedback_scan(doc, ids):
                raise ValueError("Unresolved connection or driver after one correction")

        feedback["attempts"] = 1
        transaction(doc, "Restore intended service links and terminal duties", restore)
        if feedback_scan(doc, ids):
            raise ValueError("Native regeneration changed repaired service controls")
    feedback["status"] = "corrected" if fixes else "unchanged"
    feedback["checked_joints"] = 2 * (len(JOB["ducts"]) + len(JOB["pipes"]))
