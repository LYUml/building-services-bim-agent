"""Survey proposals near window heads without inferring permission to drill."""

import math
import shapely as sh
from shapely.affinity import rotate

# These are exclusion volumes only. A slab hull can overstate an overhang.
OBSTACLES = (
    "IfcBeam",
    "IfcSlab",
    "IfcRoof",
    "IfcCovering",
    "IfcMember",
    "IfcRailing",
    "IfcStairFlight",
    "IfcRampFlight",
    "IfcShadingDevice",
    "IfcBuildingElementProxy",
)
TITLE = "Window head review"


def context(model, settings, rotation, constant, hosts):
    """Conserve the projected envelope at every elevation, across all storeys."""
    from .ifc_section import geometry

    bodies, pending = [], []
    for kind in OBSTACLES:
        if not model.schema.startswith("IFC4") and kind == "IfcShadingDevice":
            continue
        for item in model.by_type(kind):
            try:
                mesh = geometry(settings, item)
                lo, hi = map(float, mesh.bounds[:, 2])
                hull = sh.convex_hull(sh.multipoints(mesh.vertices[:, :2]))
                if hull.area <= 0 or hi <= lo or not item.GlobalId:
                    raise ValueError("No solid exclusion volume")
            except (RuntimeError, ValueError) as err:
                pending.append(
                    dict(kind=kind, guid=item.GlobalId, step=item.id(), reason=str(err))
                )
                continue
            bodies.append(
                dict(
                    kind=kind,
                    id="x" + str(item.id()),
                    guid=item.GlobalId,
                    z=lo,
                    h=hi - lo,
                    wkt=rotate(hull, rotation, origin=(0, 0)).wkt,
                )
            )
    return dict(
        bodies=bodies,
        pending=pending,
        constant_walls=sorted(constant),
        window_hosts=hosts,
        basis="Projected convex hulls over full IFC body heights. Check excluded and missing elements, services and concealed structure on site.",
    )


def policy(cfg):
    if "window_head_study" not in cfg:
        return None
    p = cfg["window_head_study"]
    if (
        not isinstance(p, dict)
        or set(p) != {"basis", "source", "min_gap_m"}
        or p["basis"] not in ("project", "assumption")
        or not isinstance(p["source"], str)
        or not p["source"].strip()
        or not p["source"].isprintable()
        or type(p["min_gap_m"]) not in (int, float)
        or not 0 < p["min_gap_m"] <= 1
    ):
        raise ValueError(
            "Window head study needs a source, project or assumption basis and a positive minimum gap in metres up to 1 m"
        )
    if cfg.get("all_storeys") is not True or cfg.get("whole_window") is not True:
        raise ValueError(
            "Window head study needs whole-window noise checks across all storeys"
        )
    if (
        type(cfg.get("drain_grade")) not in (float, int)
        or not math.isfinite(cfg["drain_grade"])
        or cfg["drain_grade"] < 0.01
    ):
        raise ValueError("Check positive condensate gradient for window head study")
    return p


def verified(e, room, context):
    return (
        e["kind"] == "WINDOW"
        and e["floor"] == room["floor"]
        and e["category"] == "opening"
        and e.get("section") == "void"
        and e.get("geometry_guid")
        and e.get("guid")
        and e["guid"] != e["geometry_guid"]
        and e["h"] > 0
        and math.isfinite(e["z"] + e["h"])
        and context["window_hosts"].get(e["guid"]) in context["constant_walls"]
    )


def screen(room, scene, cfg):
    p = policy(cfg)
    if p is None:
        return scene["openings"]
    context = scene.get("facade_context")
    if not context or context["pending"]:
        raise ValueError(
            "Resolve missing IFC facade obstruction geometry before a window head study"
        )
    # Even a zero-length drain needs the indoor port offset and the sleeve skirt.
    limit = room["z"] + room["h"] - 0.35 - p["min_gap_m"]
    return sh.union_all(
        [
            e["p"]
            for e in scene["opening_rows"]
            if not verified(e, room, context) or e["z"] + e["h"] > limit + 1e-9
        ]
    )


def record(openings, room, context, p, wall, host_guids):
    evidence = []
    for e in sorted(openings, key=lambda r: r["id"]):
        if (
            not verified(e, room, context)
            or context["window_hosts"][e["guid"]] not in host_guids
        ):
            raise ValueError("Unverified window or host at sleeve " + e["id"])
        top = e["z"] + e["h"]
        separation = wall["band_m"][0] - top
        if separation < p["min_gap_m"] - 1e-9:
            raise ValueError("Window head clearance " + e["id"])
        evidence.append(
            dict(
                id=e["id"],
                guid=e["guid"],
                opening_guid=e["geometry_guid"],
                host_guid=context["window_hosts"][e["guid"]],
                head_m=top,
                gap_m=separation,
            )
        )
    if evidence:
        wall["window_heads"] = dict(
            **p,
            openings=evidence,
            minimum_m=min(e["gap_m"] for e in evidence),
            structural_approval=False,
            fire_approval=False,
            installation_verified=False,
        )
    return wall


def note(key, data):
    case = data.get("sleeve", {}).get("window_heads")
    if case:
        return f"{key} Window head gap {case['minimum_m'] * 1000:.1f} mm / Lintel review required"


def rows(rooms):
    for key, data in rooms.items():
        wall = data.get("sleeve", {})
        if info := wall.get("window_heads"):
            for e in info["openings"]:
                yield [
                    key,
                    e["id"],
                    f"{e['head_m']:+.4f}",
                    f"{wall['band_m'][0]:+.4f}",
                    f"{e['gap_m'] * 1000:.1f}",
                    f"{info['min_gap_m'] * 1000:.1f}",
                    info["basis"],
                    "HOLD",
                ]
