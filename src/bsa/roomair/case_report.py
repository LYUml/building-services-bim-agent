"""Common case ordering and captions for the room control reports."""

from .control_checks import MODES

LABELS = {
    "base": "Primary",
    "near_rating": "Rating",
    "ground": "Slab",
    "partition": "Wall",
}
RATING_CASES = tuple((mode, LABELS[mode]) for mode in MODES)
