"""Read the declared geometry scope before attempting a multi-format issue."""

import pytest
from bsa.model_adapters.catalogue import formats
from bsa.readback.codec import load_json

from bsa import model_conversion, workspace

DEMO = workspace.ROOT / "examples/model-readback"


def test_capabilities_are_per_format():
    catalog = formats()["formats"]
    assert {key for key, entry in catalog.items() if entry["net_glazing"]} == {
        "exchange",
        "ifc",
        "sketchup",
        "moosas_rdf",
        "dxf",
        "blender",
        "rhino",
    }
    assert catalog["moosas_rdf"]["projection"]
    assert catalog["moosas"]["projection"] and not catalog["moosas"]["net_glazing"]


@pytest.mark.parametrize("target", ["gbxml", "moosas"])
def test_show_glass_losses_in_the_target_summary(tmp_path, monkeypatch, target):
    for pkg in ("shapely", "defusedxml"):
        pytest.importorskip(pkg)
    if target == "moosas":
        for pkg in ("networkx", "scipy"):
            pytest.importorskip(pkg)
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    out = tmp_path / "report"
    source = DEMO / "glazed-office.json"
    kwargs = dict(frame="office-local", targets=["exchange", target])
    for command in (model_conversion.run, model_conversion.verify):
        result = command(source, out, **kwargs)
        assert result["complete"], result
        assert result["counts"]["glazing"] == 2
        assert result["counts"]["net_glass_m2"] == pytest.approx(3.84)
        assert result["targets"][target]["omitted"] == dict(elements=0, ports=0, glazing=2)
        assert result["targets"][target]["status"] == "spaces_only"
        assert "omitted" not in result["targets"]["exchange"]
        assert not load_json(out / target / "reopened.json").get("glazing")
        assert len(load_json(out / "exchange/reopened.json")["glazing"]) == 2
