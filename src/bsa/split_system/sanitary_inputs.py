"""Validate declared sanitary transfer limits and source labels without opening a model."""

from bsa.roomair import room_use
from .room_labels import normal

NUMBERS = {
    "per_fixture_lps",
    "per_compartment_lps",
    "transfer_pa",
    "transfer_ms",
    "free_fraction",
    "opening_m",
    "edge_margin_m",
    "minimum_direct_lps",
    "minimum_throw_m",
}
CHOICES = {"labels", "makeup_uses", "through_labels", "protected_guids"}


def validate(b):
    p = b["split"].get("sanitary_exhaust")
    if (
        not isinstance(p, dict)
        or set(p) != NUMBERS | CHOICES | {"basis", "source", "centre_heights_m"}
        or p["basis"] not in ("assumption", "brief")
        or not b["split"].get("balanced_ventilation")
        or not b.get("ifc", {}).get("scope")
    ):
        raise ValueError(
            "Separate sanitary air requires a named floor, source and balanced room ventilation"
        )
    room_use.reference(p["source"])
    for k in NUMBERS:
        room_use.number(p[k], k, True)
    for k in CHOICES:
        v = p[k]
        if (
            not isinstance(v, list)
            or k in ("labels", "makeup_uses")
            and not v
            or any(not isinstance(x, str) or not x.strip() for x in v)
            or len(v) != len({normal(x) if k != "protected_guids" else x for x in v})
        ):
            raise ValueError("Check sanitary " + k)
    if set(p["makeup_uses"]) - set(b["kinds"]) or {
        normal(x) for x in p["labels"]
    }.intersection(normal(x) for x in p["through_labels"]):
        raise ValueError("Conflicting sanitary or donor uses")
    heights = p["centre_heights_m"]
    if (
        not isinstance(heights, list)
        or not heights
        or p["free_fraction"] > 1
        or any(
            room_use.number(x, "transfer height", True)
            <= p["opening_m"] / 2 + p["edge_margin_m"]
            for x in heights
        )
    ):
        raise ValueError("Check transfer opening height or free area")
    return p
