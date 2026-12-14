"""Fixed pyRevit command. Only the disposable working RVT can be saved."""

# ruff: noqa: F821
import json
import os
import traceback
from Autodesk.Revit import DB

BIP = DB.BuiltInParameter
app = __revit__.Application
label = "BSA Design Airflow"


class Reload(DB.IFamilyLoadOptions):
    def OnFamilyFound(self, in_use, overwrite):
        overwrite.Value = False
        return True

    def OnSharedFamilyFound(self, shared, in_use, source, overwrite):
        return False


def edit(doc, name, action):
    tx = DB.Transaction(doc, name)
    tx.Start()
    try:
        action()
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError(name + " did not commit")
    finally:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()


def configure(doc, item):
    family = doc.GetElement(item["uid"]).Symbol.Family
    if not family.IsEditable or family.IsInPlace:
        raise ValueError("An editable loadable family is required")
    fam = doc.EditFamily(family)
    try:
        shared = fam.OwnerFamily.get_Parameter(BIP.FAMILY_SHARED)
        if not shared or shared.AsInteger():
            raise ValueError("Need an unshared terminal family")
        (connector,) = list(
            DB.FilteredElementCollector(fam).OfClass(DB.ConnectorElement)
        )
        cfg = connector.get_Parameter(BIP.RBS_DUCT_FLOW_CONFIGURATION_PARAM)
        rate = connector.get_Parameter(BIP.RBS_DUCT_FLOW_PARAM)
        manager = fam.FamilyManager
        if not cfg or not rate or manager.GetAssociatedFamilyParameter(cfg):
            raise ValueError("Unknown or driven port configuration")
        existing = manager.GetAssociatedFamilyParameter(rate)
        if existing is not None:
            name = existing.Definition.Name
            if (
                name not in (label, "Design airflow")
                or cfg.AsInteger() != 1
                or not existing.IsInstance
                or existing.IsShared
                or existing.IsDeterminedByFormula
                or existing.Definition.GetDataType() != DB.SpecTypeId.AirFlow
            ):
                raise ValueError("Preserve existing terminal controls")
            return name, False
        if cfg.AsInteger() not in (0, 1):
            raise ValueError("Only calculated or preset terminals are supported")
        edit(
            fam,
            "Bind terminal airflow",
            lambda: preset(fam, connector, label, item["flow_lps"] / 28.316846592),
        )
        if fam.LoadFamily(doc, Reload()) is None:
            raise ValueError("Could not reload terminal family")
        return label, True
    finally:
        fam.Close(False)


def reconcile(doc):
    instances = (
        DB.FilteredElementCollector(doc)
        .OfCategory(DB.BuiltInCategory.OST_DuctTerminal)
        .WhereElementIsNotElementType()
    )
    targets = {row["uid"]: row for row in JOB["targets"]}
    families = {}
    passive = set(JOB.get("passive", []))
    for e in instances:
        uid = e.UniqueId
        if uid in passive:
            passive.remove(uid)
            continue
        if (
            uid not in targets
            or e.Pinned
            or e.GroupId != DB.ElementId.InvalidElementId
            or e.SuperComponent is not None
            or e.DesignOption is not None
        ):
            raise ValueError("Scope must cover all independent, editable terminals")
        families.setdefault(e.Symbol.Family.UniqueId, []).append(uid)
    if passive or set(targets) != set(x for group in families.values() for x in group):
        raise ValueError("Terminal inventory changed")
    rows, parameters = [], {}
    for key in sorted(families):
        group = families[key]
        name, reloaded = configure(doc, targets[group[0]])
        # LoadFamily can replace the family definition's UniqueId. The placed
        # instances are the stable identities for the design ledger.
        (current,) = set(doc.GetElement(uid).Symbol.Family.UniqueId for uid in group)
        if current in parameters:
            raise ValueError("Reload merged separate terminal families")
        parameters[current] = name
        rows.append(
            dict(
                family=key,
                current=current,
                parameter=name,
                reloaded=reloaded,
                instances=group,
            )
        )

    def apply_duties():
        check = []
        for key, row in targets.items():
            e = doc.GetElement(key)
            (param,) = list(e.GetParameters(parameters[e.Symbol.Family.UniqueId]))
            if (
                param.IsReadOnly
                or param.IsShared
                or param.Definition.GetDataType() != DB.SpecTypeId.AirFlow
                or param.Element.Id != e.Id
            ):
                raise ValueError("No unique editable instance airflow")
            q = row["flow_lps"] / 28.316846592
            if not param.HasValue or abs(param.AsDouble() - q) > 1e-10:
                param.Set(q)
            check.append((key, param, row["flow_lps"]))
        for change in JOB["comments"]:
            member = doc.GetElement(change["uid"])
            comment = member.get_Parameter(BIP.ALL_MODEL_INSTANCE_COMMENTS)
            if (
                not comment
                or comment.IsReadOnly
                or member.Pinned
                or member.GroupId != DB.ElementId.InvalidElementId
                or comment.AsString() != change["before"]
                or not comment.Set(change["after"])
            ):
                raise ValueError("Uneditable or changed comment on " + change["mark"])
        doc.Regenerate()
        for key, param, target in check:
            actual = param.AsDouble() * 28.316846592
            if (
                not param.HasValue
                or actual <= 0
                or abs(actual - target) * 3.6 > JOB["duty_tolerance_m3h"]
            ):
                raise ValueError(
                    "Airflow on %s reads %s L/s, expected %s L/s"
                    % (key, actual, target)
                )

    edit(doc, "Set each terminal from the design schedule", apply_duties)
    equipment = set_equipment(doc, JOB["equipment"]) if JOB.get("equipment") else []
    tables = []
    if JOB.get("schedule"):
        edit(
            doc,
            "Create live terminal schedule",
            lambda: tables.append(terminal_schedule(doc, JOB["schedule"])),
        )
    drains = write_drains(doc, JOB["drains"]) if JOB.get("drains") else None
    doc.Save()
    return dict(
        families=rows,
        instances=len(targets),
        equipment=equipment,
        new_table=tables[0] if tables else None,
        comments=len(JOB["comments"]),
        drains=drains,
    )


try:
    if app.Documents.Size or __revit__.ActiveUIDocument is not None:
        raise ValueError("A dedicated empty host is required")
    doc = app.OpenDocumentFile(JOB["model"])
    try:
        if (
            doc.IsFamilyDocument
            or doc.IsModelInCloud
            or doc.IsWorkshared
            or doc.IsReadOnly
            or os.path.normcase(doc.PathName) != os.path.normcase(JOB["model"])
        ):
            raise ValueError("Expected a standalone working file")
        result = reconcile(doc)
    finally:
        doc.Close(False)
except Exception:
    result = dict(error=traceback.format_exc())
with open(JOB["output"] + ".tmp", "w", encoding="utf8") as stream:
    json.dump(result, stream, allow_nan=False)
os.rename(JOB["output"] + ".tmp", JOB["output"])
