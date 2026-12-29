"""Read saved SKP references and measurements in two passes, independent of group order."""

import ctypes as c
from collections import defaultdict

from ...readback import ArchitecturalPart, CoordinationBox, Element, Model, to_document
from ...readback.footprints import polygon, require_separate
from . import entities as ent
from . import glazing, mesh, ports, rooms, runs, scene
from .coordinates import Pose
from .native import INCH


def _children(api, group, pose, data, identities):
    body = ent.items(api, group)
    if (
        api.scalar("EntitiesGetNumInstances", body)
        or api.scalar("EntitiesGetNumFaces", body)
        or next(mesh.edges(api, body), None)
    ):
        raise ValueError("Unexpected SketchUp component geometry outside engineering groups")
    groups = defaultdict(list)
    members = []
    for obj in api.collect(body, "Entities", "Groups"):
        attrs = ent.record(api, obj)
        if not attrs or attrs["kind"] not in ("axis", "port", "envelope"):
            raise ValueError("Unknown SketchUp engineering sub-group")
        pid = ent.persistent(api, obj)
        if attrs["kind"] == "port":
            if pid in identities:
                raise ValueError("Duplicate SketchUp port identity")
            identities[pid] = (data["uid"], attrs["id"])
        members.append(pid)
        groups[attrs["kind"]].append((obj, pose.child(api, obj), attrs))
    if sorted(members) != data["members"] or len(groups["axis"]) > 1 or len(groups["envelope"]) > 1:
        raise ValueError("SketchUp element membership changed")
    return groups


def _element(api, pose, data, groups, identities, info):
    axis = groups["axis"][0][:2] if groups["axis"] else None
    body = groups["envelope"][0][:2] if groups["envelope"] else None
    result = Element(
        uid=data["uid"],
        role=data["role"],
        mark=data["mark"],
        box=CoordinationBox.read(data.get("box"), rotate=pose.vector),
        fitting=data["fitting"],
        length_m=data["length_m"],
        flow_l_s=data["flow_l_s"],
        axis_m=runs.axis(api, *axis) if axis else (),
        origin_m=pose.origin if ent.flag(data, "has_origin") else None,
        ports=tuple(ports.read(api, g, p, attrs, identities) for g, p, attrs in groups["port"]),
    )
    info.update(
        axis=ent.persistent(api, axis[0]) if axis else None,
        ports={attrs["id"]: ent.persistent(api, g) for g, _, attrs in groups["port"]},
        envelope=runs.inspect(api, body, result),
    )
    return result


def _room(api, obj, pose, data):
    room, metrics = rooms.read(
        api,
        obj,
        pose,
        uid=data["uid"],
        number=data["number"],
        name=data["name"],
        order=data["order"],
        area_m2=data["area_m2"],
    )
    if bool(room.height_m) != ent.flag(data, "solid"):
        raise ValueError("SketchUp room height evidence changed")
    return room, metrics


def inspect(api, document, *, frame):
    root = api.ref("ModelGetEntities", document)
    profile = ent.record(api, document, model=True)
    if profile is not None:
        if profile.get("profile") != ent.PROFILE:
            raise ValueError("Unknown SketchUp engineering profile")
        if profile["frame"] != frame:
            raise ValueError("Selected frame differs from SketchUp model")
    identities = {}
    native = {}
    pending = []
    spaces = []
    windows = []
    parts = []
    ignored = 0
    for group in api.collect(root, "Entities", "Groups"):
        data = ent.record(api, group)
        pid = ent.persistent(api, group)
        name = api.text("GroupGetName", group)
        if data is None:
            tag = scene.tag_name(api, group)
            if tag not in ("A-ROOM", glazing.TAG):
                ignored += 1
                continue
            if profile is not None:
                raise ValueError("Do not mix " + tag + " with tagged SketchUp models")
            if tag == glazing.TAG:
                windows.append((group, name, None, pid))
                continue
            uid = f"skp-room-{pid}"
            space, metrics = rooms.read(
                api, group, Pose().child(api, group), uid=uid, name=name or None, number=None
            )
            native[uid] = dict(kind="space", pid=pid, **metrics)
            spaces.append(space)
            continue
        if profile is None:
            raise ValueError("SketchUp engineering groups require a model dictionary")
        uid = data["uid"]
        pose = Pose().child(api, group)
        info = dict(kind=data["kind"], pid=pid, group=name)
        if uid in native:
            raise ValueError("Duplicate SketchUp engineering object")
        native[uid] = info
        if data["kind"] == "element":
            children = _children(api, group, pose, data, identities)
            pending.append((pose, data, children, info))
        elif data["kind"] == "glazing":
            if not data.get("space_uid"):
                raise ValueError("Missing SketchUp glazing host")
            windows.append((group, uid, data["space_uid"], pid))
        elif data["kind"] in ("space", "architecture"):
            space, metrics = _room(api, group, pose, data)
            if data["kind"] == "architecture":
                parts.append(
                    ArchitecturalPart.from_profile(
                        space, kind=data["part_kind"], source_uid=data["source_uid"]
                    )
                )
            else:
                spaces.append(space)
            info.update(metrics)
        else:
            raise ValueError("Unexpected SketchUp engineering root")
    if profile is None:
        if not spaces:
            raise ValueError("Select a BSA SketchUp exchange file or group flat room geometry on tag A-ROOM")
        require_separate(spaces, [polygon(s)[0] for s in spaces])
    elif profile["roots"] != {uid: i["pid"] for uid, i in native.items()}:
        raise ValueError("SketchUp root group membership changed")
    elements = tuple(_element(api, p, d, g, identities, i) for p, d, g, i in pending)
    panes = []
    for group, uid, host, pid in windows:
        pane = glazing.read(api, group, spaces, uid=uid, space_uid=host)
        panes.append(pane)
        native[uid] = dict(kind="glazing", pid=pid, space_uid=pane.space_uid, measured_net_m2=pane.area_m2)
    model = Model(
        frame=frame, elements=elements, spaces=tuple(spaces), architecture=tuple(parts), glazing=tuple(panes)
    )
    return dict(
        model=to_document(model),
        native=native,
        evidence=dict(
            application="SketchUp C API",
            api_version=".".join(map(str, api.version)),
            length_scale_m=INCH,
            profile=ent.PROFILE if profile else "A-ROOM",
            **({"measured_glazing_faces": len(panes)} if panes else {}),
            ignored_root_groups=ignored,
            ignored_root_instances=api.scalar("EntitiesGetNumInstances", root),
            ignored_root_faces=api.scalar("EntitiesGetNumFaces", root),
            ignored_root_edges=api.scalar("EntitiesGetNumEdges", root, c.c_bool(True)),
            connectors=len(identities),
            swept_envelopes_checked=sum(bool(i.get("envelope")) for i in native.values()),
            native_room_volumes_checked=sum(
                i.get("kind") == "space" and i.get("native_volume_m3") is not None for i in native.values()
            ),
            **({"architectural_volumes_checked": len(parts)} if parts else {}),
        ),
    )
