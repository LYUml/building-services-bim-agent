"""A layer sensitivity must never overwrite the issued comfort case."""

from contextlib import closing
from copy import deepcopy
import sqlite3

import pytest
import shapely as sh

from bsa.roomair import partition, partition_report
from bsa.split_system import ifc_partition


def fixture():
    assembly = dict(
        layers=[
            dict(name=n, depth_m=t, kg_m3=d)
            for n, t, d in [
                ("Finish", 0.001, 1800),
                ("Board", 0.015, 1100),
                ("Core", 0.05, 75),
                ("Board", 0.015, 1100),
                ("Finish", 0.001, 1800),
            ]
        ]
    )
    brief = dict(
        ifc=dict(
            partition_study=dict(
                basis="assumption",
                source="Test",
                properties={
                    k: dict(w_mk=c, j_kgk=s, source="Test")
                    for k, c, s in [
                        ("Finish", 0.4, 900),
                        ("Board", 0.24, 840),
                        ("Core", 0.033, 1450),
                    ]
                },
            )
        )
    )
    room = dict(
        id="a",
        key="Z301",
        floor="F",
        z=2,
        h=3,
        edges=[dict(a=[0, 0], b=[5, 0], out=False), dict(a=[5, 0], b=[5, 1], out=True)],
    )
    wall = dict(floor="F", kind="WALL", z=2, h=3)
    model = dict(
        ifc_sha256="fixed",
        ifc_rooms={
            "a": dict(
                wall_boundaries=[
                    dict(wall=k, boundary="INTERNAL", kind="PHYSICAL")
                    for k in ["A", "B"]
                ]
            )
        },
        elements=[
            dict(wall, guid="A", wkt=sh.box(0, -0.082, 2, 0).wkt),
            dict(wall, guid="B", wkt=sh.box(2, -0.082, 5, 0).wkt),
        ],
        partition_screen=dict(
            ifc_sha256="fixed",
            field_verified=False,
            walls={"A": assembly, "B": deepcopy(assembly)},
        ),
    )
    return model, brief, [room]


def test_wall_contact_and_thermal_equivalence():
    m, b, r = fixture()
    study = partition.prepare(m, b, r)
    face = study["faces"]["Z301W0"]
    assert face["walls"] == ["A", "B"] and face["area_m2"] == 15
    layers = study["constructions"][face["construction"]]
    assert len(layers) == 3 and layers[0] == layers[2]
    assert sum(t / k for t, k, *_ in layers) == pytest.approx(
        2 * (0.001 / 0.4 + 0.015 / 0.24) + 0.05 / 0.033
    )
    assert sum(t * d * s for t, _, d, s in layers) == pytest.approx(
        2 * (1.8 * 900 + 16.5 * 840) + 3.75 * 1450
    )
    assert sum(t * d for t, _, d, s in layers) == pytest.approx(40.35)
    assert not study["applied_to_design"] and not study["field_verified"]


@pytest.mark.parametrize(
    "bad",
    ["virtual", "short", "gap", "overlap", "asymmetric", "mixed", "unknown", "zero"],
)
def test_incomplete_faces_keep_the_default(bad):
    m, b, r = fixture()
    wall = m["elements"][1]
    layers = m["partition_screen"]["walls"]["B"]["layers"]
    if bad == "virtual":
        m["ifc_rooms"]["a"]["wall_boundaries"][1]["kind"] = "VIRTUAL"
        del m["partition_screen"]["walls"]["B"]
    if bad == "short":
        wall["h"] -= 0.2
    if bad in ("gap", "overlap"):
        wall["wkt"] = sh.box(2.1 if bad == "gap" else 1.9, -0.082, 5, 0).wkt
    if bad == "asymmetric":
        layers[0]["depth_m"] = 0.002
    if bad == "mixed":
        layers[2]["depth_m"] = 0.06
    if bad == "unknown":
        layers[2]["name"] = "Unlisted"
    if bad == "zero":
        layers.clear()
    study = partition.prepare(m, b, r)
    assert not partition.active(study)
    assert "reason" in study["faces"]["Z301W0"]
    with pytest.raises(ValueError, match="unexpected"):
        partition.summary(study, dict(partition={}))


