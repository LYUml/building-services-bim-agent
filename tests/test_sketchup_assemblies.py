"""Independent SketchUp survey instances, geometric rejection and traceable paths."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from bsa.model_adapters import read_model
from bsa.model_adapters.sketchup import survey
from bsa.readback import Space
from bsa.readback.footprints import polygon, require_separate
from bsa.source_refs import file_hash

from bsa import model_conversion, work_area

NATIVE = pytest.mark.skipif(
    os.environ.get("BSA_TEST_SKETCHUP") != "1", reason="Explicit signed SketchUp C API required"
)


def test_horizontal_and_vertical_intersections_use_the_same_check():
    def room(z, h, offset=0):
        return Space(
            uid=f"room-{z}",
            number=None,
            name=None,
            height_m=h,
            loops_m=(tuple((x + offset, y, z) for x, y in [(0, 0), (3, 0), (3, 1), (0, 1)]),),
        )

    def check(other):
        spaces = [room(0, 3), other]
        require_separate(spaces, [polygon(s)[0] for s in spaces])

    check(room(3, 3))
    check(room(-3, 3))
    check(room(2, None))
    check(room(2, 2, 3))
    for other in (room(0, None), room(1, 3), room(-1, 2), room(0.001, 0.5)):
        with pytest.raises(ValueError, match="Overlapping"):
            check(other)


def test_cycle_cannot_recurse_forever(monkeypatch):
    class Ref:
        ptr = 10

    class API:
        def collect(self, *items):
            return [Ref()]

    monkeypatch.setattr(survey.entities, "record", lambda *a, **kw: None)
    monkeypatch.setattr(survey.entities, "items", lambda *a: Ref())
    monkeypatch.setattr(survey.scene, "tag_name", lambda *a: "Context")
    with pytest.raises(ValueError, match="Cyclic"):
        survey.scan(API(), Ref(), tagged=False)


@NATIVE
def test_nested_and_repeated_component_geometry(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-I",
                str(Path(__file__).resolve().with_name("fixtures") / "sketchup_assemblies.py"),
            ],
            cwd=root,
            check=True,
            timeout=120,
            env={**os.environ, **work_area.environment(root)},
        )

        def load(case):
            path = root / (case + ".skp")
            before = file_hash(path)
            try:
                return read_model("sketchup", path, frame="site")
            finally:
                assert file_hash(path) == before

        pair = load("pair")
        info = pair.evidence
        assert info["ignored_root_groups"] == info["ignored_root_instances"] == 1
        assert info["native_instance_paths_checked"] == 6 and info["maximum_survey_depth"] == 3
        rooms = sorted(pair.model.spaces, key=lambda p: min(v[1] for v in p.loops_m[0]))
        assert len(rooms) == 2 and len(pair.model.glazing) == 4
        assert rooms[0].uid != rooms[1].uid
        assert pair.native[rooms[0].uid]["pid"] == pair.native[rooms[1].uid]["pid"]
        for index, room in enumerate(rooms):
            native = pair.native[room.uid]
            assert native["path_kinds"] == ["Group", "ComponentInstance", "ComponentInstance"]
            assert native["path_names"] == ["Level", ("First", "Second")[index], "Office"]
            assert native["face_path"].startswith(native["instance_path"] + ".")
            assert room.uid == "skp-room-" + native["instance_path"]
            assert native["native_volume_m3"] == pytest.approx(144)
            assert native["area_m2"] == pytest.approx(48)
            assert native["origin_m"] == pytest.approx((40, 10 + 10 * index, 3))
            assert {tuple(round(x, 6) for x in p) for p in room.loops_m[0]} == {
                (x, y + 10 * index, 3) for x in (34, 40) for y in (10, 18)
            }
            panes = [p for p in pair.model.glazing if p.space_uid == room.uid]
            assert len(panes) == 2
            for pane in panes:
                y = 18 if pane.uid.startswith("W-East_") else 10
                assert pane.sill_center_m == pytest.approx((37, y + 10 * index, 4.1))
                assert pane.area_m2 == pytest.approx(1.92)
        stack = load("stack")
        assert sorted(p.sill_center_m[2] for p in stack.model.glazing) == pytest.approx([4.1, 4.1, 7.1, 7.1])
        for key in ("cancelled", "components"):
            survey_model = load(key).model
            assert len(survey_model.spaces) == 1 and len(survey_model.glazing) == 2
            assert {p.uid for p in survey_model.glazing} == {"W-East", "W-West"}
            for p in survey_model.glazing:
                assert p.sill_center_m == pytest.approx((8 if p.uid == "W-East" else 0, 3, 1.1))
        for key, problem in (
            ("scaled", "axes"),
            ("skew", "axes"),
            ("mirrored", "Mirrored"),
            ("duplicate", "Duplicate"),
            ("outside", "unambiguous"),
            ("overlap", "Overlapping"),
            ("intersect", "Overlapping"),
            ("escaped", "escaped"),
        ):
            with pytest.raises(ValueError, match=problem):
                load(key)
        opts = dict(frame="site", targets=["exchange", "sketchup"])
        result = model_conversion.run(root / "pair.skp", root / "set", **opts)
        assert result["complete"] and result["counts"]["net_glass_m2"] == pytest.approx(7.68)
        assert model_conversion.verify(root / "pair.skp", root / "set", **opts)["replayed"]
