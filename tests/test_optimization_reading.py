"""Verify that an offline comparison carries only the intended, reconciled files."""

from hashlib import sha256
import json
import runpy
from zipfile import ZipFile

import pytest

from bsa import workspace


write_copy = runpy.run_path(str(workspace.ROOT / "benchmarks/optimization/reading.py"))["write_copy"]


@pytest.fixture
def reading(tmp_path):
    def attach(name):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        data = name.encode()
        path.write_bytes(data)
        return sha256(data).hexdigest()

    drawings = attach("review/branches/drawings.pdf")
    alternative = attach("review/energy-first/drawings.pdf")
    book = dict(directory="thermal", installation_sha256=attach("thermal/installation.json"),
                book=dict(digest=attach("thermal/drawings.pdf"), rooms_sha256=attach("thermal/book/rooms.csv")))
    attach("thermal/floor-01/models/ifc/model.ifc")
    attach("thermal/book/other.csv")
    attach("study/C00003/base/eplusout.sql")
    cases = {
        "branches": dict(selected_id="C00001", digest="a", drawing_digest=drawings,
                         energy_first=dict(id="C00002", drawing_digest=alternative)),
        "study": dict(selected_id="C00003", digest="b", evaluator="roomair",
                      dwelling=dict(directory="legacy"), candidate_books={"C00004": book}),
    }
    return tmp_path / "comparison.zip", cases


def test_reading_copy_inventory_and_local_links(reading):
    path, cases = reading
    pdf = path.with_name("brief.pdf")
    pdf.write_bytes(b"%PDF-1.7\n")
    survey = {"label": "</script>"}
    write_copy(path, cases, survey, "<!--cases-->", pdf)
    with ZipFile(path) as archive:
        assert archive.testzip() is None
        inventory = json.loads(archive.read("inventory.json"))
        assert not inventory["design_accepted"]
        assert inventory["studies"] == {"branches": "a", "study": "b"}
        guide = archive.read("验算说明.md").decode()
        html = archive.read("Performance.html")
        assert b"</script>" not in html
        attachments = sorted(["review/branches/drawings.pdf", "review/energy-first/drawings.pdf",
                              "thermal/drawings.pdf", "thermal/installation.json", "thermal/book/rooms.csv"])
        assert json.loads(html) == dict(cases=cases, surveys=survey, reading=dict(files=attachments, summary=True))
        assert sorted(archive.namelist()) == sorted(attachments + [
            "inventory.json", "Performance.html", "验算说明.md", "Decision.pdf"])
        assert all(f"({f})" in guide for f in attachments + ["Performance.html", "Decision.pdf"])
        assert "C00004" in guide and "C00003" not in guide and "CC BY 4.0" in guide
        assert archive.read("Decision.pdf") == pdf.read_bytes()
        assert inventory["files"] == {k: sha256(archive.read(k)).hexdigest()
                                      for k in archive.namelist() if k != "inventory.json"}
    with pytest.raises(FileExistsError):
        write_copy(path, cases, survey, "<!--cases-->", pdf)


@pytest.mark.parametrize("change", ["renamed", "directory", "rooms", "pdf", "duplicate", "case"])
def test_reading_copy_rejects_invalid_sources_before_writing(reading, change):
    path, cases = reading
    packages = cases["study"]["candidate_books"]
    summary = None
    if change == "renamed":
        cases["../branches"] = cases.pop("branches")
    elif change == "directory":
        packages["C00004"]["directory"] = "../thermal"
    elif change == "rooms":
        (path.parent / "thermal/book/rooms.csv").write_bytes(b"changed")
    elif change == "pdf":
        summary = path.with_name("brief.pdf")
        summary.write_bytes(b"plain text")
    else:
        directory = "thermal" if change == "duplicate" else "THERMAL"
        packages["C00005"] = dict(packages["C00004"], directory=directory, installation_sha256="different")
    with pytest.raises(ValueError):
        write_copy(path, cases, {}, "<!--cases-->", summary)
    assert not path.exists()
