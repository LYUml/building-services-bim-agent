"""Change only explicitly approved unbound equipment presets on an isolated copy."""
# ruff: noqa: F821


def calculated_family(doc, uid, count):
    family = doc.GetElement(uid).Symbol.Family
    if not family.IsEditable or family.IsInPlace:
        raise ValueError("Expected a loadable equipment family")
    fam = doc.EditFamily(family)
    try:
        shared = fam.OwnerFamily.get_Parameter(BIP.FAMILY_SHARED)
        if not shared or shared.AsInteger():
            raise ValueError("Cannot edit shared equipment controls")
        ports = [
            c
            for c in DB.FilteredElementCollector(fam).OfClass(DB.ConnectorElement)
            if c.Domain == DB.Domain.DomainHvac
        ]
        if len(ports) != count:
            raise ValueError("Family and placed air ports differ")

        def calculate():
            for c in ports:
                cfg = c.get_Parameter(BIP.RBS_DUCT_FLOW_CONFIGURATION_PARAM)
                rate = c.get_Parameter(BIP.RBS_DUCT_FLOW_PARAM)
                if (
                    not cfg
                    or not rate
                    or cfg.IsReadOnly
                    or cfg.AsInteger() != 1
                    or fam.FamilyManager.GetAssociatedFamilyParameter(cfg)
                    or fam.FamilyManager.GetAssociatedFamilyParameter(rate)
                ):
                    raise ValueError("Preserve controlled equipment ports")
                if not cfg.Set(0) or cfg.AsInteger() != 0:
                    raise ValueError("Cannot make equipment flow calculated")

        edit(fam, "Calculate connected terminal totals", calculate)
        if fam.LoadFamily(doc, Reload()) is None:
            raise ValueError("Equipment family reload failed")
    finally:
        fam.Close(False)


def set_equipment(doc, targets):
    if not targets:
        return []
    by_uid = {e["uid"]: e for e in targets}
    families = {}
    for uid, t in by_uid.items():
        e = doc.GetElement(uid)
        if (
            e is None
            or e.Pinned
            or e.GroupId != DB.ElementId.InvalidElementId
            or e.DesignOption is not None
            or e.SuperComponent is not None
            or e.get_Parameter(BIP.ALL_MODEL_MARK).AsString() != t["mark"]
        ):
            raise ValueError("Equipment changed or protected at " + t["mark"])
        live = {
            int(c.Id): c
            for c in e.MEPModel.ConnectorManager.Connectors
            if c.Domain == DB.Domain.DomainHvac
            and c.ConnectorType == DB.ConnectorType.End
        }
        if set(live) != set(p["port"] for p in t["ports"]):
            raise ValueError("Unexpected equipment port inventory")
        for p in t["ports"]:
            c = live[p["port"]]
            if (
                c.AssignedDuctFlowConfiguration.ToString() != "Preset"
                or abs(c.AssignedFlow * 3600 * 0.3048**3 - p["assigned_m3h"]) > 0.001
            ):
                raise ValueError("Equipment driver changed at " + t["mark"])
        families.setdefault(e.Symbol.Family.UniqueId, []).append(uid)
    for e in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance):
        if e.Symbol.Family.UniqueId in families and e.UniqueId not in by_uid:
            raise ValueError("Equipment family is used outside approved scope")
    changes = []
    for family, members in sorted(families.items()):
        uid = members[0]
        calculated_family(doc, uid, len(by_uid[uid]["ports"]))
        current = set(doc.GetElement(i).Symbol.Family.UniqueId for i in members)
        if len(current) != 1:
            raise ValueError("Reload changed equipment membership")
        changes.append(
            dict(previous=family, current=next(iter(current)), instances=members)
        )
    return changes
