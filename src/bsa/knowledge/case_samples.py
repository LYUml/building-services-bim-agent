"""Opt-in, fixed-source buildingSMART community examples. No project-supplied URLs."""
from pathlib import Path
import shutil
from urllib.parse import quote
from urllib.request import urlopen

from bsa import workspace
from bsa.source_refs import file_hash
from .sample_catalogue import (
    CREDITS as CREDITS, REPO as REPO, REVISION as REVISION, SAMPLES as SAMPLES,
    SOURCE as SOURCE, attribution as attribution,
)

def sample(key, out):
    from tempfile import TemporaryDirectory
    from .cases import extract

    out = Path(out).resolve()
    if key not in SAMPLES or not workspace.intake_output(out) or out.exists():
        raise ValueError("Select a registered sample and fresh project output")
    project, name, digest = SAMPLES[key]
    relative = quote("IFC 2.3.0.1 (IFC 2x3)/" + name)
    url = f"https://media.githubusercontent.com/media/{REPO}/{REVISION}/{relative}"
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        path = Path(temp) / Path(name).name
        with urlopen(url, timeout=90) as response, path.open("xb") as dest:
            shutil.copyfileobj(response, dest)
        if file_hash(path) != digest:
            raise ValueError("Public IFC differs from its pinned LFS object")
        # Failed downloads and geometry reads leave the requested name available for retry.
        staged = Path(temp) / "indexed"
        record = extract(path, staged, project, "CC-BY-4.0", attribution(project, name))
        if out.exists():
            raise ValueError("Case output already exists")
        staged.rename(out)
        return dict(record, receipt=str(out / "case.json"))
