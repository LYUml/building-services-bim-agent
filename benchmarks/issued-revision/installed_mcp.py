"""Revise the actual Setup-issued model using the installed stdio MCP configuration."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import tomllib

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def configuration(clean):
    with (clean/"BSA/.codex/config.toml").open("rb") as stream:
        return tomllib.load(stream)["mcp_servers"]["building_services"]


def revision(clean, name):
    """Use the same restricted project as the installed client, including external Runs."""
    package = clean/"BSA"
    installed = json.loads((package/".bsa/setup-result.json").read_text(encoding="utf-8"))
    project = Path(configuration(clean)["env"]["BSA_PROJECT_ROOT"]).resolve(strict=True)
    if (project == clean or not project.is_relative_to(clean) or project == package
            or not name.strip() or Path(name).name != name or name in (".","..")):
        raise ValueError("Use the isolated Setup project and one fresh output name")
    prior = Path(installed["floor_issue"]).resolve(strict=True)
    relative = prior.relative_to(project)
    dest = project/name
    if dest.exists() or dest.is_symlink() or dest.resolve().parent != project:
        raise ValueError("Revision output must be a fresh project directory")
    evidence = json.loads((prior/"air-issue.json").read_text(encoding="utf-8"))
    original = Path(installed["floor_order"]).resolve(strict=True)
    original.relative_to(package.resolve(strict=True))
    data = original.read_bytes()
    if hashlib.sha256(data).hexdigest() != evidence["order_sha256"]:
        raise ValueError("The installed order differs from the order that produced the issue")
    order = prior/"order.json"
    if not order.exists() and not evidence.get("order_snapshot"):
        # Earlier issues predate order snapshots. Keep their contents unchanged.
        order = project/("order-" + evidence["order_sha256"] + ".json")
        if not order.exists():
            with order.open("xb") as stream:
                stream.write(data)
    if not order.is_file() or order.resolve(strict=True) != order or order.read_bytes() != data:
        raise ValueError("The project work order differs from the installed order")
    return project, dict(order=order.relative_to(project).as_posix(),models=(relative/"model").as_posix(),
                         prior=relative.as_posix(),out=name)


async def invoke(clean, project, phases):
    server=configuration(clean)
    win=Path(os.environ["SystemRoot"])
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","PIP_","BSA_","CONDA","VIRTUAL_ENV","NODE_"))}
    tmp = clean/"local/Temp"
    tmp.mkdir(exist_ok=True)
    env.update(APPDATA=str(clean/"roaming"),LOCALAPPDATA=str(clean/"local"),TEMP=str(tmp),TMP=str(tmp),TMPDIR=str(tmp),
               PATH=os.pathsep.join(map(str,(win/"System32",win/"System32/WindowsPowerShell/v1.0",win))),
               PYTHONUSERBASE=str(clean/"pip-user"),PYTHONNOUSERSITE="1",PIP_CONFIG_FILE="NUL",
               BSA_WORK_ROOT=str(clean), BSA_PROJECT_ROOT=str(project))
    params=StdioServerParameters(command=server["command"],args=server["args"],cwd=server["cwd"],env=env)
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        registered=await session.list_tools()
        if not any(t.name=="bsa_issue_air_floor" for t in registered.tools):
            raise ValueError("The installed server does not advertise the issue operation")
        receipts=[]
        for args in phases:
            reply=await session.call_tool("bsa_issue_air_floor",args)
            if reply.isError:
                raise RuntimeError(" ".join(p.text for p in reply.content if p.type=="text"))
            dest=project/args["out"]
            evidence=json.loads((dest/"air-issue.json").read_text(encoding="utf-8"))
            if evidence["status"]!="pass" or not evidence["saved_closed_reopened"] or evidence["revit_exit_code"]!=0:
                raise ValueError("The installed native issue failed its reopen checks")
            receipts.append(dict(operation="bsa_issue_air_floor",arguments=args,model=evidence["issued"],
                                 changes=evidence["changes"],directory=str(dest)))
        return receipts


async def run(clean, name):
    clean=clean.resolve()
    project, args=revision(clean,name)
    return (await invoke(clean,project,[args]))[0]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("clean",type=Path)
    p.add_argument("--name",default="HG coordinated issue")
    p.add_argument("--submission",type=Path,help="Isolated Codex arm with a fixed issue and revision request")
    a=p.parse_args()
    if a.submission:
        root=a.submission.resolve()
        request=json.loads((root/"request.json").read_text(encoding="utf-8"))
        if request["operation"]!="bsa_issue_air_floor":raise ValueError("Expected the installed floor operation")
        defaults={key:request[key] for key in ("order","models") if key in request}
        phases=[dict(defaults,**request["phases"][k]) for k in ("issue","revise")]
        result=asyncio.run(invoke(a.clean.resolve(),root,phases))
    else:
        result=asyncio.run(run(a.clean,a.name))
    print(json.dumps(result,indent=2))
