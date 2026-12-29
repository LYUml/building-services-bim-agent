"""Exact components from the official 26.1 Ubuntu 24.04 x86-64 archive."""

from .. import work_area
from ..source_refs import file_hash

COMMIT = "6f2e40d10250a105b49966baa24d843711e61048"
BUILD = "26.1.0-6f2e40d102"
VERSION = "EnergyPlus, Version " + BUILD
BASENAME = "EnergyPlus-" + BUILD + "-Linux-Ubuntu24.04-x86_64"
ARCHIVE = BASENAME + ".tar.gz"
URL = "https://github.com/NatLabRockies/EnergyPlus/releases/download/v26.1.0/" + ARCHIVE
SIZE = 240273063
SHA256 = "b651f4197bfc147a0f66dc92c58895d1748bdadb7a0288145fa9d50375edfbca"
EXECUTABLE = "energyplus-26.1.0"
API = "libenergyplusapi.so.26.1.0"
FILES = {
    "Energy+.schema.epJSON": "03e45cb8e8485155787a0df663868a6fd6690c04f639cbfc3c2ca8c61427638e",
    "Energy+.idd": "0bc882a38e9229c28289615ac6469a990f9050a4f95b071ac89584ffaac58e59",
    "libpython3.12.so.1.0": "29adb6c77737dbe989a58d041766d998f93898dcc6eefecb057a5eb22234261e",
    API: "fbad3e1750be9edde124846db9d51596a917991df8b8b0b414dc072580b74bc8",
    EXECUTABLE: "8bc414e178df1b98d889d04390484fd0a064494a9f1ca62b9eb9d8be286a6252",
    "LICENSE.txt": "6056c62430939d292fe52a0a7e1cf037d30b110ddb58fe4d51397531d187d653",
    "PythonLicense.txt": "3b1786f471dd2e125f5a6e877fa7d4bb62d585020a31d90e23b683f0d0f09c69",
}
ALIASES = {"energyplus": EXECUTABLE, "libenergyplusapi.so": API}
HINT = "Use bsa moosas install-annual with Ubuntu 24.04 x86-64 or its Ubuntu-24.04 WSL distribution"


def directory():
    return work_area.runtime("energyplus-261-ubuntu-6f2e40d102")


def verify(root):
    expected = FILES | {key: FILES[src] for key, src in ALIASES.items()}
    if not root.is_dir() or root.resolve() != root or set(p.name for p in root.iterdir()) != expected.keys():
        raise ValueError("Missing or unexpected EnergyPlus installation files. " + HINT)
    for name, checksum in expected.items():
        p = root / name
        if (
            not p.is_file()
            or p.is_symlink()
            or p.resolve() != p
            or p.stat().st_nlink != 1
            or file_hash(p) != checksum
        ):
            raise ValueError("Changed EnergyPlus component: " + name)
    return root
