"""Launch a reviewed IronPython body with an empty UIApplication. No authoring calls."""

import hashlib
import json
from pathlib import Path
import subprocess
from textwrap import indent
import xml.etree.ElementTree as ET


def revit(script_path, new_run_directory):
    project = Path.cwd().resolve()
    source = Path(script_path).resolve(strict=True)
    target = Path(new_run_directory).resolve()
    if (
        not (project / "sentinel").is_file()
        or not source.is_relative_to(project)
        or not target.is_relative_to(project / "draft")
        or source.suffix.lower() != ".py"
    ):
        raise ValueError("Use this station and a new dispatch directory under draft")
    config = json.loads((project / "host.json").read_text(encoding="utf8"))
    application = Path(config["revit"])
    library = Path(config["runner"])
    if (
        application.name.lower() != "revit.exe"
        or hashlib.sha256(library.read_bytes()).hexdigest()
        != "257ee47cedb556465e998de52297f93769dd912378659ba8249fb069053adf6d"
    ):
        raise ValueError("Unexpected host")
    target.mkdir(parents=True, exist_ok=False)
    payload = target / "entry.py"
    program = "# coding: utf-8\nPROJECT = " + repr(str(project)) + "\ntry:\n"
    program += indent(source.read_text(encoding="utf-8-sig"), "    ")
    program += """
finally:
    from Autodesk.Revit import UI as _ui
    if __revit__.ActiveUIDocument is None and __revit__.Application.Documents.Size == 0:
        _cmd = _ui.RevitCommandId.LookupPostableCommandId(_ui.PostableCommand.ExitRevit)
        if __revit__.CanPostCommand(_cmd):
            __revit__.PostCommand(_cmd)
"""
    payload.write_text(program, encoding="utf8")
    doc = ET.Element("RevitAddIns")
    addin = ET.SubElement(doc, "AddIn", Type="Application")
    data = dict(
        Name="pyRevitRunner",
        Assembly=str(library),
        AddInId="D49D3677-61C4-47A8-BFFF-49E6616D54C1",
        FullClassName="PyRevitRunner.PyRevitRunnerApplication",
        VendorId="eirannejad",
    )
    for k, v in data.items():
        ET.SubElement(addin, k).text = v
    ET.ElementTree(doc).write(
        target / "local.addin", encoding="utf-8", xml_declaration=True
    )
    args = {
        "ScriptSource": str(payload),
        "SearchPaths": "",
        "Models": "",
        "EngineConfigs": '{"full_frame": true}',
        "LogFile": str(target / "runner.log"),
    }
    fields = [f' , "{k}", "' + v.replace('"', '""') + '"' for k, v in args.items()]
    journal = target / "invoke.txt"
    job = [
        "' Private trial API invocation",
        "Dim Jrn",
        "Set Jrn = CrsJournalScript",
        'Jrn.RibbonEvent "TabActivated:Add-Ins"',
        'Jrn.RibbonEvent "Execute external command:CustomCtrl_%CustomCtrl_%Add-Ins%pyRevitRunner%PyRevitRunnerCommand:PyRevitRunner.PyRevitRunnerCommand"',
        'Jrn.Data "APIStringStringMapJournalData" _',
        f" , {len(args)} _",
        " _\n".join(fields),
    ]
    journal.write_text("\n".join(job) + "\n", encoding="utf8")
    proc = subprocess.Popen([str(application), str(journal)], cwd=target)
    (target / "pid.txt").write_text(str(proc.pid), encoding="ascii")
    result = proc.wait(timeout=1080)
    if result:
        raise RuntimeError(f"Dedicated Revit process {proc.pid} exited with {result}")
    return result
