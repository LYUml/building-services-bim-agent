"""The BSA envelope is a closed subset. Reject orphan links and competing values."""

import re

from ..profile import one, q, text, value
from .spec import FRACTIONS, GLASS, PHYSICAL, ROLES

_NUMERIC = {
    q(tag)
    for tag in (
        "Area",
        "Volume",
        "Coordinate",
        "Absorptance",
        *(t for t, _ in PHYSICAL.values()),
        *(t for t, _ in GLASS.values()),
    )
}
_TEXT = {q(tag) for tag in ("Name", "Description", "CADObjectId")}


def check(node, allowed=(), **attributes):
    children = {q(k) for k in allowed}
    if node.attrib != attributes or any(child.tag not in children for child in node):
        raise ValueError("Unexpected gbXML envelope content or references at " + node.tag)
    content = (node.text or "").strip()
    if node.tag in _NUMERIC:
        if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", content):
            raise ValueError("Expected decimal gbXML property or coordinate")
    elif node.tag not in _TEXT and content:
        raise ValueError("Unexpected text at " + node.tag)
    if any((child.tail or "").strip() for child in node):
        raise ValueError("Unexpected mixed gbXML content at " + node.tag)
    return node


def child(node, name):
    return one(node, name, required=True)


def label(node, name):
    check(child(node, name))
    return text(node, name, required=True)


def scalar(node, name, **attrs):
    return value(check(child(node, name), **attrs), 1.0)


class Links:
    """Resolve the profile's root references once. A repeated or unused definition is an error."""

    def __init__(self, root):
        self.entries = {}
        for item in root:
            if item.tag in (q("Campus"), q("Zone")):
                continue
            ref = item.get("id")
            if not ref or ref in self.entries:
                raise ValueError("Missing or repeated gbXML component ID")
            self.entries[ref] = item

    def take(self, kind, ref, allowed):
        node = self.entries.pop(ref, None)
        if node is None or node.tag != q(kind):
            raise ValueError(f"Missing gbXML {kind} {ref}")
        return check(node, allowed, id=ref)

    def assembly(self, role):
        node = self.take("Construction", "C-" + role, ("Description", "LayerId"))
        layers = []
        for index, link in enumerate(node.findall(q("LayerId")), 1):
            suffix = f"{role}-{index}"
            check(link, layerIdRef="L-" + suffix)
            layer = self.take("Layer", "L-" + suffix, ("MaterialId",))
            check(child(layer, "MaterialId"), materialIdRef="M-" + suffix)
            layers.append(self.material("M-" + suffix))
        return dict(source=label(node, "Description"), layers=layers)

    def material(self, ref):
        names = [key for key, _ in PHYSICAL.values()]
        mat = self.take("Material", ref, ("Name", "Description", "Roughness", "Absorptance", *names))
        rough = child(mat, "Roughness")
        check(rough, value=rough.get("value"))
        layer = dict(
            type="massive",
            name=label(mat, "Name"),
            source=label(mat, "Description"),
            roughness=rough.get("value"),
        )
        for key, (tag, unit) in PHYSICAL.items():
            layer[key] = scalar(mat, tag, unit=unit)
        parts = mat.findall(q("Absorptance"))
        if len(parts) != len(FRACTIONS) or {item.get("type") for item in parts} != set(FRACTIONS.values()):
            raise ValueError("Expected IR, solar and visible gbXML absorptances")
        for key, kind in FRACTIONS.items():
            part = next(p for p in parts if p.get("type") == kind)
            layer[key] = value(check(part, unit="Fraction", type=kind), 1.0)
        return layer

    def window(self, ref, opening):
        glass = self.take("WindowType", ref, ("Description", *(key for key, _ in GLASS.values())))
        return dict(
            source=label(glass, "Description"),
            opening_type=opening,
            **{key: scalar(glass, name, **attrs) for key, (name, attrs) in GLASS.items()},
        )

    def finish(self):
        opaque = {role: self.assembly(role) for role in ROLES}
        if self.entries:
            raise ValueError("Unreferenced gbXML components")
        return opaque
