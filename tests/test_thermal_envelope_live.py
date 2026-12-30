"""Inspect native engine evidence and the issued review without a GUI."""

import csv
import os
import sqlite3
from contextlib import closing
from copy import deepcopy

import pytest
from bsa.glazing_review import envelope
from bsa.moosas_annual import materials, replay
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash

from bsa import glazing_review, model_conversion, moosas_study, work_area, workspace

DEMO = workspace.ROOT / "examples/model-readback"
CASE = DEMO / "office-pair-thermal.json"
SOUTH = "W-West_74_75"
LIVE = pytest.mark.skipif(
    os.getenv("BSA_TEST_MOOSAS_UBUNTU") != "1", reason="MOOSAS and Ubuntu 26.1 engine required"
)


def _sql_faults(path, request, expected):
    # Work in memory so no trial can modify retained results.
    statements = [
        "UPDATE Materials SET Density=45 WHERE Name='BSA-FLOOR-L01'",
        "UPDATE Materials SET Roughness=5 WHERE Name='BSA-ROOF-L01'",
        "UPDATE Constructions SET Uvalue=3 WHERE Name='BSA-WINDOW-001'",
        "UPDATE Constructions SET OutsideAbsorpSolar=0.1 WHERE Name='BSA-FLOOR'",
        "UPDATE ConstructionLayers SET LayerIndex=3-LayerIndex WHERE ConstructionIndex=(SELECT ConstructionIndex FROM Constructions WHERE Name='BSA-FLOOR')",
        "UPDATE Surfaces SET ConstructionIndex=(SELECT ConstructionIndex FROM Constructions WHERE Name='BSA-WINDOW-002') WHERE ClassName='Window'",
        "DELETE FROM ConstructionLayers WHERE MaterialIndex=(SELECT MaterialIndex FROM Materials WHERE Name='BSA-ROOF-L01')",
        "UPDATE TabularData SET Value='12' WHERE TabularDataIndex IN (SELECT TabularDataIndex FROM TabularDataWithStrings WHERE TableName='Exterior Fenestration' AND ColumnName='Glass Area')",
    ]
    with (
        closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as src,
        closing(sqlite3.connect(":memory:")) as db,
    ):
        src.backup(db)
        db.row_factory = sqlite3.Row
        geometry = request["geometry"]
        assert materials.check(db, geometry) == expected["envelope"]
        for sql in statements:
            assert db.execute(sql).rowcount
            with pytest.raises(ValueError):
                materials.check(db, geometry)
            db.rollback()
        assert materials.check(db, geometry) == expected["envelope"]
    mismatch = deepcopy(expected)
    mismatch["envelope"]["windows"][SOUTH]["equivalent"]["solar_heat_gain_coefficient"] = 0.4
    with pytest.raises(ValueError):
        replay.compare_result(expected, mismatch)


def _csv(book, name):
    with (book / f"thermal-{name}.csv").open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _book(book, study, engine):
    from pypdf import PdfReader

    pdf = PdfReader(book / "drawings.pdf")
    pages = {p.indirect_reference.idnum: i for i, p in enumerate(pdf.pages)}

    def links(i):
        return [pages[a.get_object()["/Dest"][0].idnum] for a in pdf.pages[i].annotations]

    assert len(pdf.pages) == 6 and links(4) == [3, 5] and links(5) == [0, 4, 1, 2]
    assert "THERMAL ENVELOPE" in pdf.pages[5].extract_text()
    assemblies = _csv(book, "assemblies")
    assert [r["mark"] for r in assemblies] == ["EW1", "RF1", "GF1"]
    assert float(assemblies[0]["area_m2"]) == pytest.approx(80.16)
    assert float(assemblies[2]["resistance_m2k_w"]) == pytest.approx(0.05 / 0.03 + 0.2 / 1.95)
    layers = _csv(book, "layers")
    assert [r["outside_in"] for r in layers] == ["1", "1", "1", "2"]
    panes = _csv(book, "windows")
    assert [float(r["azimuth_deg"]) for r in panes] == [180, 0]
    assert panes[0]["uid"] == SOUTH and panes[0]["elevation"] == "G-E01"
    assert float(panes[0]["declared_u_factor_w_m2k"]) == 2.4
    assert float(panes[0]["equivalent_u_factor_w_m2k"]) == pytest.approx(2.40175, abs=1e-5)
    schedule = load_json(book / "schedule.json")
    room = schedule["rooms"][0]
    request = load_json(study / "inputs.json")
    for fault in ["face", "area", "rating", "missing", "parent", "extra"]:
        wrong = deepcopy(engine)
        pane = wrong["envelope"]["windows"][SOUTH]
        surface = wrong["geometry"]["windows"][SOUTH]
        inputs = deepcopy(request)
        if fault == "face":
            inputs["geometry"]["openings"][SOUTH]["face"] += 1
        elif fault == "area":
            surface["area_m2"] += 0.02
        elif fault == "rating":
            pane["declared"]["visible_transmittance"] = 0.9
        elif fault == "missing":
            wrong.pop("envelope")
        elif fault == "parent":
            pane["parent"] = "wall-0"
        else:
            wrong["envelope"]["windows"]["unknown"] = pane
        with pytest.raises(ValueError):
            envelope.schedule(room, inputs, wrong)


@LIVE
def test_envelope_through_native_annual_and_reopened_sheets(monkeypatch):
    pytest.importorskip("ezdxf")
    pytest.importorskip("pypdf")
    with work_area.scratch() as project:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(project))
        frame = "office-local"
        study, book = project / "study", project / "book"
        model_conversion.run(
            DEMO / "office-pair.json",
            project / "converted",
            frame=frame,
            rooms=[load_json(CASE)["space_uid"]],
            targets=["gbxml"],
            target_options=DEMO / "office-pair-envelope.json",
        )
        source = project / "converted/gbxml/model.xml"
        opts = dict(frame=frame, annual=True, scenario=CASE)
        report = moosas_study.run(source, out=study, **opts)
        engine = report["energyplus"]
        assert engine["hours"] == 8760 and engine["completion_verified"] and not engine["design_accepted"]
        assert report["metrics"]["idf"]["energyplus_envelope"]["saved_properties_match"]
        assert len(engine["envelope"]["surface_constructions"]) == 8
        assert engine["envelope"]["windows"][SOUTH]["equivalent"][
            "solar_heat_gain_coefficient"
        ] == pytest.approx(0.601)
        assert engine["geometry"]["floor_z_m"] == 0
        sql = study / "energyplus/eplusout.sql"
        digest = file_hash(sql)
        _sql_faults(sql, load_json(study / "inputs.json"), engine)
        assert file_hash(sql) == digest
        opts.update(study=study, sheet=DEMO / "office-pair-sheet.json")
        summary = glazing_review.run(source, book, **opts)
        assert summary["sheet_set"]["links"] == 21 and not summary["construction_issue"]
        _book(book, study, engine)
        assert glazing_review.verify(source, book, **opts)["replayed"]
