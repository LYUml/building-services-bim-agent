"""Ceiling assemblies. A dry clearance is not a fabrication allowance."""

import json
import math
from pathlib import Path

from .product_data import DATA

TMS = json.loads(Path(__file__).with_name("tms20.json").read_bytes())
TMS24 = json.loads(Path(__file__).with_name("tms24.json").read_bytes())
OMNI24 = json.loads(Path(__file__).with_name("omni24.json").read_bytes())
PANELS = {"TMS20": TMS, "TMS24": TMS24, "OMNI24": OMNI24}
BOX_M = (0.52, 0.52, 0.44)


def models(b):
    for title, ref in PANELS.items():
        if title.lower() in b and b[title.lower()] != ref:
            raise ValueError(title + " reference differs from the pinned data")
    # Historical briefs specify TMRA only. The IFC survey workflow also
    # considers lay-in assemblies unless the designer restricts the list.
    default = ["TMRA", "TMS20"] if "ifc" in b else ["TMRA"]
    if "scope" in b.get("ifc", {}):
        default = ["TMRA", *PANELS]
    selected = b["split"].get("terminal_models", default)
    if (
        not isinstance(selected, list)
        or not selected
        or any(name not in ("TMRA", *PANELS) for name in selected)
        or len(set(selected)) != len(selected)
    ):
        raise ValueError("Expected a nonempty list of distinct terminal models")
    return selected


def assembly(mm, box=BOX_M, *, name="TMS20"):
    """BSA side-entry plenum proposal. The bottom outlet has its own nominal bore."""
    return plenum(PANELS[name]["inches"], mm, box, name)


def plenum(inches, mm, box, name):
    dim = {k: round(v * 25.4, 6) for k, v in inches.items()}
    # The OMNI detail measures D from the tee and E across the plaque.
    # The TMS detail measures D overall and E below the tee.
    above = dim["D"] if "projection" in dim else round(dim["D"] - dim["E"], 6)
    # The native face hosting the side duct connector is 20 mm wider than
    # the round port. Check its lower edge too, not just the duct invert.
    # For a 24-inch panel the ceiling and neck sit 80 mm lower while
    # the side inlet remains on the air-unit centreline.
    extension = 80 if dim["A"] == 609.6 else 0
    inlet = 355.6 if name == "TMS24" else dim["B"]
    gap = round(box[2] * 500 + extension - mm / 2 - above, 6)
    if (
        mm != inlet
        or gap <= 10
        or min(box[:2]) < 0.52
        or box[2] * 500 < mm / 2 + 22
        or (extension and tuple(box) != BOX_M)
    ):
        raise ValueError(name + " assembly or nominal neck incompatible")
    return dict(
        **(
            dict(extension_mm=extension, inlet_mm=mm, nominal_neck_mm=dim["B"])
            if extension
            else {}
        ),
        module_mm=dim["A"],
        face_mm=dim["A"] - dim["face_reduction"],
        neck_mm=dim["B"] - dim["neck_reduction"],
        neck_length_mm=dim["C"],
        above_mm=above,
        projection_mm=dim.get("projection", dim["E"]),
        duct_gap_mm=gap,
        plate_gap_mm=round(gap - 10, 6),
        plenum_approved=False,
    )


def check(b, name, device, room):
    if name not in models(b):
        raise ValueError("Terminal model outside the project scope")
    if name in PANELS:
        face = assembly(device[8], name=name)
        free = (
            room["h"]
            - BOX_M[2]
            - (face.get("extension_mm", 0) + face["projection_mm"]) / 1000
        )
        if free < b["limits"]["free_m"] - 1e-6:
            raise ValueError("Clear height below " + name + " face")
        if "nominal_neck_mm" in face:
            speed = (
                device[5] * 0.001 / (math.pi * (face["nominal_neck_mm"] * 0.0005) ** 2)
            )
            if speed > b["limits"]["maximum_speed"]:
                raise ValueError(name + " diffuser neck velocity")


def rows(name, mm):
    if name in PANELS:
        assembly(mm, name=name)
        return PANELS[name]["rows"]
    if name != "TMRA":
        raise ValueError("Unknown diffuser")
    return DATA["tmra"][str(mm)]
