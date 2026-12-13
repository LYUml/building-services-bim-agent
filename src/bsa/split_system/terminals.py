"""Ceiling assemblies. A dry clearance is not a fabrication allowance."""

import json
from pathlib import Path

TMS = json.loads(Path(__file__).with_name("tms20.json").read_bytes())
BOX_M = (0.52, 0.52, 0.44)


def models(b):
    if "tms20" in b and b["tms20"] != TMS:
        raise ValueError("TMS20 reference differs from the pinned data")
    # Historical briefs specify TMRA only. The IFC survey workflow also
    # considers lay-in assemblies unless the designer restricts the list.
    default = ["TMRA", "TMS20"] if "ifc" in b else ["TMRA"]
    selected = b["split"].get("terminal_models", default)
    if (
        not isinstance(selected, list)
        or not selected
        or any(name not in ("TMRA", "TMS20") for name in selected)
        or len(set(selected)) != len(selected)
    ):
        raise ValueError("Expected a nonempty list of distinct terminal models")
    return selected


def assembly(mm, box=BOX_M):
    dim = {k: round(v * 25.4, 6) for k, v in TMS["inches"].items()}
    above = dim["D"] - dim["E"]
    # The native face hosting the side duct connector is 20 mm wider than
    # the round port. Check its lower edge too, not just the duct invert.
    gap = box[2] * 500 - mm / 2 - above
    if mm != dim["B"] or dim["A"] > 1000 * min(box[:2]) or gap <= 10:
        raise ValueError("TMS20 assembly or nominal neck incompatible")
    return dict(
        module_mm=dim["A"],
        face_mm=dim["A"] - dim["face_reduction"],
        neck_mm=dim["B"] - dim["neck_reduction"],
        neck_length_mm=dim["C"],
        above_mm=above,
        projection_mm=dim["E"],
        duct_gap_mm=gap,
        plate_gap_mm=gap - 10,
        plenum_approved=False,
    )


def check(b, name, device, room):
    if name not in models(b):
        raise ValueError("Terminal model outside the project scope")
    if name == "TMS20":
        face = assembly(device[8])
        free = room["h"] - BOX_M[2] - face["projection_mm"] / 1000
        if free < b["limits"]["free_m"] - 1e-6:
            raise ValueError("Clear height below TMS20 face")


def rows(name, mm):
    if name == "TMS20":
        assembly(mm)
        return TMS["rows"]
    if name != "TMRA":
        raise ValueError("Unknown diffuser")
    from .performance import DATA

    return DATA["tmra"][str(mm)]
