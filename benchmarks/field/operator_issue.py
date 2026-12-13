"""Run exactly the two unchanged submissions against the same installed host over MCP."""

import argparse
import asyncio
from datetime import timedelta
import hashlib
import json
import os
import sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import time


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


async def issue(clean, study, slots, local=False):
    root = clean / "BSA"
    python = Path(sys.executable) if local else root / ".bsa/venv/Scripts/python.exe"
    hosts = read(root / ".bsa/setup-result.json")["floor_hosts"]
    conf = read(study / "frozen.json")
    env = dict(os.environ)
    for key in ("VIRTUAL_ENV", "CONDA_PREFIX", "PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    env.update(BSA_PROJECT_ROOT=str(study), PYTHONNOUSERSITE="1")
    server = StdioServerParameters(
        command=str(python),
        args=["-X", "utf8", "-m", "bsa.mcp_server", "--autocad", hosts["autocad"]],
        env=env,
        cwd=Path.cwd() if local else root,
    )
    async with (
        stdio_client(server) as (rx, tx),
        ClientSession(rx, tx, read_timeout_seconds=timedelta(seconds=1200)) as session,
    ):
        await session.initialize()
        for case in conf["cases"]:
            name = case["case"]
            if name not in ("case-1", "case-2", "case-3"):
                raise ValueError("Unknown case")
            d = study / name
            for slot in slots:
                receipt = d / (slot + "-operator.json")
                if receipt.exists():
                    continue
                meta = read(d / (slot + "-submission.json"))
                plan = d / (slot + "-plan.json")
                if (
                    not meta["inputs_unchanged"]
                    or not plan.exists()
                    or digest(plan) != meta["plan_sha256"]
                ):
                    receipt.write_text(
                        json.dumps(dict(status="missing or invalid inputs"))
                    )
                    continue
                assert (
                    digest(d / "inputs/building.json") == case["input"]
                    and digest(d / "inputs/brief.json") == conf["brief"]
                )
                start = time.monotonic()
                print("Processing", name, slot, flush=True)
                out = slot + "-issue"
                result = await session.call_tool(
                    "bsa_issue_building",
                    arguments=dict(
                        model=name + "/inputs/building.json",
                        brief=name + "/inputs/brief.json",
                        proposal=name + "/" + plan.name,
                        out=name + "/" + out,
                        native_sheet=True,
                    ),
                )
                record = dict(
                    seconds=round(time.monotonic() - start, 2),
                    tool="bsa_issue_building",
                    status="error" if result.isError else "issued",
                )
                if result.isError:
                    record["message"] = str(result.content)[:1300]
                else:
                    issue = read(d / out / "issue.json")
                    assert (
                        issue["plan_sha256"]
                        == digest(plan)
                        == digest(d / out / "plan.json")
                    )
                    record.update(
                        readback=issue["readback"],
                        report_pages=issue["report_pages"],
                        ifc_sha256=issue["ifc_sha256"],
                        report_sha256=issue["report_sha256"],
                    )
                    cad = []
                    for s in issue["sheets"]:
                        folder = d / out / s["sheet"]
                        audit = read(folder / "drawing-result.json")["native_audit"]
                        assert (
                            s["reopened"]
                            and s["plot"]["pdf_reference_pass"]
                            and audit["editable_entity_correspondence"]
                        )
                        assert (
                            digest(folder / "Drawing.dwg") == s["dwg_sha256"]
                            and digest(folder / "Drawing.pdf")
                            == s["plot"]["pdf_sha256"]
                        )
                        cad.append(
                            dict(
                                sheet=s["sheet"],
                                unit=s["unit"],
                                floor=s["floor"],
                                entities=audit["model_entities"],
                                dimensions=audit["entity_types"].get("DIMENSION", 0),
                                scale=s["plot"]["scale_denominator"],
                                dwg=s["dwg_sha256"],
                                plot=s["plot"]["pdf_sha256"],
                            )
                        )
                    record.update(sheets=cad)
                    audit = await session.call_tool(
                        "bsa_ifc_port_inventory",
                        arguments=dict(
                            source=name + "/" + out + "/Residential.ifc",
                            out=name + "/" + slot + "-ports.json",
                            position_tolerance_m=0.0001,
                        ),
                    )
                    if audit.isError:
                        record["extra_port_review"] = "unavailable"
                    else:
                        record["extra_port_review"] = audit.structuredContent
                receipt.write_text(json.dumps(record, indent=2), encoding="utf-8")
                print(
                    name,
                    slot,
                    record["status"],
                    record["seconds"],
                    record.get("message", "")[:260],
                    flush=True,
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("clean", type=Path)
    p.add_argument("study", type=Path)
    p.add_argument("--slots", nargs="+", choices=["A", "B"], default=["A", "B"])
    p.add_argument(
        "--local",
        action="store_true",
        help="Use current interpreter for a separate post-study replay",
    )
    a = p.parse_args()
    asyncio.run(issue(a.clean.resolve(), a.study.resolve(), a.slots, local=a.local))
