"""Only trusted geometry compiled from validated numbers reaches the private host."""

import os
import math
from pathlib import Path
from bsa import revit_batch
from bsa.source_refs import file_hash
from . import air_tables, interference, issue_audit


def payload(m, b, a, out, templates):
    nodes = {k: dict(v) for k, v in a["nodes"].items()}
    for key, branch in air_tables.terminal_branches(a).items():
        nodes[key]["branch"] = branch
    families = {}
    if "services" in a:
        nodes.update(a["services"]["equipment"])
    for name, item in nodes.items():
        ports = []
        for d in a["ducts"].values():
            if name not in [d["a"], d["b"]]:
                continue
            outgoing = d["a"] == name
            pos = d["start" if outgoing else "end"]
            loc = [round(x - y, 6) for x, y in zip(pos, item["xyz"])]
            if "angle" in item:
                w = item["angle"]
                x, y, z = [u - v for u, v in zip(pos, item["xyz"])]
                loc = [
                    round(x * math.cos(w) + y * math.sin(w), 6),
                    round(y * math.cos(w) - x * math.sin(w), 6),
                    round(z, 6),
                ]
            axis = next(
                i for i in range(3) if abs(abs(loc[i]) - item["size"][i] / 2) < 1e-5
            )
            normal = [0.0, 0.0, 0.0]
            normal[axis] = math.copysign(1.0, loc[axis])
            role = item["kind"]
            preset = role == "terminal" or role == "AHU" and d["system"] in ("OA", "EA")
            direction = (2 if outgoing else 1) if role not in ("joint", "heater") else 0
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
        ports.extend(item.get("pipe_ports", []))
        family = [
            item["kind"],
            item["size"],
            sorted(ports, key=str) if item.get("pipe_ports") else sorted(ports),
        ]
        if "diffuser" in item:
            family.append(item["diffuser"])
        key = next(
            (k for k, v in families.items() if v == family),
            "AT-%s-%03d" % (item["kind"], len(families) + 1),
        )
        item["symbol"] = key
        families[key] = family
    pipes = a.get("services", {}).get("pipes", {})
    if "service_design" in a:
        from . import routed_piping

        pipes = {
            k: dict(r, caption=routed_piping.label(a, r)) for k, r in pipes.items()
        }
    return dict(
        nodes=nodes,
        **(dict(routed_services=True) if "service_design" in a else {}),
        label_terminals=a.get("label_terminals", False),
        families=families,
        pipes=pipes,
        ducts=a["ducts"],
        **(
            dict(levels=a["levels"], storeys=len(a["levels"]) - 1)
            if "levels" in a
            else dict(
                height=m["height_m"] / m["storeys"],
                storeys=m["storeys"],
                outline=m["outline"],
                slab=b["slab_m"],
                wall=b["wall_m"],
                sx=nodes["AHU"]["xyz"][0],
                gap=b["shaft_gap_m"],
            )
        ),
        output=str(out / "reopened.json"),
        model=str(out / "Air.rvt"),
        template=str(templates / "Templates/English/Mechanical-Default_Metric.rte"),
        family=str(
            templates / "Family Templates/English/Metric Mechanical Equipment.rft"
        ),
    )


def room_controls(plan, data):
    expected = {
        room["key"]: room["control"]
        for level in plan.get("levels", [])
        for room in level.get("boundaries", [])
        if room.get("control")
    }
    # Plant-only models have no room schedule. Missing room settings must
    # still fail when the design specifies any.
    survey = data.get("survey")
    observed = {} if survey is None else survey.get("control", {})
    changed = sorted(
        key
        for key in expected.keys() | observed.keys()
        if expected.get(key) != observed.get(key)
    )
    if changed:
        raise ValueError("Reopened room controls differ at " + ", ".join(changed))


def author(m, b, a, out, revit, runner, *, stage_only=False):
    interference.planned(a["ducts"], a.get("services", {}).get("pipes", {}))
    templates = (
        Path(os.environ["ProgramData"])
        / "Autodesk"
        / ("RVT " + Path(revit).parent.name.split()[-1])
    )
    job = payload(m, b, a, out, templates)
    source = file_hash(out / "plan.json") if (out / "plan.json").is_file() else None
    candidate = out / "host" / "Unissued.rvt"
    final = out / "Air.rvt"
    if final.exists():
        raise ValueError("Preserve the prior issue. Select a fresh directory.")
    job["model"] = str(candidate)
    for name in ("template", "family"):
        if not Path(job[name]).is_file():
            raise ValueError("Missing metric template " + job[name])
    script = Path(__file__).with_name("_revit.py").read_text(encoding="utf8")
    placement = Path(__file__).with_name("placement.py").read_text(encoding="utf8")
    preset = Path(__file__).with_name("_preset.py").read_text(encoding="utf8")
    tables = Path(__file__).parents[1] / "_bim" / "_air_tables.py"
    job["tables"] = True
    physical = Path(__file__).with_name("_physical.py").read_text(encoding="utf8")
    feedback = Path(__file__).with_name("_feedback.py").read_text(encoding="utf8")
    script = "\n\n".join(
        [
            physical,
            placement,
            preset,
            feedback,
            tables.read_text(encoding="utf8"),
            script,
        ]
    )
    if "levels" in job:
        from bsa.roomair import frame

        job = frame.internal(job)
        extra = Path(__file__).parents[1] / "roomair" / "_revit.py"
        script = script.replace(
            "def run():", extra.read_text(encoding="utf8") + "\n\ndef run():"
        )
    if job["pipes"]:
        extension = Path(__file__).parents[1] / "split_system" / "_revit.py"
        script = script.replace(
            "def run():", extension.read_text(encoding="utf8") + "\n\ndef run():"
        )
    proc = revit_batch.start(out / "host", revit, runner, job, script)
    try:
        data = revit_batch.wait(out / "reopened.json", proc, timeout=660)
    finally:
        status = revit_batch.wait_for_exit(proc, timeout=120)
    if "project_angle" in job:
        frame.verify(a["levels"], job["project_angle"], data["survey"]["frame"])
    air_tables.verify_issue(a, data)
    room_controls(a, data)
    if status != 0:
        raise ValueError("Native author did not exit cleanly")
    record = issue_audit.run(
        a, candidate, out / "NativeReview", revit, runner, source=source
    )
    if (
        record["status"] != "verified"
        or final.exists()
        or file_hash(candidate) != record["native"]["sha256"]
        or file_hash(out / "reopened.json") != record["author_sha256"]
        or source is not None
        and file_hash(out / "plan.json") != source
    ):
        raise ValueError("Source or reviewed native files changed before promotion")
    if not stage_only:
        candidate.rename(final)
    return data, status
