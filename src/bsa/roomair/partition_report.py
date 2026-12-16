"""Present changes in occupied comfort alongside gaps in physical wall evidence."""

import math

TITLE = "Interior walls and occupied comfort"
NOTE = "Sensitivity only. Check product data and openings. The design load and the primary comfort decision are unchanged."


def lines(data):
    faces = data["faces"]
    mapped = [f for f in faces.values() if "construction" in f]

    def area(items):
        return sum(f["area_m2"] for f in items)

    yield (
        f"Full wall contact and thermal layers    {len(mapped)} / {len(faces)} faces    "
        f"{area(mapped):.2f} / {area(faces.values()):.2f} m2 gross area"
    )
    if "study_kwh" in data:
        yield (
            f"Annual HVAC electricity    Primary {data['primary_kwh']:.2f} kWh    /    "
            f"Layer study {data['study_kwh']:.2f} kWh    /    Change {data['study_kwh'] - data['primary_kwh']:+.2f} kWh    /    Warnings {data['warnings']}"
        )
    else:
        yield "No complete thermal assembly. Simulation held for review."


def items(data):
    for key, counts in sorted(data.get("rooms", {}).items()):
        a, b = counts["primary"], counts["study"]
        faces = [(n, f) for n, f in data["faces"].items() if f["zone"] == key]
        fallback = [n[len(key) :] for n, f in faces if "reason" in f]
        yield [
            key,
            f"{len(faces) - len(fallback)} / {len(faces)}",
            ", ".join(fallback)
            if len(fallback) <= 4 and fallback
            else ("See record" if fallback else "None"),
            f"{a['normal_h']} / {a['sensitive_h']}",
            f"{b['normal_h']} / {b['sensitive_h']}",
            f"{b['sensitive_h'] - a['sensitive_h']:+d}",
            f"{b['unmet_h']:.2f}",
            b["status"].upper(),
        ]


def pages(data, page, row, txt, ink, rust):
    values = list(items(data))
    xs = [40, 106, 189, 302, 418, 535, 629, 723]
    for i in range(0, max(1, len(values)), 11):
        page(
            TITLE,
            "Occupied hours meeting both comfort limits at each speed. Change refers to the second speed. Unmet hours combine heating and cooling.",
        )
        row(
            125,
            xs,
            [
                "Room",
                "Faces used",
                "Default walls",
                "Primary h",
                "Layer study h",
                "Change h",
                "Unmet h",
                "Check",
            ],
            True,
        )
        for j, values_row in enumerate(values[i : i + 11]):
            row(148 + 20 * j, xs, values_row)
        for j, line in enumerate(lines(data)):
            txt(37, 380 + 21 * j, line, 10, ink, True)
        txt(
            37,
            426,
            "IFC supplies thickness and density. The brief supplies assumed conductivity and heat capacity. Thin finishes are combined with adjacent boards.",
            10,
        )
        txt(
            37,
            447,
            "All interior faces remain adiabatic. Partial or mixed runs keep the default mass. See partition_review for wall IDs, reasons and layer properties.",
            10,
        )
        txt(37, 469, NOTE, 10, rust, True)
        if "study_kwh" in data:
            txt(37, 498, "Expanded model SHA-256   " + data["idf_sha256"], 9)
            txt(37, 520, "Hourly database SHA-256   " + data["sql_sha256"], 9)


def verify(text, data):
    body = " ".join(text.split())
    values = list(items(data))
    labels = [TITLE, NOTE, *lines(data)]
    if "study_kwh" in data:
        labels.extend([data["idf_sha256"], data["sql_sha256"]])
    if any(
        body.count(" ".join(s.split())) != max(1, math.ceil(len(values) / 11))
        for s in labels
    ) or any(body.count(" ".join(v)) != 1 for v in values):
        raise ValueError("Partition report differs from simulated walls")
