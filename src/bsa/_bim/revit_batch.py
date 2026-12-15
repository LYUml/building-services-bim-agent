"""Submit a BSA-owned external command to a dedicated Revit process using pyRevitRunner."""
import ast
import json
from pathlib import Path
import subprocess
import sys
from textwrap import indent
import time
import xml.etree.ElementTree as ET

from .source_refs import file_hash


RUNNER_SHA256 = "257ee47cedb556465e998de52297f93769dd912378659ba8249fb069053adf6d"


def check_program(body):
    """Check fixed BSA commands before launch. This cannot certify the Revit API."""
    try:
        # CPython 3.13 raised the minimum grammar requested through ast.parse.
        grammar = (3, 4) if sys.version_info < (3, 13) else (3, 7)
        tree = ast.parse(body, filename="Revit command", feature_version=grammar)
    except SyntaxError as exc:
        raise ValueError(f"Check IronPython 3.4 syntax at line {exc.lineno}. {exc.msg}") from exc
    # commonpath was added in Python 3.5. Resolve and check project roots in the
    # controller. In the host, compare exact paths to controller-owned targets.
    missing = {"os.path.commonpath", "ntpath.commonpath"}
    message = "IronPython 3.4 lacks commonpath. Check containment in the controller."
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.JoinedStr, ast.AsyncFunctionDef, ast.Await, ast.AnnAssign)):
            raise ValueError(f"Check IronPython 3.4 syntax at line {node.lineno}")
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for part in node.names:
                if isinstance(node, ast.Import):
                    path = part.name if part.asname else part.name.split(".")[0]
                    name = part.asname or path
                else:
                    path = str(node.module) + "." + part.name
                    name = part.asname or part.name
                if path in {"os", "os.path", "ntpath"}:
                    aliases[name] = path
                if path in missing:
                    raise ValueError(message)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "commonpath":
            name, _, tail = ast.unparse(node).partition(".")
            if aliases.get(name, name) + "." + tail in missing:
                raise ValueError(message + f" Line {node.lineno}.")


def start(directory, revit, runner, job, body):
    """Internal controller used by fixed engineering operations. No global add-in registration."""
    directory, revit, runner = (Path(p).resolve() for p in (directory, revit, runner))
    if not revit.is_file() or revit.name.lower() != "revit.exe" or file_hash(runner) != RUNNER_SHA256:
        raise ValueError("The installed Revit host and pinned pyRevitRunner build are required")
    if not (runner.parent.parent.parent/"pyRevitLabs.PyRevit.dll").is_file():
        raise ValueError("The Revit runner is missing its shared assemblies. Run Setup.cmd to repair the runtime.")
    owned = [str(Path(job[key]).resolve()).lower() for key in ("model","issued")
             if job.get(key) and Path(job[key]).resolve().is_relative_to(directory.parent)]
    finish = """finally:
    if __revit__.ActiveUIDocument is None:
        for candidate in list(__revit__.Application.Documents):
            if (candidate.IsValidObject and not candidate.IsLinked and not candidate.IsModified
                    and not candidate.IsModifiable and str(candidate.PathName).lower() in OWNED_COPIES):
                candidate.Close(False)
        if __revit__.Application.Documents.Size == 0:
            from Autodesk.Revit import UI
            exit_id = UI.RevitCommandId.LookupPostableCommandId(UI.PostableCommand.ExitRevit)
            if __revit__.CanPostCommand(exit_id): __revit__.PostCommand(exit_id)
""".replace("OWNED_COPIES",repr(owned))
    receipt_api = Path(__file__).with_name("_native_receipt.py").read_text(encoding="utf8")
    check_program(receipt_api + "\ntry:\n" + indent(body, "    ") + "\n" + finish)
    directory.mkdir(parents=True, exist_ok=False)
    script = directory / "Issue.py"
    script.write_text("# coding: utf-8\n" + receipt_api + "\nJOB = " + repr(job) + "\ntry:\n" + indent(body,"    ") + "\n" + finish,
                      encoding="utf-8")
    xml = ET.Element("RevitAddIns")
    addin = ET.SubElement(xml, "AddIn", Type="Application")
    for key, value in (("Name","pyRevitRunner"),("Assembly",str(runner)),
                       ("AddInId","D49D3677-61C4-47A8-BFFF-49E6616D54C1"),
                       ("FullClassName","PyRevitRunner.PyRevitRunnerApplication"),("VendorId","eirannejad")):
        ET.SubElement(addin,key).text = value
    ET.ElementTree(xml).write(directory/"PyRevitRunner.addin", encoding="utf-8", xml_declaration=True)
    journal = directory/"BSA batch.txt"
    journal.write_text(
        "' BSA private native API job\nDim Jrn\nSet Jrn = CrsJournalScript\n"
        'Jrn.RibbonEvent "TabActivated:Add-Ins"\n'
        'Jrn.RibbonEvent "Execute external command:CustomCtrl_%CustomCtrl_%Add-Ins%pyRevitRunner%PyRevitRunnerCommand:PyRevitRunner.PyRevitRunnerCommand"\n'
        'Jrn.Data "APIStringStringMapJournalData" _\n , 5 _\n'
        f' , "ScriptSource", "{script}" _\n , "SearchPaths", "" _\n , "Models", "" _\n'
        f' , "EngineConfigs", "{{""full_frame"": true}}" _\n , "LogFile", "{directory / "native.log"}"\n',
        encoding="utf-8")
    return subprocess.Popen([str(revit),str(journal)],cwd=directory)


def check_engine_log(directory):
    log = Path(directory)/"native.log"
    if log.is_file() and log.stat().st_size:
        with log.open(encoding="utf-8-sig",errors="replace") as stream:
            first = stream.readline(2048).strip()
        if first.startswith(("System.IO.FileNotFoundException:", "System.IO.FileLoadException:")):
            raise RuntimeError(f"The private Revit runner could not load an assembly. {first}")


def wait_for_exit(process, timeout=60):
    try:
        status = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Private Revit process {process.pid} is still open. Inspect its documents before retrying.") from exc
    if status:
        raise RuntimeError(f"Private Revit process {process.pid} exited with status {status}")
    return status


def wait(receipt, process, timeout=600):
    receipt = Path(receipt)
    deadline = time.monotonic() + timeout
    while not receipt.exists():
        check_engine_log(receipt.parent/"host")
        if process.poll() is not None or time.monotonic() >= deadline:
            raise RuntimeError(f"Revit did not return {receipt.name}. Inspect the private batch journal.")
        time.sleep(0.5)
    result=json.loads(receipt.read_text(encoding="utf-8-sig"))
    if "error" in result:
        raise ValueError(result["error"])
    return result
