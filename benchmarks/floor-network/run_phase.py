"""Measure a fresh stock or BSA Codex phase in its isolated project workspace."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time


HERE = Path(__file__).resolve().parent
PHASES = {
    "model": """Complete the native authoring phase of the work order in brief.json. The two original
RVTs are in input. floor.json is the neutral native reader's initial inventory in host coordinates (mm).
family-map.json is the reviewed component palette. Interpret the room boundaries and ceiling hosts,
size and place the devices, and route the new native physical connections. The interactive Revit seat
is operated for both submissions by the same operator. Submit either a single manual Dynamo PythonNet3
graph as author.dyn or an edit.py that the operator embeds in a manual graph. The script runs in native
Revit with doc (active mechanical Document), DB (Autodesk.Revit.DB), link (the loaded architectural
RevitLinkInstance) and ROOT (absolute workspace string). Start and finish your own native transactions.
The working model is input/M04_01_2024_001.rvt. Leave saving to the operator. Do not open or modify any
other live document. You may inspect the installed RevitAPI.xml and installed engineering tools.
Save a short model-submission.json identifying your actual submitted entry. Return once ready for
native execution. If a native run fails you receive the actual error and can revise it.""",
    "drawing": """Complete the deliverable phase of brief.json. reopened.json is the independent native
