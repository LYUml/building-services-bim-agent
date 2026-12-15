"""Executed by the private Revit runner after the existing floor reader."""
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit import DB
from System.Collections.Generic import List


def pressure_systems(doc):
    settings = DB.Mechanical.DuctSettings.GetDuctSettings(doc)
    convert = DB.UnitUtils.ConvertFromInternalUnits
    air = dict(density_kg_m3=convert(settings.AirDensity,DB.UnitTypeId.KilogramsPerCubicMeter),
               viscosity_pa_s=convert(settings.AirDynamicViscosity,DB.UnitTypeId.PascalSeconds))
    systems = []
    for system in DB.FilteredElementCollector(doc).OfClass(DB.Mechanical.MechanicalSystem):
        row = dict(id=system.Id.Value, uid=system.UniqueId, name=system.Name)
        try:
            base = system.BaseEquipmentConnector
            row.update(base=[base.Owner.Id.Value,base.Id] if base else None,
                       calculation=str(doc.GetElement(system.GetTypeId()).CalculationLevel),
                       well_connected=bool(system.IsWellConnected), multiple_networks=bool(system.IsMultipleNetwork),
                       critical_numbers=list(system.GetCriticalPathSectionNumbers()), sections=[],
                       critical_pa=convert(system.PressureLossOfCriticalPath,DB.UnitTypeId.Pascals))
            for i in range(system.SectionsCount):
                section = system.GetSectionByIndex(i)
                row["sections"].append(dict(number=section.Number, ids=sorted(set(e.Value for e in section.GetElementIds())),
                                            flow_l_s=section.Flow*28.316846592,
                                            total_loss_pa=convert(section.TotalPressureLoss,DB.UnitTypeId.Pascals)))
        except Exception as exc:
            # A system without calculated sections still provides physical evidence.
            row["unavailable"] = str(exc)
        systems.append(row)
    return dict(air=air,systems=systems)


def read_air_design(doc):
    links = [e for e in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance)
             if e.GetLinkDocument() and same_path(e.GetLinkDocument().PathName, JOB["link"])]
    if len(links) != 1:
        raise ValueError("Expected one loaded instance of the selected architectural link")
    link = links[0]
    arch = architecture(link)
    transform = link.GetTotalTransform()
    arch["ceiling_tops"] = []
    for ceiling in DB.FilteredElementCollector(link.GetLinkDocument()).OfClass(DB.Ceiling):
        for ref in DB.HostObjectUtils.GetTopFaces(ceiling):
            face = ceiling.GetGeometryObjectFromReference(ref)
            loops = [[xyz(transform.OfPoint(p)) for edge in ring for p in list(edge.Tessellate())[:-1]]
                     for ring in face.EdgeLoops]
            arch["ceiling_tops"].append(dict(id=ceiling.Id.Value, loops_mm=loops))
    rows = native_elements(doc)
    for row in rows:
        element = doc.GetElement(DB.ElementId(row["id"]))
        if row["category"] in ("OST_DuctCurves", "OST_FlexDuctCurves"):
            length = element.get_Parameter(DB.BuiltInParameter.CURVE_ELEM_LENGTH)
            row["native_length_mm"] = length.AsDouble()*304.8 if length and length.HasValue else None
        elif row["category"] == "OST_DuctFitting" and element.MEPModel:
            row["part_type"] = str(element.MEPModel.PartType)
        native_ports = {c.Id:c for c in hvac(element)}
        for port in row["ports"]:
            connector = native_ports[port["id"]]
            cs = connector.CoordinateSystem
            port["axes"] = [[round(n,9) for n in (u.X,u.Y,u.Z)] for u in (cs.BasisX,cs.BasisY,cs.BasisZ)]
            port["connected"] = connector.IsConnected
            port["system_type"] = str(connector.DuctSystemType)
    return dict(schema="bsa.air-design-observation/1", action="inspect", model_modified=doc.IsModified,
                application=doc.Application.VersionBuild, architecture=arch, elements=rows,
                pressure=pressure_systems(doc), link_sha256=JOB["link_sha256"], model_sha256=hash_file(doc.PathName))


def hash_file(path):
    with open(path, "rb") as stream:
        return hashlib.sha256(stream.read()).hexdigest()


def capture_case():
    active_copy()
    app = __revit__.Application
    if hash_file(JOB["model"]) != JOB["source_sha256"] or hash_file(JOB["link"]) != JOB["link_sha256"]:
        raise ValueError("The private model or its architectural source changed")
    doc = app.OpenDocumentFile(JOB["model"])
    try:
        if not same_path(doc.PathName,JOB["model"]) or doc.IsFamilyDocument or doc.IsWorkshared or doc.IsLinked:
            raise ValueError("The audit requires the selected standalone mechanical project")
        if JOB.get("control"):
            prepare_benchmark_case(doc, JOB["control"])
            doc.Save()
    finally:
        doc.Close(False)
    reopened = app.OpenDocumentFile(JOB["model"])
    try:
        if not same_path(reopened.PathName,JOB["model"]) or reopened.IsModified:
            raise ValueError("Could not reopen the saved case cleanly")
        observed = read_air_design(reopened)
        if reopened.IsModified:
            raise ValueError("The inspection modified the reopened project")
        publish_native(os.path.join(os.path.dirname(JOB["output"]), "reopened.json"), observed)
    finally:
        if not reopened.Close(False):
            raise ValueError("Could not close the private reopened project")
    return dict(saved_closed_reopened=True, source_sha256=JOB["source_sha256"], model_sha256=observed["model_sha256"],
                link_sha256=observed["link_sha256"], application=observed["application"])


if JOB.get("operation", "capture") == "capture":
    try:
        audit_capture = capture_case()
    except Exception:
        audit_capture = dict(error=traceback.format_exc())
    publish_native(JOB["output"], audit_capture)
