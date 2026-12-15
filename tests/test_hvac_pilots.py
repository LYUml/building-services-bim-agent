"""Selection invariants using fabricated exchange headers only."""

from copy import deepcopy
import json
import hashlib
from pathlib import Path
import sys

import pytest

HERE = Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac"
sys.path.insert(0, str(HERE))
try:
    import contest
    import pilots
    import seals
finally:
    sys.path.pop(0)


def record():
    entries = {
        name: dict(size=size, checksum="md5:" + md)
        for name, (size, md) in pilots.FILES.items()
    }
    return dict(
        id=pilots.RECORD, access=dict(files="public"), files=dict(entries=entries)
    )


def test_metadata_only_stratification():
    d = record()
    sites = pilots.choose(d)
    assert list(sites) == list(pilots.CASES)
    assert len({p.split("_")[1] for p in sites.values()}) == 3
    assert tuple(p.split("_")[0] for p in sites.values()) == pilots.TYPES
    for key in ("size", "checksum"):
        x = deepcopy(d)
        x["files"]["entries"][sites["case-1"]][key] = 0
        with pytest.raises(ValueError):
            pilots.choose(x)
    d["access"]["files"] = "restricted"
    with pytest.raises(ValueError):
        pilots.choose(d)


def exchange(project, base):
    return (
        "ISO-10303-21;\n#1= IFCBUILDING ( '"
        + project * 22
        + "');\n"
        + "".join(
            f"#{i}=IfcWallStandardCase('{i:022d}');\n" for i in range(base, base + 5)
        )
    ).encode()


def test_reexport_and_duplicate_exclusions(tmp_path, monkeypatch):
    f = tmp_path / "file.ifc"
    blob = exchange("X", 10)
    f.write_bytes(blob)
    monkeypatch.setitem(
        pilots.FILES,
        f.name,
        (len(blob), hashlib.md5(blob, usedforsecurity=False).hexdigest()),
    )
    inv = pilots.inventory([f, f])
    assert len(inv["unique"]) == 1 and inv["files"] == 2
    base = inv["unique"][0]
    assert pilots.collisions(base, pilots.verify_file(f.name, f)) == "identical bytes"
    assert len(base["members"]) == 5 and base["roots"] == ["X" * 22]
    assert pilots.collisions(base, pilots.signature(exchange("X", 20))).startswith(
        "common"
    )
    assert pilots.collisions(base, pilots.signature(exchange("Y", 12))).startswith(
        "shared"
    )
    assert pilots.collisions(base, pilots.signature(exchange("Y", 31))) is None
    f.write_bytes(exchange("Y", 10))
    with pytest.raises(ValueError, match="checksum"):
        pilots.verify_file(f.name, f)


def test_isolated_rounds_with_mocked_execution(tmp_path, monkeypatch):
    store = contest.isolation.initialize(tmp_path / "trial")
    root = store / "study"
    source = tmp_path / "desktop"
    source.mkdir()
    for name in contest.cli_bundle.FILES:
        (source / name).write_text(name, encoding="utf8")
    program = tmp_path / "runtime" / "codex.exe"
    cli = contest.cli_bundle.prepare(source / "codex.exe", program.parent)
    stamp = seals.sha(program)
    seals.commit(
        tmp_path / "rules/run.json",
        dict(
            paths=dict(test=str(program)),
            sha256=dict(test=stamp),
            model="demo",
            effort="medium",
            turns=3,
            model_seconds=100,
            host_seconds=90,
            **cli,
        ),
    )
    seals.commit(tmp_path / "resources/shared.json", dict(note="test"))
    seals.commit(tmp_path / "brief.md", "task")
    seals.commit(tmp_path / "change.md", "private")
    init = seals.lock_contract(
        root,
        dict(
            commit="a" * 40,
            archive=stamp,
            verified_files=1,
            comparison=dict(control_imports_bsa=False),
        ),
        tmp_path / "rules",
        tmp_path / "brief.md",
        tmp_path / "change.md",
        tmp_path / "resources",
    )
    paths = {}
    for k in seals.CASES:
        paths[k] = tmp_path / (k + ".ifc")
        paths[k].write_text(k, encoding="ascii")
    draw = seals.draw(root, init, paths)

    def run(cmd, *, input, cwd, env, stdout, stderr, timeout):
        assert b"Turn " in input
        revising = (cwd / "input/change.md").exists()
        assert revising == (cwd / "previous").exists()
        if revising:
            assert (cwd / "previous/own").read_text() == "initial"
        (cwd / "submission/own").write_text("changed" if revising else "initial")
        return type("Done", (), {"returncode": 0})

    monkeypatch.setattr(contest.subprocess, "run", run)
    monkeypatch.setattr(contest.isolation, "inspect", lambda *a: {})
    monkeypatch.setattr(contest.isolation, "session_command", lambda *a: (["mock"], {}))
    previous = None
    for phase in seals.ROUNDS:
        turn = seals.start(root, draw, phase, previous)
        seq = contest.order(phase)
        with pytest.raises(ValueError, match="earlier"):
            contest.station(root, draw, phase, *seq[1])
        for site, label in seq:
            log = contest.station(root, draw, phase, site, label)
            for index in range(1, 4):
                outcome = contest.execute(log, program, program, program)
                assert not outcome["request"] and outcome["status"] == 0
                assert (
                    seals.read(log / f"process-{index}.json")["elapsed_s"]
                    == outcome["elapsed_s"]
                )
                contest.record_native(log, "not requested")
            with pytest.raises(ValueError, match="budget"):
                contest.execute(log, program, program, program)
            contest.close(log)
            assert json.loads((log / "timing.json").read_text())["elapsed_s"] >= 0
        previous = seals.finish(root, draw, phase, turn)
        seals.verify_round(root, draw, phase, previous)