@pytest.mark.parametrize(
    ("name", "value"),
    [("source", " "), ("w_mk", True), ("w_mk", float("inf")), ("j_kgk", 0)],
)
def test_fail_on_invalid_properties(name, value):
    m, b, r = fixture()
    b["ifc"]["partition_study"]["properties"]["Board"][name] = value
    with pytest.raises(ValueError, match="properties"):
        partition.prepare(m, b, r)


def test_source_binding():
    m, b, r = fixture()
    m["ifc_sha256"] = "changed"
    with pytest.raises(ValueError, match="original IFC"):
        partition.prepare(m, b, r)
    with pytest.raises(ValueError, match="Unexpected"):
        partition.prepare(m, {}, r)
    assert partition.prepare({}, {}, r) is None


def test_only_the_named_opaque_wall_can_change():
    study = partition.prepare(*fixture())
    line = "BuildingSurface:Detailed,Z301W0,Wall,Shared,Z301,,Adiabatic,,NoSun,NoWind,,4,0;"
    ceiling = line.replace("W0", "C").replace("Wall", "Roof")
    out = partition.apply(line + "\n" + ceiling, study)
    assert (
        "Z301W0,Wall,PARTITION1," in out
        and ceiling in out
        and out.count("Material,") == 3
    )
    for invalid in (
        line + "\n" + line,
        ceiling,
        line.replace("Adiabatic", "Outdoors"),
        line.replace("Z301,,", "Z302,,"),
    ):
        with pytest.raises(ValueError, match="thermal face"):
            partition.apply(invalid, study)
    with pytest.raises(ValueError, match="Missing"):
        partition.summary(study, {})


def test_mass_density_requires_typed_project_units():
    doc = pytest.importorskip("ifcopenshell").file(schema="IFC4")
    create = doc.create_entity
    metre = create("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE")
    kilo = create("IfcSIUnit", UnitType="MASSUNIT", Name="GRAM", Prefix="KILO")
    parts = [
        create("IfcDerivedUnitElement", metre, -3),
        create("IfcDerivedUnitElement", kilo, 1),
    ]
    unit = create("IfcDerivedUnit", parts, "MASSDENSITYUNIT")
    mat = create("IfcMaterial", Name="Core")
    prop = create(
        "IfcPropertySingleValue",
        Name="Density",
        NominalValue=create("IfcMassDensityMeasure", 75.0),
    )
    create("IfcMaterialProperties", Name="Thermal", Properties=[prop], Material=mat)
    assert ifc_partition._density(mat, unit)["kg_m3"] == 75
    assert ifc_partition._density(mat, None) is None
    prop.Unit = unit
    assert ifc_partition._density(mat, None)["kg_m3"] == 75
    kilo.Prefix = None
    assert ifc_partition._density(mat, unit) is None
    kilo.Prefix = "KILO"
    prop.NominalValue = create("IfcReal", 75.0)
    assert ifc_partition._density(mat, unit) is None


