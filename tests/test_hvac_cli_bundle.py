"""Executable identity and interruption checks for future independent trials."""

from pathlib import Path
import sys

import pytest


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac")
    )
    import cli_bundle
    import contest

    src = tmp_path / "desktop"
    src.mkdir()
    for name in cli_bundle.FILES:
        (src / name).write_bytes(name.encode("ascii"))
    local = tmp_path / "private"
    config = cli_bundle.prepare(src / "codex.exe", local)
    return cli_bundle, contest, src, local, config


@pytest.mark.parametrize("bad", ["absent", "partial", "empty", "different"])
def test_incomplete_cli_fails_before_freeze(runtime, bad):
    _, contest, src, _, conf = runtime
    if bad == "absent":
        del conf["cli_bundle"]
    elif bad == "partial":
        del conf["cli_bundle"]["rg.exe"]
    elif bad == "empty":
        conf["cli_bundle"]["rg.exe"] = ""
    else:
        conf["codex"] = "a" * 64
    policy = src.parent / "policy"
    contest.seals.commit(policy / "run.json", conf)
    study = src.parent / "study"
    with pytest.raises(ValueError, match="helper inventory"):
        contest.seals.lock_contract(study, {}, policy, None, None, None)
    assert not study.exists()


def test_private_copy_survives_desktop_replacement(runtime):
    bundle, _, src, local, settings = runtime
    for p in src.iterdir():
        p.write_bytes(b"other build")
    assert bundle.matches(local / "codex.exe", settings) == settings["cli_bundle"]
    assert all((local / k).read_bytes() == k.encode("ascii") for k in bundle.FILES)
    with pytest.raises(FileExistsError):
        bundle.prepare(src / "codex.exe", local)


def test_missing_changed_or_unexpected_helper_stops_execution(runtime):
    bundle, _, src, local, settings = runtime
    helper = "codex-windows-sandbox-setup.exe"
    (src / helper).unlink()
    with pytest.raises(ValueError, match="Incomplete"):
        bundle.prepare(src / "codex.exe", src.parent / "missing")
    (local / "extra.dll").write_bytes(b"extra")
    with pytest.raises(ValueError, match="directory contents"):
        bundle.matches(local / "codex.exe", settings)
    (local / "extra.dll").unlink()
    (local / helper).write_bytes(b"changed")
    with pytest.raises(ValueError, match=helper):
        bundle.matches(local / "codex.exe", settings)


def test_index_failure_preserves_exit_and_cannot_repeat_turn(runtime, monkeypatch):
    _, contest, src, local, settings = runtime
    log = src.parent / "log"
    log.mkdir()
    work = src.parent / "case"
    (work / "submission").mkdir(parents=True)
    (work / "draft").mkdir()
    settings.update(model="study", effort="medium", turns=3, model_seconds=20)
    monkeypatch.setattr(
        contest,
        "get_station",
        lambda p: (work, {"augmented": False, "phase": "initial"}, settings),
    )
    monkeypatch.setattr(contest.isolation, "inspect", lambda *a: {"checked": True})
    monkeypatch.setattr(
        contest.isolation,
        "session_command",
        lambda *a: ([sys.executable, "-B", "-c", "pass"], None),
    )

    def bad_inventory(path):
        raise ValueError("Unexpected link")

    monkeypatch.setattr(contest.seals, "index", bad_inventory)
    with pytest.raises(ValueError, match="Unexpected link"):
        contest.execute(log, local / "codex.exe", sys.executable, None)
    receipt = contest.read(log / "process-1.json")
    assert receipt["status"] == 0 and 0 < receipt["elapsed_s"] < 20
    invocation = contest.read(log / "invocation-1.json")
    assert invocation["dispatched_at"] <= receipt["start"]
    assert invocation["cli_bundle"] == settings["cli_bundle"]
    assert not (log / "turn-1.json").exists()
    with pytest.raises(ValueError, match="interrupted"):
        contest.execute(log, local / "codex.exe", sys.executable, None)
