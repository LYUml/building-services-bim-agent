"""Traverse survey tags by occurrence and keep native BSA engineering roots separate."""

from collections import Counter
from dataclasses import dataclass, field

from ...readback.footprints import polygon, require_separate
from . import entities, glazing, paths, rooms, scene

MAX_DEPTH = 64
MAX_OCCURRENCES = 100_000


@dataclass
class Scan:
    engineering: list = field(default_factory=list)
    marked: list = field(default_factory=list)
    ignored: Counter = field(default_factory=Counter)
    visited: int = 0

    def evidence(self):
        counts = dict(
            ignored_root_groups=self.ignored["Group"],
            ignored_root_instances=self.ignored["ComponentInstance"],
        )
        checked = [o for o in self.marked if o.evidence]
        if checked:
            counts.update(
                native_instance_paths_checked=len(checked),
                maximum_survey_depth=max(len(o.ids) for o in checked),
                survey_occurrences=len(self.marked),
            )
        return counts


def scan(api, root, *, tagged):
    """Only marked paths contribute geometry. Skip unrelated decorations, including non-rigid ones."""
    result = Scan()
    empty = set()

    def visit(body, parents, active):
        if len(parents) >= MAX_DEPTH or body.ptr in active:
            raise ValueError("Cyclic or excessively deep SketchUp assembly")
        if body.ptr in empty:
            return
        initial = len(result.marked)
        for kind, items in (("Group", "Groups"), ("ComponentInstance", "Instances")):
            for ref in api.collect(body, "Entities", items):
                result.visited += 1
                if result.visited > MAX_OCCURRENCES:
                    raise ValueError("Select a smaller SketchUp assembly")
                data = entities.record(api, ref, kind=kind)
                if data is not None:
                    if parents or kind != "Group" or not tagged:
                        raise ValueError(
                            "SketchUp engineering groups require a model dictionary and a root group"
                        )
                    result.engineering.append((ref, data))
                    continue
                obj = paths.Node(kind, ref)
                tag = scene.tag_name(api, ref, kind)
                chain = (*parents, obj)
                if tag in ("A-ROOM", glazing.TAG):
                    if tagged:
                        raise ValueError("Do not mix " + tag + " with tagged SketchUp models")
                    result.marked.append(paths.locate(api, chain, tag))
                    continue
                before = len(result.marked)
                visit(obj.body(api), chain, active | {body.ptr})
                if not parents and before == len(result.marked):
                    result.ignored[kind] += 1
        if initial == len(result.marked):
            empty.add(body.ptr)

    visit(root, (), set())
    return result


def _pane_uid(item, names):
    if not item.name.strip():
        raise ValueError("Give every A-GLAZ occurrence a window name")
    if names[item.name] > 1 and len(item.ids) > 1:
        return item.name + "_" + "_".join(map(str, item.ids[:-1]))
    return item.name


def measure(api, scan):
    spaces, glass, native = [], [], {}
    hosts = {}
    names = Counter(item.name for item in scan.marked if item.tag == glazing.TAG)
    for item in scan.marked:
        if item.tag != "A-ROOM":
            continue
        uid = "skp-room-" + ".".join(map(str, item.ids))
        room, metrics = rooms.read(
            api, item.node.ref, item.pose, uid=uid, name=item.name or None, number=None, kind=item.node.kind
        )
        native[uid] = dict(kind="space", pid=item.ids[-1], **metrics, **item.evidence)
        spaces.append(room)
        for depth in range(1, len(item.ids)):
            hosts.setdefault(item.ids[:depth], set()).add(uid)
    if not spaces:
        raise ValueError("Select a BSA SketchUp exchange file or group flat room geometry on tag A-ROOM")
    require_separate(spaces, [polygon(s)[0] for s in spaces])
    for item in scan.marked:
        if item.tag != glazing.TAG:
            continue
        uid = _pane_uid(item, names)
        if uid in native:
            raise ValueError("Duplicate SketchUp survey mark within one parent")
        pane = glazing.read(
            api, item.node.ref, spaces, uid=uid, space_uid=None, pose=item.pose, kind=item.node.kind
        )
        # A shared-wall pane is already rejected by geometry, even when the
        # assembly contains a single room. Check for an accidental reassignment
        # to a different copy of that assembly as well.
        for depth in range(len(item.ids) - 1, 0, -1):
            owners = hosts.get(item.ids[:depth])
            if owners:
                if pane.space_uid not in owners:
                    raise ValueError("SketchUp pane escaped its room assembly")
                break
        native[uid] = dict(
            kind="glazing",
            pid=item.ids[-1],
            space_uid=pane.space_uid,
            measured_net_m2=pane.area_m2,
            **item.evidence,
        )
        glass.append(pane)
    return spaces, glass, native
