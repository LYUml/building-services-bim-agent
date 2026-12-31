"""Describe ceiling assemblies and verify their panel notes."""

from .terminal_catalogue import (
    BOX_M as BOX_M,
    DATA as DATA,
    OMNI24 as OMNI24,
    PANELS as PANELS,
    TMS as TMS,
    TMS24 as TMS24,
    assembly as assembly,
    check as check,
    models as models,
    plenum as plenum,
    rows as rows,
)


def drop_label(rows):
    """Actual scheduled depths at the supply. Return connection stays at base level."""
    depths = set()
    for t in rows:
        name = t.get("terminal", "TMRA")
        v = assembly(t["diameter_mm"], name=name) if name in PANELS else {}
        depths.add(round(1000 * BOX_M[2]) + v.get("extension_mm", 0))
    return "Supply drop " + " / ".join(str(v) for v in sorted(depths)) + " mm"


def panel_notes(names):
    names = set(names)
    if "OMNI24" in names:
        return [
            *(
                [
                    "TMS24    /    Side inlet 355.6 mm    /    Neck 304.8 mm    /    Ceiling drop 520 mm    /    Face drop 31.75 mm"
                ]
                if "TMS24" in names
                else []
            ),
            "OMNI24    /    Side inlet and neck 254 mm    /    Ceiling drop 520 mm    /    Face drop 6.35 mm",
        ]
    if "TMS24" not in names:
        return []
    v = assembly(355.6, name="TMS24")
    return [
        f"TMS24    /    Side inlet {v['inlet_mm']:g} mm    /    Vertical neck nominal {v['nominal_neck_mm']:g} mm    /    Module {v['module_mm']:g} mm",
        f"Ceiling 520 mm below soffit. Face projects {v['projection_mm']:g} mm. Check support, insulation and turn loss.",
    ]


def panel_note_y(index):
    # A1 paper millimetres. Leave space below the last provision at 111
    # and above the legend divider at 84, including font descenders.
    if index not in (0, 1):
        raise ValueError("Additional assembly notes need a new sheet layout")
    return 102 - 10 * index


def verify_panel_notes(path, sheet, keys, items):
    notes = panel_notes(items["S" + k[1:]]["selection"] for k in keys)
    if not notes:
        return
    import ezdxf

    x0, y0 = sheet["window"][:2]
    scale = sheet["scale"]
    entities = list(ezdxf.readfile(path).modelspace().query("TEXT"))
    for i, s in enumerate(notes):
        vals = [
            e.dxf.text
            for e in entities
            if abs((e.dxf.insert.x - x0) / scale - 472) < 0.05
            and abs((e.dxf.insert.y - y0) / scale - panel_note_y(i)) < 0.05
        ]
        if vals != [s]:
            raise ValueError("Service sheet inlet and neck")
