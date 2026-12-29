"""Native SKP geometry edits are tested only on an opted-in Windows host."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from bsa.model_adapters import Host, read_model, sketchup
from bsa.model_adapters.sketchup import host, ports, rooms
from bsa.observed_air import review
from bsa.readback import Element, Model, Port, Space
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from bsa import model_exchange, work_area, workspace

EXAMPLE = workspace.ROOT / "examples/model-readback"
BRIEF = EXAMPLE / "duties.json"
FRAME = "office-local"
NATIVE = pytest.mark.skipif(
    os.environ.get("BSA_TEST_SKETCHUP") != "1", reason="Explicit signed SketchUp C API runtime required"
)


def test_only_installed_verified_api(monkeypatch, tmp_path):
    for value in ("relative/SketchUpAPI.dll", str(tmp_path / "SketchUp.exe")):
        monkeypatch.setenv("BSA_SKETCHUP_API", value)
        with pytest.raises(ValueError, match="absolute"):
            sketchup.library(Host())
    fake = tmp_path / host.API_NAME
    fake.write_bytes(b"not a library")
    fake.with_name(host.COMMON).write_bytes(b"untrusted")
    monkeypatch.setenv("BSA_SKETCHUP_API", str(fake))
    if os.name == "nt":
        assert sketchup.library(Host()) == fake.resolve()
        with pytest.raises(ValueError, match="signatures"):
            host.verified()


@pytest.mark.parametrize(
    "shape,size", [("round", (0.31,)), ("rectangular", (0.2, 0.31)), ("oval", (0.42, 0.19))]
)
def test_wire_must_match_recovered_dimensions(shape, size):
    pts, ids = ports._wire(shape, size)
    edges = [(pts[i], pts[j]) for i, j in reversed(ids)]
    assert ports._measure(edges, shape) == pytest.approx(size)
    with pytest.raises(ValueError):
        ports._measure(edges[:-1], shape)
    with pytest.raises(ValueError):
        ports._measure([(a, (b[0], b[1], 0.001)) for a, b in edges], shape)


def test_permutations_keep_closed_ring_and_hole_identity():
    inner = ((2, 2, 0), (2, 1, 0), (1, 1, 0), (1, 2, 0))
    outer = ((6, 4, 0), (0, 4, 0), (0, 0, 0), (6, 0, 0), (6, 4, 0))
    room = Space(uid="A", number=None, loops_m=(inner, outer), height_m=3.0)
    pts, faces, order = rooms.construct(room)
    floor = tuple(tuple(pts[i] for i in ring) for ring in faces[0])
    assert rooms._restore(floor, order) == room.loops_m
    with pytest.raises(ValueError, match="loop count"):
        rooms._restore(floor[:1], order)


@pytest.fixture
def project(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


@NATIVE
def test_reopen_sketchup_and_detect_independent_native_edits(project):
    data = load_json(EXAMPLE / "model.json")
    room = data["spaces"][0]
    room["loops_m"].append([[1, 1, 0], [1, 2, 0], [2, 2, 0], [2, 1, 0]])
    room["area_m2"] = 47.0
    source = project / "model.json"
    dump_json(source, data)
    run = project / "output"
    options = dict(adapter="exchange", target="sketchup", frame=FRAME, brief=BRIEF)
    summary = model_exchange.run(source, run, **options)
    assert summary["conversion"]["status"] == "preserved"
    assert model_exchange.verify(source, run, **options)["conversion"]["air"] == "pass"
    saved = run / "model.skp"
    before = file_hash(saved)

    def inspect(path):
        return read_model("sketchup", run / path, frame=FRAME)

    result = inspect(saved)
    assert result.evidence["connectors"] == 12
    assert result.evidence["swept_envelopes_checked"] == 3
    assert result.native["room-a"]["native_volume_m3"] == pytest.approx(141.0)
    assert result.native["room-a"]["holes"] == 1
    with pytest.raises(ValueError, match="frame"):
        read_model("sketchup", saved, frame="other")
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-I",
            str(Path(__file__).with_name("fixtures").resolve() / "readback_sketchup_edit.py"),
        ],
        cwd=run,
        check=True,
        env={**os.environ, **work_area.environment(project)},
        timeout=90,
    )
    assert review(inspect("moved.skp").model, load_json(BRIEF))["status"] == "fail"
    for name, reason in (("solid", "solid differs"), ("broken", "peer connector"), ("scaled", "axes")):
        with pytest.raises(ValueError, match=reason):
            inspect(name + ".skp")
    raw = inspect("raw.skp")
    assert not raw.model.elements
    assert raw.evidence["profile"] == "A-ROOM" and raw.evidence["ignored_root_groups"] == 1
    (space,) = raw.model.spaces
    assert space.name == "Studio" and space.height_m == pytest.approx(3)
    assert raw.native[space.uid]["native_volume_m3"] == pytest.approx(72.0)
    assert min(p[0] for p in space.loops_m[0]) == pytest.approx(5)
    assert file_hash(saved) == before


@NATIVE
def test_absent_geometry_stays_absent_and_oval_size_survives(project):
    model = Model(
        frame=FRAME,
        elements=(
            Element(
                uid="a",
                role="other",
                ports=(Port(id="empty"), Port(id="oval", shape="oval", size_m=(0.3, 0.2))),
            ),
            Element(
                uid="b",
                role="flex_duct",
                ports=(),
                axis_m=((0.0, 0.0, 0.0), (0.0, 0.1, 0.2), (0.1, 0.2, 0.3)),
            ),
        ),
    )
    saved = project / "shapes.skp"
    sketchup.write(model, saved, host=Host())
    observed = read_model("sketchup", saved, frame=FRAME).model
    assert observed.elements[0].ports[0] == Port(id="empty")
    assert observed.elements[0].ports[1].size_m == pytest.approx((0.3, 0.2))
    assert observed.elements[0].ports[1].origin_m is None
    assert observed.elements[0].ports[1].normal is None
    assert len(observed.elements[1].axis_m) == 3
    assert observed.elements[1].origin_m is None
    with pytest.raises(ValueError, match="new model path"):
        sketchup.write(model, saved, host=Host())


@NATIVE
def test_sketchup_ifc_sketchup(project):
    pytest.importorskip("ifcopenshell")
    source = EXAMPLE / "model.json"
    for step, (adapter, target) in enumerate(
        (("exchange", "sketchup"), ("sketchup", "ifc"), ("ifc", "sketchup"))
    ):
        run = project / f"step-{step}"
        report = model_exchange.run(source, run, adapter=adapter, target=target, frame=FRAME, brief=BRIEF)
        assert report["conversion"]["status"] == "preserved"
        assert report["conversion"]["air"] == "pass"
        assert report["counts"]["reciprocal_pairs"] == 6
        source = run / report["conversion"]["file"]