def test_post_simulation_substitution_is_detected():
    study = partition.prepare(*fixture())
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
        CREATE TABLE Surfaces(SurfaceName,ConstructionIndex,GrossArea,SurfaceIndex,ExtBoundCond,ClassName);
        CREATE TABLE Constructions(ConstructionIndex,Name);
        CREATE TABLE Materials(MaterialIndex,Thickness,Conductivity,Density,SpecHeat);
        CREATE TABLE ConstructionLayers(ConstructionIndex,MaterialIndex,LayerIndex);
        INSERT INTO Surfaces VALUES ('Z301W0',1,15,7,7,'Wall');
        INSERT INTO Constructions VALUES(1,'PARTITION1');
        """)
        for i, v in enumerate(study["constructions"]["PARTITION1"], 1):
            db.execute("INSERT INTO Materials VALUES (?,?,?,?,?)", [i, *v])
            db.execute("INSERT INTO ConstructionLayers VALUES(1,?,?)", [i, i])
        partition.verify_sql(db, study)
        for sql in [
            "UPDATE Materials SET Density=900",
            "UPDATE Surfaces SET GrossArea=14",
            "UPDATE Surfaces SET ExtBoundCond=0",
            "DELETE FROM ConstructionLayers WHERE LayerIndex=1",
            "UPDATE Constructions SET Name='OTHER'",
        ]:
            db.execute("SAVEPOINT trial")
            db.execute(sql)
            with pytest.raises(ValueError, match="Changed"):
                partition.verify_sql(db, study)
            db.execute("ROLLBACK TO trial")


def test_comfort_regression_remains_visible_and_report_bound():
    study = partition.prepare(*fixture())
    trial = dict(status="pass", fraction=0.82, inside_hours=2700)
    row = dict(
        comfort=trial,
        sensitivity=trial,
        unmet_pass=True,
        unmet_heating_h=5,
        unmet_cooling_h=0,
    )
    base = dict(zones={"Z301": row}, hvac_kwh=2100.0, solar_targets=[], shgc=0.35)
    case = dict(
        base,
        zones={
            "Z301": dict(
                row, sensitivity=dict(status="fail", fraction=0.78, inside_hours=2562)
            )
        },
        hvac_kwh=2120.0,
        warnings=[],
        sql_sha256="abc12345",
        idf_sha256="def12345",
    )
    data = partition.summary(study, dict(base=base, partition=case))
    parts = []

    def page(*p):
        parts.extend(p)

    def text(x, y, t, *args):
        parts.append(t)

    def fields(y, xs, v, *args):
        parts.extend(v)

    partition_report.pages(data, page, fields, text, None, None)
    body = " ".join(parts)
    assert "FAIL" in body and "-138" in body and row["sensitivity"]["status"] == "pass"
    partition_report.verify(body, data)
    for changed in [
        body.replace("-138", "+138"),
        body.replace("FAIL", "PASS"),
        body.replace("abc12345", "new"),
    ]:
        with pytest.raises(ValueError, match="differs"):
            partition_report.verify(changed, data)
    case["solar_targets"] = ["Z301"]
    with pytest.raises(ValueError, match="scope"):
        partition.summary(study, dict(base=base, partition=case))


@pytest.mark.parametrize("label", ["partition", "ground", "initial"])
def test_split_handoff_requires_every_recorded_simulation(tmp_path, monkeypatch, label):
    import json
    from bsa.roomair import transmittal as send

    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    folder = tmp_path / "energy"
    evidence = {}
    report = {}
    for name in ["base", label]:
        case = folder / name
        case.mkdir(parents=True)
        hashes = {}
        for key in (
            "model.idf",
            "in.idf",
            "eplusout.sql",
            "climate.epw",
            "engine.log",
            "eplusout.end",
            "eplusout.err",
        ):
            (case / key).write_text(key if key == "climate.epw" else name + key)
            hashes[key] = send.sha(case / key)
        (case / "completion.json").write_text(
            json.dumps(
                dict(completion_verified=True, status="complete", artifacts=hashes)
            )
        )
        report[name] = dict(
            idf_sha256=hashes["model.idf"],
            sql_sha256=hashes["eplusout.sql"],
            completion="complete",
        )
        report["weather_sha256"] = hashes["climate.epw"]
    path = folder / "annual.json"
    path.write_text(json.dumps(report))
    evidence[path] = send.sha(path)
    send.split_year(tmp_path, folder, evidence)
    paths = {p.relative_to(tmp_path).as_posix(): p for p in evidence}
    checked = {k: evidence[p] for k, p in paths.items()}
    send.check_split_cases(paths, checked)
    for key in (
        "model.idf",
        "in.idf",
        "climate.epw",
        "eplusout.sql",
        "eplusout.err",
        "completion.json",
    ):
        changed = paths.copy()
        del changed[f"energy/{label}/{key}"]
        with pytest.raises(ValueError, match="Missing published"):
            send.check_split_cases(changed, checked)
    checked[f"energy/{label}/eplusout.sql"] = report["base"]["sql_sha256"]
    with pytest.raises(ValueError, match="differs from annual"):
        send.check_split_cases(paths, checked)
    report["../undeclared"] = report[label]
    with pytest.raises(ValueError, match="Unsupported"):
        list(send.split_cases(report))


def test_partition_holds_are_in_the_handoff():
    from bsa.roomair.transmittal import review_items

    data = dict(
        status="review",
        faces={"A": dict(reason="gap"), "B": dict(construction="interior")},
        rooms={
            "Z1": dict(study=dict(status="pass")),
            "Z2": dict(study=dict(status="fail")),
        },
    )
    assert review_items(dict(partition_review=data))["partition_review"] == dict(
        status="review", unresolved_faces=["A"], check=["Z2"]
    )
