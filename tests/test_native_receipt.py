import json
import sys
from types import SimpleNamespace

import pytest

from bsa import revit_batch
from bsa._native_receipt import write_native_receipt


class Boxed:
    def __init__(self, n):
        self.n = n

    def __str__(self):
        return str(self.n)


def test_clr_integers_survive_as_integers(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "System", SimpleNamespace(Int64=Boxed))
    path = tmp_path / "result.json"
    values = [-(2**63), -1, 0, 41, 2**53 + 1, 2**63 - 1]
    write_native_receipt(str(path), dict(items=[Boxed(x) for x in values]))
    with pytest.raises(ValueError, match="Preserve"):
        write_native_receipt(str(path), {})
    saved = json.loads(path.read_text())["items"]
    assert saved == values and all(type(n) is int for n in saved)


@pytest.mark.parametrize("invalid", [object(), float("inf"), float("nan")])
def test_unreadable_result_returns_diagnostic_only(tmp_path, invalid):
    path = tmp_path / "result.json"
    write_native_receipt(str(path), dict(elements=[1, invalid]))
    assert set(json.loads(path.read_text())) == {"error"}
    with pytest.raises(ValueError, match="receipt encoding failed"):
        revit_batch.wait(path, None)
    assert not path.with_suffix(".json.tmp").exists()


def test_refuse_stale_partial(tmp_path):
    partial = tmp_path / "result.json.tmp"
    partial.write_text("previous")
    result = tmp_path / "result.json"
    with pytest.raises(FileExistsError):
        write_native_receipt(str(result), dict(status="ok"))
    assert not result.exists() and partial.read_text() == "previous"
