"""Restore the pinned Windows x64 energy engine entirely inside this repository.
Run from the project's Python environment. No global installs or PATH changes.
"""
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parents[1]
URL="https://github.com/NatLabRockies/EnergyPlus/releases/download/v25.2.0/EnergyPlus-25.2.0-cf7368216c-Windows-x86_64.zip"
SHA="4136901f7e1708f6536d84278e26ad88b414c7efc905febf6d49c2539a36f3cd"
COMMIT="9f8b6bd0b5a58fd4f97cfd8b9f7393f222a1bb43"


# Matched against the verified 25.2.0 Windows x64 archive above. In
# particular, a matching executable alone cannot validate the runtime DLL.
HOST_FILES = {
    "energyplus.exe": "51715987663666eaff1c8d3bd6ac2d7fe0486d8bc93673eea87c6912a79103f0",
    "energyplusapi.dll": "5c65018272c8d53278f77fa2dae99f4526978bfcdd3f6c14b1cfe843bb5c4345",
    "ExpandObjects.exe": "87df19cd798a5265f7158e573e7b75102a0052502f42e9f43b0387db0b30c558",
    "Energy+.idd": "5f71380fdeb7d2456dbfb71913b90c40f87e109051c62c44f08577451974f44f",
}


def checked_host(executable):
    """Check the four RoomAir host files without running a user-supplied program."""
    path = Path(executable)
    if not path.is_absolute() or path.name.lower() != "energyplus.exe" or not path.is_file():
        raise ValueError("An absolute path to the pinned Windows energyplus.exe is required")
    path = path.resolve()
    if path.name.lower() != "energyplus.exe":
        raise ValueError("Choose the actual EnergyPlus executable")
    for name, expected in HOST_FILES.items():
        entry = path.with_name(name)
        if not entry.is_file() or entry.resolve().parent != path.parent:
            raise ValueError("Missing or redirected EnergyPlus file: " + name)
        with entry.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != expected:
                raise ValueError("Expected the pinned EnergyPlus 25.2.0 Windows x64 distribution: " + name)
    return path


def publish_verified_payload(source, target):
    """Retry short Windows locks without replacing another installation."""
    for delay in (0.1, 0.2, 0.4, 0.8, 1.6, 3.2, 4.0, None):
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"EnergyPlus destination appeared during setup: {target}")
        try:
            source.rename(target)
            return
        except PermissionError as error:
            if delay is None or getattr(error, "winerror", None) not in (5, 32):
                raise
            sleep(delay)


def verify_installation(archive, target):
    with zipfile.ZipFile(archive) as package:
        for member in package.infolist():
            if not (target / member.filename).resolve().is_relative_to(target.resolve()):
                raise RuntimeError("archive path escapes target")
        if not target.exists():
            with TemporaryDirectory(dir=target.parent) as staging:
                payload = Path(staging) / "energyplus"
                package.extractall(payload)
                publish_verified_payload(payload, target)
        for member in package.infolist():
            if member.is_dir():
                continue
            installed = target / member.filename
            if not installed.is_file() or installed.stat().st_size != member.file_size:
                raise RuntimeError(f"installed EnergyPlus file differs from verified archive: {member.filename}")
            with installed.open("rb") as disk_file, package.open(member) as archive_file:
                if hashlib.file_digest(disk_file, "sha256").digest() != hashlib.file_digest(archive_file, "sha256").digest():
                    raise RuntimeError(f"installed EnergyPlus file differs from verified archive: {member.filename}")


def restore(*,room_air=False):
    downloads = ROOT / "tools/downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    archive=downloads/"energyplus.zip"
    if not archive.exists():
        with TemporaryDirectory(dir=downloads) as temp:
            candidate=Path(temp)/"package.zip"
            urllib.request.urlretrieve(URL,candidate)
            with candidate.open("rb") as fp:
                if hashlib.file_digest(fp, "sha256").hexdigest() != SHA:
                    raise RuntimeError("Invalid EnergyPlus download")
            publish_verified_payload(candidate, archive)
    with archive.open("rb") as archive_file:
        actual=hashlib.file_digest(archive_file,"sha256").hexdigest()
    if actual != SHA:
        raise RuntimeError("EnergyPlus archive checksum mismatch; refusing extraction")
    target=ROOT/("tools/roomair-energyplus-25.2" if room_air else "tools/energyplus-25.2")
    exe=target/"EnergyPlus-25.2.0-cf7368216c-Windows-x86_64/energyplus.exe"
    verify_installation(archive, target)
    return exe,actual


def main():
    if sys.prefix==sys.base_prefix:
        raise RuntimeError("activate/create this repository's .venv first")
    if not Path(sys.prefix).resolve().is_relative_to(ROOT):
        raise RuntimeError("use a virtual environment inside this repository")
    if platform.system()!="Windows" or platform.machine().lower() not in ("amd64","x86_64"):
        raise RuntimeError("bootstrap currently supports Windows x64 only")
    subprocess.run([sys.executable,"-m","pip","install","openstudio==3.11.0"],check=True)
    exe,actual=restore()
    repo=ROOT/"tools/openstudio-mcp"
    if not repo.exists():
        subprocess.run(["git","clone","https://github.com/NatLabRockies/openstudio-mcp.git",str(repo)],check=True)
        subprocess.run(["git","-C",str(repo),"checkout",COMMIT],check=True)
    head=subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()
    dirty=subprocess.check_output(["git","-C",str(repo),"status","--porcelain"],text=True).strip()
    if head != COMMIT or dirty:
        raise RuntimeError("upstream checkout differs from inspected pin; do not overwrite it")
    subprocess.run([sys.executable,"-m","pip","install","-e",str(repo)],check=True)
    print(json.dumps({"energyplus":str(exe),"archive_sha256":actual,"openstudio_mcp_commit":head},indent=2))

if __name__ == "__main__":
    main()
