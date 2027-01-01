"""True survey coordinates, mirrored assignments and independent sheet faults."""

import copy
import math

import pytest
import shapely as sh

from bsa import drawing_document
from bsa.split_system import detail, labels


def test_dimension_moves_off_wall_and_readback_rejects_old_position():
    import ezdxf

    doc = ezdxf.new("R2018", setup=True)
    doc.appids.new("BSA_DRAWING")
    layout = doc.modelspace()
    dim = layout.add_aligned_dim((0, 0), (60, 0), 26, override={"dimtxt": 3.4})
    dim.render()
    dim.dimension.set_xdata("BSA_DRAWING", [(1000, "D1")])
    wall = layout.add_line((10, 26), (50, 26), dxfattribs={"layer": "A-WALL"})
    frame = sh.box(-20, -60, 80, 60)
    content = {"D1": {"distance": 26}}
    with pytest.raises(ValueError, match="No clear installation dimension"):
        labels.installation_dimensions(layout, 1, frame)
    labels.installation_dimensions(layout, 1, frame, content=content)
    distance = content["D1"]["distance"]
    assert distance != 26
    layout.delete_entity(dim.dimension)
    layout.add_aligned_dim((0, 0), (60, 0), distance, override={"dimtxt": 3.4}).render()
    labels.installation_dimensions(layout, 1, frame)
    assert wall.dxf.start == (10, 26, 0)


def system(centres):
    items = {}
    levels = []
    specs = dict(services=dict(equipment={}), nodes={})
    for idx, x in enumerate(centres, 1):
        j = f"{idx:03d}"
        sign = (-1) ** idx
        levels.append(dict(key="Z" + j, wkt=sh.box(x - 2, 1, x + 2, 5).wkt))
        for prefix, dx, y, length, width in [
            ("S", sign * 0.86, 4, 0.5, 0.5),
            ("R", -sign * 0.86, 4, 0.5, 0.5),
            ("U", 0, 4, 0.9, 0.9),
            ("O", 0, 7, 0.78, 0.28),
            ("T", -0.23, 6.1, 0.1, 0.13),
        ]:
            tag = prefix + j
            items[tag] = dict(
                xyz=[x + dx, y, 2.4],
                rotation=math.pi if sign < 0 else 0,
                selection="Indoor / Outdoor" if prefix == "U" else "Terminal",
                airflow=540,
            )
            (specs["nodes"] if prefix in "SRU" else specs["services"]["equipment"])[
                tag
            ] = dict(size=[length, width, 0.4])
        for prefix, side in (("BS", sign), ("BR", -sign)):
            items[prefix + j] = dict(
                mm=254,
                m=0.15,
                ports=[dict(mm=254, xyz=[x + side * d, 4, 2.4]) for d in (0.45, 0.60)],
            )
        for prefix, dx, y, od in (
            ("L", 0.23, 6.86, 6.35),
            ("G", 0.08, 6.86, 9.52),
            ("C", -0.23, 6.04, 26),
        ):
            items[prefix + j] = dict(
                start=[x + dx, 4.45, 2.4],
                end=[x + dx, y, 2.37 if prefix == "C" else 2.4],
                od_mm=od,
            )
    return dict(rooms=levels), items, specs


def make_installation(width=254, reverse=False):
    level, items, spec = system([0, 5])
    for tag in ("BS001", "BR001"):
        items[tag]["mm"] = width
        ports = items[tag]["ports"]
        for port in ports:
            port["mm"] = width
        if reverse:
            ports.reverse()
    layers = (
        set(detail.LAYERS.values())
        | set(detail.LINES.values())
        | {"A-WALL", "H-GRID", "H-NOTE", "H-DIM"}
    )
    overview = dict(
        schema="bsa.drawing-document/1",
        source="Test",
        units="mm",
        layers={name: dict(color=7, lineweight=25) for name in layers},
        blocks={},
        sheet=dict(
            paper="A1", typeface="sans", number="M-001", scale=150, window=[0, 0, 1, 1]
        ),
        entities=[
            dict(
                kind="polyline",
                layer="A-WALL",
                points=[[-20000, 5000], [20000, 5000], [20000, 5200], [-20000, 5200]],
            )
        ],
    )
    m = dict(
        building="test", source="Test", ifc_sha256="d" * 64, credit="Synthetic fixture"
    )
    pages, index = detail.expand(m, [level], [("M-001", overview)], spec, items)
    assert len(pages) == 1 and "M-101" in overview["entities"][-1]["text"]
    assert not detail.expand(
        m, [level], [("M-001", dict(overview, sheet=dict(scale=50)))], spec, items
    )[0]
    name, doc = pages[0]
    return doc, index[name], items


