"""Compare large ledgers with the original single-document JSON encoder."""

import json

import pytest

from bsa.system_design import evidence


def _data(count):
    rows = [dict(id=f"C{i:06d}", choices={"温度": i}, failures=['quote " and newline\n', "送风"],
                 metrics={"x": i / 3, "y": -0.0, "z": 1e-32}) for i in range(count)]
    return {"z": True, "candidates": rows, "a": {"b": [1, False, None]}, 'a"\\': "\t中文"}


@pytest.mark.parametrize("count", [0, 1, 512, 513, 1024, 1025])
def test_original_canonical_encoding_and_exclusive_write(tmp_path, count):
    path = tmp_path / "search.json"
    data = _data(count)
    expected = json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
    raw = (expected + "\n").encode()
    evidence.record(path, data, False, compact=True)
    assert path.read_bytes() == raw
    evidence.record(path, data, True, compact=True)
    with pytest.raises(FileExistsError):
        evidence.record(path, data, False, compact=True)
    assert path.read_bytes() == raw
    assert list(tmp_path.iterdir()) == [path]


def test_read_only_replay_rejects_missing_truncated_extended_or_edited_bytes(tmp_path):
    path = tmp_path / "search.json"
    data = _data(1025)
    with pytest.raises(ValueError, match="search.json"):
        evidence.record(path, data, True, compact=True)
    evidence.record(path, data, False, compact=True)
    raw = path.read_bytes()
    for altered in (raw[:-1], raw + b" ", raw.replace(b"C000512", b"C900512"), raw.replace(b"\n", b"\r\n")):
        path.write_bytes(altered)
        with pytest.raises(ValueError, match="search.json"):
            evidence.record(path, data, True, compact=True)
        assert path.read_bytes() == altered


def test_nonfinite_late_in_second_block_never_publishes_partial_data(tmp_path):
    data = _data(600)
    data["candidates"][-1]["metrics"]["x"] = float("nan")
    with pytest.raises(ValueError):
        evidence.record(tmp_path / "search.json", data, False, compact=True)
    assert not list(tmp_path.iterdir())
