"""Bounded label search against complete products and an editable exhaust sheet."""

from io import StringIO
from itertools import combinations, product
from random import Random

import ezdxf
from ezdxf import bbox
import pytest
import shapely as sh

from bsa import drawing_document
from bsa.annotation_layout import choose
from bsa.plant import bank_annotation, bank_sheet


def crowded_sheet():
    """Synthetic M-381 exhaust branches, in millimetres on A1 paper."""
    page = bank_sheet.Page(
        dict(source="Synthetic exhaust layout", credit="Test", label="HVAC"),
        "M-381", "Exhaust branch spacing study", 60, (0, 0), register=True,
    )

    def box(x, y, w, h, layer):
        page.poly([(x-w, y-h), (x+w, y-h), (x+w, y+h), (x-w, y+h)], layer)

    box(190, 300, 174, 2, "A-WALL")
    anchors, paths = {}, []
    drops = [(26, 45), (58, 46), (83, 32), (109, 44), (140, 27), (168, 46),
             (195, 47), (227, 42), (256, 48), (287, 33), (319, 48), (344, 21)]
    for i, (x, drop) in enumerate(drops, 1):
        y = 300 - drop
        paths.append(((x, 300), (x, y)))
        box(x, (307 + y) / 2, 1, (307 - y) / 2, "H-EXTRACT")
        for tag, t in (("VX", 307), ("FVX", y + 12), ("EAVX", y)):
            anchors[f"{tag}{i:03d}"] = x, t
            box(x, t, 2.5, 2.5, "H-UNIT")
    return page, anchors, paths, (10, 210, 372, 355)


def test_dense_joint_sheet_reopens_with_every_label_and_dimension(monkeypatch):
    page, anchors, paths, frame = crowded_sheet()
    ink = list(bank_annotation.objects(page))
    selected = []

    def check(groups):
        with pytest.raises(ValueError, match="search limit"):
            choose(groups, budget=47)
        result = choose(groups, budget=256)
        assert result == choose(groups)
        assert result.keys() == groups.keys()
        selected.extend(next(g for value, g in options if value == result[k])
                        for k, options in groups.items())
        return result

    monkeypatch.setattr(bank_annotation, "choose", check)
    bank_annotation.branch_annotations(page, anchors, paths, frame)
    assert len(selected) == 48
    assert all(sh.box(*frame).covers(g) for g in selected)
    assert not any(a.intersects(b) for a, b in combinations(selected, 2))
    document, _ = drawing_document.author(page.doc)
    stream = StringIO()
    document.write(stream)
    stream.seek(0)
    reopened = ezdxf.read(stream)
    assert not reopened.audit().errors
    model = reopened.modelspace()
    labels = [e for e in model.query("TEXT") if e.dxf.text in anchors]
    assert sorted(e.dxf.text for e in labels) == sorted(anchors)
    dims = list(model.query("DIMENSION"))
    assert sorted(d.get_measurement() for d in dims) == pytest.approx(
        sorted((a[1] - b[1]) * page.scale for a, b in paths))
    for dim in dims:
        for part in dim.virtual_entities():
            if part.dxftype() == "MTEXT":
                labels.append(part)
            elif part.dxftype() == "LINE":
                ink.append(sh.LineString([tuple(p / page.scale)[:2] for p in (part.dxf.start, part.dxf.end)]))
    assert len(labels) == 48
    boxes = []
    for e in labels:
        bounds = bbox.extents([e])
        rect = sh.box(*tuple(bounds.extmin / page.scale)[:2], *tuple(bounds.extmax / page.scale)[:2])
        assert sh.box(*frame).covers(rect)
        assert not any(rect.intersects(g) for g in ink + boxes)
        boxes.append(rect)


def test_conflict_jumps_match_exhaustive_products():
    rng = Random(381)
    for _ in range(80):
        groups = {}
        for k in range(5):
            options = []
            for i in range(rng.randint(1, 3)):
                x, y = rng.randrange(6), rng.randrange(6)
                options.append((i, sh.box(x, y, x + 1, y + 1)))
            groups[k] = options
        valid = {tuple(i for i, _ in trial) for trial in product(*groups.values())
                 if all(not a.intersects(b) for (_, a), (_, b) in combinations(trial, 2))}
        for prune in (False, True):
            result = choose(groups, prune=prune)
            if valid:
                assert tuple(result[k] for k in groups) in valid
            else:
                assert result is None
