"""End-to-end air coordination drawings from the redistributable two-room fixture."""

from copy import deepcopy

import pytest
from bsa.air_coordination import review
from bsa.coordination_book import source
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash
from test_roomair_coordination import _fixture, _slim, _supply

from bsa import coordination_book, work_area
from bsa.roomair import coordination


@pytest.fixture
def work(monkeypatch):
    pytest.importorskip("ifcopenshell")
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def _issue(work, *, slim=False):
    occ = _slim(work) if slim else coordination.occupancy(*_fixture(work))
    target = work / "issue"
    report = coordination.issue(occ, _supply(occ), target)
    assert report["counts"]["proposed_sleeves"] == 1
    return target


def _snapshot(folder):
    return {p.name: (p.stat().st_mtime_ns, file_hash(p)) for p in folder.iterdir()}


@pytest.mark.parametrize("slim", [True, False])
def test_a3_book_rereads_all_sources_and_never_approves(work, slim):
    pytest.importorskip("reportlab")
    pytest.importorskip("manifold3d")
    target = _issue(work, slim=slim)
    before = _snapshot(target)
    out = work / "proof"
    register = work / "sheet.json"
    frame = load_json(target / "coordination.json")["frame"]
    dump_json(register, dict(schema="bsa.plan-sheet/1", drawing_no="V", frame=frame, project="Two rooms"))
    opts = dict(sheet=register, solids=slim)
    answer = coordination_book.run(target, out, **opts)
    assert answer["status"] == "HOLD"
    assert answer["pages"] == 7 and answer["links"] >= 12 and answer["cross_system_pairs"] == 30
    assert (
        not answer["construction_approved"]
        and not answer["design_accepted"]
        and not answer["wall_openings_cut"]
    )
    if slim:
        assert answer["solid_check"]["checked_pairs"] == 30 and answer["failures"]
    else:
        assert answer["solid_check"] is None and not answer["service_access"]["any_hand_each_room"]
    saved = load_json(out / "review.json")
    assert len(saved["openings"]) == 1 and saved["openings"][0]["approval"] == "required"
    for proof in saved["proofs"][1:3]:
        assert proof["drawing"]["geometry"]["checked_axes"] == 1
        assert proof["drawing"]["geometry"]["maximum_error_mm"] < 1e-5
    issued = _snapshot(out)
    assert coordination_book.verify(target, out, **opts) == dict(answer, replayed=True)
    assert before == _snapshot(target) and issued == _snapshot(out)
    if not slim:
        return
    for name in ("ducts.csv", "access.csv", "sheet-001.json", "sheet-101.pdf", "drawings.pdf", "review.json"):
        p = out / name
        raw = p.read_bytes()
        p.write_bytes(b"{}")
        with pytest.raises(ValueError):
            coordination_book.verify(target, out, **opts)
        p.write_bytes(raw)
    import ezdxf

    p = out / "sheet-102.dxf"
    doc = ezdxf.readfile(p)
    (line,) = [item for item in doc.modelspace() if item.dxf.layer == "M-OA-AXIS"]
    line.dxf.start = (0, 0, 0)
    doc.saveas(p)
    with pytest.raises(ValueError):
        coordination_book.verify(target, out, **opts)


def test_review_rejects_unbound_or_relabelled_records(work):
    folder = _issue(work)
    origin = source.reopen(folder, solids=False)
    level = origin.level
    duties = load_json(folder / "duties.json")
    tables = {n: (folder / n).read_bytes() for n in ("clearance.csv", "sleeves.csv")}
    for keys, value in [
        (("construction_approved",), True),
        (("wall_openings_cut",), True),
        (("counts", "ports"), 18),
        (("room_air", "circuits", 0, "indoor"), "Other"),
        (("room_air", "circuits", 0, "supply", "length_m"), 8),
        (("supply", "deliveries", 0, "flow_l_s"), 22),
        (("clearance", "minimum_gap_m"), 0.98),
        (("sleeves", 0, "approval"), "approved"),
        (("sleeves", 0, "entry_m"), [0, 1, 2]),
        (("sleeves", 0, "door_head_clearance_m"), 0.95),
        (("sleeves", 0, "projected_clear_width_m"), 2.4),
        (("sleeves",), []),
    ]:
        test = deepcopy(origin.report)
        target = test
        for k in keys[:-1]:
            target = target[k]
        target[keys[-1]] = value
        with pytest.raises(ValueError):
            review.rebuild(level.model, test, duties, tables)
    with pytest.raises(ValueError, match="separate"):
        coordination_book.run(folder, folder / "bad")
    for name in source.FILES:
        path = folder / name
        data = path.read_bytes()
        path.write_bytes(b"{}")
        with pytest.raises(ValueError, match="hashes"):
            source.reopen(folder, solids=False)
        path.write_bytes(data)
