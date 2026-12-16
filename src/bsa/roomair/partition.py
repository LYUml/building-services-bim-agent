"""Adiabatic partition mass sensitivity. Never change the design load or pass gate."""

import math

from bsa.split_system import ifc_partition

from .operation import governing


def _check(cfg):
    def text(x):
        return isinstance(x, str) and x.strip() and x.isprintable()

    def number(x):
        return type(x) in (int, float) and math.isfinite(x) and x > 0

    if (
        not isinstance(cfg, dict)
        or set(cfg) != {"basis", "source", "properties"}
        or cfg["basis"] != "assumption"
        or not text(cfg["source"])
        or not isinstance(cfg["properties"], dict)
        or not cfg["properties"]
    ):
        raise ValueError("State partition assumptions, source and thermal properties")
    for name, p in cfg["properties"].items():
        if (
            not text(name)
            or not isinstance(p, dict)
            or set(p) != {"w_mk", "j_kgk", "source"}
            or not text(p["source"])
            or not number(p["w_mk"])
            or not number(p["j_kgk"])
            or p["j_kgk"] < 100
        ):
            raise ValueError("Check partition material properties and source")


def _combine(a, b):
    # Preserve static series resistance, mass and areal heat capacity of a thin skin.
    t, k, rho, c = a
    u, conductivity, d, s = b
    mass = t * rho + u * d
    return (
        t + u,
        (t + u) / (t / k + u / conductivity),
        mass / (t + u),
        (t * rho * c + u * d * s) / mass,
    )


def _material(wall, props):
    result = []
    for item in wall.get("layers", []):
        p = props.get(item["name"])
        if not p:
            return None
        values = (item["depth_m"], p["w_mk"], item["kg_m3"], p["j_kgk"])
        if any(
            type(x) not in (int, float) or not math.isfinite(x) or x <= 0
            for x in values
        ):
            raise ValueError("Invalid partition material")
        result.append(values)
    if not result or result != result[::-1] or len(result) > 10:
        return None
    if len(result) >= 4 and result[0][0] < 0.003:
        skin = _combine(*result[:2])
        result = [skin, *result[2:-2], skin]
    if min(t for t, *_ in result) < 0.003:
        return None
    return [list(v) for v in result]


def prepare(m, b, rooms):
    screen = m.get("partition_screen")
    if "partition_study" not in b.get("ifc", {}):
        if screen is not None:
            raise ValueError("Unexpected partition study")
        return None
    cfg = b["ifc"]["partition_study"]
    _check(cfg)
    if (
        not screen
        or not m.get("ifc_sha256")
        or screen["ifc_sha256"] != m["ifc_sha256"]
        or screen["field_verified"] is not False
        or set(screen["walls"]) != ifc_partition.selected(m)
    ):
        raise ValueError("Partition study requires original IFC wall evidence")
    catalog = {}
    faces = dict(ifc_partition.contacts(m, rooms))
    for face in faces.values():
        if "reason" in face:
            continue
        walls = [screen["walls"][g] for g in face["walls"]]
        layers = [_material(w, cfg["properties"]) for w in walls]
        if not layers[0] or any(layer != layers[0] for layer in layers):
            face["reason"] = "Check source properties, symmetry or mixed wall types"
            continue
        name = next((n for n, x in catalog.items() if x == layers[0]), None)
        if name is None:
            name = f"PARTITION{len(catalog) + 1}"
            catalog[name] = layers[0]
        face["construction"] = name
    return dict(
        assumption=cfg,
        status="review" if catalog else "held",
        faces=faces,
        constructions=catalog,
        field_verified=False,
        ifc_sha256=m["ifc_sha256"],
        applied_to_design=False,
    )


def active(study):
    return bool(study and study["constructions"])


def apply(template, study):
    """Operate only on the BSA writer's adiabatic wall records."""
    expected = {name: f for name, f in study["faces"].items() if "construction" in f}
    seen = set()
    rows = template.splitlines()
    for index, line in enumerate(rows):
        parts = line.split(",", 7)
        if parts[0] != "BuildingSurface:Detailed":
            continue
        if parts[1] in seen:
            raise ValueError("Duplicate thermal face " + parts[1])
        seen.add(parts[1])
        if parts[1] not in expected:
            continue
        face = expected.pop(parts[1])
        if parts[2:7] != ["Wall", "Shared", face["zone"], "", "Adiabatic"]:
            raise ValueError("Unexpected thermal face " + parts[1])
        parts[3] = face["construction"]
        rows[index] = ",".join(parts)
    if expected:
        raise ValueError("Missing thermal face " + next(iter(expected)))
    for name, layers in study["constructions"].items():
        names = []
        for i, layer in enumerate(layers, 1):
            names.append(f"{name}L{i}")
            rows.append(
                f"Material,{names[-1]},MediumSmooth," + ",".join(map(str, layer)) + ";"
            )
        rows.append(f"Construction,{name}," + ",".join(names) + ";")
    return "\n".join(rows) + "\n"


def verify_sql(db, study):
    """Reconcile actual heat-transfer faces with the physical contacts and material stack."""
    walls = db.execute("""SELECT s.SurfaceName, c.Name, s.GrossArea, s.SurfaceIndex=s.ExtBoundCond
        FROM Surfaces s JOIN Constructions c USING(ConstructionIndex)
        WHERE s.ClassName='Wall' AND (s.ExtBoundCond=s.SurfaceIndex OR c.Name LIKE 'PARTITION%')""").fetchall()
    faces = study["faces"]
    if len(walls) != len(faces) or {w[0] for w in walls} != set(faces):
        raise ValueError("Changed partition wall list")
    for key, name, area, adiabatic in walls:
        f = faces[key]
        if (
            not adiabatic
            or name != f.get("construction", "SHARED")
            or not math.isclose(area, f["area_m2"], rel_tol=1e-5, abs_tol=1e-5)
        ):
            raise ValueError("Changed partition face " + key)
    for name, layers in study["constructions"].items():
        records = db.execute(
            """SELECT m.Thickness,m.Conductivity,m.Density,m.SpecHeat
            FROM Constructions c JOIN ConstructionLayers l USING(ConstructionIndex)
            JOIN Materials m USING(MaterialIndex) WHERE c.Name=? ORDER BY l.LayerIndex""",
            (name,),
        ).fetchall()
        if len(records) != len(layers) or any(
            not math.isclose(a, b)
            for row, layer in zip(records, layers, strict=True)
            for a, b in zip(row, layer, strict=True)
        ):
            raise ValueError("Changed partition material " + name)


def summary(study, annual):
    if active(study) != ("partition" in annual):
        raise ValueError("Missing or unexpected partition simulation")
    if not active(study):
        return study
    before, case = annual["base"], annual["partition"]
    if (
        set(before["zones"]) != set(case["zones"])
        or before["solar_targets"] != case["solar_targets"]
        or before["shgc"] != case["shgc"]
    ):
        raise ValueError("Changed partition comparison scope")

    def counts(z):
        return dict(
            normal_h=z["comfort"]["inside_hours"],
            sensitive_h=z["sensitivity"]["inside_hours"],
            unmet_h=z["unmet_heating_h"] + z["unmet_cooling_h"],
            status=governing(z)[1],
        )

    rooms = {
        k: dict(primary=counts(z), study=counts(case["zones"][k]))
        for k, z in before["zones"].items()
    }
    return dict(
        study,
        rooms=rooms,
        primary_kwh=before["hvac_kwh"],
        study_kwh=case["hvac_kwh"],
        sql_sha256=case["sql_sha256"],
        idf_sha256=case["idf_sha256"],
        warnings=len(case["warnings"]),
    )
