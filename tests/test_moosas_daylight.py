"""Native opt-in replay and host-free validation of daylight evidence."""

import os

import pytest
from bsa.daylight_analysis import grid
from bsa.moosas_light import profiles, results, scene, sky
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from bsa import moosas_daylight, moosas_inputs, work_area, workspace

EXAMPLE = workspace.ROOT / "examples/model-readback"
MODEL = EXAMPLE / "glazed-office.json"
SHIFT = EXAMPLE / "glazed-office-shift.json"
CASE = EXAMPLE / "moosas-glazing.json"
SETTINGS = EXAMPLE / "daylight-review.json"
FRAME = "office-local"


def test_settings_are_finite_and_do_not_accept_executable_options():
    base = load_json(SETTINGS)
    profiles.validate(base)
    for changed in (
        {"profile": "-ad 30"},
        {"profile": []},
        {"max_point_relative_change": float("nan")},
        {"max_mean_relative_change": True},
        {"executable": "custom"},
        {"coarse_spacing_m": 0.02},
    ):
        with pytest.raises(ValueError):
            profiles.validate(dict(base, **changed))


def test_models_must_have_the_same_measured_shell_and_pane_uids(monkeypatch, tmp_path):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    data = load_json(CASE)

    def bind(p):
        return moosas_inputs.bind(p, data, frame=FRAME, epw=None, blender=None)

    assert moosas_inputs.paired(bind(MODEL), bind(SHIFT)) == ["W-East"]
    other = load_json(SHIFT)
    for v in other["spaces"][0]["loops_m"][0]:
        v[0] += 1
    for pane in other["glazing"]:
        pane["sill_center_m"][0] += 1
    path = tmp_path / "moved-room.json"
    dump_json(path, other)
    with pytest.raises(ValueError, match="same measured room"):
        moosas_daylight.run(MODEL, CASE, SETTINGS, tmp_path / "out", frame=FRAME, compare=path)
    assert not (tmp_path / "out").exists()
    with pytest.raises(ValueError, match="measured net glass"):
        moosas_daylight.run(
            EXAMPLE / "model.json",
            EXAMPLE / "moosas-study.json",
            SETTINGS,
            tmp_path / "out",
            frame=FRAME,
            compare=EXAMPLE / "model.json",
        )


def test_calibration_sky_materials_and_invalid_primitives():
    request = {
        "scenario": load_json(CASE),
        "weather": {"latitude": 39.783, "longitude": 116.383, "utc_offset_hours": 8},
    }
    header = (
        "# gensky 3 21 12.0 -c -a 39.78 -o -116.38 -m -120.0 -g 0.200 -B 83.79888268156425\n"
        "void brightfunc skyfunc 2 skybr skybright.cal 0 3 2 34.30 5.335\n" + sky.HEMISPHERES + "\n"
    )
    tokens, params = sky.inspect(header, request)
    assert not tokens and abs(params["ideal_overcast_lux"] - 15000) < 3
    for wrong in (
        header + "!bad",
        header.replace("34.30", "33"),
        header.replace("12.0", "12.5"),
        header.replace("-c ", "-u "),
        header.replace("skybright.cal", "path.cal"),
        header.replace("116.38", "116.39"),
        header.replace("5.335", "nan"),
    ):
        with pytest.raises(ValueError):
            sky.inspect(wrong, request)
    spec = dict(visible_transmittance=0.7)
    assert scene._material((0.7628419848230164,) * 3, spec, True)["recovered_transmittance"] == pytest.approx(
        0.7
    )
    with pytest.raises(ValueError, match="transmissivity"):
        scene._material((0.7,) * 3, spec, True)
    with pytest.raises(ValueError, match="reflectance"):
        scene._material((0.6, 0.6, 0.6, 0.02, 0), dict(visible_reflectance=0.6), False)
    with pytest.raises(ValueError, match="trailing"):
        scene.meshes(["extra"], [], {})


def test_rgb_readback_is_pointwise_and_checks_sequence():
    p = (grid.Sensor("N", (1.0, 2.0, 0.78)), grid.Sensor("A", (2.0, 3.0, 0.78)))
    field = dict(native_checked=p, refined_reverse=p)
    room = dict(floor_m=0, loops_m=[((0, 0), (5, 0), (5, 5), (0, 5))])
    raw = {
        "native.rgb": b"1 1 1\n2 2 2\n",
        "native_checked.rgb": b"1 1 1\n2 2 2\n",
        "refined_reverse.rgb": b"2 2 2\n1 1 1\n",
        "native_checked.input": grid.rays(p),
        "refined_reverse.input": grid.rays(p[::-1]),
        "daylight.csv": b"x_m,y_m,z_m,illuminance_lux\n1,2,0.78,179\n2,3,0.78,358\n",
    }
    summary = dict(
        point_count=2,
        workplane_above_floor_m=0.78,
        minimum_lux=179,
        mean_lux=268.5,
        maximum_lux=358,
        daylight_factor_percent=100 * 268.5 / 15000,
    )

    def read(data):
        return results.read(field, data, summary, room, dict(diffuse_horizontal_lux=15000))

    output = read(raw)
    assert output["native"].lux == output["refined_reverse"].lux == pytest.approx((179, 358))
    for key, data in [
        ("native.rgb", raw["refined_reverse.rgb"]),
        ("refined_reverse.input", grid.rays(p)),
        ("native_checked.rgb", b"0 0 0"),
        ("native.rgb", b"1 1 1 1"),
        ("native.rgb", b"1 -1 0"),
        ("refined_reverse.rgb", b"nan 0 0"),
    ]:
        with pytest.raises(ValueError):
            read({**raw, key: data})


@pytest.mark.skipif(os.getenv("BSA_TEST_MOOSAS_RUNTIME") != "1", reason="Requires a verified MOOSAS host")
def test_fresh_optical_replay_without_annual_solver(monkeypatch):
    with work_area.scratch() as project:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(project))
        review = project / "review"
        settings = project / "grid.json"
        dump_json(settings, dict(load_json(SETTINGS), profile="screen", coarse_spacing_m=2.0))
        args = dict(source=MODEL, scenario=CASE, settings=settings, frame=FRAME)
        result = moosas_daylight.run(**args, out=review)
        receipt = load_json(review / "daylight.json")
        info = result["cases"]["baseline"]
        assert not result["design_accepted"] and not result["replayed"]
        assert info["triangles"] == 28 and info["net_glass_m2"] == pytest.approx(3.84)
        assert info["points"]["native"] == 12 and info["points"]["refined"] == 48
        assert info["violations"] and result["status"] == "hold"
        assert all(file_hash(review / k) == v for k, v in receipt["files"].items())
        relocate = review.rename(project / "saved")
        assert moosas_daylight.verify(**args, run_dir=relocate)["replayed"]
        damaged = relocate / "baseline/refined.rgb"
        with damaged.open("ab") as stream:
            stream.write(b"0 0 0\n")
        with pytest.raises(ValueError, match="refined.rgb"):
            moosas_daylight.verify(**args, run_dir=relocate)
