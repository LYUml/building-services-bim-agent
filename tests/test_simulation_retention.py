"""Check producer selection, native file recovery and failure boundaries."""

import pytest

from bsa import work_area
from bsa.annual_evaluator.evidence import ARTIFACTS as annual
from bsa.optimization.retention import finalize, shared
from bsa.roomair.optimization.replay import ARTIFACTS as rooms


@pytest.fixture
def study(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        monkeypatch.delenv("BSA_KEEP_ENERGY_RAW", raising=False)
        yield root


def make(folder, inventory):
    for name in inventory.files:
        path = folder / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(name.encode() * 100)
    return inventory.seal(folder)


@pytest.mark.parametrize("inventory,sub", [(rooms, ""), (annual, ""), (annual, "annual")])
def test_selected_and_baseline_keep_native_files(study, inventory, sub):
    ids = ["C00001", "C00002", "C00003"]
    paths = [study / uid / sub for uid in ids]
    hashes = [make(p, inventory) for p in paths]
    result = dict(baseline_id=ids[0], selected_id=ids[2], candidates=[dict(id=i) for i in ids])
    finalize(study, result, None)
    assert [(p / "native.zip").exists() for p in paths] == [False, True, False]
    assert [inventory.verify(p) for p in paths] == hashes
    with inventory.view(paths[1]) as restored:
        for name in inventory.files:
            assert (restored / name).read_bytes() == name.encode() * 100
    assert not restored.exists()
    (paths[1] / "native.zip").write_bytes(b"corrupt")
    with pytest.raises(ValueError):
        inventory.verify(paths[1])


def test_shared_and_opt_out(study, monkeypatch):
    jobs = ["E00001", "E00002"]
    for job in jobs:
        make(study / "annual" / job, annual)
    monkeypatch.setenv("BSA_KEEP_ENERGY_RAW", "1")
    shared(study, jobs, jobs[:1])
    monkeypatch.delenv("BSA_KEEP_ENERGY_RAW")
    shared(study, jobs, [])
    assert not list(study.rglob("native.zip"))
    shared(study, jobs, jobs[:1])
    assert list(study.rglob("native.zip")) == [study / "annual/E00002/native.zip"]


def test_tampering_stops_cleanup(study):
    folder = study / "annual/E00002"
    make(folder, annual)
    (folder / "model.idf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash"):
        shared(study, ["E00001", "E00002"], ["E00001"])
    assert (folder / "eplusout.sql").is_file()
    assert not (folder / "native.zip").exists()


def test_factored_bindings_and_no_selection(study):
    jobs = ["C00001", "C00002", "C00003"]
    for job in jobs:
        make(study / "annual" / job, annual)
    assignments = {uid: dict(annual=job) for uid, job in zip(jobs, reversed(jobs))}
    mapping = dict(assignments=assignments, annual=dict.fromkeys(jobs))
    result = dict(baseline_id=jobs[0], selected_id=None)
    finalize(study, result, mapping)
    assert not list(study.rglob("native.zip"))
    result["selected_id"] = jobs[1]
    finalize(study, result, mapping)
    assert list(study.rglob("native.zip")) == [study / "annual/C00001/native.zip"]
