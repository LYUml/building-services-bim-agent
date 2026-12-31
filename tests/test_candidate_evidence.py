"""One evidence contract for annual models and surveyed room-air candidates."""

import math
import subprocess
import sys

import pytest

from bsa import candidate_evidence as evidence
from bsa import work_area


@pytest.fixture
def folder(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def test_json_readers_do_not_load_the_model_or_contract_validators():
    code = """
import sys
existing = set(sys.modules)
from bsa import candidate_evidence
assert 'bsa.module_contract' not in sys.modules
from bsa import module_contract
assert not (set(sys.modules) - existing) & {
    'bsa.readback', 'bsa.readback.model', 'ifcopenshell', 'importlib.metadata', 'jsonschema', 'shapely'
}
"""
    subprocess.run([sys.executable, "-B", "-c", code], check=True, timeout=10)


def test_comparison_preserves_json_types_and_array_order():
    from bsa.project_inputs import same_json

    assert evidence.same_json is same_json
    expected = {"readings": [1, 0], "accepted": False}
    assert same_json({"accepted": False, "readings": [1, 0]}, expected)
    for values in ([True, 0], [1, False], [1.0, 0], [0, 1]):
        changed = dict(expected, readings=values)
        assert not same_json(changed, expected)
        with pytest.raises(ValueError, match="Changed candidate readings"):
            evidence.require_same(changed, expected, "readings")
    with pytest.raises(ValueError):
        same_json(dict(expected, readings=[math.inf]), expected)


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e999", "-1e309"])
def test_nonfinite_numbers_rejected_at_both_json_boundaries(folder, token):
    from bsa import module_contract
    from bsa.readback import codec

    path = folder / "input.json"
    text = '{"values": [0, ' + token + ']}'
    path.write_text(text, encoding="utf-8-sig")
    for reader, source in ((codec.parse_json, text), (evidence.load_json, path), (module_contract.read_json, path)):
        with pytest.raises(ValueError) as error:
            reader(source)
        assert str(error.value) == "Nonfinite JSON number: " + token


def test_json_values_duplicate_diagnostics_and_exclusive_output(folder):
    from bsa import module_contract, project_inputs
    from bsa.readback import codec

    assert codec.load_json is evidence.load_json is project_inputs.load_json
    assert codec.dump_json is evidence.dump_json is project_inputs.dump_json
    path = folder / "input.json"
    path.write_text('{"a":{"x": 1, "x": 2}}', encoding="utf-8-sig")
    with pytest.raises(ValueError, match="^Duplicate JSON field: x$"):
        codec.load_json(path)
    with pytest.raises(ValueError, match="^Duplicate contract key: x$"):
        module_contract.read_json(path)
    path.write_text('[1, 1.0, 1.7976931348623157e308, -1e-999, "1e999"]', encoding="utf-8-sig")
    for reader in (module_contract.read_json, evidence.load_json):
        values = reader(path)
        assert values == [1, 1.0, sys.float_info.max, 0.0, "1e999"]
        assert type(values[0]) is int and type(values[1]) is float
        assert math.copysign(1, values[3]) == -1
    out = folder / "report.json"
    evidence.dump_json(out, {"z": "µ", "a": 1})
    with pytest.raises(FileExistsError):
        codec.dump_json(out, {})
    assert out.read_bytes() == '{\n  "a": 1,\n  "z": "µ"\n}\n'.encode("utf-8")


@pytest.mark.parametrize(
    "name", [".", "..", "/absolute", "out/../secret", "game:stream", "x\\a", "evidence.json", ""]
)
def test_inventory_paths_are_static_and_relative(name):
    with pytest.raises(ValueError):
        evidence.Inventory("test", (name,))


def test_nested_seal_is_exact_and_partial_failures_stay_unsealed(folder):
    inventory = evidence.Inventory("test", ("annual.json", "base/engine.log"))
    job = folder / "job"
    (job / "base").mkdir(parents=True)
    (job / "annual.json").write_text("{}")
    partial = evidence.fresh(folder / "failed")
    inventory.copy(job, partial, partial=True)
    assert (partial / "annual.json").exists()
    assert not (partial / "evidence.json").exists()
    with pytest.raises(ValueError):
        inventory.verify(partial)
    (job / "base/engine.log").write_text("original")
    root = evidence.fresh(folder / "ok")
    inventory.copy(job, root)
    assert inventory.verify(root)
    with pytest.raises(ValueError):
        evidence.fresh(root)
    other = root / "base/foreign"
    other.mkdir()
    with pytest.raises(ValueError, match="Unexpected"):
        inventory.verify(root)
    other.rmdir()
    (root / "base/engine.log").write_text("changed")
    with pytest.raises(ValueError, match="hash"):
        inventory.verify(root)
