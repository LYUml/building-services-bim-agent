"""The public, host-neutral model exchange format. No runtime or commands."""

import json
from dataclasses import fields
from pathlib import Path

from .model import (
    ArchitecturalPart,
    CoordinationBox,
    Element,
    Glazing,
    Model,
    Port,
    Space,
    optional_point,
    point,
)

SCHEMA = "bsa.model-readback/1"
UNITS = {"length": "m", "flow": "L/s"}


def _distinct(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("Duplicate JSON field: " + key)
        data[key] = value
    return data


def _reject(value):
    raise ValueError(f"Nonfinite JSON number: {value}")


def parse_json(text):
    return json.loads(text, object_pairs_hook=_distinct, parse_constant=_reject)


def load_json(path):
    return parse_json(Path(path).read_text(encoding="utf-8-sig"))


def dump_json(path, data):
    with Path(path).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
        stream.write("\n")


def _row(obj):
    return {f.name: getattr(obj, f.name) for f in fields(obj)}


def to_document(model: Model) -> dict:
    elements = []
    for e in sorted(model.elements, key=lambda e: e.uid):
        ports = [dict(_row(p), peers=sorted(p.peers)) for p in sorted(e.ports, key=lambda p: p.id)]
        entry = dict(_row(e), ports=ports)
        if e.box:
            entry["box"] = e.box.record()
        else:
            del entry["box"]
        if e.outer_diameter_m is None:
            del entry["outer_diameter_m"]
        elements.append(entry)
    return dict(
        schema=SCHEMA,
        units=UNITS.copy(),
        frame=model.frame,
        elements=elements,
        **(
            {"architecture": [_row(p) for p in sorted(model.architecture, key=lambda p: p.uid)]}
            if model.architecture
            else {}
        ),
        **(
            {"glazing": [_row(g) for g in sorted(model.glazing, key=lambda g: g.uid)]}
            if model.glazing
            else {}
        ),
        spaces=[_row(r) for r in sorted(model.spaces, key=lambda r: r.uid)],
    )


def _array(values):
    if not isinstance(values, (tuple, list)):
        raise ValueError("Expected an array in the readback")
    return values


def _port(data):
    if not isinstance(data, dict):
        raise ValueError("Port record required")
    return Port(
        **dict(
            data,
            origin_m=optional_point(data.get("origin_m")),
            normal=optional_point(data.get("normal")),
            width_axis=optional_point(data.get("width_axis")),
            size_m=tuple(_array(data.get("size_m", ()))),
            peers=tuple(tuple(_array(ref)) for ref in _array(data.get("peers", ()))),
        )
    )


def _element(data):
    if not isinstance(data, dict):
        raise ValueError("Element record required")
    return Element(
        **dict(
            data,
            box=CoordinationBox.read(data.get("box")),
            ports=tuple(_port(p) for p in _array(data["ports"])),
            origin_m=optional_point(data.get("origin_m")),
            axis_m=tuple(point(x) for x in _array(data.get("axis_m", ()))),
        )
    )


def _space(data, cls=Space):
    if not isinstance(data, dict):
        raise ValueError("Space record required")
    return cls(
        **dict(data, loops_m=tuple(tuple(point(x) for x in _array(loop)) for loop in _array(data["loops_m"])))
    )


def from_document(data) -> Model:
    if not isinstance(data, dict) or set(data) - {"architecture", "glazing"} != {
        "schema",
        "units",
        "frame",
        "elements",
        "spaces",
    }:
        raise ValueError(
            "Expected model schema, units, frame, elements, spaces and optional architecture or glazing"
        )
    if data["schema"] != SCHEMA or data["units"] != UNITS:
        raise ValueError(f"Expected {SCHEMA} with metres and L/s")
    try:
        return Model(
            frame=data["frame"],
            elements=tuple(_element(e) for e in _array(data["elements"])),
            spaces=tuple(_space(s) for s in _array(data["spaces"])),
            glazing=tuple(
                Glazing(**dict(g, sill_center_m=point(g["sill_center_m"])))
                for g in _array(data.get("glazing", ()))
            ),
            architecture=tuple(_space(p, ArchitecturalPart) for p in _array(data.get("architecture", ()))),
        )
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError(f"Invalid model record: {exc}") from exc


def read(path) -> Model:
    return from_document(load_json(path))


def write(model: Model, path) -> None:
    dump_json(path, to_document(model))
