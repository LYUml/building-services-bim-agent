"""Export fault injection against the issue gate and the independent measurements."""

import math
from pathlib import Path

import ezdxf
import pytest

from bsa.roomair import duct_outlines


@pytest.fixture(params=("issue", "independent"))
def check(request, monkeypatch):
    if request.param == "issue":
        return duct_outlines.verify
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    from check_details import check_air

    return check_air


def example(angle):
    doc = ezdxf.new()
    ms = doc.modelspace()
    items = {}
    u, v = math.cos(angle), math.sin(angle)

    def xy(x, y):
        return (12004 + u * x - v * y, -7805 + v * x + u * y)

    def xyz(x):
        a, b = xy(x, 0)
        return [a / 1000, b / 1000, 2.37]

    entries = {}
    for sign, tag, layer in ((1, "S138", "H-SUPPLY"), (-1, "R138", "H-RETURN")):
        doc.layers.add(layer)
        items[tag] = dict(xyz=xyz(1120 * sign))
        items["B" + tag] = dict(
            mm=355.6,
            m=0.41,
            ports=[dict(xyz=xyz(sign * x), mm=355.6) for x in (860, 450)],
        )
        for key, a, b, w in ((tag, 860, 1380, 260), ("B" + tag, 450, 860, 177.8)):
            entries[key] = ms.add_lwpolyline(
                [xy(sign * x, y) for x, y in [(a, w), (b, w), (b, -w), (a, -w)]],
                close=True,
                dxfattribs={"layer": layer},
            )
    return ms, items, entries


@pytest.mark.parametrize("angle", [0, math.pi / 2, 0.93, 2.12])
def test_arbitrary_winding_origin_and_port_order(check, angle):
    ms, items, entries = example(angle)
    for t in range(4):
        for key in ("BS138", "BR138"):
            e = entries[key]
            p = e.get_points("xy")
            e.set_points(p[1:] + p[:1], format="xy")
            if t % 2:
                e.set_points(e.get_points("xy")[::-1], format="xy")
                items[key]["ports"].reverse()
        sizes = check(ms, ["Z138"], items, "M-042")
        if sizes is not None:
            assert sizes == {"BS138": 355.6, "BR138": 355.6}


@pytest.mark.parametrize(
    "fault",
    [
        "stale_width",
        "width_tolerance",
        "wrong_end",
        "translated",
        "length",
        "missing",
        "duplicate",
        "crossed",
        "hidden",
        "off",
        "frozen",
        "unplotted",
        "open",
        "arc",
        "stroke",
        "layer",
        "z",
        "tilt",
        "collapsed",
        "port_width",
        "wrong_length",
        "unknown_length",
        "missing_port",
        "wrong_grille",
        "two_terminals",
    ],
)
def test_cannot_hide_bad_geometry_behind_a_correct_label(check, fault):
    ms, items, entries = example(0)
    branch = items["BR138"]
    e = entries["BR138"]
    pts = e.get_points("xy")
    layer = ms.doc.layers.get("H-RETURN")
    if fault in ("stale_width", "width_tolerance"):
        d = 127 if fault == "stale_width" else 177.66
        e.set_points(
            [(x, -7805 + (d if y > -7805 else -d)) for x, y in pts], format="xy"
        )
    elif fault == "wrong_end":
        x, y = pts[0]
        e[0] = (x + 2, y)
    elif fault == "translated":
        e.translate(0.3, 0, 0)
    elif fault == "length":
        e.set_points(
            [(x + (0.14 if i in (0, 3) else -0.14), y) for i, (x, y) in enumerate(pts)],
            format="xy",
        )
    elif fault == "missing":
        ms.delete_entity(e)
    elif fault == "duplicate":
        ms.add_entity(e.copy())
    elif fault == "crossed":
        e.set_points([pts[i] for i in (0, 2, 1, 3)], format="xy")
    elif fault == "hidden":
        e.dxf.invisible = 1
    elif fault == "off":
        layer.off()
    elif fault == "frozen":
        layer.freeze()
    elif fault == "unplotted":
        layer.dxf.plot = 0
    elif fault == "open":
        e.closed = False
    elif fault == "arc":
        e[1] = (*pts[1], 0, 0, 0.3)
    elif fault == "stroke":
        e.dxf.const_width = 50
    elif fault == "layer":
        e.dxf.layer = "H-SUPPLY"
        entries["BS138"].dxf.layer = "H-RETURN"
    elif fault == "z":
        e.dxf.elevation = 3
    elif fault == "tilt":
        branch["ports"][0]["xyz"][2] += 0.1
    elif fault == "collapsed":
        branch["ports"][1] = branch["ports"][0]
    elif fault == "port_width":
        branch["ports"][0]["mm"] = 354
    elif fault == "wrong_length":
        branch["m"] += 0.05
    elif fault == "unknown_length":
        branch["m"] = float("nan")
    elif fault == "missing_port":
        branch["ports"].pop()
    elif fault == "wrong_grille":
        entries["R138"].translate(3, 0, 0)
    elif fault == "two_terminals":
        e.set_points(entries["R138"].get_points("xy"), format="xy")
    else:
        raise AssertionError(fault)
    with pytest.raises(ValueError, match="M-042"):
        check(ms, ["Z138"], items, "M-042")
