"""JSON transport checks on fixtures. No contestant code or host launch."""

import json
from pathlib import Path
import sys

import pytest

BENCH = Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac"
sys.path.insert(0, str(BENCH))
try:
    import contest
    import host_request
    import seals
finally:
    sys.path.pop(0)


def put(file, data="test"):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(data, encoding="utf8")
    return file


@pytest.fixture
def order(tmp_path):
    put(tmp_path / "input/model.ifc")
    put(tmp_path / "input/references/Zurich.epw")
    put(tmp_path / "draft/brief.json")
    put(tmp_path / "draft/case.py")
    return [
        "bsa",
        "coordination",
        "deliver-hvac",
        "input/model.ifc",
        "draft/brief.json",
        "--weather",
        "input/references/Zurich.epw",
        "--out",
        "submission/Air",
        "--work",
        "draft/working",
    ]


HOSTS = {"revit": "host", "runner": "dll", "autocad": "console"}


def test_neutral_operator(tmp_path, order):
    body = json.dumps(order)
    args = host_request.command(tmp_path, body, True, False, HOSTS)
    assert args[:4] == ["-I", "-B", "-m", "bsa.cli"] and args[4:-6] == order[1:]
    assert args[-6:] == ["--revit", "host", "--runner", "dll", "--autocad", "console"]
    assert not (tmp_path / "submission").exists()
    with pytest.raises(ValueError, match="permitted"):
        host_request.command(tmp_path, body, False, False, HOSTS)
    for augmented in (True, False):
        argv = host_request.command(
            tmp_path, '["python","-B","draft/case.py"]', augmented, True, HOSTS
        )
        assert argv == ["-B", str(tmp_path / "draft/case.py")]


@pytest.mark.parametrize(
    "index,value",
    [
        (0, "cmd.exe"),
        (1, "-c"),
        (2, "other"),
        (3, "draft/model.ifc"),
        (4, "draft/../other.json"),
        (5, "--revit"),
        (6, "draft/site.epw"),
        (7, "--weather"),
        (8, "draft/copy"),
        (8, "submission/out:stream"),
        (8, "submission/AUX"),
        (8, "submission/.."),
        (8, "submission/a.bat|cmd"),
        (9, "--runner"),
        (10, "draft/case.py"),
        (10, "draft/..\\previous/a"),
        (10, "draft/join/../outside"),
    ],
)
def test_no_model_host_or_station_override(tmp_path, order, index, value):
    order[index] = value
    with pytest.raises(ValueError):
        host_request.command(tmp_path, json.dumps(order), True, False, HOSTS)


def test_revision_requires_receipt(tmp_path, order):
    token = seals.sha(put(tmp_path / "previous/Air/transmittal.json"))
    with pytest.raises(ValueError):
        host_request.command(tmp_path, json.dumps(order), True, True, HOSTS)
    order.extend(["--revise-from", "previous/Air", "--previous-sha256", token])
    assert token in host_request.command(tmp_path, json.dumps(order), True, True, HOSTS)
    order[-1] = "a" * 64
    with pytest.raises(ValueError):
        host_request.command(tmp_path, json.dumps(order), True, True, HOSTS)


@pytest.mark.parametrize("revision", [False, True])
def test_routed_network_is_installed_draft_work_only(tmp_path, order, revision):
    command = [
        "bsa",
        "coordination",
        "author-air-network",
        order[3],
        order[4],
        "--out",
        "draft/check",
    ]

    def prepare(args, installed=True):
        return host_request.command(
            tmp_path, json.dumps(args), installed, revision, HOSTS
        )

    assert prepare(command)[4:-6] == command[1:]
    with pytest.raises(ValueError):
        prepare(command, False)
    for bad in (
        command + ["--runner", "draft/case.py"],
        command[:3] + ["draft/model.ifc"] + command[4:],
        command[:4] + ["draft/case.py"] + command[5:],
        command[:-2] + ["--runner", "draft/test"],
        command[:-1] + ["draft/brief.json"],
        command[:-1] + ["submission/issue"],
        command[:-1] + ["draft/../escape"],
    ):
        with pytest.raises(ValueError):
            prepare(bad)


@pytest.mark.parametrize("legacy", [True, False])
def test_preflight_checks_frozen_inputs_and_submitted_files(tmp_path, legacy):
    trial = tmp_path / "trial"
    root = trial / "private/study"
    rules = tmp_path / "rules"
    host = put(tmp_path / "host")
    seals.commit(
        rules / "run.json",
        dict(
            paths={"revit": str(host)},
            sha256={"revit": seals.sha(host)},
            turns=3,
            host_seconds=1200,
        ),
    )
    cand = dict(
        commit="a" * 40,
        archive="b" * 64,
        verified_files=2,
        comparison={"control_imports_bsa": False},
    )
    lock = seals.lock_contract(
        root,
        cand,
        rules,
        put(tmp_path / "brief"),
        put(tmp_path / "change", "new"),
        put(tmp_path / "refs/file").parent,
    )
    draw = seals.draw(
        root, lock, {k: put(tmp_path / (k + ".ifc"), k) for k in seals.CASES}
    )
    seals.start(root, draw, "initial")
    case, slot = seals.entries()[0]
    log = root / "operator/initial" / case / slot
    work = trial / "station-example"
    augmented = (
        seals.read(root / "private/mapping.json")["labels"][case][slot] == "augmented"
    )
    seals.commit(
        log / "station.json", dict(work=work.name, phase="initial", augmented=augmented)
    )
    seals.snapshot(seals.station(root, "initial", case, slot) / "input", work / "input")
    seals.commit(work / "host.json", {"revit": str(host)})
    (work / "submission").mkdir()
    job = put(work / "draft/issue.py")
    request = put(work / "request-host.txt", '["python","-B","draft/issue.py"]')
    extra = {}
    if legacy:
        job = put(work / "host.py")
        extra["host_sha256"] = seals.sha(job)
        put(request, "Run my host script for the first issue")
    seals.commit(
        log / "turn-1.json",
        dict(
            request=True,
            request_sha256=seals.sha(request),
            files={},
            draft_sha256=seals.digest(seals.index(work / "draft")),
            **extra,
        ),
    )
    assert contest.prepare_command(log, draw)["argv"] == ["-B", str(job)]
    for p in (
        job,
        work / "input/model.ifc",
        request,
        root / "private/rules/host_request.py",
        host,
    ):
        before = p.read_bytes()
        p.write_bytes(b"changed")
        with pytest.raises(ValueError):
            contest.prepare_command(log, draw)
        p.write_bytes(before)
