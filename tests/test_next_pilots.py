"""New pilot selection. Synthetic metadata and STEP identity lines only."""

import hashlib
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac"
sys.path.insert(0, str(HERE))
try:
    import next_pilots as sample
    import pilots
    import seals
finally:
    sys.path.pop(0)


def exchange(tag):
    return f"ISO-10303-21;\n#3=IFCBUILDING('{tag * 22}',$,$);".encode()


@pytest.fixture
def criteria(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(HERE))
    rules = tmp_path / "criteria"
    rules.mkdir()
    for name in sample.REVIEW:
        (rules / name).write_bytes((HERE / name).read_bytes())
    pool = {}
    entries = {}
    previous = {}
    for site, use in zip(
        "ABCDF", ["hospital", "office", "school", "school", "warehouse"], strict=True
    ):
        name = site + ".ifc"
        data = exchange(site)
        md = hashlib.md5(data, usedforsecurity=False).hexdigest()
        pool[name] = ("33", len(data), md, site, use)
        entries[name] = dict(size=len(data), checksum="md5:" + md)
        previous[site] = dict(
            status="unused" if site != "F" else "prior", evidence="Mock"
        )
    monkeypatch.setattr(sample, "POOL", pool)
    monkeypatch.setattr(
        sample, "PREVIOUS", {seals.digest(pilots.signature(exchange("F")))}
    )
    v = dict(
        id="33",
        is_published=True,
        is_draft=False,
        pids=dict(doi=dict(identifier="10.5281/zenodo.33")),
        metadata=dict(title="Example", creators=["A"], rights=[dict(id="cc-by-4.0")]),
        access=dict(record="public", files="public", embargo=dict(active=False)),
        files=dict(entries=entries),
    )
    seals.commit(rules / "records/33.json", v)
    seals.commit(rules / "site-history.json", previous)
    seals.commit(
        rules / "prior.json", dict(files=1, unique=[pilots.signature(exchange("F"))])
    )
    return rules


def frozen_case(rules):
    base = rules.parent
    for name in ("brief", "change", "resources/conditions"):
        seals.commit(base / name, name)
    root = base / "study"
    lock = seals.lock_contract(
        root,
        dict(
            commit="a" * 40,
            archive="b" * 64,
            verified_files=12,
            comparison=dict(control_imports_bsa=False),
        ),
        rules,
        base / "brief",
        base / "change",
        base / "resources",
    )
    token = sample.reserve(root, lock)
    folder = base / "transfer"
    folder.mkdir()
    for name in seals.read(root / "sites.json")["files"].values():
        (folder / name).write_bytes(exchange(name[0]))
    return root, lock, token, folder


def test_use_and_exclusion(criteria):
    catalog = sample.provenance(criteria)
    assert "F.ifc" not in catalog
    for seed in ("1", "2", "3"):
        selection = sample.select(catalog, seed)
        assert selection == sample.select(dict(reversed(list(catalog.items()))), seed)
        files = set(selection.values())
        assert {"A.ifc", "B.ifc"} < files
        assert len(files & {"C.ifc", "D.ifc"}) == 1
    catalog.pop("A.ifc")
    with pytest.raises(ValueError, match="Insufficient"):
        sample.select(catalog, "3")


def test_previous_fingerprints_cover_both_sealed_draws():
    first = seals.read(HERE / "trial-lock.json")
    last = seals.read(HERE / "repeat-lock.json")
    rows = [*first["files"].values(), *last["identities"]["cases"].values()]
    assert sample.PREVIOUS == {r["identity"] for r in rows}
    assert len(sample.PREVIOUS) == 6
    assert sample.RETIRED == {
        sample.POOL[name][3] for name in last["reservation"]["files"].values()
    }


def test_unretiring_a_site_in_the_operator_notes_cannot_restore_it(
    criteria, monkeypatch
):
    monkeypatch.setattr(sample, "RETIRED", {"B"})
    with pytest.raises(ValueError, match="Previously drawn"):
        sample.provenance(criteria)


@pytest.mark.parametrize("error", ["replace", "strip"])
def test_keep_original_guid_sets_and_model_hashes_before_reservation(criteria, error):
    path = criteria / "prior.json"
    previous = seals.read(path)
    if error == "replace":
        previous["unique"][0] = pilots.signature(exchange("Z"))
    else:
        previous["unique"][0]["roots"] = []
    path.write_bytes(seals.encode(previous))
    with pytest.raises(ValueError, match="earlier draw"):
        frozen_case(criteria)
    assert not (criteria.parent / "study/sites.json").exists()


@pytest.mark.parametrize("change", ["restricted", "revoked", "replaced", "embargo"])
def test_metadata_hold(criteria, change):
    path = criteria / "records/33.json"
    data = seals.read(path)
    if change == "restricted":
        data["access"]["files"] = "restricted"
    elif change == "revoked":
        data["metadata"]["rights"].clear()
    elif change == "replaced":
        data["files"]["entries"]["A.ifc"]["size"] += 1
    else:
        data["access"]["embargo"]["active"] = True
    path.write_bytes(seals.encode(data))
    with pytest.raises(ValueError):
        sample.provenance(criteria)


def test_missing_sampler_cannot_fall_back_to_direct_draw(criteria):
    (criteria / "next_pilots.py").rename(criteria / "unused.txt")
    with pytest.raises(ValueError, match="fresh-site sampler"):
        frozen_case(criteria)


def test_draw_locks_sites_and_integrity(criteria):
    root, freeze, token, folder = frozen_case(criteria)
    with pytest.raises(FileExistsError):
        sample.reserve(root, freeze)
    with pytest.raises(ValueError, match="Reservation"):
        sample.register(root, freeze, "0" * 64, folder)
    bad = folder / "A.ifc"
    bad.write_bytes(exchange("F"))
    with pytest.raises(ValueError, match="deposited"):
        sample.register(root, freeze, token, folder)
    bad.write_bytes(exchange("A"))
    draw = sample.register(root, freeze, token, folder)
    seals.check(root, draw)
    (root / "identities.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="sample evidence"):
        seals.check(root, draw)


def test_stop_on_reexport_before_station_allocation(criteria):
    sig = pilots.signature(exchange("A"))
    sig["sha256"] = "c" * 64
    prior = seals.read(criteria / "prior.json")
    prior["unique"].append(sig)
    prior["files"] += 1
    (criteria / "prior.json").write_bytes(seals.encode(prior))
    root, freeze, token, folder = frozen_case(criteria)
    with pytest.raises(ValueError, match="conflict"):
        sample.register(root, freeze, token, folder)
    assert any(
        r["conflicts"] for r in seals.read(root / "identities.json")["cases"].values()
    )
    assert not (root / "private/mapping.json").exists()