@pytest.fixture
def installation():
    return make_installation()


def test_fractional_diameter_survives_at_both_terminals(installation):
    doc, entry, _ = installation
    fresh, _, items = make_installation(width=355.6)
    native, _ = drawing_document.author(doc)
    space = native.modelspace()
    text = next(e for e in space.query("TEXT") if "D254" in e.dxf.text)
    with pytest.raises(ValueError, match="Detail schedule"):
        detail.verify(space, doc["sheet"], entry, items)
    text.dxf.text = text.dxf.text.replace("D254", "D355.6")
    with pytest.raises(ValueError, match="M-101 BS001"):
        detail.verify(space, doc["sheet"], entry, items)
    native, _ = drawing_document.author(fresh)
    space = native.modelspace()
    detail.verify(space, fresh["sheet"], entry, items)
    text = next(e for e in space.query("TEXT") if "D355.6" in e.dxf.text)
    for count in (1, 2):
        text.dxf.text = text.dxf.text.replace("D355.6", "D356", count)
        with pytest.raises(ValueError, match="Detail schedule"):
            detail.verify(space, doc["sheet"], entry, items)
        text.dxf.text = text.dxf.text.replace("D356", "D355.6")


def test_port_order_does_not_change_installation_drawing():
    original, entry, _ = make_installation(width=355.6)
    reverse, _, items = make_installation(width=355.6, reverse=True)
    assert original == reverse
    native, _ = drawing_document.author(original)
    detail.verify(native.modelspace(), original["sheet"], entry, items)


def test_multiple_clusters_respect_floor_and_table_size():
    level, items, _ = system([0, 5, 10, 70, 75, 80])
    grouping = detail.groups(level, items)
    assert [g[0] for g in grouping] == [
        ("Z001", "Z002", "Z003"),
        ("Z004", "Z005", "Z006"),
    ]
    level["rooms"].reverse()
    assert detail.groups(level, items) == grouping


def test_installation_is_to_scale_and_reopens(installation, tmp_path):
    doc, entry, items = installation
    native, _ = drawing_document.author(doc)
    sheet = doc["sheet"]
    assert sheet["scale"] <= 25
    m = native.modelspace()
    dims = list(m.query("DIMENSION"))
    assert len(dims) == 2
    for d in dims:
        assert d.dxf.defpoint2.x < d.dxf.defpoint3.x
        assert d.get_measurement() == pytest.approx(1720)
    path = tmp_path / "test.dxf"
    native.saveas(path)
    detail.verify_export(path, sheet, entry, items)
    assert not labels.crossing_leaders(m)
    x, y = sheet["window"][:2]
    for e in m.query('LWPOLYLINE[layer=="A-WALL"]'):
        assert not e.closed
        for a, b in e.get_points("xy"):
            assert (
                18 < (a - x) / sheet["scale"] < 500
                and 103 < (b - y) / sheet["scale"] < 498
            )


@pytest.mark.parametrize(
    "fault",
    ["reverse", "override", "schedule", "pipe", "outline", "swap", "leader", "gap"],
)
def test_independent_faults(installation, fault):
    doc, entry, items = installation
    bad = copy.deepcopy(doc)
    es = bad["entities"]
    if fault == "reverse":
        d = next(e for e in es if e["kind"] == "dimension")
        d["p1"], d["p2"] = d["p2"], d["p1"]
    if fault == "pipe":
        next(e for e in es if e["layer"] == "P-LIQUID")["end"][0] += 10
    if fault == "outline":
        next(e for e in es if e["layer"] == "H-UNIT" and e["kind"] == "polyline")[
            "points"
        ][0][1] += 50
    if fault == "schedule":
        next(e for e in es if e.get("text", "").startswith("Liquid "))["text"] = (
            "Wrong pipe"
        )
    if fault == "swap":
        a, b = [
            e
            for e in es
            if e.get("text") in ("U001", "U002")
            and e["insert"][0] < bad["sheet"]["window"][0] + 513 * entry["scale"]
        ]
        a["text"], b["text"] = b["text"], a["text"]
    if fault == "leader":
        es.remove(next(e for e in es if e["id"].startswith("leader:")))
    if fault == "gap":
        es.remove(next(e for e in es if e["kind"] == "dimension"))
    native, _ = drawing_document.author(bad)
    m = native.modelspace()
    if fault == "override":
        list(m.query("DIMENSION"))[0].dxf.text = "1720"
    with pytest.raises(ValueError):
        detail.verify(m, bad["sheet"], entry, items)
