"""Only trusted geometry compiled from validated numbers reaches the private host."""

import os
import math
from pathlib import Path
from bsa import revit_batch


def payload(m, b, a, out, templates):
    nodes = {k: dict(v) for k, v in a["nodes"].items()}
    families = {}
    for name, item in nodes.items():
        ports = []
        for d in a["ducts"].values():
            if name not in [d["a"], d["b"]]:
                continue
            outgoing = d["a"] == name
            pos = d["start" if outgoing else "end"]
            loc = [round(x - y, 6) for x, y in zip(pos, item["xyz"])]
            axis = next(
                i for i in range(3) if abs(abs(loc[i]) - item["size"][i] / 2) < 1e-5
            )
            normal = [0.0, 0.0, 0.0]
            normal[axis] = math.copysign(1.0, loc[axis])
            role = item["kind"]
            preset = role == "terminal" or role == "AHU" and d["system"] in ("OA", "EA")
            direction = (2 if outgoing else 1) if role != "joint" else 0
            ports.append(
                [
                    normal,
                    loc,
                    d["mm"],
                    d["q"] if preset else 0,
                    d["system"] if direction else "",
                    direction,
                ]
            )
        family = [item["kind"], item["size"], sorted(ports)]
        key = next(
            (k for k, v in families.items() if v == family),
            "AT-%s-%03d" % (item["kind"], len(families) + 1),
        )
        item["symbol"] = key
        families[key] = family
    return dict(
        nodes=nodes,
        families=families,
        ducts=a["ducts"],
        height=m["height_m"] / m["storeys"],
        storeys=m["storeys"],
        outline=m["outline"],
        slab=b["slab_m"],
        wall=b["wall_m"],
        sx=nodes["AHU"]["xyz"][0],
        gap=b["shaft_gap_m"],
        output=str(out / "reopened.json"),
        model=str(out / "Air.rvt"),
        template=str(templates / "Templates/English/Mechanical-Default_Metric.rte"),
        family=str(
            templates / "Family Templates/English/Metric Mechanical Equipment.rft"
        ),
    )


def author(m, b, a, out, revit, runner):
    templates = (
        Path(os.environ["ProgramData"])
        / "Autodesk"
        / ("RVT " + Path(revit).parent.name.split()[-1])
    )
    job = payload(m, b, a, out, templates)
    for name in ("template", "family"):
        if not Path(job[name]).is_file():
            raise ValueError("Missing metric template " + job[name])
    script = Path(__file__).with_name("_revit.py").read_text(encoding="utf8")
    proc = revit_batch.start(out / "host", revit, runner, job, script)
    try:
        data = revit_batch.wait(out / "reopened.json", proc, timeout=660)
    finally:
        status = revit_batch.wait_for_exit(proc, timeout=120)
    return data, status
