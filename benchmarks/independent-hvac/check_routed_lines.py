"""Read-only development cross-check of direct plant lines from the brief and fresh captures."""

import math
from parity import require


def close(tag, x, y, tolerance=1e-5):
    require(abs(x - y) <= tolerance, "Pipe observation " + tag)


def verify(source, elements, native, observations, details):
    """Recompute using the original taps, units, physical joints and formatted schedule."""
    members = set()
    actual = {r["mark"]: r for r in observations["lines"]}
    require(len(actual) == len(observations["lines"]), "Duplicate pipe route")
    printed = {}
    for table in native["pipe_tables"]:
        if not table.get("diameter_mm") or not table.get("length_mm"):
            continue
        for row in table["rows"]:
            require(row["mark"] not in printed, "Repeated native pipe row")
            printed[row["mark"]] = row
    drains = {}
    expected = set()
    supply = {}
    for circuit in source["circuits"].values():
        if circuit["system"] != "S":
            continue
        unit = circuit["unit"]
        demand = sum(
            source["nodes"][r["b"]]["duty_m3h"]
            for r in circuit["ducts"].values()
            if source["nodes"][r["b"]]["kind"] == "terminal"
        )
        supply[unit] = sum(
            elements[k]["flow_m3h"]
            for k, r in circuit["ducts"].items()
            if r["a"] == unit
        )
        close(unit, supply[unit], demand, 0.01)

    for unit, groups in source["services"].items():
        for kind, g in groups.items():
            dest = g["target"]
            members.add(dest)
            lengths = []
            for code in ("C",) if kind == "drain" else ("L", "G"):
                spec = g[code]
                mark = spec["mark"]
                members.add(mark)
                expected.add(mark)
                e = elements[mark]
                label = {"C": "Condensate", "G": "Gas", "L": "Liquid"}[code]
                record = actual[mark]
                require(
                    record["unit"] == unit
                    and record["end"] == dest
                    and record["service"].split()[1] == label
                    and "segments" not in record,
                    "Wrong equipment on " + mark,
                )
                a, b = e["axis_m"]
                close(mark, math.dist(a, spec["tap_m"]), 0)
                run = math.dist(a[:2], b[:2])
                require(
                    any(abs(run - r) < 1e-6 for r in g["runs_m"]),
                    "Unlisted plant position",
                )
                lengths.append(run)
                length = math.dist(a, b)
                for field in ("od_mm", "bore_mm", "nominal_mm"):
                    close(
                        mark,
                        e[field if field != "nominal_mm" else "diameter_mm"],
                        spec[field],
                        0.001,
                    )
                text = printed[mark]
                require(
                    text["comment"] == e["comment"]
                    and text["service"] == "SS " + label,
                    "Pipe schedule service " + mark,
                )
                for k, number in [
                    ("length", 1000 * length),
                    ("diameter", spec["nominal_mm"]),
                ]:
                    close(
                        mark,
                        float(text[k].removesuffix("mm").strip().replace(",", ".")),
                        number,
                        0.0051,
                    )
                columns, notes = details[mark]
                require(columns[1:3] == [label, dest], "DWG service " + mark)
                fall = a[2] - b[2]
                for value, shown, tol in zip(
                    [
                        spec[k]
                        for k in ("nominal_mm", "od_mm", "bore_mm", "insulation_mm")
                    ]
                    + [run, length, a[2], b[2], fall * 1000],
                    columns[3:],
                    [
                        0.0051,
                        0.0051,
                        0.0051,
                        0.0001,
                        0.00051,
                        0.00051,
                        0.00051,
                        0.00051,
                        0.051,
                    ],
                    strict=True,
                ):
                    close(mark, float(shown), value, tol)
                if code != "C":
                    close(mark, fall, 0)
                    require(
                        g["minimum_m"] - 1e-6 <= run <= g["maximum_m"] + 1e-6,
                        "Refrigerant range " + mark,
                    )
                    continue
                grade = fall / run
                close(mark, grade, g["grade"])
                require(grade >= 0.01 - 1e-6, "Drain slope")
                # Half-full wetted area and perimeter, SI units.
                radius = e["bore_mm"] * 0.0005
                area = math.pi * radius**2 / 2
                v = (
                    (area / (math.pi * radius)) ** (2 / 3)
                    * math.sqrt(grade)
                    / g["manning_n"]
                )
                flow = v * area * 3_600_000
                demand = (
                    g["cooling_kw_th"]
                    * 1000
                    / g["latent_j_kg"]
                    / g["density_kg_m3"]
                    * 3_600_000
                )
                require(
                    flow >= demand
                    and f"{demand:.1f} L/h" in notes
                    and f"{flow:.1f} L/h" in notes
                    and f"Full latent {demand:.2f} L/h" in text["comment"],
                    "Drain envelope " + mark,
                )
                result = drains[mark] = dict(
                    grade=grade, design_lph=demand, available_lph=flow
                )
                if "coil" in g:
                    coil = g["coil"]
                    moisture = coil["entering_kg_kg"] - coil["leaving_kg_kg"]
                    duty = (
                        supply[unit]
                        * coil["dry_air_kg_m3"]
                        * moisture
                        / (g["density_kg_m3"] * 0.001)
                    )
                    require(
                        0 < duty <= demand
                        and f"Coil {duty:.2f} L/h" in text["comment"]
                        and f"Coil {duty:.2f} L/h at {supply[unit]:.1f} m3/h" in notes,
                        "Coil estimate " + mark,
                    )
                    result.update(coil_lph=duty, supply_m3h=supply[unit])
            close(dest, max(lengths), min(lengths))
    require(
        expected == printed.keys() == actual.keys() == details.keys(),
        "Pipe and table inventories",
    )
    return members, drains
