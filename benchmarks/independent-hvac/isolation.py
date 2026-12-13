"""Measure the Windows CLI read barrier on disposable benchmark workspaces."""

import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess

from parity import require, sha

PROBE = """import importlib.util as util, json, os, pathlib, sys
def denied(argument):
    try:
        with open(argument,'rb') as handle:handle.read(1)
    except PermissionError:
        return True
    return False
from pathlib import Path
import ifcopenshell, ezdxf, fitz, numpy, scipy, shapely, reportlab
print(json.dumps(dict(
    cwd=str(Path.cwd()), probe=Path('sentinel').read_text(),
    protected=[denied(path) for path in sys.argv[1:]],
    bsa=util.find_spec('bsa') is not None
)))
"""


def folder(p):
    resolved = Path(p).resolve(strict=True)
    require(
        resolved.is_dir() and resolved.parent != resolved,
        "Use an existing trial directory",
    )
    return resolved


# Elevated Windows deny rules may persist for the shared sandbox group after
# command exit. Never apply one to a checkout, installation or future station.
STAMP = ".local-benchmark"


def initialize(path):
    """Create the only directories that may ever be denied to the benchmark CLI."""
    path = Path(path).resolve()
    path.mkdir(parents=True, exist_ok=False)
    (path / STAMP).write_text(secrets.token_hex(32), encoding="ascii")
    return reserve(path, "vault")


def reserve(path, name=None):
    base = folder(path)
    require((base / STAMP).is_file(), "Create the isolated trial first")
    require(name in (None, "vault"), "Fresh anonymous workspace required")
    work = base / (name or "station-" + secrets.token_hex(10))
    work.mkdir()
    (work / "sentinel").write_text(secrets.token_hex(16), encoding="ascii")
    return work


def retire(work):
    """Only after sealing a job and copying its submission into the vault."""
    work = folder(work)
    require(
        work.name.startswith("station-") and (work / "sentinel").is_file(),
        "Unknown station",
    )
    with (work / ".retired").open("x", encoding="ascii") as f:
        f.write(sha(work / "sentinel"))


def profile(work, barriers):
    here = folder(work)
    roots = sorted({folder(p) for p in barriers})
    base = here.parent
    require(
        (base / STAMP).is_file()
        and here.name.startswith("station-")
        and (here / "sentinel").is_file()
        and not (here / ".retired").exists(),
        "Use a new station in the isolated study",
    )
    require(
        base / "vault" in roots and set(base.iterdir()) == {base / STAMP, here, *roots},
        "Protect the private vault and all previous work",
    )
    require(
        roots
        and all(
            p.parent == base
            and p != here
            and (p / "sentinel").is_file()
            and (
                p.name == "vault"
                or (
                    p.name.startswith("station-")
                    and (p / ".retired").is_file()
                    and (p / ".retired").read_text(encoding="ascii")
                    == sha(p / "sentinel")
                )
            )
            for p in roots
        ),
        "Only a disposable vault or closed station can be hidden",
    )
    denied = ",".join(json.dumps(p.as_posix()) + '="deny"' for p in roots)
    # The native Windows elevated sandbox requires effective read access at :root.
    table = '{":root"="read",":workspace_roots"={"."="write"},' + denied + "}"
    return [
        "-c",
        'windows.sandbox="elevated"',
        "-c",
        "permissions.entry.filesystem=" + table,
        "-c",
        "permissions.entry.network.enabled=false",
        "-c",
        'default_permissions="entry"',
    ]


def environment(work, python, augmented):
    allowed = {
        "APPDATA",
        "COMMONPROGRAMFILES",
        "COMMONPROGRAMFILES(X86)",
        "COMMONPROGRAMW6432",
        "COMPUTERNAME",
        "COMSPEC",
        "HOMEDRIVE",
        "HOMEPATH",
        "LOCALAPPDATA",
        "NUMBER_OF_PROCESSORS",
        "OS",
        "PATHEXT",
        "PROCESSOR_ARCHITECTURE",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMW6432",
        "PUBLIC",
        "SYSTEMDRIVE",
        "SYSTEMROOT",
        "USERDOMAIN",
        "USERNAME",
        "USERPROFILE",
        "WINDIR",
    }
    env = {k.upper(): v for k, v in os.environ.items() if k.upper() in allowed}
    win = Path(env["WINDIR"])
    scratch = work / "scratch"
    scratch.mkdir(exist_ok=True)
    require(
        scratch.resolve() == scratch and scratch.is_dir(), "Use private local scratch"
    )
    options = dict(
        PATH=os.pathsep.join(
            map(
                str,
                (
                    python.parent,
                    win / "System32",
                    win,
                    win / "System32/WindowsPowerShell/v1.0",
                ),
            )
        ),
        TEMP=str(scratch),
        TMP=str(scratch),
        TMPDIR=str(scratch),
        PYTHONNOUSERSITE="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
    )
    if augmented:
        options["BSA_PROJECT_ROOT"] = str(work)
    else:
        require(
            shutil.which("bsa", path=options["PATH"]) is None,
            "Control PATH exposes BSA",
        )
    env.update(options)
    return env, options


def inspect(codex, python, work, files, augmented):
    require(os.name == "nt", "Native Windows preflight only")
    work = folder(work)
    blocked = [Path(p).resolve(strict=True) for p in files]
    require(all(p.is_file() for p in blocked), "Use known files as probes")
    flags = profile(work, [p.parent for p in blocked])
    env, options = environment(work, python, augmented)
    cmd = [
        codex,
        "sandbox",
        "-C",
        work,
        "-P",
        "entry",
        *flags,
        "--",
        python,
        "-I",
        "-B",
        "-c",
        PROBE,
        *blocked,
    ]
    r = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf8",
        cwd=work,
        env=env,
        timeout=300,
    )
    require(r.returncode == 0, "Sandbox probe error " + r.stderr[-250:])
    obs = json.loads(r.stdout)
    require(
        Path(obs["cwd"]).resolve() == work
        and obs["probe"] == (work / "sentinel").read_text(),
        "Probe location changed",
    )
    require(
        obs["protected"] == [True] * len(blocked) and obs["bsa"] is augmented,
        "Read barrier or package visibility failed",
    )
    return dict(blocked=len(blocked), bsa=obs["bsa"], codex_sha256=sha(codex))


def session_command(codex, python, work, barriers, augmented, model, effort):
    work = folder(work)
    env, options = environment(work, python, augmented)
    cmd = [
        codex,
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--skip-git-repo-check",
        "-C",
        work,
        *profile(work, barriers),
        "-m",
        model,
        "-c",
        "model_reasoning_effort=" + json.dumps(effort),
        "-c",
        'web_search="disabled"',
    ]
    for feature in (
        "apps",
        "browser_use",
        "computer_use",
        "plugins",
        "image_generation",
        "memories",
        "multi_agent",
        "shell_snapshot",
    ):
        cmd += ["--disable", feature]
    for name, value in options.items():
        cmd += ["-c", "shell_environment_policy.set." + name + "=" + json.dumps(value)]
    return [*cmd, "--json", "-"], env


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("codex", "python", "work"):
        parser.add_argument(name, type=Path)
    parser.add_argument("blocked", nargs="+", type=Path)
    parser.add_argument("--augmented", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            inspect(args.codex, args.python, args.work, args.blocked, args.augmented),
            indent=2,
        )
    )
