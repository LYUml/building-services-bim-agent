"""Reconstruction of native direct and reflected transport without a solver install."""

import hashlib

import numpy as np
import pytest
from bsa.moosas_sun import matrix, reconstruction

LOCATION = dict(latitude=12.5, longitude=-76.381)


def fixture(folder):
    (folder / "weather.wea").write_text(
        "header\n" * 6 + "1 1 0.5 50 8\n" + "1 1 1.5 0 0\n" * 8759, encoding="ascii"
    )
    (folder / "sunmods.txt").write_text("solar30\n", encoding="ascii")
    (folder / "suns.rad").write_text(
        "void light solar30 0 0 3 1 1 1 solar30 source sun30 0 0 4 0 0 1 0.5330", encoding="ascii"
    )


def write(path, data, stamp="test"):
    r, c, channels = data.shape
    header = (
        f"#?RADIANCE\nCAPDATE= {stamp}\nLATLONG= 12.500 -76.381\nNROWS={r}\nNCOLS={c}\n"
        f"NCOMP={channels}\nBigEndian=0\nFORMAT=float   \n\n"
    )
    path.write_bytes(header.encode("ascii") + data.astype("<f4").tobytes())


def test_binary_payload_is_bound_to_site_shape_type_and_precision(tmp_path):
    path = tmp_path / "sky.mtx"
    receipts = {}
    rgb = np.array([[[0, 1, 2], [3, 4, 5]]], dtype="<f4")

    def load():
        return matrix.read(path, 1, 2, receipts, site=LOCATION)

    write(path, rgb)
    assert np.array_equal(load(), rgb)
    write(path, rgb, "next day")
    assert np.array_equal(load(), rgb)
    assert receipts[path.name]["body_sha256"] == hashlib.sha256(rgb.tobytes()).hexdigest()
    valid = path.read_bytes()
    for changed in [
        valid[:-1],
        valid + b"x",
        valid.replace(b"BigEndian=0", b"BigEndian=1"),
        valid.replace(b"NCOLS=2", b"NCOLS=1"),
        valid.replace(b"NCOMP=3", b"NCOMP=3\nNCOMP=3"),
        valid.replace(b"float", b"ascii"),
        valid.replace(b"-76.381", b"-76.380"),
        valid[3:],
    ]:
        path.write_bytes(changed)
        with pytest.raises(ValueError):
            load()
    for value in (float("inf"), float("nan"), -0.001):
        rgb[0, 0, 0] = value
        write(path, rgb)
        with pytest.raises(ValueError):
            load()


def test_direction_source_minute_and_substitution_are_checked(tmp_path):
    fixture(tmp_path)
    axis, info = matrix.solar_axis(tmp_path)
    assert axis == [0] and info["positive_sources"] == 1 and info["positive_dni_without_bright_source"] == []
    source = tmp_path / "suns.rad"
    text = source.read_text()
    for change in (
        text.replace("sun30", "sun90"),
        text.replace("4 0 0 1", "4 0 0 0.5"),
        text.replace("1 1 1", "1 2 1"),
        text + " extra",
    ):
        source.write_text(change)
        with pytest.raises(ValueError):
            matrix.solar_axis(tmp_path)
    for name in ("solar0", "solar60", "solar525630", "solar90", "solar0030"):
        (tmp_path / "sunmods.txt").write_text(name)
        source.write_text(text.replace("30", name[5:]))
        with pytest.raises(ValueError):
            matrix.solar_axis(tmp_path)


def test_full_year_rebuild_and_numerical_boundary_event(tmp_path):
    fixture(tmp_path)
    shape = (1, 8760)
    # A single active patch with a known full and direct coefficient. Camera RGB
    # values are equal here, so one white unit projects to 179 photopic units.
    coeff = np.zeros((1, 146, 3), dtype=np.float32)
    coeff[0, 0] = [0.5, 0.25, 0.5]
    write(tmp_path / "coeff.mtx", coeff)
    write(tmp_path / "sun-exact.mtx", np.full((1, 1, 3), 2, dtype=np.float32))
    sky = np.zeros((146, 8760, 3), dtype=np.float32)
    sky[0, 0] = 6
    write(tmp_path / "sky.mtx", sky)
    sky[0, 0] = 4
    write(tmp_path / "sun-coarse.mtx", sky)
    direct = np.zeros(shape, dtype="f4")
    total = direct.copy()
    direct[0, 0] = 2 * 179.0
    total[0, 0] = (2 + 0.5 * 2 + 0.25 * 4) * 179.0

    def rebuild():
        return reconstruction.reconstruct(
            tmp_path,
            dict(sky_subdivision=1),
            LOCATION,
            [True] + [False] * 8759,
            dict(
                da_threshold_lux=716,
                ase_threshold_lux=358,
                ase_hours=0,
                required_time_fraction=0.5,
                udi_lower_lux=100,
                udi_upper_lux=2000,
            ),
            total,
            direct,
        )

    report = rebuild()
    assert report["compared_per_field"] == 8760
    assert report["max_abs_difference_lux"] == {"direct": 0.0, "total": 0.0}
    assert report["examples"] == []
    total[0, 0] = 715.99994
    check = rebuild()
    assert check["changed_annual_class_indices"]["meets_da"] == [0]
    assert check["examples"][0]["hour_index"] == 0 and check["examples"][0]["criterion"] == "da"
    total[0, 0] = 700
    with pytest.raises(ValueError, match="total"):
        rebuild()
    total[0, 0] = 716.0
    direct[0, 1] = 1.0
    with pytest.raises(ValueError, match="direct"):
        rebuild()
    direct[0, 1] = 0.0
    coeff[0, 0, 1] = 0.75
    write(tmp_path / "coeff.mtx", coeff)
    with pytest.raises(ValueError, match="channels"):
        rebuild()
