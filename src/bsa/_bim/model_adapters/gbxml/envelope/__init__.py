"""Opt into a measured one-room envelope with explicit thermal properties."""

from functools import partial

from ....opaque_assembly import properties
from ....readback.glazing import EPSILON
from ....readback.room_projection import compare_spaces
from ....room_envelope import SCHEMA, validate
from ...base import TargetOptions
from ..profile import ENVELOPE, measure
from .write import write


def compare(source, reopened, *, settings):
    if reopened.evidence.get("exchange_profile") != ENVELOPE:
        raise ValueError("Expected the gbXML envelope exchange profile")
    changes = compare_spaces(
        source, reopened, measure=measure, length_limit=EPSILON, area_limit=1e-6, net_glazing=True
    )
    native = reopened.native[source.spaces[0].uid]
    observed = native["envelope"]
    if (
        any(observed[k] != settings[k] for k in settings if k != "ground_elevation_m")
        or abs(observed["ground_elevation_m"] - settings["ground_elevation_m"]) > EPSILON
    ):
        raise ValueError("Changed gbXML envelope properties")
    opaque = {}
    for role, assembly in observed["opaque_constructions"].items():
        resistance, capacity = properties(assembly["layers"])
        opaque[role] = dict(
            layer_count=len(assembly["layers"]),
            layer_resistance_m2k_w=resistance,
            areal_heat_capacity_j_m2k=capacity,
        )
    changes["envelope"] = dict(
        schema=SCHEMA,
        surfaces=native["envelope_surfaces"],
        opaque=opaque,
        windows=len(observed["windows"]),
        properties_verified=True,
    )
    return changes


def prepare(model, settings):
    validate(model, settings)
    return partial(write, settings=settings), partial(compare, settings=settings)


OPTIONS = TargetOptions(SCHEMA, prepare, net_glazing=True, extension=".xml")
