import hashlib
import json
from pathlib import Path
import runpy

import pytest

from bsa.air_floor_issue import previous

HERE = Path(__file__).resolve().parents[1]
DRIVER = HERE / "benchmarks/issued-revision/installed_mcp.py"
revision = runpy.run_path(str(DRIVER))["revision"]
DATA = b'\xef\xbb\xbf{"project":"test"}\r\n'


def prepare(clean, project):
    package = clean / "BSA"
    prior = project / "floor"
    prior.mkdir(parents=True)
    (package / ".codex").mkdir(parents=True)
    (package / ".bsa").mkdir()
    order = package / "original.json"
    order.write_bytes(DATA)
    (package / ".codex/config.toml").write_text(
        "[mcp_servers.building_services.env]\nBSA_PROJECT_ROOT = "
        + json.dumps(project.as_posix()),
        encoding="utf-8",
    )
    (package / ".bsa/setup-result.json").write_text(
        json.dumps(dict(floor_issue=str(prior), floor_order=str(order)))
    )
    (prior / "air-issue.json").write_text(
        json.dumps(
            dict(
                order_sha256=hashlib.sha256(DATA).hexdigest(),
                status="pass",
                saved_closed_reopened=True,
            )
        )
    )
    return prior


@pytest.mark.parametrize("relative", ["BSA/runs", "Runs/bsa-123"])
@pytest.mark.parametrize("saved", [False, True])
def test_issue_order_has_no_dependency_on_a_wider_project(tmp_path, relative, saved):
    project = tmp_path / relative
    prior = prepare(tmp_path, project)
    if saved:
        (prior / "order.json").write_bytes(DATA)
    path, args = revision(tmp_path, "new issue")
    assert path == project
    assert args["models"] == "floor/model" and args["out"] == "new issue"
    assert (path / args["order"]).read_bytes() == DATA
    assert (path / args["order"]).parent == (prior if saved else path)
    assert revision(tmp_path, "new issue") == (path, args)
    (path / args["order"]).write_bytes(b"{}")
    with pytest.raises(ValueError, match="work order"):
        revision(tmp_path, "another")
    if saved:
        with pytest.raises(ValueError, match="work order"):
            previous(prior)


@pytest.mark.parametrize("name", ["..", ".", "nested/dir", "floor", "../package", " "])
def test_no_output_overwrite_or_escape(tmp_path, name):
    prior = prepare(tmp_path, tmp_path / "Runs")
    with pytest.raises(ValueError):
        revision(tmp_path, name)
    assert list(prior.parent.iterdir()) == [prior]


def test_changed_package_order_and_outside_issue_cannot_enter_replay(tmp_path):
    project = tmp_path / "Runs"
    prior = prepare(tmp_path, project)
    (tmp_path / "BSA/original.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="installed order"):
        revision(tmp_path, "new")
    (tmp_path / "BSA/original.json").write_bytes(DATA)
    (tmp_path / "BSA/.bsa/setup-result.json").write_text(
        json.dumps(dict(floor_issue=str(tmp_path / "BSA")))
    )
    with pytest.raises(ValueError):
        revision(tmp_path, "new")
    assert list(project.iterdir()) == [prior]


def test_missing_snapshot_does_not_trigger_legacy_fallback(tmp_path):
    prior = prepare(tmp_path, tmp_path / "Runs")
    record = prior / "air-issue.json"
    record.write_text(
        json.dumps(dict(json.loads(record.read_text()), order_snapshot="order.json"))
    )
    with pytest.raises(ValueError, match="work order"):
        revision(tmp_path, "another")
    with pytest.raises(ValueError, match="work order"):
        previous(prior)
