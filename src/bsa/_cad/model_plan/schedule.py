"""Use the same observed and scheduled quantities as the network review."""

from ..readback.topology import Index

AIR = {"supply_air", "return_air", "exhaust_air"}


def _quantity(item):
    if item.flow_l_s is not None:
        return item.flow_l_s
    ports = [p for p in item.ports if p.service in AIR]
    return ports[0].flow_l_s if len(ports) == 1 else None


def table(model, review):
    duties = {}
    if review:
        for branch in review["branches"]:
            for finding in branch["findings"]:
                if finding["check"] == "terminal_duty":
                    duties[finding["components"][0]] = finding
    index = Index(model)
    terminals = []
    devices = []
    for e in sorted(model.elements, key=lambda e: (e.mark or "", e.uid)):
        if e.role == "terminal":
            ref = f"T{len(terminals) + 1:02d}"
            result = duties.get(e.mark)
            if index.one(e.mark) is None:
                result = None
            terminals.append(
                dict(
                    ref=ref,
                    uid=e.uid,
                    mark=e.mark,
                    origin_m=e.origin_m,
                    flow_l_s=_quantity(e),
                    **({"box": e.box.record()} if e.box else {}),
                    target_l_s=result["evidence"]["design_l_s"] if result else None,
                    status=result["status"] if result else "unscoped",
                )
            )
        elif e.role == "equipment" and any(p.service in AIR for p in e.ports):
            devices.append(
                dict(
                    ref=f"E{len(devices) + 1:02d}",
                    uid=e.uid,
                    mark=e.mark,
                    origin_m=e.origin_m,
                    **({"box": e.box.record()} if e.box else {}),
                )
            )
    return dict(terminals=terminals, equipment=devices)
