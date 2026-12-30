"""Exercise sheet continuation without requiring either native solver."""

from math import ceil

import pytest
from bsa.glazing_review.envelope import COMPONENTS
from bsa.glazing_review.tables import tables
from bsa.glazing_sheets import compose, layout
from bsa.sheet_templates import Register


def _sheet_data(depth, panes):
    groups = []
    layers = []
    for mark, role in COMPONENTS:
        groups.append(
            dict(
                mark=mark,
                role=role,
                area_m2=20.0,
                thickness_m=0.01 * depth,
                layers=depth,
                resistance_m2k_w=0.2 * depth,
                conductance_w_m2k=5 / depth,
                heat_capacity_j_m2k=500 * depth,
            )
        )
        for i in range(1, depth + 1):
            layers.append(
                dict(
                    mark=mark,
                    outside_in=i,
                    name="=A1" if i == 1 else "a" * 165,
                    roughness="MediumSmooth",
                    thickness_m=0.01,
                    thermal_absorptance=0.9,
                    solar_absorptance=0.55,
                    visible_absorptance=0.5,
                    resistance_m2k_w=0.2,
                    conductivity_w_mk=0.05,
                    density_kg_m3=50,
                    specific_heat_j_kgk=1000,
                )
            )
    fields = {
        a + "_" + b: value
        for a in ("declared", "equivalent")
        for b, value in dict(
            u_factor_w_m2k=2.0, solar_heat_gain_coefficient=0.4, visible_transmittance=0.65
        ).items()
    }
    windows = [
        dict(mark=f"W{i:02d}", opening_type="FixedWindow", azimuth_deg=20, area_m2=1.0, **fields)
        for i in range(1, panes + 1)
    ]
    return dict(assemblies=groups, layers=layers, windows=windows)


@pytest.mark.parametrize("depth,panes", [(1, 1), (10, 2), (1, 19), (5, 8), (10, 16)])
def test_independent_pagination_and_elevation_links(depth, panes):
    pytest.importorskip("reportlab")
    data = _sheet_data(depth, panes)
    wall = dict(view="E01", panes=data["windows"])
    room = dict(plan="P01", uid="room", walls=[wall])
    analysis = dict(study_sha256="a" * 64, room="room", paths=[{}], monthly=[{}], envelope=data)
    book = layout(dict(rooms=[room]), Register("TEST"), "c" * 64, None, analysis)
    thermal = [v for v in book.views if v.key.startswith("T")]
    assert len(thermal) == max(ceil(depth * 3 / 8), ceil(panes / 4))
    for i, key in enumerate(("layers", "windows")):
        assert [r for view in thermal for r in view.rows[i]] == data[key]
    for view in thermal:
        spec, _, links = compose(book, view)
        assert all(link.page == book.index[view.key] and link.page != link.target for link in links)
        keys = [book.views[link.target].key for link in links]
        assert keys[:2] == ["P01", "A01"]
        assert [k for k in keys if k.startswith("E")] == [
            book.sheet_for_mark[p["mark"]] for p in view.rows[1]
        ]
        assert all(k in keys for k in (view.previous, view.following) if k)
        text = [e["text"] for e in spec["entities"] if e["kind"] == "text"]
        assert not any("a" * 100 in s for s in text)
        if any(r["outside_in"] > 1 for r in view.rows[0]):
            assert "SEE LAYER CSV" in text
        if not view.rows[0] or not view.rows[1]:
            assert any("LAST ENTRY ON" in t for t in text)
        assert all(7 <= x < u <= 413 and 7 <= y < v <= 290 for x, y, u, v in [l.area for l in links])
    assert book.sheet_for_mark[data["windows"][-1]["mark"]] == (
        "E01" if panes <= 4 else f"E01-{ceil(panes / 4)}"
    )


def test_thermal_csv_escapes_untrusted_name(monkeypatch):
    from types import SimpleNamespace

    from bsa.glazing_review import tables as csv_schedules

    monkeypatch.setattr(csv_schedules, "_measurements", lambda *args: ())
    data = _sheet_data(1, 1)
    study = dict(sensors=[dict(x=1)], paths=[dict(y=1)], monthly=[dict(z=1)], envelope=data)
    book = SimpleNamespace(analysis=study, number=lambda k: "G-" + k, sheet_for_mark={"W01": "E01"})
    outputs = dict(tables({}, book))
    assert b"'=A1" in outputs["thermal-layers.csv"]
    assert b"G-E01" in outputs["thermal-windows.csv"]
