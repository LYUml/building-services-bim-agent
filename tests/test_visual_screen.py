"""Anonymous reviewer packet safeguards on disposable plots and rasters."""

from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import visual_review

    return visual_review


@pytest.fixture
def pdf(reader):
    module = pytest.importorskip("pymupdf")
    if module.VersionBind != reader.RENDERER:
        pytest.skip("Use the locked renderer")
    return module


@pytest.mark.parametrize(
    "line",
    [
        "Stock team",
        "B S A",
        "C-O-D-E-X",
        "Stock transitionally",
        "result /Users/a/log",
        "run C:/Design/test",
    ],
)
def test_unresolved_word_or_path_stops_export(pdf, reader, line):
    with pdf.open() as doc:
        pg = doc.new_page()
        pg.insert_text((40, 90), line)
        with pytest.raises(reader.Disclosure, match="identity"):
            reader.page_data(pg)


def test_normalization_and_annotation_content(pdf, reader):
    assert reader.normalized("Ｃｏ\u200bdex") == "Codex"
    with pdf.open() as doc:
        pg = doc.new_page()
        pg.insert_text((50, 90), "Flow 250 L/s")
        pg.add_freetext_annot((20, 110, 220, 150), "Author Codex", fontsize=10)
        with pytest.raises(reader.Disclosure, match="annotation"):
            reader.page_data(pg)


def test_keep_fitting_note_and_mask_only_the_source_hash(pdf, reader):
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text(
            (30, 90), "Marked stock transitions and 125 mm duct", fontsize=9
        )
        page.insert_text((30, 102), "f" * 64 + ".", fontsize=9)
        page.insert_text(
            (30, 114), "Gas line 12.7 mm and unit flow 145 L/s", fontsize=9
        )
        raw = page.get_pixmap(dpi=reader.DPI, colorspace=pdf.csRGB, alpha=False)
        value, details = reader.page_data(page)
        (box,) = details["boxes"]
        mask = pdf.IRect(box)
        hits = [
            w[4]
            for w in page.get_text("words")
            if mask.intersects((pdf.Rect(*w[:4]) * pdf.Matrix(2, 2)).irect)
        ]
        assert hits == ["f" * 64 + "."]
        assert raw.set_rect(mask, (223, 223, 223))
        assert raw.tobytes("png") == value


def test_genuine_overlap_is_held(pdf, reader):
    with pdf.open() as doc:
        p = doc.new_page()
        p.insert_text((100, 40), "250 L/s")
        p.insert_text((100, 42), "BSA")
        with pytest.raises(reader.Disclosure, match="overlap"):
            reader.page_data(p)


@pytest.mark.parametrize("status", ["identity", "obscured"])
def test_whole_document_is_held_and_operator_notes_are_private(
    reader, pdf, tmp_path, status
):
    s = reader.seals
    source = tmp_path / "sealed"
    source.mkdir()
    for filename, times in (("drawing.pdf", 1), ("performance.pdf", 3)):
        with pdf.open() as doc:
            for n in range(times):
                page = doc.new_page()
                page.insert_text((80, 80), "Test output " + str(n))
            doc.save(source / filename)
    locked = s.index(source)
    preview = tmp_path / "private"
    record = reader.export(source, dict(files=locked), preview)
    template = {
        k: dict(sha256=h, status="clear")
        for k, h in s.read(preview / "pages.json")["pages"].items()
    }
    bad = sorted(record["files"]["performance.pdf"]["pages"])[1]
    template[bad].update(status=status, finding="Private screen note")
    reader.inspect_screen(
        s.index(preview), dict(pages=template, preview="signed"), "signed"
    )
    target = tmp_path / "review"
    target.mkdir()
    result = reader.distribute(dict(record, alias="alias"), preview, target, template)
    assert result["stopped"] == {"performance.pdf": [bad]}
    card = s.read(target / "pages.json")
    assert card["documents"] == 2 and card["withheld"] == 1
    assert len(card["pages"]) == 1 and sorted(target.glob("*.png")) == [
        target / next(iter(card["pages"]))
    ]
    assert "Private" not in (target / "pages.json").read_text()
    assert s.index(source) == locked


def test_page_hash_coverage_and_holds_need_a_reason(reader):
    def check(pages):
        reader.inspect_screen({"1.png": "aaa"}, dict(pages=pages, preview="c"), "c")

    with pytest.raises(ValueError, match="every"):
        check({})
    for status in ("identity", "obscured", "unknown", "pending"):
        with pytest.raises(ValueError):
            check({"1.png": dict(sha256="aaa", status=status)})
    with pytest.raises(ValueError):
        check({"1.png": dict(sha256="mismatch", status="clear")})
    check({"1.png": dict(sha256="aaa", status="clear")})


def test_exposure_is_bound_to_a_reviewed_page_and_never_waived(reader):
    record = dict(attempt="locked", card="proof")
    card = dict(pages={"a.png": "sample"}, withheld=0)
    observation = dict(
        card=card,
        notes={"a.png": dict(status="pass", finding="Legible")},
        identity_observed=True,
    )
    for finding in ({}, {"a.png": " "}, {"b.png": "author"}):
        with pytest.raises(ValueError, match="page"):
            reader.judgment(record, card, dict(observation, identity_findings=finding))
    notes = {"a.png": "Possible author at bottom right"}
    observation.update(identity_findings=notes)
    receipt = reader.judgment(record, card, observation)
    assert receipt["exposed"] and receipt["identity_findings"] == notes
    with pytest.raises(ValueError, match="page"):
        reader.judgment(record, card, dict(observation, identity_observed=False))
