"""Describe completeness of observable fields without issuing an engineering verdict."""

from collections import Counter
from math import dist, fsum

from .topology import Index


def inventory(model):
    index = Index(model)
    roles = Counter(e.role for e in model.elements)
    missing = []
    for e in sorted(model.elements, key=lambda e: e.uid):
        fields = []
        if not e.mark:
            fields.append("mark")
        if not e.ports:
            fields.append("ports")
        if e.role in ("duct", "flex_duct", "pipe"):
            if not e.axis_m:
                fields.append("axis_m")
            if e.length_m is None:
                fields.append("length_m")
        if e.role == "terminal" and e.flow_l_s is None and not any(p.flow_l_s is not None for p in e.ports):
            fields.append("flow_l_s")
        if fields:
            missing.append(dict(uid=e.uid, fields=fields))
    port_gaps = []
    for key, port in sorted(index.ports.items()):
        fields = [
            label
            for label in ("origin_m", "normal", "service", "shape", "direction", "flow_l_s")
            if getattr(port, label) is None
        ]
        if port.shape in ("rectangular", "oval") and not port.width_axis:
            fields.append("width_axis")
        if not port.size_m:
            fields.append("size_m")
        if fields:
            port_gaps.append(dict(port=key, fields=fields))
    pairs = []
    for left, right in index.pairs():
        a, b = index.ports[left], index.ports[right]
        gap = dist(a.origin_m, b.origin_m) if a.origin_m and b.origin_m else None
        pairs.append(dict(a=left, b=right, gap_m=gap))
    return dict(
        elements=len(model.elements),
        spaces=len(model.spaces),
        **(
            {"glazing": len(model.glazing), "net_glass_m2": fsum(g.area_m2 for g in model.glazing)}
            if model.glazing
            else {}
        ),
        roles=dict(sorted(roles.items())),
        **(
            {"architecture": dict(sorted(Counter(p.kind for p in model.architecture).items()))}
            if model.architecture
            else {}
        ),
        ports=len(index.ports),
        reciprocal_pairs=len(pairs),
        joints=pairs,
        missing_element_fields=missing,
        missing_port_fields=port_gaps,
        duplicate_marks=sorted(mark for mark, items in index.marks.items() if len(items) > 1),
        open_ports=sorted(k for k, p in index.ports.items() if p.connected is False and not p.peers),
        invalid_references=[dict(port=k, reason=v) for k, v in sorted(index.invalid.items())],
        unresolved_references=[dict(port=k, reason=v) for k, v in sorted(index.unresolved.items())],
        scope="Saved model observations only. Missing fields and open ports require review in the selected scope.",
        design_accepted=False,
    )
