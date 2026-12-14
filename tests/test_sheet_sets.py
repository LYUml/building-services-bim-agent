"""Balanced service pages with independent room and drawing coverage checks."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest
import shapely as sh

from bsa.split_system import sheet_sets as sets


def floor(n, count, start=1):
    rooms = []
    for i in range(count):
        x, y = (i % 2) * 60, (i // 2) * 6
        rooms.append(dict(key=f"Z{i + start:03d}", wkt=sh.box(x, y, x + 4, y + 5).wkt))
    return dict(id=f"floor-{n}", z=n * 3.1, rooms=rooms)


def test_source_and_known_curve():
    folder = Path(sets.__file__).parent
    record = json.loads((folder / "upstream.json").read_text(encoding="utf-8"))[
        "hilbertcurve"
    ]
    assert record["revision"] == "6599899ee2156fe7833b15447325f330cf5b8113"
    assert record["license"] == "MIT"
    assert (
        hashlib.sha256(
            (folder / "hilbertcurve.LICENSE").read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        == record["files"]["LICENSE"]
    )
    order = [
        (0, 0),
        (1, 0),
        (1, 1),
        (0, 1),
        (0, 2),
        (0, 3),
        (1, 3),
        (1, 2),
        (2, 2),
        (2, 3),
        (3, 3),
        (3, 2),
        (3, 1),
        (2, 1),
        (2, 0),
        (3, 0),
    ]
    assert [sets.hilbert_distance(x, y, 2) for x, y in order] == list(range(16))
    with pytest.raises(ValueError):
        sets.hilbert_distance(-1, 0)
    with pytest.raises(ValueError):
        sets.hilbert_distance(0, 16, 4)


def test_split_is_spatial_and_does_not_renumber_model_levels():
    levels = [floor(1, 2), floor(2, 10, 3), floor(3, 1, 13)]
    old = deepcopy(levels)
    pages = sets.paginate(levels)
    assert old == levels
    assert pages[0] is levels[0]
    assert [x.get("source_level", 1) for x in pages] == [1, 2, 2, 3]
    assert [len(page["rooms"]) for page in pages] == [2, 5, 5, 1]
    table = sets.index(pages)
    assert table["M-002"]["keys"] == [f"Z{i:03d}" for i in (3, 5, 7, 9, 11)]
    assert table["M-003"]["service"] == "M-503"
    assert table["M-004"]["floor"] == "floor-3"
    assert "5 of 10" in sets.title(pages[1])
    levels[1]["rooms"].reverse()
    assert sets.index(sets.paginate(levels)) == table


def test_limits():
    small = floor(1, 6)
    assert sets.paginate([small]) == [small]
    assert not sets.index([small])
    with pytest.raises(ValueError, match="Empty"):
        sets.paginate([floor(1, 0)])
    with pytest.raises(ValueError, match="Repeated"):
        sets.paginate([small, small])
    with pytest.raises(ValueError, match="M-099"):
        sets.paginate([floor(i, 1, i) for i in range(100)])
    rooms = floor(1, 19)["rooms"]
    assert sorted(map(len, sets.groups(rooms))) == [4, 5, 5, 5]


@pytest.mark.parametrize("service", [True, False])
def test_reopen_reads_row_order_and_contents(service):
    rooms = floor(1, 4)["rooms"]
    x, y, step = (472, 372, 16) if service else (524, 522, 14)
    cells = [(x, y - step * i, r["key"]) for i, r in enumerate(rooms, 1)]
    if service:
        with pytest.raises(ValueError, match="outdoor"):
            sets.verify_rows(cells, rooms, service)
        cells.extend(
            (x, 521 - 16 * i, "O" + r["key"][1:]) for i, r in enumerate(rooms, 1)
        )
    sets.verify_rows(cells, rooms, service)
    for bad in (cells[1:], cells + cells[:1], [(x, y - step, "Z002")] + cells[1:]):
        with pytest.raises(ValueError, match="coverage"):
            sets.verify_rows(bad, rooms, service)


def test_register_checks_pair_and_missing_or_duplicated_sheet(tmp_path):
    pages = sets.paginate([floor(1, 7)])
    table = sets.index(pages)
    lines = []
    sets.register(table, lambda *a: None, lambda y, c, v, *a: lines.append(" ".join(v)))
    text = "\n".join(lines)
    sets.verify_report(text, table)
    for bad in (text.replace("M-502", "M-501"), text + text):
        with pytest.raises(ValueError, match="report"):
            sets.verify_report(bad, table)
    with pytest.raises(ValueError, match="coverage"):
        sets.replay(tmp_path, {}, pages)
    manifest = dict(drawing_sets=table, sheets=[dict(sheet="M-001")] * 2)
    with pytest.raises(ValueError, match="duplicated"):
        sets.replay(tmp_path, manifest, pages)
