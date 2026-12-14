"""Revit crop and AutoCAD viewport regression tests without a live host."""

import ezdxf
import pytest
from bsa import storey_layout as sl, storey_viewports as sv


def test_larger_plan_needs_an_overview_only_for_distant_services():
    room = [(0, 0), (14800, 7500)]
    same = sl.storey_layout(room, [(0, 200)], [], 1189, 841)
    assert len(same) == 1
    points = [(19800, -17000)]
    detail, key = sl.storey_layout(room, points, [(7000, 8200)], 1189, 841)
    assert detail[1] == 25 and key[1] == 100
    assert detail[0][3] > 8200 and key[0][1] < -17000
    # Remote annotations must be placed with their leaders in the primary view.
    assert len(sl.storey_layout(room, points, points, 1189, 841)) == 1
    with pytest.raises(ValueError, match="extents"):
        sl.storey_layout(room, [(float("inf"), 1)], [], 1189, 841)
    with pytest.raises(ValueError, match="paper"):
        sl.storey_layout(room, points, [], 10, 10)


def fixture():
    def plan(i, x, y, w, h, scale):
        return dict(
            id=i,
            scale=scale,
            crop_active=True,
            target_visible=True,
            level="L",
            notes=[],
            crop_x=[1, 0],
            crop_y=[0, 1],
            crop_size_mm=[w * scale, h * scale],
            crop_center_mm=[0, 0],
            name="Air" if i == 1 else "Air / Key plan",
            viewport_mm=[x, y, x + w, y + h],
            label_mm=[x, y - 16, x + w, y - 3],
        )

    views = [plan(1, 30, 100, 600, 300, 25), plan(2, 700, 400, 240, 260, 100)]
    views[0]["crop_center_mm"] = [-900, 3400]
    return dict(paper_mm=[1000, 800], plans=views)


def test_view_coverage_in_rotated_axes():
    sh = fixture()
    for v in sh["plans"]:
        v.update(crop_x=[0, 1], crop_y=[-1, 0])
    inv = dict(
        rooms=[dict(loops_mm=[[[0, 0], [1000, 1000], [2100, 9000]]])],
        elements=[dict(bounds_mm=[[-8100, 0, 1000], [-8000, 500, 1250]])],
    )
    sl.verify_floor_coverage(sh["plans"], inv, [dict(xy_mm=[500, 0])])
    with pytest.raises(ValueError, match="crop"):
        sl.verify_floor_coverage(sh["plans"][:1], inv, [])
    with pytest.raises(ValueError, match="crop"):
        sl.verify_floor_coverage(
            sh["plans"], inv, [dict(xy_mm=[0, 0], leader_mm=[7100, 0])]
        )
    sh["plans"][1]["crop_x"] = [1, 0]
    with pytest.raises(ValueError, match="axes"):
        sl.verify_floor_coverage(sh["plans"], inv, [])


@pytest.mark.parametrize(
    "change",
    [
        dict(notes=[{}]),
        dict(target_visible=False),
        dict(id=1),
        dict(name="Other"),
        dict(scale=25),
        dict(viewport_mm=[830, 210, 970, 540]),
        dict(label_mm=[350, 380, 800, 401]),
        dict(viewport_mm=[620, 290, 745, 440]),
        dict(label_mm=[1, 1, 1099, 5]),
        dict(crop_active=False),
        dict(level="Other"),
    ],
)
def test_view_reopen_rejects_missing_key_or_collisions(change):
    sh = fixture()
    sl.verify_floor_views(sh, "Air", "L")
    sh["plans"][1].update(change)
    with pytest.raises(ValueError):
        sl.verify_floor_views(sh, "Air", "L")


def drawing():
    cad = ezdxf.new()
    layout = cad.layout()
    for view in fixture()["plans"]:
        x, y, u, v = view["viewport_mm"]
        vp = layout.add_viewport(
            center=((x + u) / 2 - 1000, (y + v) / 2),
            size=(u - x, v - y),
            view_center_point=(40000, 12000),
            view_height=(v - y) * view["scale"],
        )
        vp.dxf.id = 1 + view["id"]
        vp.dxf.status = -1
    for a, b in zip((0, 1, 2, 3), (1, 2, 3, 0)):
        corners = [(31600, 11650), (46600, 11650), (46600, 19150), (31600, 19150)]
        cad.modelspace().add_line(corners[a], corners[b])
    return layout


@pytest.mark.parametrize("fault", ["scale", "position", "missing", "rectangle", "off"])
def test_autocad_checks_paper_origin_scale_and_locator(fault):
    paper = drawing()
    views = fixture()["plans"]
    assert sv.verify(paper, views, (-1000, 0))[1]["locator_edges"] == 4
    key = list(paper.query("VIEWPORT"))[-1]
    if fault == "missing":
        paper.delete_entity(key)
    elif fault == "position":
        key.dxf.center = (0, 0)
    elif fault == "scale":
        key.dxf.view_height += 1
    elif fault == "off":
        key.dxf.status = 0
    else:
        paper.doc.modelspace().query("LINE")[0].dxf.end = (0, 0)
    with pytest.raises(ValueError):
        sv.verify(paper, views, (-1000, 0))
