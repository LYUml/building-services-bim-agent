"""Run the published ZIP's unmodified Setup.cmd in empty Windows dependency profiles."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from bsa import work_area


def run(archive,expected,out=None,*,retire_runtime=None):
    # Explicit paths have existing downstream consumers that replay the installation.
    disposable = out is None
    if retire_runtime is None:
        retire_runtime = out is None
    if out is None:
        out = work_area.tests() / ("qa-" + uuid.uuid4().hex[:12])
    with work_area.scratch() as scratch:
        return _install(archive,expected,out,scratch,retire_runtime,disposable)


def _retire_unpacked(archive, expected, package, identity):
    """Keep the original ZIP, generated outputs, edited files and installation receipts."""
    removed = 0
    sources = {
        ".agents", ".github", "adapters", "benchmarks", "contracts", "docs",
        "examples", "locks", "regulations", "scripts", "sources", "src", "tests",
        "third_party",
    }
    try:
        work_area._plain(package)
        if not os.path.samestat(identity, package.lstat()):
            return 0
        with archive.open("rb") as raw:
            if hashlib.file_digest(raw, "sha256").hexdigest() != expected:
                return 0
            with zipfile.ZipFile(raw) as saved:
                for entry in saved.infolist():
                    parts = entry.filename.split("/")
                    if entry.is_dir() or parts[0] not in sources or any(
                        not s or s in (".", "..") or "\\" in s or ":" in s for s in parts
                    ):
                        continue
                    path = package.joinpath(*parts)
                    work_area._plain(path)
                    if not path.is_file():
                        continue
                    old = path.lstat()
                    if old.st_nlink != 1 or old.st_size != entry.file_size:
                        continue
                    with saved.open(entry) as original:
                        digest = hashlib.file_digest(original, "sha256").hexdigest()
                    if (os.path.samestat(identity, package.lstat())
                            and work_area.retire_copy(path, old, digest)):
                        removed += 1
    except (OSError, ValueError, zipfile.BadZipFile):
        pass  # A changed profile, unavailable archive or a lock leaves the rest in place.
    return removed


def _install(archive,expected,out,scratch,retire_runtime,disposable=False):
    with archive.open("rb") as stream:digest=hashlib.file_digest(stream,"sha256").hexdigest()
    if digest!=expected:raise ValueError("Release ZIP differs from its SHA256SUMS entry")
    out=out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    package=out/"BSA"
    package.mkdir()
    identity=package.lstat()
    with zipfile.ZipFile(archive) as source:
        if any(not (package/entry.filename).resolve().is_relative_to(package) for entry in source.infolist()):
            raise ValueError("Invalid release archive path")
        source.extractall(package)
    if retire_runtime and ((package/".bsa").exists() or (package/"tools").exists()):
        raise ValueError("Expected a source-only test package before retiring runtimes")
    for name in ("local","roaming","pip-user"):(out/name).mkdir()
    local_identity=(out/"local").lstat()
    for name in ("tmp","pip-cache"):(scratch/name).mkdir()
    win=Path(os.environ["SystemRoot"])
    env=dict(os.environ)
    for k in ("BSA_PROJECT_ROOT","BSA_SETUP_PYTHON","VIRTUAL_ENV","CONDA_PREFIX","PYTHONPATH","PYTHONHOME",
              "PYTHONPYCACHEPREFIX","PIP_FIND_LINKS","PIP_EXTRA_INDEX_URL","PIP_INDEX_URL","PIP_NO_INDEX","NODE_PATH"):
        env.pop(k,None)
    env.update(PATH=os.pathsep.join(str(p) for p in (win/"System32",win/"System32/WindowsPowerShell/v1.0",win)),
               APPDATA=str(out/"roaming"),LOCALAPPDATA=str(out/"local"),TEMP=str(scratch/"tmp"),TMP=str(scratch/"tmp"),
               TMPDIR=str(scratch/"tmp"),BSA_WORK_ROOT=str(out),
               PIP_CACHE_DIR=str(scratch/"pip-cache"),PYTHONUSERBASE=str(out/"pip-user"),PYTHONNOUSERSITE="1",PIP_CONFIG_FILE="NUL")
    excluded={name:shutil.which(name,path=env["PATH"]) for name in ("python","py","git","pip","node","bsa")}
    if any(excluded.values()):raise ValueError("Development tools are visible to the clean installation")
    report=dict(archive_sha256=digest,command=["Setup.cmd"],prior_tools_on_path=excluded,
                empty_roaming_and_local_profiles=True,uses_installed_licensed_autodesk_hosts=True)
    write=lambda: (out/"clean-release.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    write()
    with (out/"setup.log").open("wb") as log:
        proc=subprocess.run([win/"System32/cmd.exe","/d","/c","Setup.cmd"],cwd=package,env=env,stdout=log,stderr=subprocess.STDOUT)
    report["exit_code"]=proc.returncode
    write()
    if proc.returncode:raise RuntimeError("Setup.cmd failed. See "+str(out/"setup.log"))
    result=json.loads((package/".bsa/setup-result.json").read_text(encoding="utf-8"))
    server=Path(result["revit_mcp"]["server"]).resolve()
    if not server.is_relative_to(out/"local") or not result["floor_saved_closed_reopened"]:
        raise ValueError("The fresh bridge installation and actual native floor reopen are required")
    delivery=json.loads(Path(result["floor_evidence"]).read_text(encoding="utf-8"))
    exits=[delivery["revit_exit_code"]]
    if delivery.get("schema")=="bsa.air-floor-issue/1":
        if delivery["status"]!="pass" or not delivery.get("cad") or not delivery["saved_closed_reopened"]:
            raise ValueError("The reopened installed floor and DWGs must pass their checks")
        duties=delivery["duty_review"]
        record=Path(result["floor_duty_evidence"])
        raw=record.read_bytes()
        data=json.loads(raw)
        if (duties!=result["floor_duty_review"] or duties["sha256"]!=hashlib.sha256(raw).hexdigest()
                or data["whole_system_accepted"] is not False or data["status"]!="pass"
                or data["failures"] or data["scheduled"]!=delivery["schedule_members"]
                or len(data["unverified_existing"])!=duties["existing_unverified"]):
            raise ValueError("Installed airflow evidence differs from the reopened order")
        report["floor_duty_review"]=duties
    else:
        exits.append(delivery["whole_storey"]["revit_exit_code"])
        if delivery.get("design_status","pass")!="pass":
            raise ValueError("The installed branch design failed its review")
    if any(exits):
        raise ValueError("Every dedicated Revit process must exit after checking its saved documents")
    report.update(rooms=result["floor_rooms"],members=result["floor_schedule_members"],sheets=result["floor_sheets"],
                  revit_exit_codes=exits,
                  floor_model=result["floor_model"],floor_dwg=result["floor_dwg"],floor_plot=result["floor_plot"],
                  native_evidence=result["floor_evidence"],fresh_bridge_sha256=result["revit_mcp"]["server_sha256"])
    report["installation"] = str(out)
    if retire_runtime:
        report["retained_runtime_directories"] = work_area.retire_installation(
            package, identity, local_identity=local_identity
        )
        if disposable:
            report["retired_source_copies"] = _retire_unpacked(archive, digest, package, identity)
    write()
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--sha256",required=True)
    p.add_argument("--out",type=Path,help="Explicit fresh installation to keep for downstream replay")
    group=p.add_mutually_exclusive_group()
    group.add_argument("--retire-runtime",dest="retire",action="store_true",default=None,
                       help="Release generated runtimes after successful verification")
    group.add_argument("--keep-runtime",dest="retire",action="store_false",
                       help="Keep the installation when another test will reuse it")
    a=p.parse_args()
    print(json.dumps(run(a.archive,a.sha256,a.out,retire_runtime=a.retire),indent=2))
