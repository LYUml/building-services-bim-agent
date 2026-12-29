"""Building services agent with a stable public module namespace."""
from pathlib import Path

__version__ = "0.1.0"

# Engineering workflows and saved commands address modules as bsa.<name>.
# Search the owned implementation folders without importing optional engines.
DOMAINS = (
    "air", "bim", "cad", "energy", "lighting", "networks", "optimization", "platform",
    "power", "simulation", "water", "workflow",
)
_PACKAGE = Path(__file__).resolve().parent
# Keep regular packages and the grouped modules on the same physical root.
# Editable installs on Windows can point at a junction while evidence paths
# are resolved before being made repository-relative.
__path__[0] = str(_PACKAGE)
__path__.extend(str(_PACKAGE / ("_" + domain)) for domain in DOMAINS)


def module_source(name):
    """Resolve a known in-package method file for source-bound verification."""
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts or relative.suffix != ".py":
        raise ValueError(f"Invalid method source: {name}")
    for base in __path__:
        candidate = Path(base) / relative
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(name)
