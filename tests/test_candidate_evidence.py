"""One evidence contract for annual models and surveyed room-air candidates."""

import pytest

from bsa import candidate_evidence as evidence
from bsa import work_area


@pytest.fixture
def folder(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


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
