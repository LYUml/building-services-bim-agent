"""KIT Institute development check with original quantities and IFC connection planes."""

from collections import Counter
import json
import math
from pathlib import Path
import sys

import ifcopenshell
from ifcopenshell.util import element
from pypdf import PdfReader

from check_details import check
from check_program import require, sha, read


def near(actual, expected):
    require(math.isclose(actual, expected, abs_tol=2e-4), f"{actual} vs {expected}")


def exterior(space, height):
    # Independently integrate the raw local plane polygons. No BSA wall geometry.
    faces = []
    glass = []
    for b in space.BoundedBy:
        if b.InternalOrExternalBoundary != "EXTERNAL":
            continue
        host = b.RelatedBuildingElement
        if host.is_a("IfcWindow"):
            glass.append(host.OverallWidth * host.OverallHeight)
        if not host.is_a("IfcWall"):
            continue
        plane = b.ConnectionGeometry.SurfaceOnRelatingElement
        require(
            plane.is_a("IfcCurveBoundedPlane")
            and len(plane.OuterBoundary.Segments) == 1,
            "wall surface",
        )
        vertices = [
            list(p.Coordinates)
            for p in plane.OuterBoundary.Segments[0].ParentCurve.Points
        ]
        require(
            len(vertices) == 5 and vertices[0] == vertices[-1], "closed plane rectangle"
        )
        area = (
            abs(sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(vertices, vertices[1:])))
            / 2
        )
        faces.append(area / height)
    return sum(faces), sum(glass)


def check_floor(project, d, pilot=False):
    data = read(d / "survey/scope.json")
    task = read(d / "brief.json")
    require(
        sha(d / "brief.json") == data["brief_sha256"] and "rooms" not in task["ifc"],
        "source brief",
    )
    name = "1. Obergeschoss" if pilot else "2. Obergeschoss"
    spaces = {
        s.GlobalId: s
        for s in project.by_type("IfcSpace")
        if element.get_aggregate(s).Name == name
    }
    require(len(spaces) == 22 and set(spaces) == set(data["rooms"]), "floor coverage")
    selected = {k for k, r in data["rooms"].items() if r["status"] == "selected"}
    expected = {
        k
        for k, v in spaces.items()
        if (v.Name in {"201", "207", "208", "219"} if pilot else v.LongName == "Buero")
    }
    require(
        selected == expected
        and all(
            r["status"] == "excluded" and r["reason"]
            for k, r in data["rooms"].items()
            if k not in expected
        ),
        "use/exclusion coverage",
    )
    totals = Counter()
    blocked = []
    for key in sorted(selected):
        space = spaces[key]
        row = data["rooms"][key]
        q = element.get_psets(space, qtos_only=True)["BaseQuantities"]
        area = q["GrossFloorArea"]
        h = q["Height"]
        near(area, row["section_m2"])
        near(area, row["quantities"]["GrossFloorArea"][0]["m2"])
        near(q["NetFloorArea"], row["quantities"]["NetFloorArea"][0]["m2"])
        width, glass = exterior(space, h)
        near(row["facade_m"], width)
        near(row["glass_m2"], glass)
        n = math.ceil(area / 12)
        fresh = 5 * n + 0.3 * area
        # Constant project assumptions for this development case. Intermediate storeys.
        dry = 1.2 * (0.7 * area * h / 3600 + fresh / 1000)
        transfer = 0.55 * (h * width - glass) + 1.6 * glass + 1006 * dry
        sensible = 9 * transfer + 11 * area + 86 * glass + 70 * n + fresh * 0.2
        latent = 45 * n + 10000 * dry
        duty = dict(
            cooling_w=sensible + latent,
            heating_w=30 * transfer,
            sensible_w=sensible,
            latent_w=latent,
        )
        for k, v in duty.items():
            near(row["duty"][k], v)
        program = row["duty"]["program"]
        near(program["outdoor_lps"], fresh)
        require(
            program["people"] == n and not row["roof"] and not row["base"],
            "use and exposure",
        )
        viable = [
            dev
            for dev in task["devices"]
            if min(
                dev[2] / duty["cooling_w"],
                dev[3] / sensible,
                (dev[2] - dev[3]) / latent,
                dev[4] / duty["heating_w"],
            )
            >= 1.1
        ]
        require(
            min(viable, key=lambda t: t[2])[0] == row["capacity_screen"]["indoor"],
            "product screen",
        )
        if not row["candidate_axes"]:
            blocked.append(space.Name)
        totals.update(
            dict(
                **duty,
                outdoor_lps=fresh,
                people=n,
                section_m2=area,
                declared_net_m2=q["NetFloorArea"],
                exterior_m=width,
            )
        )
    for k, v in data["design_day_sums"].items():
        near(v, totals[k])
    if not pilot:
        require(
            len(selected) == 17
            and len(blocked) == 13
            and {spaces[k].Name for k in selected} - set(blocked)
            == {"301", "307", "308", "319"},
            "direct split restrictions",
        )
        require(
            data == read(d / "plan.json")["scope"] == read(d / "issue/scope.json"),
            "survey, design and issue agree",
        )
        require(
            not any(
                (d / "issue" / s).exists()
                for s in ("issue.json", "Air.rvt", "building.json")
            ),
            "no partial delivery",
        )
    return dict(
        inventory=len(spaces),
        selected=len(selected),
        explicitly_excluded=len(spaces) - len(selected),
        design_sums={k: round(v, 4) for k, v in totals.items()},
        preliminary_pairs=data["capacity_screen"],
        direct_route_unavailable=sorted(blocked),
        issues=dict(Counter(v["code"] for v in data["issues"])),
        scope_sha256=sha(d / "survey/scope.json"),
    )


