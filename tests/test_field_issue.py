import json
import pytest
from test_field_design import fixture

pytest.importorskip("ifcopenshell")
pytest.importorskip("reportlab")
from bsa.field import issue, model


def test_external_input_names_and_missing_transfer_evidence(tmp_path, monkeypatch):
    from hashlib import sha256
    from bsa.field import design, report

    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    m, b = fixture()
    source, brief = tmp_path / "input.json", tmp_path / "request.json"
    source.write_text(json.dumps(m))
    brief.write_text(json.dumps(b))
    proposal = tmp_path / "submission.json"
    p = design.plan(m, b)
    hashes = {x.name: sha256(x.read_bytes()).hexdigest() for x in (brief, source)}
    p["input_sha256"] = hashes
    p["units"][0]["review"] = ["Check access to all equipment. " * 30]
    option = p["units"][0]["alternatives"][0]
    option["worst_pa"] = option.pop("critical_pa")
    option["relative_cost_index"] = option.pop("cost_index")
    p["units"][0]["transfer"] = {
        "shortfall_m3h": 2.2,
        "proposed_openings": [{"status": "unknown"}],
    }
    proposal.write_text(json.dumps(p))
    target = tmp_path / "issued"
    issue.run(source, brief, target, proposal=proposal)
    assert (target / "plan.json").read_bytes() == proposal.read_bytes()
    with report.pymupdf.open(target / "Performance.pdf") as pdf:
        assert "pending verification" in pdf[1].get_text()
        assert "Additional review items" in pdf[1].get_text()
        assert "Alternative details in submission" not in pdf[1].get_text()
    status, _ = report.transfer_notes(
        {
            "door_only_shortfall_m3h": 32,
            "shortfall_allowing_modeled_open_passages_m3h": 11.234,
        }
    )
    assert "11.23 m3/h" in status
    for invalid in [
        dict(reversed(list(hashes.items())[:1])),
        dict(hashes, third="unexpected"),
        dict(zip(hashes, reversed(list(hashes.values())))),
    ]:
        p["input_sha256"] = invalid
        proposal.write_text(json.dumps(p))
        with pytest.raises(ValueError, match="different inputs"):
            issue.run(source, brief, tmp_path / "bad", proposal=proposal)
    assert (
        "pending"
        in report.transfer_notes({"shortfall_m3h": 3, "remaining_m3h": None})[0]
    )
    assert (
        "pending"
        not in report.transfer_notes({"shortfall_m3h": 3, "remaining_m3h": 0})[0]
    )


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
