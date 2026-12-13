import json
import pytest
from test_field_design import fixture

pytest.importorskip("ifcopenshell")
pytest.importorskip("reportlab")
from bsa.field import issue, model


def test_reopen_and_faults(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    m, b = fixture()
    source, brief = tmp_path / "model.json", tmp_path / "brief.json"
    source.write_text(json.dumps(m))
    brief.write_text(json.dumps(b))
    target = tmp_path / "output"
    outcome = issue.run(source, brief, target)
    assert outcome["report_pages"] == 3 and not outcome["construction_approved"]
    assert outcome["dwg_reopened"] == 0 and (target / "M-001/Drawing.dxf").is_file()
    p = json.loads((target / "plan.json").read_bytes())
    assert outcome["readback"]["connections"] == 2 * len(p["units"][0]["branches"])
    import ifcopenshell as ifc

    path = target / "Residential.ifc"
    for change in ["disconnect", "bore", "duty"]:
        x = ifc.open(str(path))
        seg = x.by_type("IfcDuctSegment")[0]
        if change == "disconnect":
            x.remove(x.by_type("IfcRelConnectsPorts")[0])
        if change == "bore":
            seg.Representation.Representations[0].Items[0].Radius *= 2
        if change == "duty":
            props = seg.IsDefinedBy[0].RelatingPropertyDefinition.HasProperties
            next(
                prop for prop in props if prop.Name == "Flow"
            ).NominalValue = x.createIfcReal(5000.0)
        fault = tmp_path / (change + ".ifc")
        x.write(str(fault))
        with pytest.raises(ValueError):
            model.reopen(fault, m, b, p)
    b["air"]["area_m3h_m2"] = 4
    brief.write_text(json.dumps(b))
    with pytest.raises(ValueError, match="different inputs"):
        issue.run(source, brief, tmp_path / "revision", proposal=target / "plan.json")