def verify(original, held, pilot):
    model = ifcopenshell.open(str(original))
    fingerprint = sha(original)
    require(
        fingerprint
        == "cfb2124497b25d9a72101075e84be0feb44ff669cb1bd3251be11efebeea945c",
        "KIT IFC",
    )
    require(len(model.by_type("IfcSpace")) == 82, "building count")
    for d in (held, pilot):
        require(
            read(d / "survey/scope.json")["ifc_sha256"] == fingerprint,
            "room survey source",
        )
    whole = check_floor(model, held)
    subset = check_floor(model, pilot, True)
    d = pilot / "issued"
    proof = check(d)
    info = read(d / "issue.json")
    require(
        info["sha256"]["IFC"] == fingerprint
        and sha(d / "inputs/building.json") == sha(pilot / "survey/building.json"),
        "source binding",
    )
    require(
        read(d / "plan.json") == read(pilot / "plan.json"), "independent raw invocation"
    )
    native = read(d / "reopened.json")["survey"]
    body = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(d / "Performance.pdf").pages
        ).split()
    )
    require(
        "Storey inventory 22 / Selected 4 / Excluded by brief 18 / Unresolved 0"
        in body,
        "report coverage",
    )
    for g, r in read(pilot / "survey/scope.json")["rooms"].items():
        if r["status"] != "selected":
            continue
        key = r["key"]
        near(native["areas"][key], r["section_m2"])
        u = r["duty"]["program"]
        require(
            g in body
            and f"People {u['people']} / OA {u['outdoor_lps']:.2f} L/s"
            in native["program"][key][1],
            "reported use",
        )
        require(
            f"{key} {r['section_m2']:.4f} {r['section_m2']:.4f} {r['quantities']['NetFloorArea'][0]['m2']:.4f}"
            in body,
            "area definitions",
        )
    require(
        info["speed_review"] == {"Z001": [222, 243]}
        and proof["occurrence"] == {"speed_range": 1},
        "retained finding",
    )
    return dict(
        scope="KIT Institute development only. Assumed rates and ventilation. The complete storey remains on hold. Four offices on a different storey exercise raw IFC issue and review.",
        ifc_sha256=fingerprint,
        full_office_scope=whole,
        pilot_scope=subset,
        delivery=proof,
        speed_review=info["speed_review"],
        report_pages=info["pages"],
    )


if __name__ == "__main__":
    print(json.dumps(verify(*map(Path, sys.argv[1:])), indent=2, allow_nan=False))