readback after the operator saved, closed and reopened your model. Produce the editable issued DWG and
fixed-scale PDF and check them against that readback. If native authoring was incomplete, accurately
identify omissions and deliver the best supported drawing possible. The shared engine is AutoCAD 2027
Core Console. You may use it directly, or submit an editable DXF with plot settings (mm, landscape
A4/A3/A1, scale denominator and [xmin,ymin,xmax,ymax] model window) for the operator to convert,
reopen and plot in the same AutoCAD. Name the output paths and your checks in drawing-submission.json."""
}
COMMON = """Work only in this workspace using the installed Python on PATH and available project tools.
Do not retrieve another submission or inspect other workspaces. Do not change host configuration.
The input schedule specifies design duties. Apply the acceptance criteria in brief.json."""


def setup(work, source, inventory):
    work.mkdir(parents=True,exist_ok=False)
    (work/"input").mkdir()
    spec = json.loads((HERE/"brief.json").read_text())
    for n, sha in spec["model_sha256"].items():
        model = source/n
        if hashlib.sha256(model.read_bytes()).hexdigest()!=sha:
            raise ValueError("Fresh pinned source required")
        shutil.copyfile(model,work/"input"/n)
    for name in ("brief.json","family-map.json"):
        shutil.copyfile(HERE/name,work/name)
    raw = json.loads(inventory.read_text(encoding="utf-8"))
    if raw["action"]!="inventory" or raw["link_sha256"]!=spec["model_sha256"]["Link Model 2024.rvt"]:
        raise ValueError("Initial inventory must come from the frozen link")
    raw["document"] = str(work/"input"/"M04_01_2024_001.rvt")
    (work/"floor.json").write_text(json.dumps(raw,indent=2),encoding="utf-8")


def measure(args, *, prompt=None):
    work = args.work.resolve()
    if work.is_relative_to(HERE.parents[1]):
        raise ValueError("Use an external isolated benchmark workspace")
    if args.source:
        setup(work,args.source,args.inventory)
        if args.arm=="bsa":
            skill=Path(".agents/skills/mep-revit/SKILL.md")
            (work/skill).parent.mkdir(parents=True)
            shutil.copyfile(HERE.parents[1]/skill,work/skill)
            (work/"AGENTS.md").write_text("BSA is installed in this environment. Use the mep-revit skill in .agents/skills/mep-revit/SKILL.md for native modeling and delivery.\n",encoding="utf-8")
    name=args.phase+("-"+args.attempt if args.attempt else "")
    log = work.parent/(work.name+"-records")/name
    log.mkdir(parents=True,exist_ok=False)
    py = args.python.resolve()
    has_bsa = subprocess.check_output([py,"-I","-c",
        "import importlib.util;print(importlib.util.find_spec('bsa') is not None)"],text=True).strip()=="True"
    if has_bsa != (args.arm=="bsa"):
        raise ValueError("Runtime installation does not match the selected arm")
    env=dict(os.environ)
    for key in ("PYTHONPATH","VIRTUAL_ENV","BSA_PROJECT_ROOT","CODEX_APP_RUNTIME_CLI_PATH",
                "CODEX_WINDOWS_REGISTERED_CORE","CODEX_WINDOWS_SANDBOX_PACKAGE_FAMILY"):
        env.pop(key,None)
    env["PATH"]=str(py.parent)+os.pathsep+env["PATH"]
    if args.arm=="stock" and shutil.which("bsa",path=env["PATH"]):
        raise ValueError("A BSA command is on the stock PATH")
    scratch=work/".scratch"
    scratch.mkdir(exist_ok=True)
    env.update(TEMP=str(scratch),TMP=str(scratch),TMPDIR=str(scratch),PYTHONUTF8="1",PYTHONIOENCODING="utf-8")
    cmd=[str(args.codex),"exec","--ephemeral","--ignore-user-config","--skip-git-repo-check",
         "-C",str(work),"-s","workspace-write","-m",args.model,"-c",'model_reasoning_effort="medium"',
         "-c",'web_search="disabled"',"-c","shell_environment_policy.set.PATH="+json.dumps(env["PATH"])]
    if os.name=="nt":
        cmd.extend(["-c",'windows.sandbox="elevated"',"-c","sandbox_workspace_write.exclude_tmpdir_env_var=true",
                    "-c","sandbox_workspace_write.exclude_slash_tmp=true"])
    if args.arm=="bsa":
        env["BSA_PROJECT_ROOT"]=str(work)
        cmd.extend(["-c","shell_environment_policy.set.BSA_PROJECT_ROOT="+json.dumps(str(work))])
    if prompt is None:
        prompt=COMMON+"\n"+PHASES[args.phase]
    if args.attempt:
        prompt+="\nRead operator-feedback.json for the result of your preceding submission and revise it."
    (log/"prompt.txt").write_text(prompt,encoding="utf-8")
    start=time.monotonic()
    with (log/"trace.jsonl").open("wb") as out,(log/"stderr.log").open("wb") as err:
        process=subprocess.Popen(cmd+["--json","-"],cwd=work,env=env,stdin=subprocess.PIPE,stdout=out,stderr=err)
        try:
            process.communicate(prompt.encode("utf-8"),timeout=1500)
        except subprocess.TimeoutExpired:
            if os.name=="nt":
                subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],capture_output=True)
            else:
                process.kill()
            process.wait()
    events=[json.loads(line) for line in (log/"trace.jsonl").read_text(encoding="utf-8").splitlines() if line.startswith("{")]
    metrics=dict(arm=args.arm,phase=args.phase,seconds=round(time.monotonic()-start,2),exit_code=process.returncode,
                 model=args.model,usage=next((e["usage"] for e in reversed(events) if "usage" in e),None),
                 tool_calls=sum(e["type"]=="item.completed" and e["item"]["type"] in ("command_execution","mcp_tool_call") for e in events))
    (log/"metrics.json").write_text(json.dumps(metrics,indent=2),encoding="utf-8")
    if not getattr(args, "masked", False):
        print(json.dumps(metrics))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("codex","python","work"):parser.add_argument("--"+name,type=Path,required=True)
    for name in ("source","inventory"):parser.add_argument("--"+name,type=Path)
    parser.add_argument("--model",default="gpt-6.2-sol")
    parser.add_argument("--arm",choices=("stock","bsa"),required=True)
    parser.add_argument("--phase",choices=PHASES,required=True)
    parser.add_argument("--attempt")
    measure(parser.parse_args())
