"""Run a common operator on locked answers without consulting the arm mapping."""

import os
import json
import hashlib
import time
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


async def operate(package, study):
    setup = read(package / ".bsa/setup-result.json")
    python = package / ".bsa/venv/Scripts/python.exe"
    host = setup["floor_hosts"]
    params = StdioServerParameters(
        command=str(python),
        args=[
            "-X",
            "utf8",
            "-m",
            "bsa.mcp_server",
            "--autocad",
            host["autocad"],
            "--revit",
            host["revit"],
            "--pyrevit-runner",
            host["runner"],
        ],
        cwd=package,
        env={
            **{
                k: v
                for k, v in os.environ.items()
                if k
                not in ("PYTHONPATH", "VIRTUAL_ENV", "PYTHONHOME", "BSA_PROJECT_ROOT")
            },
            "BSA_PROJECT_ROOT": str(study),
        },
    )
    frozen = read(study / "frozen.json")
    table = read(study / "anonymous.json")
    cases = {c["case"]: c for c in frozen["cases"]}
    if len(table) != len(cases) * 2:
        raise ValueError("Missing anonymous review")
    async with stdio_client(params) as (rx, tx), ClientSession(rx, tx) as client:
        await client.initialize()
        for row in table:
            case = row["case"]
            slot = row["slot"]
            d = study / case
            receipt = d / (slot + "-native.json")
            if receipt.exists():
                continue
            submission = d / (slot + "-plan.json")
            start = time.perf_counter()
            data = dict(case=case, slot=slot, completed=False)
            if (
                row.get("plan_sha256")
                and row.get("inputs_unchanged")
                and sha(submission) == row["plan_sha256"]
                and sha(d / "inputs/brief.json") == frozen["brief"]
                and sha(d / "inputs/building.json") == cases[case]["input"]
            ):
                args = dict(
                    model=case + "/inputs/building.json",
                    brief=case + "/inputs/brief.json",
                    proposal=case + "/" + slot + "-plan.json",
                    out=case + "/" + slot + "-issue",
                )
                print("Native issue", case, slot, flush=True)
                operation = "bsa_issue_plant"
                if frozen.get("study") in (
                    "roomair",
                    "split-system",
                    "platform",
                    "exposure",
                    "operating",
                    "low-speed",
                ):
                    operation = "bsa_issue_room_air"
                    args["weather"] = "climate.epw"
                x = await client.call_tool(operation, arguments=args)
                if x.isError:
                    data.update(
                        error=" ".join(i.text for i in x.content if i.type == "text")[
                            :1800
                        ]
                    )
                else:
                    proof = read(d / (slot + "-issue") / "issue.json")
                    data.update(
                        completed=proof["revit_exit"] == 0
                        and proof["sha256"]["Proposal"] == row["plan_sha256"],
                        checked=proof["checked"],
                        traced=proof["traced"],
                        sheets=len(proof["sheets"]),
                        pages=proof["pages"],
                    )
            else:
                data["error"] = "No unmodified submitted plan"
            data["seconds"] = round(time.perf_counter() - start, 2)
            with receipt.open("x", encoding="utf8") as f:
                json.dump(data, f, indent=2)
            print(case, slot, data["completed"], data["seconds"], flush=True)


if __name__ == "__main__":
    import argparse
    import asyncio
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("study", type=Path)
    args = parser.parse_args()
    asyncio.run(operate(args.package.resolve(), args.study.resolve()))
