"""Shared proposed sleeve and maintenance envelopes in metres."""

from .geometry import rectangle

HALF = 0.215
BACK = -0.12
FRONT = 0.70


def sleeve(slot):
    return rectangle(slot["anchor"], slot["along"], BACK, FRONT, HALF)


def sweep_face(slot):
    return rectangle(slot["anchor"], slot["along"], -0.20, FRONT + 0.15, HALF)


def reservation(slot, size, cfg):
    w, d, _ = size
    return rectangle(
        slot["anchor"],
        slot["along"],
        cfg["back_from_inner_face_m"] - 0.20,
        slot["setback_m"] + d + cfg["discharge_m"],
        w / 2 + cfg["access_side_m"],
    )
