"""Find installed Windows SDK components. Model data cannot provide paths or invoke a host."""

import os
import subprocess
from functools import lru_cache
from pathlib import Path

from ...source_refs import file_hash

API_NAME = "SketchUpAPI.dll"
COMMON = "SketchUpCommonPreferences.dll"
HINT = "Install a supported SketchUp for Windows or set BSA_SKETCHUP_API to an absolute SketchUpAPI.dll path."
# No interpolation of paths into PowerShell code.
_INSPECT = r"""
$ErrorActionPreference = 'Stop'
foreach ($name in 'SketchUpAPI.dll','SketchUpCommonPreferences.dll') {
    $file = Join-Path $env:BSA_SKP_DIRECTORY $name
    $sig = Microsoft.PowerShell.Security\Get-AuthenticodeSignature -LiteralPath $file
    if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch '^CN=Trimble (Inc\.|Navigation Limited),') { exit 9 }
    (Microsoft.PowerShell.Utility\Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash
}
"""


def _selected():
    selected = os.environ.get("BSA_SKETCHUP_API")
    if selected:
        path = Path(selected)
        if not path.is_absolute() or path.name.lower() != API_NAME.lower():
            raise ValueError(HINT)
        return path
    root = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "SketchUp"
    for year in range(2026, 2022, -1):
        path = root / f"SketchUp {year}" / API_NAME
        if path.is_file():
            return path
    raise ValueError(HINT)


def digests(path):
    return tuple(file_hash(p) for p in (path, path.with_name(COMMON)))


@lru_cache(maxsize=4)
def _validate(path, hashes):
    system = Path(os.environ["SystemRoot"]) / "System32"
    powershell = system / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "SYSTEMDRIVE",
            "PROGRAMFILES",
            "USERPROFILE",
            "TEMP",
            "TMP",
            "LOCALAPPDATA",
            "APPDATA",
        }
    }
    env.update(
        BSA_SKP_DIRECTORY=str(path.parent), PSModulePath=str(powershell.parent / "Modules"), PATH=str(system)
    )
    try:
        result = subprocess.run(
            [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _INSPECT],
            cwd=system,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Could not verify SketchUp library signatures") from exc
    if result.returncode or tuple(result.stdout.decode("ascii", errors="replace").lower().split()) != hashes:
        raise ValueError("Both SketchUp libraries must have valid Trimble signatures")


def library(host):
    """Locate the pair without launching any process or reading library contents."""

    if os.name != "nt" or not os.environ.get("SystemRoot"):
        raise ValueError(HINT)
    path = _selected().resolve()
    other = path.with_name(COMMON)
    if (
        not path.is_absolute()
        or path.name.lower() != API_NAME.lower()
        or not path.is_file()
        or not other.is_file()
        or other.resolve() != other
        or path.drive.startswith("\\\\")
    ):
        raise ValueError(HINT)
    return path


def verified():
    """Authenticate actual file contents just before an exchange operation."""
    path = library(None)
    hashes = digests(path)
    _validate(path, hashes)
    return path, hashes
