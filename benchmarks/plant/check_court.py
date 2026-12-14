"""Make a two-office IFC development case with competing outdoor duct routes."""

from pathlib import Path
import argparse
from hashlib import sha256
import sys
import json
import uuid
import ifcopenshell
from ifcopenshell import guid


def source(folder, *, study=None):
    folder.mkdir(parents=True, exist_ok=False)
    ifc = ifcopenshell.file(schema="IFC4")

    def create(typ, *args, **fields):
        return ifc.create_entity("Ifc" + typ, *args, **fields)

    def entity(typ, **fields):
        key = uuid.uuid5(uuid.NAMESPACE_URL, "bsa-court/" + str(len(list(ifc))))
        return create(typ, GlobalId=guid.compress(key.hex), **fields)

    def origin(x, y, z):
        return create(
            "Axis2Placement3D", create("CartesianPoint", (float(x), float(y), float(z)))
        )

    zero = origin(0, 0, 0)
    ctx = create(
        "GeometricRepresentationContext",
        None,
        "Model",
        3,
        1.0e-6,
        zero,
        create("Direction", (0.0, 1.0)),
    )
    unit = create("SIUnit", UnitType="LENGTHUNIT", Name="METRE")
    project = entity(
        "Project",
        Name="Facing routes",
        RepresentationContexts=[ctx],
        UnitsInContext=create("UnitAssignment", [unit]),
    )

    def place():
        return create("LocalPlacement", None, zero)

    building = entity("Building", Name="Court", ObjectPlacement=place())
    level = entity(
        "BuildingStorey", Name="Ground", ObjectPlacement=place(), Elevation=0.0
    )

    def group(parent, *items):
        entity("RelAggregates", RelatingObject=parent, RelatedObjects=items)

    group(project, building)
    group(building, level)
    objects = []
    up = create("Direction", (0.0, 0.0, 1.0))

    def block(typ, name, x, y, w, d, z=0.0, height=2.7):
        rect = create("RectangleProfileDef", "AREA", None, None, float(w), float(d))
        shape = create(
            "ExtrudedAreaSolid",
            rect,
            origin(x + w / 2, y + d / 2, z),
            up,
            float(height),
        )
        body = create("ShapeRepresentation", ctx, "Body", "SweptSolid", [shape])
        form = create("ProductDefinitionShape", Representations=[body])
        obj = entity(typ, Name=name, Representation=form, ObjectPlacement=place())
        if typ == "Space":
            obj.LongName = "Office"
        elif typ != "OpeningElement":
            objects.append(obj)
        return obj

    spaces = []
    width = 5.2 if study else 2.8
    for index, x in enumerate((0.0, width + 10), 1):
        label = "O" + str(index)
        room = block("Space", label, x, 0, width, 4.4)
        spaces.append(room)
        block("Wall", label + " W", x - 0.2, 0, 0.2, 4.4)
        block("Wall", label + " E", x + width, 0, 0.2, 4.4)
        overall = round(width + 0.4, 6)
        block("Wall", label + " N", x - 0.2, 4.4, overall, 0.2)
        wall = block("Wall", label + " S", x - 0.2, -0.2, overall, 0.2)
        spec = (label + " glazing", x + 0.65, -0.2, 1.5, 0.2, 0.85, 1.0)
        opening = block("OpeningElement", *spec)
        window = block("Window", *spec)
        entity(
            "RelVoidsElement",
            RelatingBuildingElement=wall,
            RelatedOpeningElement=opening,
        )
        entity(
            "RelFillsElement",
            RelatingOpeningElement=opening,
            RelatedBuildingElement=window,
        )
    group(level, *spaces)
    block("Column", "East obstruction", 2 * width + 12.4, 2, 0.4, 0.4)
    if study == "column":
        block("Column", "Internal column", 2.36, 1.78, 0.48, 0.48)
    entity(
        "RelContainedInSpatialStructure",
        RelatedElements=objects,
        RelatingStructure=level,
    )
    model = folder / "Court.ifc"
    ifc.write(str(model))
    brief = json.loads(
        (
            Path(__file__).resolve().parents[1] / "independent-hvac/shared-air.json"
        ).read_bytes()
    )
    if study:
        brief["loads"]["wall"] = 0.42
        brief["origin"] = (
            "Controlled column study. Assumed wall U value of 0.42 W/(m2 K) in both runs. No measured inputs."
        )
    brief["ifc"] = dict(
        building="Office court",
        source="Two-office IFC geometry regression",
        credit="BSA synthetic development fixture",
        scope=dict(
            storey="Ground",
            source="Exercise both synthetic office bays",
            uses={"Office": "OFFICE"},
            exclude={},
            match="full",
        ),
    )
    (folder / "brief.json").write_text(
        json.dumps(brief, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    return model


def verify(folder):
    from pypdf import PdfReader

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "independent-hvac"))
    import ports

    def read(path):
        return json.loads(path.read_bytes())

    def digest(path):
        return sha256(path.read_bytes()).hexdigest()

    def require(value, label):
        if not value:
            raise ValueError("Court regression failed at " + label)

    issue = folder / "issue"
    capture = folder / "read"
    record = read(issue / "issue.json")
    files = record["sha256"]
    doc = issue / "Performance.pdf"
    for name, f in [
        ("Model", folder / "Court.ifc"),
        ("Brief", folder / "brief.json"),
        ("Proposal", issue / "plan.json"),
        ("Revit", issue / "Air.rvt"),
    ]:
        require(digest(f) == files[name], name)
    plan = read(issue / "plan.json")
    require(plan == read(folder / "proposal.json"), "issued source")
    change = plan["route_correction"]
    require(
        change["before"][0][0]["sign"] == -1
        and change["after"][0][0]["sign"] == 1
        and change["before"][1] == change["after"][1],
        "moved group",
    )
    require(change["before_metrics"][0] == plan["metrics"][0] == 720, "flow")
    require(digest(doc) == record["report_sha256"], "report bytes")
    text = " ".join(page.extract_text() for page in PdfReader(doc).pages)
    require(
        change["cause"] in text and "Routing change after coordination" in text,
        "reported obstruction",
    )
    native = read(capture / "reopen.json")["model"]
    clashes = capture / "service-intersections.json"
    require(
        digest(clashes) == native["interference_sha256"]
        and read(clashes)["capture_sha256"] == digest(capture / "services.json"),
        "reread geometry",
    )
    r = read(clashes)
    require(r["checked"] == 12 and not r["overlaps"] and not r["skipped"], "axes")
    items = read(capture / "services.json")["elements"]
    marks = {x["mark"] for x in items}
    require(
        "OA01W" in marks and "DOA02W" in marks and "OA01E" not in marks, "revised marks"
    )
    drawings = sorted(issue.glob("M-*/Drawing.dwg"))
    s = ports.summary(ports.verify(capture, issue / "Air.rvt", drawings))
    require(
        s["status"] == "pass"
        and s["ports"] == 48
        and s["connections"] == 24
        and s["terminal_paths"] == 4,
        "physical paths",
    )
    require(
        s["flow_m3h"] == {"SupplyAir": 720.0, "ReturnAir": 720.0}
        and abs(s["duct_m"] - plan["metrics"][-1]) < 0.001,
        "physical quantities",
    )
    require(len(drawings) == 2 and s["linear_dimensions"] == 8, "native drawings")
    return dict(
        route=change,
        metrics=plan["metrics"],
        evidence=s,
        scope="Two synthetic office bays. Design-day estimates. Inspect both plotted sheets separately.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--study", choices=("open", "column"))
    args = parser.parse_args()
    if args.check:
        print(json.dumps(verify(args.folder), indent=2))
    else:
        print(source(args.folder, study=args.study))
