"""Analytical IFC survey checks. No host or source model is needed here."""

from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace as Obj

import ezdxf
import pytest
import shapely as sh
import trimesh

from bsa.roomair import sheet
from bsa.split_system import ifc_section as cuts, ifc_survey as survey


def test_ifc2plan_pin():
    folder = Path(cuts.__file__).parent
    pin = json.loads((folder / "upstream.json").read_bytes())["ifc2plan"]
    assert pin["license"] == "MIT" and len(pin["revision"]) == 40
    assert pin["files"]["LICENSE"] == sha256((folder / "ifc2plan.LICENSE").read_bytes()).hexdigest()
    assert len(pin["files"]) == 3 and pin["changes"]


def test_split_system_license_bytes_match_pins():
    folder = Path(cuts.__file__).parent
    records = json.loads((folder / "upstream.json").read_bytes())
    expected = {k: v["files"]["LICENSE"] for k, v in records.items()}
    actual = {p.stem: sha256(p.read_bytes()).hexdigest() for p in folder.glob("*.LICENSE")}
    assert actual == expected


def test_nested_sections_and_missing_ring():
    shapes = [
        trimesh.creation.box(extents=[w, w, 4]) for w in (6, 10, 2)
    ]
    mesh = trimesh.util.concatenate(shapes)
    p = cuts.section(mesh, 0.5)
    assert p.area == pytest.approx(100 - 36 + 4)
    assert p.contains(sh.Point(0, 0)) and not p.contains(sh.Point(2, 2))
    with pytest.raises(ValueError, match="Empty section"):
        cuts.section(mesh, 3)
    with pytest.raises(ValueError, match="Duplicate"):
        cuts.assemble([sh.box(0, 0, 1, 1)] * 2)
    open_box = shapes[0].copy()
    open_box.update_faces(open_box.face_normals[:, 0] < 0.99)
    with pytest.raises(ValueError, match="open or invalid"):
        cuts.section(open_box, 0)


def test_opening_identity_and_north():
    v = Obj(RelatingOpeningElement="original")
    assert cuts.filled_opening(Obj(FillsVoids=[v])) == "original"
    assert cuts.filled_opening(Obj()) is None
    with pytest.raises(ValueError, match="Ambiguous"):
        cuts.filled_opening(Obj(FillsVoids=[v, v]))
    assert cuts.box_polygon([sh.box(1, 2, 3, 4)]).area == pytest.approx(4)
    angles = [Obj(TrueNorth=Obj(DirectionRatios=(1.0, 0.0)))]
    model = Obj(by_type=lambda *a, **kw: angles)
    assert survey.north_angle(model) == 90.0
    angles.append(Obj(TrueNorth=Obj(DirectionRatios=(0.0, 1.0))))
    with pytest.raises(ValueError, match="north"):
        survey.north_angle(model)


def test_unverified_scope_and_window_misattribution():
    brief = dict(ifc=dict(ifc_sha256="bad", rooms={"A": "OFFICE"}), kinds=["OFFICE"])
    data = dict(
        ifc_sha256="correct",
        rooms={"A": dict(exterior_windows=["W"])},
        elements=[dict(guid="A", id="a1"), dict(guid="W", id="o2"), dict(guid="V", id="o3")],
        pending=["Missing frame"],
    )
    with pytest.raises(ValueError, match="digest"):
        survey.prepare(data, brief)
    brief["ifc"]["ifc_sha256"] = "correct"
    with pytest.raises(ValueError, match="Unresolved"):
        survey.prepare(data, brief)
    room = dict(id="a1", windows=[dict(id="o2")])
    survey.verify_glazing(data, dict(zones=[room]))
    with pytest.raises(ValueError, match="boundaries"):
        survey.verify_glazing(data, dict(zones=[room, room]))
    room["windows"][0]["id"] = "o3"
    with pytest.raises(ValueError, match="boundaries"):
        survey.verify_glazing(data, dict(zones=[room]))


def test_ifc_plan_links_room_number_to_its_own_row(tmp_path):
    m = dict(
        ifc_sha256="a" * 64, source="Architect IFC", credit="Plan source", building="A",
        ifc_rooms={"a": {"number": "101"}, "b": {"number": "102"}},
    )
    level = {"rooms": [dict(id="a", key="Z001"), dict(id="b", key="Z002")]}
    layout = dict(window=[0, 0], scale=1)
    label, note = sheet.source_note(m)
    assert "Swiss" not in label and "IFC" in label
    drawing = ezdxf.new()
    space = drawing.modelspace()
    path = tmp_path / "mapping.dxf"
    for xy, text in [
        ((1, 1), "IFC SURVEY / BUILDING A"), ((1, 2), label), ((1, 3), note),
        ((524, 508), "Z001"), ((524, 494), "Z002"), ((549, 494), "102"),
    ]:
        space.add_text(text).set_placement(xy)
    cell = space.add_text("101").set_placement((549, 508))
    drawing.saveas(path)
    sheet.verify_ifc_text(path, layout, m, level, False)
    cell.dxf.text = "102"
    drawing.saveas(path)
    with pytest.raises(ValueError, match="mapping Z001"):
        sheet.verify_ifc_text(path, layout, m, level, False)
