"""Native RDF is checked independently of the transient topology exchange."""

import os
import re
import shutil

import pytest
from bsa.model_adapters import Host, moosas_rdf, read_model
from bsa.model_adapters.moosas_rdf import staging
from bsa.readback import from_document
from bsa.readback.codec import dump_json, load_json

from bsa import model_conversion, work_area, workspace

DEMO = workspace.ROOT / "examples/model-readback"
FRAME = "office-local"
NATIVE = pytest.mark.skipif(
    os.getenv("BSA_TEST_MOOSAS_RUNTIME") != "1", reason="Optional isolated MoosasPy runtime required"
)


@pytest.fixture
def project(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def test_preparation_requires_recorded_geometry(tmp_path):
    data = load_json(DEMO / "model.json")
    for change, reason in ((dict(area_m2=123), "area"), (dict(height_m=None), "height")):
        test = dict(data, spaces=[dict(data["spaces"][0], **change)])
        with pytest.raises(ValueError, match=reason):
            staging.prepare(tmp_path, from_document(test))
    assert not list(tmp_path.iterdir())


def test_native_summary_has_to_match_saved_surface_coordinates():
    from bsa.readback.prism_faces import surfaces
    from shapely import Polygon

    shape = Polygon([(0, 0), (4, 0), (4, 3), (0, 3)])
    faces = [points for _, points in surfaces(shape, 0, 3)]
    row = dict(
        identity=dict(uid="A", number=None, name="Room"),
        reported_height_m=3.0,
        reported_area_m2=12.0,
        faces=faces,
        glazing=0,
        skylights=0,
        boundary=shape.wkt,
    )
    spaces, evidence = moosas_rdf._observations({"S": row}, tagged=True)
    assert spaces[0].area_m2 == 12.0 and evidence["A"]["measured_volume_m3"] == 36.0
    shifted = "POLYGON ((1 0, 5 0, 5 3, 1 3, 1 0))"
    for edit in (dict(boundary=shifted), dict(reported_height_m=3.5), dict(reported_area_m2=14.0)):
        with pytest.raises(ValueError, match="summary"):
            moosas_rdf._observations({"S": dict(row, **edit)}, tagged=True)
    _, raw = moosas_rdf._observations({"S": dict(row, boundary=shifted)}, tagged=False)
    assert raw["A"]["boundary_difference_m2"] == pytest.approx(6)
    with pytest.raises(ValueError):
        moosas_rdf._observations({"S": dict(row, faces=faces[:-1])}, tagged=True)


@NATIVE
def test_native_floor_relocation_and_return(project):
    pytest.importorskip("ifcopenshell")
    data = load_json(DEMO / "model.json")
    a = data["spaces"][0]
    a["loops_m"].append([[1, 1, 0], [1, 2, 0], [2, 2, 0], [2, 1, 0]])
    a["area_m2"] = 47
    data["spaces"].append(
        dict(
            uid="room-b",
            number="102",
            name="Storage",
            height_m=3.0,
            loops_m=[[[9.0, 0.123454, 0], [10.23456, 0.123454, 0], [10.23456, 1.7, 0], [9.0, 1.7, 0]]],
        )
    )
    source = project / "model.json"
    dump_json(source, data)
    out = project / "native"
    args = dict(frame=FRAME, targets=["moosas_rdf"], brief=DEMO / "duties.json")
    report = model_conversion.run(source, out, **args)
    assert report["complete"], report
    assert report["targets"]["moosas_rdf"]["status"] == "spaces_only"
    assert model_conversion.verify(source, out, **args)["replayed"]
    comparison = load_json(out / "moosas_rdf/comparison.json")
    assert comparison["omitted"] == dict(elements=7, ports=12)
    assert not comparison["simulation_executed"]
    saved = project / "isolated.ttl"
    shutil.copyfile(out / "moosas_rdf/model.ttl", saved)
    content = saved.read_text(encoding="utf8")
    assert "file:" not in content and str(project) not in content
    assert "external-thermal-model" not in content and "thermalEvidence:projection" not in content
    assert "moosas:Category -1" not in content
    assert "moosas:Category 3" in content and "moosas:Category 4" in content
    obs = read_model("moosas_rdf", saved, frame=FRAME)
    assert obs.evidence["quantity_conflicts"] == 0
    assert obs.native["room-a"]["measured_volume_m3"] == pytest.approx(141.0)
    assert obs.native["room-b"]["reported_area_m2"] == pytest.approx(1.23456 * (1.7 - 0.123454))
    assert not obs.model.elements
    assert len(obs.model.spaces) == 2
    with pytest.raises(ValueError, match="frame"):
        read_model("moosas_rdf", saved, frame="wrong")
    replacement = 'boundaryWKT "POLYGON ((1 0,9 0,9 6,1 6,1 0))"'
    altered, n = re.subn('boundaryWKT "[^"]+"', replacement, content, count=1)
    assert n == 1
    edited = project / "edited.ttl"
    edited.write_text(altered, encoding="utf8")
    with pytest.raises(ValueError):
        read_model("moosas_rdf", edited, frame=FRAME)
    back = project / "returned"
    checks = model_conversion.run(saved, back, frame=FRAME, targets=["ifc", "gbxml"])
    assert checks["complete"], checks
    assert model_conversion.verify(saved, back, frame=FRAME, targets=["ifc", "gbxml"])["replayed"]
    with pytest.raises(ValueError, match="new RDF"):
        moosas_rdf.write(obs.model, saved, host=Host())
