"""Check the installed candidate and prepare a separate equal-library control environment."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

IDENTITY = "building-services-agent"
RUNTIME = "Scripts/python.exe"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def installed(folder, archive, receipt):
    package = folder / "BSA"
    install = read(folder / "clean-release.json")
    source = read(receipt)
    digest = sha(archive)
    require(
        install["archive_sha256"] == digest == source["sha256"]
        and install["command"] == ["Setup.cmd"]
        and install["exit_code"] == 0
        and install["empty_roaming_and_local_profiles"] is True
        and install["uses_installed_licensed_autodesk_hosts"] is True
        and set(install["prior_tools_on_path"])
        == {"python", "py", "git", "pip", "node", "bsa"}
        and all(v is None for v in install["prior_tools_on_path"].values())
        and install["revit_exit_codes"]
        and not any(install["revit_exit_codes"]),
        "Missing clean setup or native host exit",
    )
    check = read(package / ".bsa/setup-result.json")
    require(
        check["floor_saved_closed_reopened"]
        and check["floor_rooms"] == install["rooms"] > 0
        and check["floor_sheets"] == install["sheets"] > 0
        and check["floor_schedule_members"] == install["members"] > 0,
        "Missing floor check",
    )
    verified = set()
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            path = (package / entry.filename).resolve(strict=True)
            require(
                path.is_relative_to(package.resolve())
                and path not in verified
                and sha(path) == hashlib.sha256(z.read(entry)).hexdigest(),
                f"Installed file mismatch {entry.filename}",
            )
            verified.add(path)
    require(
        len(verified) >= source["verified_committed_members"] > 0,
        "Missing committed files",
    )
    return dict(
        commit=source["commit"],
        archive=digest,
        verified_files=len(verified),
        revit_exits=install["revit_exit_codes"],
        sheets=install["sheets"],
        members=install["members"],
        rooms=install["rooms"],
    )


def runtime(py):
    # Isolated import resolution includes only the installation and its own virtual environment.
    script = """import importlib.metadata as m, importlib.util, json, platform, sys
print(json.dumps(dict(
 executable=sys._base_executable, version=platform.python_version(), arch=platform.machine(),
 packages={d.name:d.version for d in m.distributions()}, bsa=importlib.util.find_spec('bsa') is not None
)))"""
    return json.loads(
        subprocess.check_output([py, "-I", "-B", "-c", script], text=True)
    )


def requirements(candidate):
    data = runtime(candidate)
    rows = data["packages"].copy()
    require(data["bsa"] and IDENTITY in rows, "Missing installed BSA")
    del rows[IDENTITY]
    for key, value in rows.items():
        require(
            re.fullmatch(r"[A-Za-z0-9][0-9A-Za-z._-]*", key)
            and re.fullmatch(r"[0-9][0-9A-Za-z.+!-]*", value),
            "Expected simple installed version pins",
        )
    return rows


def prepare(candidate, control):
    require(not control.exists(), "Use a fresh control directory")
    wanted = requirements(candidate)
    base = runtime(candidate)["executable"]
    subprocess.run([base, "-I", "-m", "venv", control], check=True)
    interpreter = control / RUNTIME
    subprocess.run(
        [
            interpreter,
            "-I",
            "-m",
            "pip",
            "--isolated",
            "install",
            "--no-input",
            "--disable-pip-version-check",
            "--no-deps",
            "--no-compile",
            *(f"{k}=={v}" for k, v in sorted(wanted.items())),
        ],
        check=True,
    )
    subprocess.run([interpreter, "-I", "-m", "pip", "--isolated", "check"], check=True)


def compare(candidate, control):
    before = runtime(candidate)
    plain = runtime(control)
    pins = requirements(candidate)
    require(
        not plain["bsa"] and not (control.parent / "bsa.exe").exists(),
        "BSA visible in control",
    )
    require(
        plain["packages"] == pins
        and plain["arch"] == before["arch"]
        and plain["version"] == before["version"]
        and sha(plain["executable"]) == sha(before["executable"]),
        "Different runtime or library distribution",
    )
    require(candidate.resolve() != control.resolve(), "Separate interpreters required")
    data = json.dumps(pins, sort_keys=True, separators=(",", ":")).encode()
    return dict(
        python=before["version"],
        arch=before["arch"],
        base_sha256=sha(before["executable"]),
        libraries=len(pins),
        versions_sha256=hashlib.sha256(data).hexdigest(),
        control_imports_bsa=plain["bsa"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "archive", "receipt", "control"):
        p.add_argument(name, type=Path)
    p.add_argument("--prepare", action="store_true")
    a = p.parse_args()
    result = installed(a.folder, a.archive, a.receipt)
    candidate = a.folder / "BSA/.bsa/venv" / RUNTIME
    if a.prepare:
        prepare(candidate, a.control)
    result["comparison"] = compare(candidate, a.control / RUNTIME)
    print(json.dumps(result, indent=2))
